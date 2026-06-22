"""最小调用示例。"""

from material_process import ProcessInput, simulate_process


def main() -> None:
    result = simulate_process(ProcessInput())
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
