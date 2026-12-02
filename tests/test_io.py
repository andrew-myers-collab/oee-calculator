import tempfile
import unittest
from pathlib import Path

from oee_calculator.io import InputError, parse_ts, read_counts, read_products, read_shifts, read_states
from tests.helpers import SAMPLES


def write(text, name="f.csv"):
    folder = Path(tempfile.mkdtemp())
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


class IoTests(unittest.TestCase):
    def test_each_csv_reads(self):
        states = read_states(SAMPLES / "states.csv")
        self.assertEqual(states[0].machine, "DEMO-M01")
        self.assertEqual(states[0].state, "RUN")
        counts = read_counts(SAMPLES / "counts.csv")
        self.assertTrue(all(isinstance(c.total, int) for c in counts))
        self.assertEqual(read_products(SAMPLES / "products.csv"), {"DEMO-P100": 30.0, "DEMO-P200": 45.0})

    def test_bad_timestamp(self):
        path = write("timestamp,machine,state,reason\nnot-a-time,DEMO-M01,RUN,\n")
        with self.assertRaisesRegex(InputError, "bad timestamp"):
            read_states(path)
        naive = write("timestamp,machine,state,reason\n2026-11-02T07:00:00,DEMO-M01,RUN,\n")
        with self.assertRaisesRegex(InputError, "no UTC offset"):
            read_states(naive)

    def test_missing_column(self):
        path = write("timestamp,machine,product,total\n2026-11-02T07:00:00-06:00,DEMO-M01,DEMO-P100,5\n")
        with self.assertRaisesRegex(InputError, "missing column.*good"):
            read_counts(path)

    def test_shifts_json(self):
        cfg = read_shifts(SAMPLES / "shifts.json")
        self.assertEqual(cfg.offset, -360)
        self.assertEqual([s.name for s in cfg.shifts], ["DAY", "SWING", "NIGHT"])
        self.assertEqual(cfg.shifts[2].breaks, ((120, 150),))
        self.assertEqual(cfg.shifts[2].duration, 480)
        bad = write('{"utc_offset": "-06:00", "shifts": [{"name": "A", "start": "6am", "end": "14:00"}]}')
        with self.assertRaises(InputError):
            read_shifts(bad)

    def test_offset_handling(self):
        self.assertEqual(parse_ts("2026-11-02T07:00:00-06:00"), parse_ts("2026-11-02T13:00:00+00:00"))
        self.assertEqual(parse_ts("2026-11-02T13:00:00Z"), parse_ts("2026-11-02T14:00:00+01:00"))
        self.assertEqual(parse_ts("2026-11-02T07:01:00-06:00") - parse_ts("2026-11-02T07:00:00-06:00"), 1.0)


if __name__ == "__main__":
    unittest.main()
