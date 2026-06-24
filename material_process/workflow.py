"""五大工艺流程主函数。"""

from .coiling import run_coiling
from .corrosion_pickling import run_corrosion_pickling
from .finish_rolling import run_finish_rolling
from .models import MaterialState, ProcessInput, ProcessResult
from .rapid_cooling import run_rapid_cooling
from .relaxation import run_relaxation


STAGE_SCORE_WEIGHTS = {
    "finish_rolling": 20.0,
    "relaxation": 25.0,
    "rapid_cooling": 20.0,
    "coiling": 15.0,
    "corrosion_pickling": 20.0,
}


def _constraint_score(constraint) -> float:
    """保留兜底评分：满足约束为1，越界后按偏离比例扣分。"""
    actual = constraint.actual
    lower = constraint.lower
    upper = constraint.upper

    if lower is not None and actual < lower:
        return max(0.0, actual / lower) if lower != 0 else 0.0
    if upper is not None and actual > upper:
        return max(0.0, upper / actual) if actual != 0 else 0.0
    return 1.0


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _higher_is_better_score(actual: float, target: float) -> float:
    """用于再结晶率等越高越好的指标，达到目标后记为满分。"""
    if target <= 0:
        return 1.0
    return _clamp01(actual / target)


def _lower_is_better_score(actual: float, upper: float) -> float:
    """用于析出指数、酸洗时间、截面温差等越低越好的指标。"""
    if upper <= 0:
        return 1.0
    return _clamp01(1.0 - actual / upper)


def _center_range_score(actual: float, lower: float, upper: float) -> float:
    """用于硬度、终轧温度等有合理区间且越靠近区间中心越好的指标。"""
    center = 0.5 * (lower + upper)
    half_width = 0.5 * (upper - lower)
    if half_width <= 0:
        return 1.0
    return _clamp01(1.0 - abs(actual - center) / half_width)


def _target_range_score(actual: float, target: float, tolerance: float) -> float:
    """用于终冷温度等有目标值和允许偏差的指标。"""
    if tolerance <= 0:
        return 1.0
    return _clamp01(1.0 - abs(actual - target) / tolerance)


def _default_stage_score(stage) -> float:
    """没有专门评分规则时，用约束兜底计算0～1分数。"""
    if not stage.constraints:
        return 1.0
    return sum(_constraint_score(item) for item in stage.constraints) / len(
        stage.constraints
    )


def _stage_score(stage, process_input: ProcessInput) -> float:
    """根据工序关键指标计算0～1模块评分。"""
    requirements = process_input.requirements

    if stage.name == "finish_rolling":
        return (
            0.4
            * _center_range_score(stage.metrics["finish_temperature_c"], 950.0, 1050.0)
            + 0.4 * _center_range_score(stage.metrics["true_strain"], 0.1, 0.6)
            + 0.2
            * _center_range_score(process_input.finish_rolling.strain_rate_s, 1.0, 10.0)
        )

    if stage.name == "relaxation":
        return (
            0.5
            * _higher_is_better_score(
                stage.metrics["min_recrystallization_fraction"],
                requirements.min_recrystallization_fraction,
            )
            + 0.3
            * _center_range_score(
                stage.metrics["hardness_hv"],
                requirements.hardness_min_hv,
                requirements.hardness_max_hv,
            )
            + 0.2
            * _lower_is_better_score(
                stage.metrics["section_delta_c"], requirements.max_section_delta_c
            )
        )

    if stage.name == "rapid_cooling":
        return (
            0.4
            * _target_range_score(
                stage.metrics["mean_exit_temperature_c"],
                process_input.rapid_cooling.target_temperature_c,
                30.0,
            )
            + 0.4
            * _lower_is_better_score(
                stage.metrics["max_precipitation_index"],
                requirements.max_precipitation_index,
            )
            + 0.2
            * _lower_is_better_score(
                stage.metrics["section_delta_c"], requirements.max_section_delta_c
            )
        )

    if stage.name == "coiling":
        return (
            0.4
            * _center_range_score(
                stage.metrics["coiling_entry_temperature_c"], 400.0, 495.0
            )
            + 0.6
            * _lower_is_better_score(
                stage.metrics["max_total_precipitation_index"],
                requirements.max_precipitation_index,
            )
        )

    if stage.name == "corrosion_pickling":
        pickling_limit = min(
            requirements.max_pickling_time_s,
            process_input.corrosion_pickling.line_time_limit_s,
        )
        return (
            0.6
            * _lower_is_better_score(
                stage.metrics["max_precipitation_index"],
                requirements.max_precipitation_index,
            )
            + 0.4
            * _lower_is_better_score(
                stage.metrics["predicted_pickling_time_s"], pickling_limit
            )
        )

    return _default_stage_score(stage)


def _attach_process_scores(stages, process_input: ProcessInput) -> float:
    """给每个工序写入stage_score，并按权重计算全流程总分。"""
    process_score = 0.0
    for stage in stages:
        score_fraction = _stage_score(stage, process_input)
        stage.metrics["stage_score"] = 100.0 * score_fraction
        stage.metrics["stage_score_fraction"] = score_fraction
        process_score += STAGE_SCORE_WEIGHTS[stage.name] * score_fraction
    return process_score


def simulate_process(process_input: ProcessInput) -> ProcessResult:
    """按真实工艺顺序运行五个模块，并汇总约束结果。"""
    warnings = []
    if process_input.material.grade.upper() != "304":
        warnings.append(
            f"材料 {process_input.material.grade} 缺少专属经验模型时使用304默认系数；"
            "热物性仍使用输入材料数据，经验性能结果为低置信度。"
        )

    state = MaterialState(
        temperatures_c=[process_input.finish_rolling.finish_temperature_c] * 7
    )
    stages = []

    stage = run_finish_rolling(  # 高温终轧
        process_input.material,
        process_input.finish_rolling,
        process_input.requirements,
        state,
    )
    stages.append(stage)

    stage = run_relaxation(  # 空冷弛豫
        process_input.material,
        process_input.relaxation,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    stage = run_rapid_cooling(  # 快速冷却
        process_input.material,
        process_input.rapid_cooling,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    stage = run_coiling(  # 卷取冷却
        process_input.material,
        process_input.coiling,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    stage = run_corrosion_pickling(  # 耐腐蚀与酸洗
        process_input.material,
        process_input.corrosion_pickling,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    failed = [item.name for item in stages if not item.passed]
    process_score = _attach_process_scores(stages, process_input)
    warnings.extend(warning for item in stages for warning in item.warnings)
    return ProcessResult(
        passed=not failed,
        final_state=stages[-1].state,
        stages=stages,
        failed_stages=failed,
        parameter_summary={
            "finish_temperature_c": process_input.finish_rolling.finish_temperature_c,
            "true_strain": stages[0].metrics["true_strain"],
            "relaxation_time_s": process_input.relaxation.duration_s,
            "rapid_cooling_exit_temperature_c": stages[2].metrics[
                "mean_exit_temperature_c"
            ],
            "coiling_temperature_c": stages[3].metrics["coiling_entry_temperature_c"],
            "hardness_hv": stages[1].metrics["hardness_hv"],
            "recrystallization_fraction": stages[1].metrics[
                "min_recrystallization_fraction"
            ],
            "precipitation_index": stages[3].metrics["max_total_precipitation_index"],
            "pickling_time_s": stages[4].metrics["predicted_pickling_time_s"],
            "finish_rolling_score": stages[0].metrics["stage_score"],
            "relaxation_score": stages[1].metrics["stage_score"],
            "rapid_cooling_score": stages[2].metrics["stage_score"],
            "coiling_score": stages[3].metrics["stage_score"],
            "corrosion_pickling_score": stages[4].metrics["stage_score"],
            "process_score": process_score,
        },
        warnings=warnings,
    )
