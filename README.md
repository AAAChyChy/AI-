# AI + 材料工艺模型

这是一个可供上层智能体调用的简化工艺计算包。模型按真实顺序运行：

`高温终轧 → 空冷弛豫 → 快速冷却 → 卷取冷却 → 耐腐蚀与酸洗评价`

每个工序独立放在一个 Python 文件中，共享统一的材料与工艺状态结构体。温度场由单独的 7 节点厚度方向隐式导热模块计算。

## 快速运行

```powershell
python example.py
python -m unittest discover -s tests -v
```

## 主要接口

```python
from material_process import simulate_process

result = simulate_process(process_input)
print(result.passed)
print(result.failed_stages)
```

工艺包负责计算、约束检查和参数调整建议；上层智能体根据建议修改输入后再次调用。

## 重要说明

- 第一版以 304 奥氏体不锈钢经验模型为默认参数集。
- 新材料缺少经验系数时会回退到 304，并在结果中给出低置信度警告。
- 新材料自己的密度、比热和导热系数仍用于温度场，不会被 304 覆盖。
- 经验公式只适合其标定区间，不应作为未经验证的生产控制模型。

