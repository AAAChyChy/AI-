import unittest

from material_process import ProcessInput, simulate_process
from material_process.models import MaterialProperties
from material_process.temperature_field import (
    SevenPointTemperatureField,
    ThermalBoundary,
)


class TemperatureFieldTests(unittest.TestCase):
    def test_symmetric_boundary_keeps_symmetric_field(self):
        material = MaterialProperties()
        solver = SevenPointTemperatureField(2.0, material)
        boundary = ThermalBoundary(30.0, 20.0)
        result = solver.step([1000.0] * 7, 0.1, boundary, boundary)
        for left, right in zip(result, reversed(result)):
            self.assertAlmostEqual(left, right, places=7)

    def test_surface_cools_faster_than_center(self):
        material = MaterialProperties()
        solver = SevenPointTemperatureField(2.0, material)
        boundary = ThermalBoundary(30.0, 3000.0, include_radiation=False)
        result = solver.step([1000.0] * 7, 0.1, boundary, boundary)
        self.assertLess(result[0], result[3])
        self.assertLess(result[-1], result[3])


class WorkflowTests(unittest.TestCase):
    def test_full_workflow_returns_five_stages(self):
        result = simulate_process(ProcessInput())
        self.assertEqual(len(result.stages), 5)
        self.assertEqual(
            [stage.name for stage in result.stages],
            [
                "finish_rolling",
                "relaxation",
                "rapid_cooling",
                "coiling",
                "corrosion_pickling",
            ],
        )

    def test_non_304_material_emits_fallback_warning(self):
        process_input = ProcessInput()
        process_input.material.grade = "201"
        result = simulate_process(process_input)
        self.assertTrue(any("304默认系数" in text for text in result.warnings))


if __name__ == "__main__":
    unittest.main()

