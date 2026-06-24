"""卷取后表层、中间层和芯部简化冷却模块。"""

import math

from .models import (
    AdjustmentSuggestion,
    CoilingParameters,
    MaterialProperties,
    MaterialState,
    ProcessRequirements,
    StageResult,
    bounded_constraint,
    copy_state,
)
from .rapid_cooling import precipitation_incubation_s


def run_coiling(
    material: MaterialProperties,
    params: CoilingParameters,
    requirements: ProcessRequirements,
    state: MaterialState,
) -> StageResult:
    result_state = copy_state(state)

    ##卷取以后不再精细算带钢厚度 7 个点，而是把钢卷简化成 3 个代表位置：表层 surface、中间层 middle、芯部 core
    initial = sum(result_state.temperatures_c) / 7
    temperatures = [initial, initial, initial]
    time_constants = [
        params.effective_surface_time_constant_s,
        params.effective_middle_time_constant_s,
        params.effective_core_time_constant_s,
    ]
    layer_indices = [0.0, 0.0, 0.0]

    finish_temperature = float(result_state.metadata["finish_temperature_c"])
    strain = sum(result_state.strains) / 7
    strain_rate = float(result_state.metadata["strain_rate_s"])

    elapsed = 0.0
    while elapsed < params.duration_s and max(temperatures) > params.safe_temperature_c:
        dt = min(params.time_step_s, params.duration_s - elapsed)
        for i, tau in enumerate(time_constants):
            old = temperatures[i]
            temperatures[i] = params.ambient_temperature_c + (
                old - params.ambient_temperature_c
            ) * math.exp(-dt / max(tau, 1e-9))
            representative = 0.5 * (old + temperatures[i])
            if 450.0 <= representative <= 900.0:
                layer_indices[i] += dt / precipitation_incubation_s(
                    representative, finish_temperature, strain, strain_rate
                )
        elapsed += dt

    inherited = max(result_state.precipitation_indices)
    total_indices = [inherited + value for value in layer_indices]
    max_index = max(total_indices)
    result_state.precipitation_indices = [
        max(value, max_index) for value in result_state.precipitation_indices
    ]
    result_state.metadata.update(
        {
            "coil_surface_temperature_c": temperatures[0],
            "coil_middle_temperature_c": temperatures[1],
            "coil_core_temperature_c": temperatures[2],
            "coil_layer_precipitation_indices": total_indices,
        }
    )

    constraints = [
        bounded_constraint("卷取入口温度", initial, lower=400.0, upper=495.0, unit="℃"),
        bounded_constraint(
            "卷取总析出指数",
            max_index,
            upper=requirements.max_precipitation_index,
        ),
    ]
    suggestions = []
    if initial > 495.0:
        suggestions.append(
            AdjustmentSuggestion(
                "rapid_cooling.duration_s",
                "increase",
                "降低卷取入口温度，减少钢卷中间层析出风险。",
            )
        )
    if max_index >= requirements.max_precipitation_index:
        suggestions.append(
            AdjustmentSuggestion(
                "rapid_cooling.target_temperature_c",
                "decrease",
                "降低卷取温度以减少钢卷缓冷阶段的孕育期消耗。",
            )
        )

    return StageResult(
        name="coiling",
        passed=all(item.passed for item in constraints),
        state=result_state,
        metrics={
            "coiling_entry_temperature_c": initial,
            "coil_middle_temperature_c": temperatures[1],
            "max_total_precipitation_index": max_index,
        },
        constraints=constraints,
        suggestions=suggestions,
    )
