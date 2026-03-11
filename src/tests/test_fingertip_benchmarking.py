import tempfile
import unittest
from pathlib import Path

import numpy as np
import scipy.io as sio

from robot_grasp.robotics.sensing.benchmarking import (
    compute_hysteresis_index,
    estimate_effective_channel_count,
    run_fingertip_benchmark,
    write_benchmark_csv,
)


class TestFingertipBenchmarking(unittest.TestCase):
    def test_effective_channel_count_reflects_channel_diversity(self):
        repeated = np.tile(np.linspace(0.0, 1.0, 40).reshape(-1, 1), (1, 4))
        diverse = np.column_stack(
            [
                np.linspace(0.0, 1.0, 40),
                np.linspace(0.0, 1.0, 40) ** 2,
                np.sin(np.linspace(0.0, np.pi, 40)),
                np.cos(np.linspace(0.0, np.pi, 40)),
            ]
        )

        eff_repeated = estimate_effective_channel_count(repeated)
        eff_diverse = estimate_effective_channel_count(diverse)

        self.assertLess(eff_repeated, 2.0)
        self.assertGreater(eff_diverse, eff_repeated)

    def test_hysteresis_index_detects_loop_area(self):
        force = np.concatenate([np.linspace(0.0, 4.0, 120), np.linspace(4.0, 0.0, 120)])
        reading = np.concatenate(
            [
                20.0 * np.linspace(0.0, 4.0, 120),
                (20.0 * np.linspace(4.0, 0.0, 120)) + 8.0,
            ]
        )

        hysteresis = compute_hysteresis_index(force, reading)
        self.assertGreater(hysteresis, 0.01)

    def test_run_benchmark_smoke_single_family(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            data_dir = root
            sensor_data = data_dir / "sensor_data"
            sensor_data.mkdir(parents=True, exist_ok=True)

            forces = np.linspace(0.0, 5.0, 150).reshape(-1, 1)
            base = np.linspace(100.0, 400.0, 150).reshape(-1, 1)
            measurements = np.hstack([base, base * 1.02, base * 0.99])

            for mode, gain in (
                ("normal", 1.00),
                ("bent", 0.85),
                ("straight", 1.10),
                ("human", 1.15),
                ("temp", 0.95),
            ):
                sio.savemat(
                    sensor_data / f"sensor_N1_{mode}.mat",
                    {
                        "forces": forces,
                        "measurements": measurements * gain,
                    },
                )

            results, traces = run_fingertip_benchmark(
                data_dir=data_dir,
                families=["N1"],
                channel=0,
                include_noise=False,
                include_deformation=True,
                sample_count=80,
            )

            self.assertEqual(len(results), 1)
            self.assertIn("N1", traces)
            self.assertGreaterEqual(results[0].quality_score, 0.0)
            self.assertLessEqual(results[0].quality_score, 1.0)
            self.assertGreater(results[0].force_sensitivity_adc_per_n, 0.0)

            csv_path = root / "benchmark.csv"
            write_benchmark_csv(results, csv_path)
            self.assertTrue(csv_path.exists())


if __name__ == "__main__":
    unittest.main()
