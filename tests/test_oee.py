import json
import tempfile
import unittest
from pathlib import Path

from oee_calculator.oee import Raw, metrics
from tests.helpers import cli, ct, run, sample_analysis, shift, st


def sample_shift(an, machine, day, name):
    return next(r for r in an.results if r.machine == machine and str(r.date) == day and r.shift == name)


class OeeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.an = sample_analysis()
        cls.ref = sample_shift(cls.an, "DEMO-M01", "2026-11-02", "DAY")

    def test_reference_shift_to_four_places(self):
        m = self.ref.metrics
        self.assertAlmostEqual(self.ref.raw.st, 480.0)
        self.assertAlmostEqual(self.ref.raw.pst, 30.0)
        self.assertAlmostEqual(m.ppt, 450.0)
        self.assertAlmostEqual(m.rt, 405.0)
        self.assertAlmostEqual(m.a, 0.9000, places=4)
        self.assertAlmostEqual(m.p, 0.8642, places=4)
        self.assertAlmostEqual(m.q, 0.9500, places=4)
        self.assertAlmostEqual(m.oee, 0.7389, places=4)
        self.assertEqual((self.ref.raw.good, self.ref.raw.total), (665, 700))
        self.assertEqual(self.ref.raw.dt_by_reason, {"JAM-INFEED": 30.0, "CHANGEOVER": 15.0})

    def test_oee_direct_equals_product_with_one_product(self):
        m = self.ref.metrics
        self.assertAlmostEqual(m.oee_direct, 332.5 / 450, places=12)
        self.assertAlmostEqual(m.oee_direct, m.oee, places=12)

    def test_oee_direct_differs_with_two_products(self):
        night = sample_shift(self.an, "DEMO-M02", "2026-11-02", "NIGHT")
        self.assertGreater(abs(night.metrics.oee - night.metrics.oee_direct), 1e-4)

    def test_losses_sum_to_ppt_minus_git(self):
        checked = 0
        for r in self.an.results:
            m = r.metrics
            self.assertAlmostEqual(m.loss_avail + m.loss_perf + m.loss_qual, m.ppt - r.raw.git, places=9)
            checked += 1
        self.assertEqual(checked, 12)
        m = self.ref.metrics
        self.assertAlmostEqual(m.loss_avail, 45.0)
        self.assertAlmostEqual(m.loss_perf, 55.0)
        self.assertAlmostEqual(m.loss_qual, 17.5)

    def test_ppt_zero_gives_na_and_no_loss(self):
        an = run([st("11-02 06:00", "PLANNED", "NO-STAFF")])
        day = shift(an, "DAY").metrics
        # The 30 min break is planned and the rest is PLANNED, so PPT is 0.
        self.assertEqual(day.ppt, 0.0)
        self.assertEqual((day.a, day.p, day.q, day.oee, day.oee_direct), (None,) * 5)
        self.assertEqual((day.loss_avail, day.loss_perf, day.loss_qual), (None,) * 3)

    def test_rt_zero_gives_oee_zero_and_p_na(self):
        an = run([st("11-02 06:00", "DOWN", "JAM"), st("11-02 14:00", "RUN")])
        m = shift(an, "DAY").metrics
        self.assertEqual(m.rt, 0.0)
        self.assertEqual(m.a, 0.0)
        self.assertIsNone(m.p)
        self.assertEqual((m.oee, m.oee_direct), (0.0, 0.0))

    def test_total_zero_gives_q_na(self):
        m = shift(run([st("11-02 06:00", "RUN")]), "DAY").metrics
        self.assertIsNone(m.q)
        self.assertIsNone(m.oee)
        self.assertEqual(m.p, 0.0)
        self.assertEqual(m.oee_direct, 0.0)

    def test_performance_is_not_capped(self):
        an = run([st("11-02 06:00", "RUN")], [ct("11-02 14:00", 1000, 1000)])
        m = shift(an, "DAY").metrics
        self.assertAlmostEqual(m.p, 500 / 450)  # IPT 500 min over RT 450 min
        self.assertGreater(m.p, 1.0)
        self.assertGreater(m.oee_direct, 1.0)

    def test_mixed_products_headline_is_oee_direct(self):
        night = sample_shift(self.an, "DEMO-M02", "2026-11-02", "NIGHT").metrics
        self.assertEqual(night.headline, night.oee_direct)
        self.assertNotEqual(night.headline, night.oee)

    def test_json_numbers_are_unrounded(self):
        out = Path(tempfile.mkdtemp()) / "r.json"
        code, _, _ = cli("report", "--format", "json", "--out", str(out))
        self.assertEqual(code, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        ref = data["rows"][0]
        self.assertEqual((ref["machine"], ref["date"], ref["shift"]), ("DEMO-M01", "2026-11-02", "DAY"))
        self.assertAlmostEqual(ref["performance"], 350 / 405, places=14)
        self.assertEqual(ref["oee_headline"], ref["oee_direct"])

    def test_total_sums_times_before_dividing(self):
        total = self.an.totals["DEMO-M01"]
        rows = [r for r in self.an.results if r.machine == "DEMO-M01"]
        self.assertAlmostEqual(total.metrics.ppt, sum(r.metrics.ppt for r in rows))
        self.assertAlmostEqual(total.metrics.oee_direct, sum(r.raw.git for r in rows) / sum(r.metrics.ppt for r in rows))
        mean = sum(r.metrics.oee_direct for r in rows) / len(rows)
        self.assertNotAlmostEqual(total.metrics.oee_direct, mean, places=6)

    def test_metrics_function_directly(self):
        m = metrics(Raw(st=100.0, pst=0.0, dt=10.0, ipt=45.0, git=40.5, total=100, good=90))
        self.assertAlmostEqual(m.a, 0.9)
        self.assertAlmostEqual(m.p, 0.5)
        self.assertAlmostEqual(m.q, 0.9)
        self.assertAlmostEqual(m.oee, 0.405)


if __name__ == "__main__":
    unittest.main()
