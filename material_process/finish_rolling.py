"""高温终轧模块。"""

import math

from .models import (
    AdjustmentSuggestion,
    FinishRollingParameters,
    MaterialProperties,
    MaterialState,
    ProcessRequirements,
    StageResult,
    bounded_constraint,
    copy_state,
)


def run_finish_rolling(
    material: MaterialProperties,
    params: FinishRollingParameters,
    requirements: ProcessRequirements,
    state: MaterialState,
) -> StageResult:
    if params.entry_thickness_mm <= params.exit_thickness_mm:
        raise ValueError("终轧入口厚度必须大于出口厚度")

    result_state = copy_state(state)
    true_strain = math.log(params.entry_thickness_mm / params.exit_thickness_mm)
    factors = [
        params.surface_strain_factor,
        1.04,
        1.00,
        params.center_strain_factor,
        1.00,
        1.04,
        params.surface_strain_factor,
    ]
    result_state.temperatures_c = [params.finish_temperature_c] * 7
    result_state.strains = [true_strain * factor for factor in factors]

    activation = 240000.0
    temperature_k = params.finish_temperature_c + 273.15

    # 计算截面7个节点的变形储能相对指标(公式待更正)
    result_state.stored_energy_indices = [
        strain**2
        * max(params.strain_rate_s, 1e-6) ** 0.1
        * math.exp(-activation / (8.314 * temperature_k))
        * 1e9
        for strain in result_state.strains
    ]
    result_state.metadata.update(
        {
            "finish_temperature_c": params.finish_temperature_c,
            "true_strain": true_strain,
            "strain_rate_s": params.strain_rate_s,
            "exit_thickness_mm": params.exit_thickness_mm,
        }
    )

    # 判断终轧温度、真应变、应变速率是否在要求范围
    constraints = [
        bounded_constraint(
            "终轧温度", params.finish_temperature_c, lower=950.0, upper=1050.0, unit="℃"
        ),
        bounded_constraint("真应变", true_strain, lower=0.1, upper=0.6),
        bounded_constraint(
            "应变速率", params.strain_rate_s, lower=1.0, upper=10.0, unit="s⁻¹"
        ),
    ]

    # 给出整改建议
    suggestions = []
    if params.finish_temperature_c < 1000.0:
        suggestions.append(
            AdjustmentSuggestion(
                "finish_rolling.finish_temperature_c",
                "increase",
                "提高终轧温度可促进后续静态再结晶，并延长碳化物孕育期。",
            )
        )
    if params.strain_rate_s > 10.0:
        suggestions.append(
            AdjustmentSuggestion(
                "finish_rolling.strain_rate_s",
                "decrease",
                "应变速率超出304默认硬度模型适用范围。",
            )
        )

    return StageResult(
        name="finish_rolling",
        passed=all(item.passed for item in constraints),
        state=result_state,  # 所有工序后不断更新的状态
        metrics={
            "finish_temperature_c": params.finish_temperature_c,
            "true_strain": true_strain,
            "max_stored_energy_index": max(result_state.stored_energy_indices),
        },
        constraints=constraints,  # 指标判断结果
        suggestions=suggestions,  # 建议
    )
