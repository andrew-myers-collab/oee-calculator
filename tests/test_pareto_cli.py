import json
import subprocess
import sys
import unittest

from oee_calculator import pareto
from tests.helpers import DEFECTS, ROOT, cli


class ParetoTests(unittest.TestCase):
    def test_order_and_cumulative_percent(self):
        rows = pareto.table({"B": 30.0, "A": 50.0, "C": 20.0, "ZERO": 0.0, "GAIN": -5.0})
        self.assertEqual([r.name for r in rows], ["A", "B", "C"])
        self.assertEqual([round(r.pct, 6) for r in rows], [50.0, 30.0, 20.0])
        self.assertEqual([round(r.cum_pct, 6) for r in rows], [50.0, 80.0, 100.0])
        self.assertEqual(rows[0].bar, "#" * 25)
        self.assertEqual(pareto.table({"A": 3.0, "B": 97.0}, top=1)[0].name, "B")

    def test_ties_sort_by_name(self):
        rows = pareto.table({"ZED": 10.0, "ALPHA": 10.0, "MID": 10.0})
        self.assertEqual([r.name for r in rows], ["ALPHA", "MID", "ZED"])
        self.assertEqual(pareto.ParetoRow("x", 1.0, 3.9, 3.9).bar, "#")  # rounded down

    def test_exit_0_on_samples(self):
        for command in ("report", "check", "pareto"):
            code, out, err = cli(command)
            self.assertEqual((command, code, err), (command, 0, ""))
        self.assertEqual(cli("check")[1], "No findings.\n")

    def test_exit_1_on_defects(self):
        code, out, _ = cli("check", folder=DEFECTS)
        self.assertEqual(code, 1)
        for check_id in ("OEE001", "OEE011", "OEE012", "OEE013", "OEE014", "OEE015"):
            self.assertIn(check_id, out)
        self.assertEqual(cli("report", folder=DEFECTS)[0], 1)

    def test_csv_output_header(self):
        code, out, _ = cli("report", "--format", "csv")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(lines[0], "machine,date,shift,st_min,pst_min,ppt_min,dt_min,rt_min,ipt_min,git_min,"
                                   "total,good,availability_pct,performance_pct,quality_pct,oee_pct,"
                                   "oee_direct_pct,loss_availability_min,loss_performance_min,"
                                   "loss_quality_min,unknown_min")
        self.assertEqual(len(lines), 13)
        self.assertTrue(lines[1].startswith("DEMO-M01,2026-11-02,DAY,480.0,30.0,450.0,45.0,405.0,350.0,332.5,"
                                            "700,665,90.0,86.4,95.0,73.9,73.9,"))


class DemoTests(unittest.TestCase):
    def test_demo_prints_12_rows_and_reference_row(self):
        code, out, _ = cli("report")
        self.assertEqual(code, 0)
        rows = [l for l in out.splitlines() if l.startswith("DEMO-M0") and "TOTAL" not in l]
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0], "DEMO-M01  2026-11-02 DAY    PPT 450.0  A 90.0%  P 86.4%  Q 95.0%  "
                                  "OEE 73.9%  good 665/700")
        self.assertEqual(sum("TOTAL" in l for l in out.splitlines()), 2)
        self.assertIn("Top 5 losses", out)

    def test_pareto_options(self):
        code, out, _ = cli("pareto", "--by", "category", "--machine", "DEMO-M01", "--format", "json")
        self.assertEqual(code, 0)
        names = [r["name"] for r in json.loads(out)["rows"]]
        self.assertEqual(sorted(names), ["Availability loss", "Scrap and rework", "Speed and minor stops"])
        self.assertEqual(names[0], "Speed and minor stops")
        self.assertEqual(len(json.loads(cli("pareto", "--top", "2", "--format", "json")[1])["rows"]), 2)

    def test_usage_and_file_errors_exit_2(self):
        self.assertEqual(cli("report", "--machine", "NOPE")[0], 2)
        self.assertEqual(cli("report", "--from", "11/02/2026")[0], 2)
        self.assertEqual(cli("report", "--from", "2026-11-03", "--to", "2026-11-02")[0], 2)
        self.assertEqual(cli("report", "--format", "xml")[0], 2)
        code, _, err = cli("report", folder=ROOT / "nowhere")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_date_range_and_machine_filter(self):
        code, out, _ = cli("report", "--from", "2026-11-03", "--to", "2026-11-03", "--machine", "DEMO-M02")
        rows = [l for l in out.splitlines() if l.startswith("DEMO-M0") and "TOTAL" not in l]
        self.assertEqual((code, len(rows)), (0, 3))
        self.assertTrue(all(r.startswith("DEMO-M02  2026-11-03") for r in rows))

    def test_module_entry_point(self):
        done = subprocess.run([sys.executable, "-m", "oee_calculator", "check", "--states", "samples/states.csv",
                               "--counts", "samples/counts.csv", "--shifts", "samples/shifts.json",
                               "--products", "samples/products.csv"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (0, "No findings.\n"))


if __name__ == "__main__":
    unittest.main()
