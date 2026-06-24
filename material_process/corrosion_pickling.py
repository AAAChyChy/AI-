"""耐腐蚀风险与酸洗效率评价模块。
来判断：
晶间腐蚀风险高不高；
酸洗时间会不会超出产线允许时间；
如果不合格，应该调整哪个前序工艺参数
"""

import math

from .models import (
    AdjustmentSuggestion,
    CorrosionPicklingParameters,
    MaterialProperties,
    MaterialState,
    ProcessRequirements,
    StageResult,
    bounded_constraint,
    copy_state,
)


def _pickling_time_proxy(
    finish_temperature_c: float, relaxation_time_s: float, final_temperature_c: float
) -> float:
    """
    用来预测酸洗时间
    依据论文响应趋势构造的可替换代理式；系数应在获得原始试验表后重新标定。
    """

    t1 = finish_temperature_c
    t = relaxation_time_s
    t2 = final_temperature_c

    return max(
        0.2266 * t**2
        - 3.7663 * t
        + 533.255 * math.exp(-0.0012 * t1)
        + 54.126 * math.exp(0.0018 * t2)
        - 0.0001204 * t1 * t2
        - 113.397,
        1.0,
    )


def run_corrosion_pickling(
    material: MaterialProperties,
    params: CorrosionPicklingParameters,
    requirements: ProcessRequirements,
    state: MaterialState,
) -> StageResult:
    result_state = copy_state(state)

    # 读取最大析出指数,
    precipitation = max(result_state.precipitation_indices)
    if precipitation < 0.5:
        risk_level = 0.0
    elif precipitation < 1.0:
        risk_level = 1.0
    else:
        risk_level = 2.0

    pickling_time = _pickling_time_proxy(
        float(result_state.metadata["finish_temperature_c"]),
        float(result_state.metadata["relaxation_time_s"]),
        float(result_state.metadata["rapid_cooling_exit_temperature_c"]),
    )
    result_state.metadata.update(
        {
            "intergranular_corrosion_risk_level": risk_level,
            "predicted_pickling_time_s": pickling_time,
        }
    )
    limit = min(requirements.max_pickling_time_s, params.line_time_limit_s)
    constraints = [
        bounded_constraint(
            "晶间腐蚀析出指标",
            precipitation,
            upper=requirements.max_precipitation_index,
        ),
        bounded_constraint("完全酸洗时间", pickling_time, upper=limit, unit="s"),
    ]
    suggestions = []
    if precipitation >= requirements.max_precipitation_index:
        suggestions.append(
            AdjustmentSuggestion(
                "rapid_cooling.target_temperature_c",
                "decrease",
                "降低卷取温度并缩短敏感温区停留时间。",
            )
        )
    if pickling_time > limit:
        suggestions.extend(
            [
                AdjustmentSuggestion(
                    "finish_rolling.finish_temperature_c",
                    "increase",
                    "在模型适用范围内提高终轧温度可缩短酸洗时间。",
                ),
                AdjustmentSuggestion(
                    "rapid_cooling.target_temperature_c",
                    "decrease",
                    "降低终冷温度可改善酸洗效率。",
                ),
            ]
        )

    return StageResult(
        name="corrosion_pickling",
        passed=all(item.passed for item in constraints),
        state=result_state,
        metrics={
            "intergranular_corrosion_risk_level": risk_level,
            "predicted_pickling_time_s": pickling_time,
            "max_precipitation_index": precipitation,
        },
        constraints=constraints,
        suggestions=suggestions,
        warnings=["酸洗时间当前采用趋势代理式，获得原始试验数据后应重新标定。"],
    )
