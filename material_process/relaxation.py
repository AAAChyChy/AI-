"""轧后空冷弛豫与再结晶软化模块。"""

import math

from .models import (
    AdjustmentSuggestion,
    MaterialProperties,
    MaterialState,
    ProcessRequirements,
    RelaxationParameters,
    StageResult,
    bounded_constraint,
    copy_state,
)
from .temperature_field import SevenPointTemperatureField, ThermalBoundary


def _recrystallization_fraction(
    temperature_c: float,
    time_s: float,
    strain: float,
    strain_rate_s: float,
    coefficients,
) -> float:
    # 默认值为可替换的工艺级参数；生产应用前必须按目标材料重新标定。
    n = coefficients.get("srx_n", 1.6)
    b = coefficients.get("srx_B", 8.0e-11)
    p = coefficients.get("srx_p", -0.5048)
    q = coefficients.get("srx_q", -0.3149)
    activation = coefficients.get("srx_Q_j_mol", 244585.53)
    temperature_k = max(temperature_c + 273.15, 1.0)
    t05 = (
        b
        * max(strain, 1e-6) ** p
        * max(strain_rate_s, 1e-6) ** q
        * math.exp(activation / (8.314 * temperature_k))
    )
    return 1.0 - math.exp(-0.693 * (max(time_s, 0.0) / max(t05, 1e-9)) ** n)


def _hardness_304(
    finish_temperature_c: float, strain: float, strain_rate_s: float, time_s: float
) -> float:
    return (
        117.885338
        * math.exp(997.492372 / (finish_temperature_c + 273.15))
        * max(strain_rate_s, 1e-6) ** 0.014460
        * max(strain, 1e-6) ** 0.103092
        * math.exp(-0.483143 * strain)
        - 4.944470 * max(time_s, 0.0) ** 0.566739
    )


def run_relaxation(
    material: MaterialProperties,
    params: RelaxationParameters,
    requirements: ProcessRequirements,
    state: MaterialState,
) -> StageResult:
    result_state = copy_state(state)
    thickness_mm = float(result_state.metadata["exit_thickness_mm"])
    solver = SevenPointTemperatureField(thickness_mm, material)
    boundary = ThermalBoundary(
        ambient_temperature_c=params.ambient_temperature_c,
        convection_w_m2k=params.convection_w_m2k,
        include_radiation=True,
    )
    history = solver.run(
        result_state.temperatures_c,
        params.duration_s,
        params.time_step_s,
        boundary,
        boundary,
    )
    result_state.temperatures_c = history[-1]

    strain_rate = float(result_state.metadata["strain_rate_s"])
    result_state.recrystallization_fractions = [
        _recrystallization_fraction(
            temperature,
            params.duration_s,
            strain,
            strain_rate,
            material.model_coefficients,
        )
        for temperature, strain in zip(
            result_state.temperatures_c, result_state.strains
        )
    ]
    mean_strain = sum(result_state.strains) / 7
    result_state.hardness_hv = _hardness_304(
        float(result_state.metadata["finish_temperature_c"]),
        mean_strain,
        strain_rate,
        params.duration_s,
    )
    hardness_to_strength = material.model_coefficients.get(
        "hardness_to_strength_mpa_per_hv"
    )
    if hardness_to_strength is not None:
        result_state.strength_mpa = result_state.hardness_hv * hardness_to_strength

    delta = max(result_state.temperatures_c) - min(result_state.temperatures_c)
    min_srx = min(result_state.recrystallization_fractions)
    constraints = [
        bounded_constraint(
            "最低再结晶率",
            min_srx,
            lower=requirements.min_recrystallization_fraction,
        ),
        bounded_constraint(
            "室温硬度",
            result_state.hardness_hv,
            lower=requirements.hardness_min_hv,
            upper=requirements.hardness_max_hv,
            unit="HV",
        ),
        bounded_constraint(
            "截面温差",
            delta,
            upper=requirements.max_section_delta_c,
            unit="℃",
        ),
    ]
    suggestions = []
    if min_srx < requirements.min_recrystallization_fraction:
        suggestions.extend(
            [
                AdjustmentSuggestion(
                    "relaxation.duration_s",
                    "increase",
                    "延长弛豫时间可提高最低点再结晶率。",
                ),
                AdjustmentSuggestion(
                    "finish_rolling.finish_temperature_c",
                    "increase",
                    "较高终轧温度可加速静态再结晶。",
                ),
            ]
        )
    if result_state.hardness_hv > requirements.hardness_max_hv:
        suggestions.append(
            AdjustmentSuggestion(
                "relaxation.duration_s", "increase", "增加软化时间以降低硬度。"
            )
        )

    result_state.metadata["relaxation_time_s"] = params.duration_s
    return StageResult(
        name="relaxation",
        passed=all(item.passed for item in constraints),
        state=result_state,
        metrics={
            "min_recrystallization_fraction": min_srx,
            "mean_recrystallization_fraction": sum(
                result_state.recrystallization_fractions
            )
            / 7,
            "hardness_hv": result_state.hardness_hv,
            "section_delta_c": delta,
        },
        constraints=constraints,
        suggestions=suggestions,
    )
