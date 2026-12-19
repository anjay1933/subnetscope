import unittest

from subnetscope.core import analyze, cosine, gini, hhi, parse_snapshot, top_share
from subnetscope.report import render_html
from subnetscope.simulate import (
    generate_snapshot, inject_sybil_split, inject_weight_copy, stress_test,
)


class TestMetrics(unittest.TestCase):
    def test_gini_equal_is_zero(self):
        self.assertAlmostEqual(gini([1, 1, 1, 1]), 0.0, places=6)

    def test_gini_concentrated_is_high(self):
        self.assertGreater(gini([100, 1, 1, 1]), 0.7)

    def test_hhi(self):
        self.assertAlmostEqual(hhi([1, 1]), 0.5)
        self.assertAlmostEqual(hhi([10, 0]), 1.0)

    def test_top_share(self):
        self.assertAlmostEqual(top_share([5, 3, 2], 1), 0.5)

    def test_cosine_identical(self):
        self.assertAlmostEqual(cosine({1: 0.5, 2: 0.5}, {1: 0.5, 2: 0.5}), 1.0)


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.snap = generate_snapshot(seed=42)

    def test_sample_analyzes(self):
        meta, neurons = parse_snapshot(self.snap)
        report = analyze(meta, neurons)
        self.assertEqual(report["metrics"]["neurons"], 72)
        self.assertTrue(0 <= report["health"]["score"] <= 100)
        self.assertIn(report["health"]["grade"], "ABCDF")

    def test_weight_copy_detected(self):
        attacked, _ = inject_weight_copy(self.snap)
        meta, neurons = parse_snapshot(attacked)
        report = analyze(meta, neurons)
        self.assertGreaterEqual(len(report["anomalies"]["weight_copy_pairs"]), 1)

    def test_sybil_detected(self):
        attacked, _ = inject_sybil_split(self.snap)
        meta, neurons = parse_snapshot(attacked)
        report = analyze(meta, neurons)
        self.assertGreaterEqual(len(report["anomalies"]["sybil_clusters"]), 1)

    def test_stress_all_detected(self):
        results = stress_test(self.snap)
        for name in ("weight_copy", "sybil_split", "whale"):
            self.assertTrue(results[name]["detected"], name)
            self.assertLess(results[name]["health_delta"], 0, name)

    def test_html_renders(self):
        meta, neurons = parse_snapshot(self.snap)
        page = render_html(analyze(meta, neurons))
        self.assertIn("SubnetScope", page)
        self.assertIn("grade", page)


if __name__ == "__main__":
    unittest.main()
