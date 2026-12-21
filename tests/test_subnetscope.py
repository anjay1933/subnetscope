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


class TestLiveDetectors(unittest.TestCase):
    def _live_like(self):
        import json as _json
        from subnetscope.taostats import rows_to_snapshot
        fx = _json.load(open("examples/taostats-fixture.json", encoding="utf-8"))
        return rows_to_snapshot(fx["metagraph_rows"], 1, fx["weight_rows"])

    def test_taostats_conversion(self):
        snap = self._live_like()
        self.assertEqual(snap["block"], 6000000)
        val = snap["neurons"][-1]
        self.assertTrue(val["is_validator"])
        self.assertEqual(val["stake"], 50000.0)       # RAO -> alpha
        self.assertEqual(val["weights"], {"0": 0.5, "1": 0.5})
        self.assertEqual(snap["neurons"][0]["emission"], 864.0)

    def test_stale_and_coldkey_and_danger(self):
        meta, neurons = parse_snapshot(self._live_like())
        report = analyze(meta, neurons)
        a = report["anomalies"]
        self.assertEqual([s["uid"] for s in a["stale_validators"]], [6])
        self.assertEqual(a["coldkey_concentration"][0]["coldkey"], "5ColdShared")
        self.assertGreater(a["coldkey_concentration"][0]["incentive_share"], 0.3)
        self.assertEqual(a["deregistration_risk"]["in_danger_uids"], [5])
        self.assertLess(report["health"]["score"], 100)

    def test_fetch_without_key_is_honest_error(self):
        import os
        from subnetscope.taostats import TaostatsError, fetch_snapshot
        old = os.environ.pop("TAOSTATS_API_KEY", None)
        try:
            with self.assertRaises(TaostatsError):
                fetch_snapshot(1)
        finally:
            if old:
                os.environ["TAOSTATS_API_KEY"] = old

    def test_fetch_pagination_with_fake_opener(self):
        import io, json as _json
        from subnetscope.taostats import fetch_snapshot
        fx = _json.load(open("examples/taostats-fixture.json", encoding="utf-8"))
        rows = fx["metagraph_rows"]
        pages = {
            1: {"data": rows[:4], "pagination": {"next_page": 2}},
            2: {"data": rows[4:], "pagination": {"next_page": None}},
        }

        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(req, timeout=30):
            url = req.full_url
            if "validators/weights" in url:
                return Resp(_json.dumps(
                    {"data": fx["weight_rows"],
                     "pagination": {"next_page": None}}).encode())
            page = 2 if "page=2" in url else 1
            return Resp(_json.dumps(pages[page]).encode())

        snap = fetch_snapshot(1, api_key="test-key", opener=opener)
        self.assertEqual(len(snap["neurons"]), 7)
        self.assertEqual(snap["neurons"][-1]["weights"], {"0": 0.5, "1": 0.5})

    def test_normalise_weights_formats(self):
        from subnetscope.taostats import normalise_weights
        self.assertEqual(normalise_weights({"1": 0.5, "2": 0}), {"1": 0.5})
        self.assertEqual(normalise_weights([0.5, 0, 0.5]), {"0": 0.5, "2": 0.5})
        self.assertEqual(normalise_weights([{"uid": 3, "weight": 1}]),
                         {"3": 1.0})


class TestCompare(unittest.TestCase):
    def test_compare_detects_movement_and_churn(self):
        from subnetscope.core import compare_snapshots
        from subnetscope.simulate import inject_whale
        base = generate_snapshot(seed=42)
        attacked, info = inject_whale(base)
        attacked["block"] = base["block"] + 7200
        attacked["neurons"] = attacked["neurons"][:-1]  # one UID gone
        diff = compare_snapshots(base, attacked)
        self.assertLess(diff["health_delta"], 0)
        self.assertEqual(diff["top_incentive_movers"][0]["uid"], info["uid"])
        self.assertEqual(len(diff["gone_uids"]), 1)

class TestV3(unittest.TestCase):
    def test_recommendations_and_validator_concentration(self):
        snap=generate_snapshot(seed=42)
        meta,neurons=parse_snapshot(snap); r=analyze(meta,neurons)
        self.assertTrue(r["recommendations"])
        self.assertIn("validator_stake_hhi", r["metrics"])
    def test_ci_gate(self):
        from subnetscope.cli import main
        self.assertEqual(main(["analyze","examples/sample.json","--fail-under","10"]),0)
        self.assertEqual(main(["analyze","examples/sample.json","--fail-under","101"]),3)
