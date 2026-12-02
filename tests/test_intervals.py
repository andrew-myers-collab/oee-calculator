import unittest
from datetime import date

from oee_calculator.shifts import ShiftConfig, ShiftDef, instances, validate
from tests.helpers import CFG, ct, ids, run, shift, st, ts


class ShiftTests(unittest.TestCase):
    def test_overnight_shift_belongs_to_start_date(self):
        night = [i for i in instances(CFG, date(2026, 11, 2), date(2026, 11, 2)) if i.name == "NIGHT"][0]
        self.assertEqual(night.date, date(2026, 11, 2))
        self.assertEqual(night.start, ts("11-02 22:00"))
        self.assertEqual(night.end, ts("11-03 06:00"))
        self.assertEqual(night.minutes, 480)

    def test_split_at_shift_edge(self):
        an = run([st("11-02 06:00", "RUN"), st("11-02 21:40", "DOWN", "JAM"), st("11-02 22:20", "RUN")])
        self.assertAlmostEqual(shift(an, "SWING").raw.dt, 20.0)
        self.assertAlmostEqual(shift(an, "NIGHT").raw.dt, 20.0)

    def test_split_at_break(self):
        an = run([st("11-02 06:00", "RUN"), st("11-02 09:30", "DOWN", "JAM"), st("11-02 10:15", "RUN")])
        day = shift(an, "DAY")
        self.assertAlmostEqual(day.raw.dt, 30.0)   # 09:30 to 10:00 only
        self.assertAlmostEqual(day.raw.pst, 30.0)  # the break, including the DOWN part inside it

    def test_run_in_break_is_planned(self):
        an = run([st("11-02 06:00", "RUN")])
        day = shift(an, "DAY")
        self.assertAlmostEqual(day.metrics.ppt, 450.0)
        self.assertIn("OEE014", ids(an))

    def test_idle_is_planned(self):
        an = run([st("11-02 06:00", "RUN"), st("11-02 12:00", "IDLE"), st("11-02 13:00", "RUN")])
        day = shift(an, "DAY")
        self.assertAlmostEqual(day.raw.pst, 90.0)  # 30 break + 60 idle
        self.assertAlmostEqual(day.metrics.ppt, 390.0)
        self.assertAlmostEqual(day.raw.dt, 0.0)

    def test_count_on_shift_start_goes_to_earlier_shift(self):
        counts = [ct("11-02 14:00", 10, 10), ct("11-02 14:30", 20, 20), ct("11-02 22:00", 5, 5)]
        an = run([st("11-02 06:00", "RUN")], counts)
        self.assertEqual(shift(an, "DAY").raw.total, 10)
        self.assertEqual(shift(an, "SWING").raw.total, 25)  # 14:30 and 22:00 (the SWING end)
        self.assertEqual(shift(an, "NIGHT").raw.total, 0)

    def test_shf001_shifts_must_tile_24_hours(self):
        gap = ShiftConfig(0, (ShiftDef("A", 360, 840), ShiftDef("B", 840, 1260), ShiftDef("C", 1320, 360)))
        self.assertIn("SHF001", [c for c, _ in validate(gap)])
        overlap = ShiftConfig(0, (ShiftDef("A", 360, 900), ShiftDef("B", 840, 1320), ShiftDef("C", 1320, 360)))
        self.assertIn("SHF001", [c for c, _ in validate(overlap)])
        self.assertEqual(validate(CFG), [])

    def test_shf002_break_outside_shift(self):
        cfg = ShiftConfig(0, (ShiftDef("A", 360, 840, ((900, 930),)), ShiftDef("B", 840, 1320),
                              ShiftDef("C", 1320, 360)))
        self.assertEqual([c for c, _ in validate(cfg)], ["SHF002"])
        an = run([st("11-02 06:00", "RUN")], cfg=cfg)
        self.assertEqual(ids(an), {"SHF002"})
        self.assertEqual(an.results, [])


if __name__ == "__main__":
    unittest.main()
