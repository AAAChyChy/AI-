# AI + 材料工艺模型

这是一个可供上层智能体调用的简化工艺计算包。模型按真实顺序运行：

`高温终轧 → 空冷弛豫 → 快速冷却 → 卷取冷却 → 耐腐蚀与酸洗评价`

每个工序独立放在一个 Python 文件中，共享统一的材料与工艺状态结构体。温度场由单独的 7 节点厚度方向隐式导热模块计算。

## 调用说明

本程序用于对不锈钢在线固溶退火相关工艺进行简化流程计算。调用方只需要构造一个总输入结构体 `ProcessInput`，然后调用 `simulate_process(process_input)`，程序会按照高温终轧、空冷弛豫、快速冷却、卷取冷却、耐腐蚀/酸洗评价的顺序进行计算，最终返回 `ProcessResult`。

```text
输入：ProcessInput
调用：result = simulate_process(process_input)
输出：ProcessResult
```

- `ProcessInput`：统一输入，包含材料参数、产品要求和五个工序的工艺参数。
- `ProcessResult`：统一输出，包含总流程是否合格、失败模块、每个工序结果、最终材料状态、参数汇总、综合评分和警告信息。
- `StageResult`：每个工序的输出，包含该工序是否合格、关键指标、约束检查、优化建议和工序结束后的材料状态。

## 主要接口

```python
from material_process import ProcessInput, simulate_process

process_input = ProcessInput()
result = simulate_process(process_input)

print(result.passed)
print(result.failed_stages)
print(result.parameter_summary["process_score"])
```

工艺包负责计算、约束检查和参数调整建议；上层智能体根据建议修改输入后再次调用。

## 输入结构说明

`ProcessInput` 由七部分组成。

| 字段 | 类型 | 作用 |
| --- | --- | --- |
| `material` | `MaterialProperties` | 材料牌号、化学成分和热物性参数 |
| `requirements` | `ProcessRequirements` | 产品性能和工艺约束要求 |
| `finish_rolling` | `FinishRollingParameters` | 高温终轧工艺参数 |
| `relaxation` | `RelaxationParameters` | 终轧后空冷弛豫参数 |
| `rapid_cooling` | `RapidCoolingParameters` | 快速冷却/层流冷却参数 |
| `coiling` | `CoilingParameters` | 卷取后钢卷缓冷参数 |
| `corrosion_pickling` | `CorrosionPicklingParameters` | 耐腐蚀与酸洗评价参数 |

### 材料参数 `MaterialProperties`

| 参数 | 说明 |
| --- | --- |
| `grade` | 钢种名称，用于选择 304、316L、321 等经验模型系数 |
| `chemistry` | 化学成分，当前主要记录，后续可扩展到析出/腐蚀模型 |
| `density` | 密度，用于温度场计算 |
| `specific_heat` | 比热容，用于温度场计算 |
| `conductivity` | 导热系数，用于厚度方向传热 |
| `emissivity` | 表面发射率，用于空冷辐射换热 |
| `initial_grain_size_um` | 初始晶粒尺寸，当前预留 |
| `model_coefficients` | 外部传入的模型系数扩展字典 |

### 产品要求 `ProcessRequirements`

| 参数 | 说明 |
| --- | --- |
| `hardness_min_hv` / `hardness_max_hv` | 室温硬度上下限 |
| `min_recrystallization_fraction` | 最低再结晶率要求 |
| `max_precipitation_index` | 最大碳化物析出风险指数 |
| `max_section_delta_c` | 截面最大温差 |
| `max_pickling_time_s` | 完全酸洗时间上限 |

### 五个工序参数

| 工序 | 关键参数 | 说明 |
| --- | --- | --- |
| 高温终轧 | `entry_thickness_mm`, `exit_thickness_mm`, `finish_temperature_c`, `strain_rate_s`, `speed_m_s`, `surface_strain_factor`, `center_strain_factor` | 计算真应变、七节点应变分布和变形储能指标 |
| 空冷弛豫 | `duration_s`, `time_step_s`, `ambient_temperature_c`, `convection_w_m2k` | 计算空冷温度场、再结晶率、硬度和强度 |
| 快速冷却 | `duration_s`, `time_step_s`, `coolant_temperature_c`, `top_convection_w_m2k`, `bottom_convection_w_m2k`, `target_temperature_c` | 计算终冷温度、实际冷却时间、截面温差和析出风险 |
| 卷取 | `duration_s`, `time_step_s`, `ambient_temperature_c`, `effective_surface_time_constant_s`, `effective_middle_time_constant_s`, `effective_core_time_constant_s`, `safe_temperature_c` | 计算钢卷表层/中间层/芯部冷却及卷取阶段析出风险 |
| 耐腐蚀/酸洗 | `acid_temperature_c`, `line_time_limit_s` | 评价晶间腐蚀风险和预测酸洗时间 |

## 输出结果说明

`simulate_process()` 返回 `ProcessResult`。

| 输出字段 | 类型 | 说明 |
| --- | --- | --- |
| `passed` | `bool` | 五个模块是否全部通过约束 |
| `final_state` | `MaterialState` | 最后一个工序结束后的材料状态 |
| `stages` | `List[StageResult]` | 五个工序的详细结果 |
| `failed_stages` | `List[str]` | 不合格模块名称列表 |
| `parameter_summary` | `Dict[str, float]` | 关键工艺参数、性能指标和综合评分汇总 |
| `warnings` | `List[str]` | 模型回退、低置信度或适用性提示 |

每个 `StageResult` 包含：

| 字段 | 说明 |
| --- | --- |
| `name` | 工序名称 |
| `passed` | 当前工序是否满足全部硬约束 |
| `state` | 该工序结束后的材料状态，会传递给下一工序 |
| `metrics` | 当前工序关键指标，例如再结晶率、硬度、终冷温度、析出指数、模块评分等 |
| `constraints` | 当前工序的约束检查结果 |
| `suggestions` | 不合格时给出的参数调整建议 |
| `warnings` | 当前模块的模型警告 |

`parameter_summary` 当前主要包含：

| 字段 | 含义 |
| --- | --- |
| `finish_temperature_c` | 终轧温度 |
| `true_strain` | 终轧真应变 |
| `relaxation_time_s` | 空冷弛豫时间 |
| `rapid_cooling_exit_temperature_c` | 快速冷却出口平均温度 |
| `coiling_temperature_c` | 卷取入口温度 |
| `hardness_hv` | 空冷弛豫后预测室温硬度 |
| `recrystallization_fraction` | 最低再结晶率 |
| `precipitation_index` | 卷取后最大总析出指数 |
| `pickling_time_s` | 预测完全酸洗时间 |
| `finish_rolling_score`, `relaxation_score`, `rapid_cooling_score`, `coiling_score`, `corrosion_pickling_score` | 五个子模块得分，0–100 |
| `process_score` | 综合工艺合理性评分，0–100 |

## 主流程与各模块功能说明

程序按照真实工艺顺序串联计算，上一工序输出的 `MaterialState` 会作为下一工序输入。

```text
高温终轧 → 空冷弛豫 → 快速冷却 → 卷取冷却 → 耐腐蚀/酸洗评价
```

### 1. 高温终轧 `finish_rolling`

功能：根据入口厚度、出口厚度和终轧温度初始化七节点温度场和应变场，并计算变形储能相对指标。

主要公式：

```text
真应变：ε = ln(h_entry / h_exit)
节点应变：ε_i = ε × strain_factor_i
储能相对指标：E_i = ε_i² × strain_rate^0.1 × exp[-Q / (R T)] × 1e9
```

主要输出：

- `finish_temperature_c`：终轧温度
- `true_strain`：真应变
- `max_stored_energy_index`：七节点最大变形储能相对指标

### 2. 空冷弛豫 `relaxation`

功能：调用七节点温度场模型计算空冷后的截面温度，并根据温度、应变和应变速率计算静态再结晶率、硬度和强度。

主要公式：

```text
静态再结晶：X = 1 - exp[-0.693 × (t / t0.5)^n]
t0.5 = B × ε^p × strain_rate^q × exp[Q / (R T)]

硬度：
HV = A × exp[B / (T_finish + 273.15)] × strain_rate^m × ε^n × exp(-Cε) - D × t^p

强度估算：
strength_MPa = HV × hardness_to_strength_mpa_per_hv
```

主要输出：

- `min_recrystallization_fraction`：七节点最低再结晶率
- `mean_recrystallization_fraction`：平均再结晶率
- `hardness_hv`：预测室温维氏硬度
- `strength_mpa`：由硬度换算得到的室温强度估算值
- `section_delta_c`：空冷后截面温差

### 3. 快速冷却 `rapid_cooling`

功能：使用上、下表面水冷换热边界计算七节点温度场。若平均温度提前达到目标终冷温度，则提前结束，并输出实际冷却时间。

主要公式：

```text
析出孕育时间：Ps = aT² + bT + c

a = -0.018103 + 0.000055T1 + 0.004850ε + 0.000057strain_rate
b = 13.7290 - 0.0732T1 - 6.9167ε - 0.0775strain_rate
c = -3748.6639 + 28.4363T1 + 704.1667ε - 17.6943strain_rate

析出指数累计：
I_i = Σ Δt / Ps(T_i)，仅在 450℃ ≤ T_i ≤ 900℃ 时累计
```

主要输出：

- `mean_exit_temperature_c`：快速冷却出口平均温度
- `actual_cooling_time_s`：达到目标温度实际使用的冷却时间
- `section_delta_c`：快冷后截面温差
- `max_precipitation_index`：七节点最大析出风险指数

### 4. 卷取 `coiling`

功能：将卷取后钢卷简化为表层、中间层和芯部三层，用指数冷却模型近似缓冷过程，并继续累计碳化物析出风险。

主要公式：

```text
三层冷却：
T_new = T_env + (T_old - T_env) × exp(-Δt / τ)

卷取新增析出指数：
I_layer = Σ Δt / Ps(T_representative)

总析出指数：
I_total = max(前序七节点析出指数) + I_layer
```

主要输出：

- `coiling_entry_temperature_c`：卷取入口温度，即快冷出口平均温度
- `coil_middle_temperature_c`：卷取结束中间层温度
- `max_total_precipitation_index`：卷取后最大总析出指数

### 5. 耐腐蚀与酸洗 `corrosion_pickling`

功能：使用累计析出指数评价晶间腐蚀风险，并用酸洗时间代理式预测完全酸洗时间。

主要公式：

```text
晶间腐蚀风险等级：
I < 0.5 为低风险；0.5 ≤ I < 1.0 为中风险；I ≥ 1.0 为高风险

当前代码酸洗代理式：
Y = 110 - 0.275(T_finish - 1000) - 1.5t + 0.10t² + 0.10(T_final - 450)

可替换论文回归式：
Y = 0.2266t² - 3.7663t + 533.255e^(-0.0012T1)
    + 54.126e^(0.0018T2) - 0.0001204T1T2 - 113.397
```

主要输出：

- `intergranular_corrosion_risk_level`：晶间腐蚀风险等级，0 低、1 中、2 高
- `predicted_pickling_time_s`：预测完全酸洗时间
- `max_precipitation_index`：最大析出风险指数

## 温度场说明

温度场模块 `temperature_field.py` 将带钢厚度方向离散为 7 个节点，采用隐式欧拉格式求解一维瞬态导热方程。该温度场被空冷弛豫和快速冷却模块调用。

```text
节点：T0 - T1 - T2 - T3 - T4 - T5 - T6
T0 为上表面，T3 接近厚度中心，T6 为下表面。
```

控制方程：

```text
ρCp ∂T/∂t = λ ∂²T/∂x² + Q
```

边界换热：

```text
表面对流换热：q_conv = h(T_surface - T_ambient)
辐射等效换热系数：h_rad = εσ(Ts + Ta)(Ts² + Ta²)
表面总换热：h_total = h_conv + h_rad
```

说明：

- 空冷阶段通常考虑空气对流和热辐射。
- 快速水冷阶段主要考虑水冷对流，当前代码中关闭辐射项。
- 温度场返回值为 `时间步 × 7个温度节点` 的二维列表。
- 若只需要某一工序结束温度，通常读取 `history[-1]`。

## 评分模型说明

程序会为五个子流程分别计算 0–100 分的模块评分，再按权重得到 0–100 分的综合工艺得分。

```text
process_score =
20 × finish_rolling_score
+ 25 × relaxation_score
+ 20 × rapid_cooling_score
+ 15 × coiling_score
+ 20 × corrosion_pickling_score
```

其中每个子模块内部先按 0–1 计算，输出时乘以 100 显示。

| 模块 | 评分构成 |
| --- | --- |
| 高温终轧 | 0.4×终轧温度区间中心得分 + 0.4×真应变区间中心得分 + 0.2×应变速率区间中心得分 |
| 空冷弛豫 | 0.5×再结晶率得分 + 0.3×硬度中心得分 + 0.2×截面温差得分 |
| 快速冷却 | 0.4×终冷温度目标得分 + 0.4×析出指数得分 + 0.2×截面温差得分 |
| 卷取 | 0.4×卷取入口温度中心得分 + 0.6×卷取总析出指数得分 |
| 耐腐蚀/酸洗 | 0.6×析出指数得分 + 0.4×酸洗时间得分 |

基础评分函数：

```text
再结晶率得分：score = min(X / X_target, 1)
越低越好指标得分：score = max(0, 1 - actual / upper)
区间中心得分：score = max(0, 1 - |actual - center| / half_width)
目标值偏差得分：score = max(0, 1 - |actual - target| / tolerance)
```

注意：综合评分用于比较不同参数组合的合理性，不应替代硬约束合格性判断。调用方仍应优先查看 `result.passed` 和 `result.failed_stages`。

## 重要说明

- 第一版以 304 奥氏体不锈钢经验模型为默认参数集。
- 新材料缺少经验系数时会回退到 304，并在结果中给出低置信度警告。
- 新材料自己的密度、比热和导热系数仍用于温度场，不会被 304 覆盖。
- 析出指数是风险累计指标，不是碳化物真实体积分数。
