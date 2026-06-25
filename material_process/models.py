"""统一输入、状态、约束和结果结构。"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

NODE_POSITIONS = (0.0, 1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0)


@dataclass
class MaterialProperties:  # 材料物性参数
    grade: str = "304"  # 钢种
    chemistry: Dict[str, float] = field(
        default_factory=lambda: {
            "C": 0.05,
            "Cr": 18.0,
            "Ni": 8.0,
            "Mn": 0.74,
            "P": 0.031,
            "S": 0.0084,
            "Nb": 0.023,
            "N": 0.23,
            "Si": 0.36,
        }
    )  # 化学成分
    density: float = 7900.0  # 密度
    specific_heat: float = 600.0  # 比热
    conductivity: float = 22.0  # 导热系数
    emissivity: float = 0.75  # 发射率
    initial_grain_size_um: float = 40.0  # 初始晶粒尺寸
    model_coefficients: Dict[str, float] = field(default_factory=dict)  # 材料模型系数


@dataclass
class ProcessRequirements:  # 产品约束要求
    hardness_min_hv: float = 170.0  # 硬度下限
    hardness_max_hv: float = 205.0  # 硬度上限
    min_recrystallization_fraction: float = 0.60  # 最低再结晶率
    max_precipitation_index: float = 1.0  # 最大析出指数
    max_section_delta_c: float = 80.0  # 最大截面温差
    max_pickling_time_s: float = 130.0  # 最大酸洗时间


@dataclass
class FinishRollingParameters:
    """高温终轧工艺参数。"""

    entry_thickness_mm: float = 2.7
    # 终轧道次入口厚度，单位 mm

    exit_thickness_mm: float = 2.0
    # 终轧结束后的带钢厚度，单位 mm
    # 用于计算真应变：ε = ln(entry_thickness / exit_thickness)

    finish_temperature_c: float = 1030.0
    # 终轧结束温度，单位 ℃
    # 影响变形储能、再结晶、硬度以及碳化物析出行为

    strain_rate_s: float = 5.0
    # 终轧过程的应变速率，单位 s^-1
    # 表示单位时间内塑性变形积累的速度

    speed_m_s: float = 10.6
    # 带钢运行速度，单位 m/s
    # 后续可用于计算工序停留时间：时间 = 工艺段长度 / 带速
    # 当前版本尚未直接进入计算公式

    surface_strain_factor: float = 1.08
    # 表面应变修正系数
    # 考虑摩擦等因素，使表面应变略高于名义平均应变

    center_strain_factor: float = 0.94
    # 中心应变修正系数
    # 表示带钢中心应变略低于名义平均应变


@dataclass
class RelaxationParameters:
    """终轧后空冷弛豫阶段参数。"""

    duration_s: float = 3.8
    # 空冷弛豫持续时间，单位 s
    # 直接影响温降、静态再结晶率和最终硬度

    time_step_s: float = 0.1
    # 温度场数值计算的时间步长，单位 s
    # 越小计算越精细，但计算次数越多

    ambient_temperature_c: float = 30.0
    # 空冷阶段环境温度，单位 ℃

    convection_w_m2k: float = 18.0
    # 带钢表面与空气之间的对流换热系数，单位 W/(m²·K)
    # 数值越大，带钢向环境散热越快


@dataclass
class RapidCoolingParameters:
    """喷水或层流快速冷却阶段参数。"""

    duration_s: float = 8.0
    # 快速冷却允许的最长持续时间，单位 s
    # 当前程序达到目标温度后会提前停止

    time_step_s: float = 0.05
    # 快速冷却温度场计算的时间步长，单位 s

    coolant_temperature_c: float = 30.0
    # 冷却水或其他冷却介质温度，单位 ℃

    top_convection_w_m2k: float = 3500.0
    # 带钢上表面等效换热系数，单位 W/(m²·K)
    # 综合表示水流量、喷嘴、水压等冷却作用

    bottom_convection_w_m2k: float = 3000.0
    # 带钢下表面等效换热系数，单位 W/(m²·K)
    # 可以与上表面不同，用于反映上下冷却不对称

    target_temperature_c: float = 450.0
    # 快速冷却阶段的目标平均温度，单位 ℃
    # 达到该温度后停止冷却，并进入卷取工序


@dataclass
class CoilingParameters:
    """卷取后钢卷缓慢冷却阶段参数。"""

    duration_s: float = 5000.0
    # 卷取冷却的最大模拟时间，单位 s

    time_step_s: float = 10.0
    # 卷取冷却计算时间步长，单位 s

    ambient_temperature_c: float = 30.0
    # 钢卷所处环境温度，单位 ℃

    effective_surface_time_constant_s: float = 900.0
    # 钢卷表层等效冷却时间常数，单位 s
    # 数值越小，表层冷却越快

    effective_middle_time_constant_s: float = 2400.0
    # 钢卷中间层等效冷却时间常数，单位 s
    # 中间层通常是碳化物析出的重点监测位置

    effective_core_time_constant_s: float = 3200.0
    # 钢卷芯部等效冷却时间常数，单位 s
    # 数值最大，表示芯部散热最慢

    safe_temperature_c: float = 450.0
    # 碳化物析出风险计算的安全截止温度，单位 ℃
    # 全部代表位置冷却到该温度以下后停止风险累加


@dataclass
class CorrosionPicklingParameters:
    """耐腐蚀性及酸洗效率评价参数。"""

    acid_temperature_c: float = 50.0
    # 酸洗液温度，单位 ℃
    # 当前仅作为预留参数，尚未进入酸洗时间代理公式

    line_time_limit_s: float = 130.0
    # 生产线允许的最大完全酸洗时间，单位 s
    # 超过该值则酸洗工序判定为不合格


@dataclass
class ProcessInput:
    """工艺计算包的统一输入对象。"""

    material: MaterialProperties = field(default_factory=MaterialProperties)
    requirements: ProcessRequirements = field(default_factory=ProcessRequirements)
    finish_rolling: FinishRollingParameters = field(
        default_factory=FinishRollingParameters
    )
    relaxation: RelaxationParameters = field(default_factory=RelaxationParameters)
    rapid_cooling: RapidCoolingParameters = field(
        default_factory=RapidCoolingParameters
    )
    coiling: CoilingParameters = field(default_factory=CoilingParameters)
    corrosion_pickling: CorrosionPicklingParameters = field(
        default_factory=CorrosionPicklingParameters
    )


@dataclass
class MaterialState:
    """材料经过各工序后不断更新的状态。"""

    temperatures_c: List[float]
    # 厚度方向7个节点的温度，单位 ℃
    # 顺序为：上表面 → 中间节点 → 厚度中心 → 中间节点 → 下表面

    strains: List[float] = field(default_factory=lambda: [0.0] * 7)
    # 7个厚度节点的等效塑性应变，无量纲

    stresses_mpa: List[Optional[float]] = field(default_factory=lambda: [None] * 7)
    # 7个节点的等效应力，单位 MPa
    # 当前尚未接入完整流变应力模型，因此默认值为None

    stored_energy_indices: List[float] = field(default_factory=lambda: [0.0] * 7)
    # 7个节点的变形储能相对指标
    # 用于表示再结晶驱动力，目前不是具有明确单位的真实储能值

    recrystallization_fractions: List[float] = field(default_factory=lambda: [0.0] * 7)
    # 7个节点的静态再结晶体积分数，范围0～1
    # 0表示未再结晶，1表示完全再结晶

    precipitation_indices: List[float] = field(default_factory=lambda: [0.0] * 7)
    # 7个节点的碳化物孕育期累积分数
    # 小于1表示尚未达到析出条件，大于等于1表示开始析出

    hardness_hv: Optional[float] = None
    # 预测的室温维氏硬度，单位HV
    # 尚未计算时为None

    strength_mpa: Optional[float] = None
    # 预测强度，单位MPa
    # 只有提供硬度—强度换算系数后才会计算

    metadata: Dict[str, object] = field(default_factory=dict)
    # 保存模块间需要传递、但不适合设为固定字段的附加数据
    # 例如终轧温度、应变速率、出口厚度、空冷时间等


@dataclass
class ConstraintResult:
    """一个指标的约束检查结果。"""

    name: str
    # 约束名称，例如“终轧温度”“最低再结晶率”

    actual: float
    # 实际计算值

    lower: Optional[float] = None
    # 允许下限；没有下限时为None

    upper: Optional[float] = None
    # 允许上限；没有上限时为None

    passed: bool = True
    # 是否满足约束

    message: str = ""
    # 面向用户或智能体的可读说明


@dataclass
class AdjustmentSuggestion:
    """某项约束不合格时给智能体的调整建议。"""

    parameter: str
    # 建议调整的参数路径
    # 例如 relaxation.duration_s

    direction: str
    # 建议调整方向，例如 increase 或 decrease

    reason: str
    # 推荐调整该参数的原因


@dataclass
class StageResult:
    """一个工艺模块的完整计算结果。"""

    name: str
    # 模块名称，例如 relaxation

    passed: bool
    # 该模块所有硬约束是否全部合格

    state: MaterialState
    # 该工序结束后的材料状态，将传递给下一模块

    metrics: Dict[str, float]
    # 本工序重点指标
    # 例如再结晶率、硬度、终冷温度、析出指数等

    constraints: List[ConstraintResult]
    # 本工序全部约束检查结果

    suggestions: List[AdjustmentSuggestion] = field(default_factory=list)
    # 不合格时返回的参数调整建议

    warnings: List[str] = field(default_factory=list)
    # 模型回退、超出适用域或低置信度提示


@dataclass
class ProcessResult:
    """五个工序全部运行完成后的汇总结果。"""

    passed: bool
    # 五个模块是否全部合格

    final_state: MaterialState
    # 最后一个工序结束后的材料状态

    stages: List[StageResult]
    # 五个工序各自的详细结果

    failed_stages: List[str]
    # 不合格模块名称列表

    parameter_summary: Dict[str, float]
    # 关键工艺参数和性能指标汇总

    warnings: List[str] = field(default_factory=list)
    # 整个流程的模型适用性和置信度警告


def bounded_constraint(
    name: str,
    actual: float,
    lower: Optional[float] = None,
    upper: Optional[float] = None,
    unit: str = "",
) -> ConstraintResult:
    """统一检查某个数值是否在上下限内"""
    passed = (lower is None or actual >= lower) and (upper is None or actual <= upper)
    limits = []
    if lower is not None:
        limits.append(f">= {lower:g}{unit}")
    if upper is not None:
        limits.append(f"<= {upper:g}{unit}")
    return ConstraintResult(
        name=name,
        actual=actual,
        lower=lower,
        upper=upper,
        passed=passed,
        message=f"{actual:.4g}{unit}; 要求 {' 且 '.join(limits)}",
    )


def copy_state(state: MaterialState) -> MaterialState:
    """复制上一工序状态，防止下一工序直接改坏上一工序结果。"""
    return MaterialState(
        temperatures_c=list(state.temperatures_c),
        strains=list(state.strains),
        stresses_mpa=list(state.stresses_mpa),
        stored_energy_indices=list(state.stored_energy_indices),
        recrystallization_fractions=list(state.recrystallization_fractions),
        precipitation_indices=list(state.precipitation_indices),
        hardness_hv=state.hardness_hv,
        strength_mpa=state.strength_mpa,
        metadata=dict(state.metadata),
    )
