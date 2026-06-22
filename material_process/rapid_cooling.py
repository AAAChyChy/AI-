"""快速冷却与连续冷却碳化物析出风险模块。"""

from typing import List

from .models import (
    AdjustmentSuggestion,
    MaterialProperties,
    MaterialState,
    ProcessRequirements,
    RapidCoolingParameters,
    StageResult,
    bounded_constraint,
    copy_state,
)
from .temperature_field import SevenPointTemperatureField, ThermalBoundary


def precipitation_incubation_s(
    temperature_c: float, finish_temperature_c: float, strain: float, strain_rate_s: float
) -> float:
    a = (
        -0.018103
        + 0.000055 * finish_temperature_c
        + 0.004850 * strain
        + 0.000057 * strain_rate_s
    )
    b = (
        13.7290
        - 0.0732 * finish_temperature_c
        - 6.9167 * strain
        - 0.0775 * strain_rate_s
    )
    c = (
        -3748.6639
        + 28.4363 * finish_temperature_c
        + 704.1667 * strain
        - 17.6943 * strain_rate_s
    )
    return max(a * temperature_c * temperature_c + b * temperature_c + c, 1.0)


def accumulate_precipitation(
    indices: List[float],
    temperatures_c: List[float],
    dt_s: float,
    finish_temperature_c: float,
    strains: List[float],
    strain_rate_s: float,
) -> List[float]:
    updated = list(indices)
    for i, temperature in enumerate(temperatures_c):
        if 450.0 <= temperature <= 900.0:
            updated[i] += dt_s / precipitation_incubation_s(
                temperature, finish_temperature_c, strains[i], strain_rate_s
            )
    return updated


def run_rapid_cooling(
    material: MaterialProperties,
    params: RapidCoolingParameters,
    requirements: ProcessRequirements,
    state: MaterialState,
) -> StageResult:
    result_state = copy_state(state)
    solver = SevenPointTemperatureField(
        float(result_state.metadata["exit_thickness_mm"]), material
    )
    top = ThermalBoundary(
        params.coolant_temperature_c,
        params.top_convection_w_m2k,
        include_radiation=False,
    )
    bottom = ThermalBoundary(
        params.coolant_temperature_c,
        params.bottom_convection_w_m2k,
        include_radiation=False,
    )
    remaining = params.duration_s
    finish_temperature = float(result_state.metadata["finish_temperature_c"])
    strain_rate = float(result_state.metadata["strain_rate_s"])
    while remaining > 1e-12:
        if sum(result_state.temperatures_c) / 7 <= params.target_temperature_c:
            break
        dt = min(params.time_step_s, remaining)
        result_state.temperatures_c = solver.step(
            result_state.temperatures_c, dt, top, bottom
        )
        result_state.precipitation_indices = accumulate_precipitation(
            result_state.precipitation_indices,
            result_state.temperatures_c,
            dt,
            finish_temperature,
            result_state.strains,
            strain_rate,
        )
        remaining -= dt

    mean_temperature = sum(result_state.temperatures_c) / 7
    delta = max(result_state.temperatures_c) - min(result_state.temperatures_c)
    max_index = max(result_state.precipitation_indices)
    constraints = [
        bounded_constraint(
            "平均终冷温度",
            mean_temperature,
            lower=params.target_temperature_c - 30.0,
            upper=params.target_temperature_c + 30.0,
            unit="℃",
        ),
        bounded_constraint(
            "碳化物析出指数",
            max_index,
            upper=requirements.max_precipitation_index,
        ),
        bounded_constraint(
            "截面温差", delta, upper=requirements.max_section_delta_c, unit="℃"
        ),
    ]
    suggestions = []
    if mean_temperature > params.target_temperature_c + 30.0:
        suggestions.append(
            AdjustmentSuggestion(
                "rapid_cooling.duration_s",
                "increase",
                "延长快速冷却时间以达到目标卷取温度。",
            )
        )
    if max_index >= requirements.max_precipitation_index:
        suggestions.append(
            AdjustmentSuggestion(
                "rapid_cooling.top_convection_w_m2k",
                "increase",
                "提高冷却强度以缩短敏感温区停留时间。",
            )
        )

    result_state.metadata["rapid_cooling_exit_temperature_c"] = mean_temperature
    return StageResult(
        name="rapid_cooling",
        passed=all(item.passed for item in constraints),
        state=result_state,
        metrics={
            "mean_exit_temperature_c": mean_temperature,
            "section_delta_c": delta,
            "max_precipitation_index": max_index,
        },
        constraints=constraints,
        suggestions=suggestions,
    )
