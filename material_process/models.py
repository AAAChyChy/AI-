"""统一输入、状态、约束和结果结构。"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


NODE_POSITIONS = (0.0, 1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0)


@dataclass
class MaterialProperties:
    grade: str = "304"
    chemistry: Dict[str, float] = field(
        default_factory=lambda: {"C": 0.05, "Cr": 18.0, "Ni": 8.0}
    )
    density: float = 7900.0
    specific_heat: float = 600.0
    conductivity: float = 22.0
    emissivity: float = 0.75
    initial_grain_size_um: float = 40.0
    model_coefficients: Dict[str, float] = field(default_factory=dict)


@dataclass
class ProcessRequirements:
    hardness_min_hv: float = 170.0
    hardness_max_hv: float = 205.0
    min_recrystallization_fraction: float = 0.60
    max_precipitation_index: float = 1.0
    max_section_delta_c: float = 80.0
    max_pickling_time_s: float = 130.0


@dataclass
class FinishRollingParameters:
    entry_thickness_mm: float = 2.7
    exit_thickness_mm: float = 2.0
    finish_temperature_c: float = 1030.0
    strain_rate_s: float = 5.0
    speed_m_s: float = 10.6
    surface_strain_factor: float = 1.08
    center_strain_factor: float = 0.94


@dataclass
class RelaxationParameters:
    duration_s: float = 3.8
    time_step_s: float = 0.1
    ambient_temperature_c: float = 30.0
    convection_w_m2k: float = 18.0


@dataclass
class RapidCoolingParameters:
    duration_s: float = 8.0
    time_step_s: float = 0.05
    coolant_temperature_c: float = 30.0
    top_convection_w_m2k: float = 3500.0
    bottom_convection_w_m2k: float = 3000.0
    target_temperature_c: float = 450.0


@dataclass
class CoilingParameters:
    duration_s: float = 5000.0
    time_step_s: float = 10.0
    ambient_temperature_c: float = 30.0
    effective_surface_time_constant_s: float = 900.0
    effective_middle_time_constant_s: float = 2400.0
    effective_core_time_constant_s: float = 3200.0
    safe_temperature_c: float = 450.0


@dataclass
class CorrosionPicklingParameters:
    acid_temperature_c: float = 50.0
    line_time_limit_s: float = 130.0


@dataclass
class ProcessInput:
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
    temperatures_c: List[float]
    strains: List[float] = field(default_factory=lambda: [0.0] * 7)
    stresses_mpa: List[Optional[float]] = field(default_factory=lambda: [None] * 7)
    stored_energy_indices: List[float] = field(default_factory=lambda: [0.0] * 7)
    recrystallization_fractions: List[float] = field(
        default_factory=lambda: [0.0] * 7
    )
    precipitation_indices: List[float] = field(default_factory=lambda: [0.0] * 7)
    hardness_hv: Optional[float] = None
    strength_mpa: Optional[float] = None
    metadata: Dict[str, object] = field(default_factory=dict)


@dataclass
class ConstraintResult:
    name: str
    actual: float
    lower: Optional[float] = None
    upper: Optional[float] = None
    passed: bool = True
    message: str = ""


@dataclass
class AdjustmentSuggestion:
    parameter: str
    direction: str
    reason: str


@dataclass
class StageResult:
    name: str
    passed: bool
    state: MaterialState
    metrics: Dict[str, float]
    constraints: List[ConstraintResult]
    suggestions: List[AdjustmentSuggestion] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class ProcessResult:
    passed: bool
    final_state: MaterialState
    stages: List[StageResult]
    failed_stages: List[str]
    parameter_summary: Dict[str, float]
    warnings: List[str] = field(default_factory=list)


def bounded_constraint(
    name: str,
    actual: float,
    lower: Optional[float] = None,
    upper: Optional[float] = None,
    unit: str = "",
) -> ConstraintResult:
    passed = (lower is None or actual >= lower) and (
        upper is None or actual <= upper
    )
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
