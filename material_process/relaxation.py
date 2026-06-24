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

HARDNESS_COEFFICIENTS = {
    # 304 奥氏体不锈钢经验硬度模型系数。
    # HV = A * exp(B / (T + 273.15)) * strain_rate^m
    #      * strain^n * exp(-C * strain) - D * time^p
    "304": {
        "A": 117.885338,
        "B": 997.492372,
        "m": 0.014460,
        "n": 0.103092,
        "C": 0.483143,
        "D": 4.944470,
        "p": 0.566739,
    },
    # 下面两个钢种先沿用304系数作为占位。
    # 后续如果有316L、321实验数据，只需要替换这里的系数，不需要修改流程代码。
    "316L": {
        "A": 117.885338,
        "B": 997.492372,
        "m": 0.014460,
        "n": 0.103092,
        "C": 0.483143,
        "D": 4.944470,
        "p": 0.566739,
    },
    "321": {
        "A": 117.885338,
        "B": 997.492372,
        "m": 0.014460,
        "n": 0.103092,
        "C": 0.483143,
        "D": 4.944470,
        "p": 0.566739,
    },
}


SRX_COEFFICIENTS = {
    # 静态再结晶模型系数。
    # X = 1 - exp[-0.693 * (t / t0.5)^n]
    # t0.5 = B * strain^p * strain_rate^q * exp(Q / (R * T))
    "304": {
        "n": 1.6,
        "B": 8.0e-11,
        "p": -0.5048,
        "q": -0.3149,
        "Q_j_mol": 244585.53,
    },
    # 下面两个钢种先沿用304系数作为占位。
    # 后续如果有316L、321实验数据，只需要替换这里的系数，不需要修改流程代码。
    "316L": {
        "n": 1.6,
        "B": 8.0e-11,
        "p": -0.5048,
        "q": -0.3149,
        "Q_j_mol": 244585.53,
    },
    "321": {
        "n": 1.6,
        "B": 8.0e-11,
        "p": -0.5048,
        "q": -0.3149,
        "Q_j_mol": 244585.53,
    },
}


STRENGTH_COEFFICIENTS = {
    # 由维氏硬度估算室温抗拉强度的工程换算系数。
    # tensile_strength_mpa ≈ hardness_hv * hardness_to_strength_mpa_per_hv
    # 该关系只适合工艺级快速估算，生产应用前应按钢种和热处理状态重新标定。
    "304": {
        "hardness_to_strength_mpa_per_hv": 3.2,
    },
    # 下面两个钢种先使用工程估算值作为占位。
    # 后续如果有316L、321的硬度-强度实测数据，只需要替换这里的系数。
    "316L": {
        "hardness_to_strength_mpa_per_hv": 3.1,
    },
    "321": {
        "hardness_to_strength_mpa_per_hv": 3.2,
    },
}


def _normalize_grade(grade: str) -> str:
    return grade.strip().upper().replace(" ", "").replace("-", "")


def _select_strength_coefficients(material: MaterialProperties):
    """根据材料钢种选择硬度-强度换算系数；没有对应钢种时回退到304。"""

    grade = _normalize_grade(material.grade)
    if grade in STRENGTH_COEFFICIENTS:
        return STRENGTH_COEFFICIENTS[grade], grade, False

    return STRENGTH_COEFFICIENTS["304"], "304", True


def _select_srx_coefficients(material: MaterialProperties):
    """根据材料钢种选择静态再结晶模型系数；没有对应钢种时回退到304。"""

    grade = _normalize_grade(material.grade)
    if grade in SRX_COEFFICIENTS:
        return SRX_COEFFICIENTS[grade], grade, False

    return SRX_COEFFICIENTS["304"], "304", True


def _select_hardness_coefficients(material: MaterialProperties):
    """根据材料的钢种，去查找是否有对应的硬度经验公式对应的系数，
    没有就默认返回304奥氏体不锈钢的系数
    """

    grade = _normalize_grade(material.grade)
    if grade in HARDNESS_COEFFICIENTS:
        return HARDNESS_COEFFICIENTS[grade], grade, False

    return HARDNESS_COEFFICIENTS["304"], "304", True


def _recrystallization_fraction(
    temperature_c: float,
    time_s: float,
    strain: float,
    strain_rate_s: float,
    coefficients,
) -> float:
    """计算空冷弛豫下的静态再结晶分数。
    coefficients 由钢种对应的 SRX_COEFFICIENTS 提供，生产应用前应按目标材料重新标定。
    """
    n = coefficients["n"]
    b = coefficients["B"]
    p = coefficients["p"]
    q = coefficients["q"]
    activation = coefficients["Q_j_mol"]
    temperature_k = max(temperature_c + 273.15, 1.0)

    # 先计算50%再结晶所需时间 t0.5
    t05 = (
        b
        * max(strain, 1e-6) ** p
        * max(strain_rate_s, 1e-6) ** q
        * math.exp(activation / (8.314 * temperature_k))
    )

    # 代入 Avrami 方程算出，当前弛豫时间的再结晶分数
    return 1.0 - math.exp(-0.693 * (max(time_s, 0.0) / max(t05, 1e-9)) ** n)


def _empirical_hardness(
    finish_temperature_c: float,
    strain: float,
    strain_rate_s: float,
    time_s: float,
    coefficients,
) -> float:
    """ "计算硬度，将终轧温度、应变、应变速率、弛豫时间 映射到最终维氏硬度(HV)"""
    temperature_k = max(finish_temperature_c + 273.15, 1.0)
    strain = max(strain, 1e-6)
    strain_rate_s = max(strain_rate_s, 1e-6)
    time_s = max(time_s, 0.0)

    return (
        coefficients["A"]
        * math.exp(coefficients["B"] / temperature_k)
        * strain_rate_s ** coefficients["m"]
        * strain ** coefficients["n"]
        * math.exp(-coefficients["C"] * strain)
        - coefficients["D"] * time_s ** coefficients["p"]
    )


def run_relaxation(
    material: MaterialProperties,
    params: RelaxationParameters,
    requirements: ProcessRequirements,
    state: MaterialState,
) -> StageResult:
    result_state = copy_state(state)
    thickness_mm = float(result_state.metadata["exit_thickness_mm"])

    # 解器将带钢厚度划分成7个节点
    solver = SevenPointTemperatureField(thickness_mm, material)

    # 定义空冷时的表面边界条件
    boundary = ThermalBoundary(
        ambient_temperature_c=params.ambient_temperature_c,  # 环境空气温度
        convection_w_m2k=params.convection_w_m2k,  # 对流换热系数
        include_radiation=True,  # 考虑热辐射散热
    )

    # 正式执行温度场计算
    history = solver.run(
        result_state.temperatures_c,  # 初始7节点温度
        params.duration_s,  # 整个空冷弛豫持续时间
        params.time_step_s,  # 每次计算推进的时间
        boundary,  # 上表面边界
        boundary,  # 下表面边界
    )
    result_state.temperatures_c = history[-1]

    strain_rate = float(result_state.metadata["strain_rate_s"])
    srx_coefficients, srx_model_grade, used_srx_304_fallback = _select_srx_coefficients(
        material
    )
    # 再结晶分数
    result_state.recrystallization_fractions = [
        _recrystallization_fraction(
            temperature,
            params.duration_s,
            strain,
            strain_rate,
            srx_coefficients,
        )
        for temperature, strain in zip(
            result_state.temperatures_c, result_state.strains
        )
    ]
    mean_strain = sum(result_state.strains) / 7
    hardness_coefficients, hardness_model_grade, used_304_fallback = (
        _select_hardness_coefficients(material)
    )
    # 硬度计算
    result_state.hardness_hv = _empirical_hardness(
        float(result_state.metadata["finish_temperature_c"]),
        mean_strain,
        strain_rate,
        params.duration_s,
        hardness_coefficients,
    )
    result_state.metadata["hardness_model_grade"] = hardness_model_grade
    if used_304_fallback:
        result_state.metadata["hardness_model_warning"] = (
            f"未找到{material.grade}硬度模型系数，已暂用304系数。"
        )
    result_state.metadata["srx_model_grade"] = srx_model_grade
    if used_srx_304_fallback:
        result_state.metadata["srx_model_warning"] = (
            f"未找到{material.grade}静态再结晶模型系数，已暂用304系数。"
        )

    # 强度计算
    strength_coefficients, strength_model_grade, used_strength_304_fallback = (
        _select_strength_coefficients(material)
    )
    hardness_to_strength = strength_coefficients["hardness_to_strength_mpa_per_hv"]
    result_state.strength_mpa = result_state.hardness_hv * hardness_to_strength

    # 材料状态
    result_state.metadata["strength_model_grade"] = strength_model_grade
    result_state.metadata["hardness_to_strength_mpa_per_hv"] = hardness_to_strength
    if used_strength_304_fallback:
        result_state.metadata["strength_model_warning"] = (
            f"未找到{material.grade}硬度-强度换算系数，已暂用304系数。"
        )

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
    warnings = []
    if used_304_fallback:
        warnings.append(f"未找到{material.grade}硬度模型系数，已暂用304系数。")
    if used_srx_304_fallback:
        warnings.append(f"未找到{material.grade}静态再结晶模型系数，已暂用304系数。")
    if used_strength_304_fallback:
        warnings.append(f"未找到{material.grade}硬度-强度换算系数，已暂用304系数。")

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
            "strength_mpa": result_state.strength_mpa,
            "section_delta_c": delta,
            "srx_model_grade": srx_model_grade,
            "hardness_model_grade": hardness_model_grade,
            "strength_model_grade": strength_model_grade,
        },
        constraints=constraints,
        suggestions=suggestions,
        warnings=warnings,
    )
