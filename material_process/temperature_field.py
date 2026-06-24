"""七节点厚度方向隐式瞬态导热模型。

由旧 C++ 温度梯度程序重构而来，当前采用均匀网格和隐式欧拉格式，适合工艺级快速计算。

模型假设：
1. 只考虑厚度方向的一维导热，不考虑长度和宽度方向温差；
2. 将厚度方向均匀离散为7个节点，上下表面节点为边界节点；
3. 每个时间步采用隐式欧拉格式求解瞬态导热方程；
4. 表面边界考虑对流换热，可选考虑辐射换热；
5. 材料热物性参数在当前时间步内视为常数；
6. 返回值 history 为 时间步 × 7节点温度 的二维列表。
"""

import math
from dataclasses import dataclass
from typing import List

from .models import MaterialProperties

STEFAN_BOLTZMANN = 5.670374419e-8


@dataclass
class ThermalBoundary:
    ambient_temperature_c: float
    convection_w_m2k: float
    include_radiation: bool = True


class SevenPointTemperatureField:
    node_count = 7

    def __init__(self, thickness_mm: float, material: MaterialProperties):
        if thickness_mm <= 0:
            raise ValueError("厚度必须大于0")
        self.thickness_m = thickness_mm / 1000.0
        self.material = material
        self.dx = self.thickness_m / (self.node_count - 1)

    @staticmethod
    def _radiation_coefficient(
        surface_c: float, ambient_c: float, emissivity: float
    ) -> float:
        surface_k = max(surface_c + 273.15, 1.0)
        ambient_k = max(ambient_c + 273.15, 1.0)
        return (
            emissivity
            * STEFAN_BOLTZMANN
            * (surface_k + ambient_k)
            * (surface_k * surface_k + ambient_k * ambient_k)
        )

    @staticmethod
    def _solve_tridiagonal(
        lower: List[float],
        diagonal: List[float],
        upper: List[float],
        rhs: List[float],
    ) -> List[float]:
        """三对角矩阵的快速求解器"""
        n = len(diagonal)
        c_prime = [0.0] * n
        d_prime = [0.0] * n
        c_prime[0] = upper[0] / diagonal[0]
        d_prime[0] = rhs[0] / diagonal[0]
        for i in range(1, n):
            denominator = diagonal[i] - lower[i] * c_prime[i - 1]
            if abs(denominator) < 1e-12:
                raise ArithmeticError("温度场矩阵接近奇异")
            c_prime[i] = upper[i] / denominator if i < n - 1 else 0.0
            d_prime[i] = (rhs[i] - lower[i] * d_prime[i - 1]) / denominator
        result = [0.0] * n
        result[-1] = d_prime[-1]
        for i in range(n - 2, -1, -1):
            result[i] = d_prime[i] - c_prime[i] * result[i + 1]
        return result

    def step(
        self,
        temperatures_c: List[float],
        dt_s: float,
        top: ThermalBoundary,
        bottom: ThermalBoundary,
        volumetric_source_w_m3: float = 0.0,  # 材料内部体积热源，默认没有内热源
    ) -> List[float]:
        """负责求解每一个时间步的7节点温度"""

        if len(temperatures_c) != self.node_count:
            raise ValueError("温度场必须包含7个节点")
        if dt_s <= 0:
            raise ValueError("时间步长必须大于0")

        # 读取材料热物性
        rho = self.material.density
        cp = self.material.specific_heat
        conductivity = self.material.conductivity
        conductance = conductivity / self.dx  # 相邻节点之间的单位面积导热系数

        # 创建三对角方程
        lower = [0.0] * self.node_count
        diagonal = [0.0] * self.node_count
        upper = [0.0] * self.node_count
        rhs = [0.0] * self.node_count

        for i in range(self.node_count):
            """控制体宽度，上下表面节点只代表半个控制体
            这里按单位表面积计算，所以“体积”数值上等于控制体宽度"""
            control_width = self.dx * (0.5 if i in (0, self.node_count - 1) else 1.0)

            capacity = (
                rho * cp * control_width / dt_s
            )  # 热容量项,表示该控制体抵抗温度变化的能力
            diagonal[i] += capacity
            rhs[i] += capacity * temperatures_c[i]
            rhs[i] += volumetric_source_w_m3 * control_width
            if i > 0:
                diagonal[i] += conductance
                lower[i] -= conductance
            if i < self.node_count - 1:
                diagonal[i] += conductance
                upper[i] -= conductance

        for index, boundary in ((0, top), (self.node_count - 1, bottom)):
            """处理上下表面边界"""
            h = max(boundary.convection_w_m2k, 0.0)
            if boundary.include_radiation:
                h += self._radiation_coefficient(
                    temperatures_c[index],
                    boundary.ambient_temperature_c,
                    self.material.emissivity,
                )
            diagonal[index] += h
            rhs[index] += h * boundary.ambient_temperature_c

        return self._solve_tridiagonal(lower, diagonal, upper, rhs)

    def run(
        self,
        initial_temperatures_c: List[float],
        duration_s: float,
        dt_s: float,
        top: ThermalBoundary,
        bottom: ThermalBoundary,
    ) -> List[List[float]]:  # 返回二维列表，时间步 × 7个温度节点
        """负责控制时间循环"""

        history = [list(initial_temperatures_c)]
        remaining = max(duration_s, 0.0)
        while remaining > 1e-12:
            dt = min(dt_s, remaining)

            # 根据上一时刻温度、时间步长和上下边界，计算下一时刻温度
            history.append(self.step(history[-1], dt, top, bottom))

            remaining -= dt
        return history
