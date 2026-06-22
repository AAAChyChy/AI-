"""五大工艺流程主函数。"""

from .coiling import run_coiling
from .corrosion_pickling import run_corrosion_pickling
from .finish_rolling import run_finish_rolling
from .models import MaterialState, ProcessInput, ProcessResult
from .rapid_cooling import run_rapid_cooling
from .relaxation import run_relaxation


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

    stage = run_finish_rolling(
        process_input.material,
        process_input.finish_rolling,
        process_input.requirements,
        state,
    )
    stages.append(stage)

    stage = run_relaxation(
        process_input.material,
        process_input.relaxation,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    stage = run_rapid_cooling(
        process_input.material,
        process_input.rapid_cooling,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    stage = run_coiling(
        process_input.material,
        process_input.coiling,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    stage = run_corrosion_pickling(
        process_input.material,
        process_input.corrosion_pickling,
        process_input.requirements,
        stage.state,
    )
    stages.append(stage)

    failed = [item.name for item in stages if not item.passed]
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
            "coiling_temperature_c": stages[3].metrics[
                "coiling_entry_temperature_c"
            ],
            "hardness_hv": stages[1].metrics["hardness_hv"],
            "recrystallization_fraction": stages[1].metrics[
                "min_recrystallization_fraction"
            ],
            "precipitation_index": stages[3].metrics[
                "max_total_precipitation_index"
            ],
            "pickling_time_s": stages[4].metrics["predicted_pickling_time_s"],
        },
        warnings=warnings,
    )

