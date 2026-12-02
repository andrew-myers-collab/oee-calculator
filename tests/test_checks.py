import unittest

from oee_calculator.checks import Finding, result_findings
from oee_calculator.oee import Metrics, Raw, Result
from tests.helpers import ct, ids, run, shift, st

RUNNING = [st("11-02 06:00", "RUN")]


def findings(an, code):
    return [f for f in an.findings if f.id == code]


class CheckTests(unittest.TestCase):
    def test_oee001_performance_above_one(self):
        an = run(RUNNING, [ct("11-02 14:00", 1000, 990)])
        self.assertEqual(len(findings(an, "OEE001")), 1)
        self.assertEqual(findings(an, "OEE001")[0].severity, "error")
        self.assertTrue(an.has_error)

    def test_oee010_unknown_time_before_first_row(self):
        an = run([st("11-02 08:00", "RUN")])
        f = findings(an, "OEE010")
        self.assertEqual(len(f), 1)
        self.assertIn("120.0 min", f[0].message)
        day = shift(an, "DAY")
        self.assertAlmostEqual(day.raw.st, 360.0)      # 480 - 120 unknown
        self.assertAlmostEqual(day.metrics.ppt, 330.0)  # 360 - 30 break

    def test_oee011_duplicate_timestamp(self):
        an = run([st("11-02 06:00", "RUN"), st("11-02 08:00", "DOWN", "JAM"), st("11-02 08:00", "RUN")])
        self.assertEqual(len(findings(an, "OEE011")), 1)

    def test_oee012_bad_count_numbers(self):
        an = run(RUNNING, [ct("11-02 07:00", 5, 6), ct("11-02 08:00", -1, -1), ct("11-02 09:00", 10, 10)])
        self.assertEqual(len(findings(an, "OEE012")), 2)
        self.assertEqual(shift(an, "DAY").raw.total, 10)  # bad rows are left out of the sums

    def test_oee013_unknown_product(self):
        an = run(RUNNING, [ct("11-02 07:00", 5, 5, product="DEMO-P999")])
        self.assertEqual(len(findings(an, "OEE013")), 1)
        self.assertEqual(shift(an, "DAY").raw.total, 0)

    def test_oee015_empty_reason(self):
        an = run([st("11-02 06:00", "RUN"), st("11-02 08:00", "DOWN", ""), st("11-02 08:10", "PLANNED", ""),
                  st("11-02 08:20", "RUN")])
        self.assertEqual(len(findings(an, "OEE015")), 2)
        self.assertIn("(blank)", shift(an, "DAY").raw.dt_by_reason)

    def test_oee016_counts_while_down_or_planned(self):
        an = run([st("11-02 06:00", "RUN"), st("11-02 07:30", "DOWN", "JAM"), st("11-02 08:30", "RUN")],
                 [ct("11-02 08:00", 5, 5), ct("11-02 09:00", 5, 5)])
        f = findings(an, "OEE016")
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0].severity, "warning")
        self.assertFalse(an.has_error)

    def test_oee002_other_value_outside_range(self):
        res = Result("DEMO-M01", "2026-11-02", "DAY", Raw(), Metrics(450.0, 450.0, a=1.2, p=0.9, q=0.9))
        f = result_findings(res)
        self.assertEqual([x.id for x in f], ["OEE002"])
        self.assertEqual(Finding("OEE002", "", "", "").severity, "warning")


if __name__ == "__main__":
    unittest.main()
