"""最小调用示例。"""

from material_process import ProcessInput, simulate_process
from material_process.models import (
    MaterialProperties,
    ProcessRequirements,
    FinishRollingParameters,
    RelaxationParameters,
    RapidCoolingParameters,
    CoilingParameters,
    CorrosionPicklingParameters,
)

process_input = ProcessInput(
    material=MaterialProperties(
        grade="304",
        chemistry={"C": 0.05, "Cr": 18.0, "Ni": 8.0},
        density=7900.0,
        specific_heat=600.0,
        conductivity=22.0,
        emissivity=0.75,
    ),
    requirements=ProcessRequirements(
        hardness_min_hv=170,
        hardness_max_hv=205,
        min_recrystallization_fraction=0.60,
        max_precipitation_index=1.0,
        max_section_delta_c=80,
        max_pickling_time_s=130,
    ),
    finish_rolling=FinishRollingParameters(
        entry_thickness_mm=2.7,
        exit_thickness_mm=2.0,
        finish_temperature_c=1040,
        strain_rate_s=5.0,
        speed_m_s=10.6,
    ),
    relaxation=RelaxationParameters(
        duration_s=3.8,
        time_step_s=0.1,
        ambient_temperature_c=30,
        convection_w_m2k=18,
    ),
    rapid_cooling=RapidCoolingParameters(
        duration_s=8,
        time_step_s=0.05,
        coolant_temperature_c=30,
        top_convection_w_m2k=3500,
        bottom_convection_w_m2k=3000,
        target_temperature_c=450,
    ),
    coiling=CoilingParameters(
        duration_s=5000,
        time_step_s=10,
        ambient_temperature_c=30,
        effective_surface_time_constant_s=900,
        effective_middle_time_constant_s=2400,
        effective_core_time_constant_s=3200,
        safe_temperature_c=450,
    ),
    corrosion_pickling=CorrosionPicklingParameters(
        acid_temperature_c=50,
        line_time_limit_s=130,
    ),
)


def main() -> None:
    result = simulate_process(process_input)
    print("总流程合格:", result.passed)
    print("不合格模块:", result.failed_stages or "无")
    print("参数汇总:")
    for name, value in result.parameter_summary.items():
        print(f"  {name}: {value:.4f}")
    for stage in result.stages:
        print(f"\n[{stage.name}] {'PASS' if stage.passed else 'FAIL'}")
        for constraint in stage.constraints:
            safe_message = constraint.message.replace("⁻¹", "^-1")
            print(f"  - {constraint.name}: {safe_message}")
        for suggestion in stage.suggestions:
            print(
                f"  建议: {suggestion.parameter} {suggestion.direction}；"
                f"{suggestion.reason}"
            )
    for warning in result.warnings:
        print("警告:", warning)


if __name__ == "__main__":
    main()
