"""七节点厚度方向隐式瞬态导热模型。

由旧 C++ 温度梯度程序重构而来，删除授权、DLL、固定数组越界及 kcal 单位，
统一使用 SI 单位。当前采用均匀网格和隐式欧拉格式，适合工艺级快速计算。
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
        volumetric_source_w_m3: float = 0.0,
    ) -> List[float]:
        if len(temperatures_c) != self.node_count:
            raise ValueError("温度场必须包含7个节点")
        if dt_s <= 0:
            raise ValueError("时间步长必须大于0")

        rho = self.material.density
        cp = self.material.specific_heat
        conductivity = self.material.conductivity
        conductance = conductivity / self.dx

        lower = [0.0] * self.node_count
        diagonal = [0.0] * self.node_count
        upper = [0.0] * self.node_count
        rhs = [0.0] * self.node_count

        for i in range(self.node_count):
            control_width = self.dx * (0.5 if i in (0, self.node_count - 1) else 1.0)
            capacity = rho * cp * control_width / dt_s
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
    ) -> List[List[float]]:
        history = [list(initial_temperatures_c)]
        remaining = max(duration_s, 0.0)
        while remaining > 1e-12:
            dt = min(dt_s, remaining)
            history.append(self.step(history[-1], dt, top, bottom))
            remaining -= dt
        return history

