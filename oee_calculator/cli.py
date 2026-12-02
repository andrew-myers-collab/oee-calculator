"""Command line: report, pareto, check."""
import argparse
import csv
import json
import sys
from datetime import date
from io import StringIO
from pathlib import Path

from . import pareto
from .io import InputError, Inputs, read_counts, read_products, read_shifts, read_states
from .oee import analyze

TOP_IN_REPORT = 5
CSV_COLUMNS = ["machine", "date", "shift", "st_min", "pst_min", "ppt_min", "dt_min", "rt_min",
               "ipt_min", "git_min", "total", "good", "availability_pct", "performance_pct",
               "quality_pct", "oee_pct", "oee_direct_pct", "loss_availability_min",
               "loss_performance_min", "loss_quality_min", "unknown_min"]


def _pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def _min(x):
    return "" if x is None else f"{x:.1f}"


def _pct_cell(x):
    return "n/a" if x is None else f"{x * 100:.1f}"


# ---------- report ----------

def _text_row(res, w, sw):
    m = res.metrics
    day = "TOTAL" if res.date is None else str(res.date)
    shift = "" if res.date is None else res.shift
    return (f"{res.machine:<{w}}  {day:<10} {shift:<{sw}} PPT {m.ppt:.1f}  A {_pct(m.a)}  "
            f"P {_pct(m.p)}  Q {_pct(m.q)}  OEE {_pct(m.headline)}  "
            f"good {res.raw.good}/{res.raw.total}")


def report_text(an):
    w = max([8] + [len(r.machine) for r in an.results])
    sw = max([6] + [len(r.shift) for r in an.results])
    lines = []
    for machine, total in an.totals.items():
        lines += [_text_row(r, w, sw) for r in an.results if r.machine == machine]
        lines.append(_text_row(total, w, sw))
    rows = pareto.table(pareto.loss_items(an.results), TOP_IN_REPORT)
    lines += ["", f"Top {TOP_IN_REPORT} losses by reason, all machines and shifts"]
    return "\n".join(lines + pareto.render_text(rows)) + "\n"


def _result_dict(res):
    m, r = res.metrics, res.raw
    return {
        "machine": res.machine, "date": None if res.date is None else str(res.date),
        "shift": res.shift, "st_min": r.st, "pst_min": r.pst, "ppt_min": m.ppt, "dt_min": r.dt,
        "rt_min": m.rt, "ipt_min": r.ipt, "git_min": r.git, "total": r.total, "good": r.good,
        "availability": m.a, "performance": m.p, "quality": m.q, "oee": m.oee,
        "oee_direct": m.oee_direct, "oee_headline": m.headline,
        "loss_availability_min": m.loss_avail, "loss_performance_min": m.loss_perf,
        "loss_quality_min": m.loss_qual, "unknown_min": res.unknown,
        "downtime_by_reason": r.dt_by_reason,
    }


def _pareto_dicts(rows):
    return [{"name": r.name, "minutes": r.minutes, "pct": r.pct, "cum_pct": r.cum_pct} for r in rows]


def _csv_text(header, rows):
    buf = StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def report_csv(an):
    rows = []
    for res in an.results:
        m, r = res.metrics, res.raw
        rows.append([res.machine, res.date, res.shift, _min(r.st), _min(r.pst), _min(m.ppt),
                     _min(r.dt), _min(m.rt), _min(r.ipt), _min(r.git), r.total, r.good,
                     _pct_cell(m.a), _pct_cell(m.p), _pct_cell(m.q), _pct_cell(m.oee),
                     _pct_cell(m.oee_direct), _min(m.loss_avail), _min(m.loss_perf),
                     _min(m.loss_qual), _min(res.unknown)])
    return _csv_text(CSV_COLUMNS, rows)


def report_json(an):
    rows = pareto.table(pareto.loss_items(an.results), TOP_IN_REPORT)
    return json.dumps({"rows": [_result_dict(r) for r in an.results],
                       "totals": [_result_dict(t) for t in an.totals.values()],
                       "pareto": _pareto_dicts(rows),
                       "findings": [f.as_dict() for f in an.findings]}, indent=2) + "\n"


# ---------- pareto ----------

def pareto_output(an, by, top, fmt):
    rows = pareto.table(pareto.loss_items(an.results, by), top)
    if fmt == "json":
        return json.dumps({"by": by, "rows": _pareto_dicts(rows)}, indent=2) + "\n"
    if fmt == "csv":
        return _csv_text(["name", "minutes", "pct", "cum_pct"],
                         [[r.name, f"{r.minutes:.1f}", f"{r.pct:.1f}", f"{r.cum_pct:.1f}"] for r in rows])
    return "\n".join([f"Loss Pareto by {by} (minutes)"] + pareto.render_text(rows)) + "\n"


# ---------- check ----------

def check_output(findings, fmt):
    if fmt == "json":
        return json.dumps([f.as_dict() for f in findings], indent=2) + "\n"
    if fmt == "csv":
        return _csv_text(["id", "severity", "machine", "where", "message"],
                         [[f.id, f.severity, f.machine, f.where, f.message] for f in findings])
    return "\n".join([f.text() for f in findings] or ["No findings."]) + "\n"


# ---------- main ----------

def _parser():
    common = argparse.ArgumentParser(add_help=False)
    for name in ("states", "counts", "shifts", "products"):
        common.add_argument(f"--{name}", required=True, metavar=f"{name.upper()}.csv" if name != "shifts"
                            else "SHIFTS.json")
    common.add_argument("--from", dest="d_from", metavar="DATE", help="first shift date, YYYY-MM-DD")
    common.add_argument("--to", dest="d_to", metavar="DATE", help="last shift date, YYYY-MM-DD")
    common.add_argument("--machine", help="only this machine")
    common.add_argument("--format", choices=("text", "csv", "json"), default="text")
    common.add_argument("--out", metavar="FILE", help="write the output to FILE")
    p = argparse.ArgumentParser(prog="oee_calculator", description="OEE per machine and shift.")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("report", parents=[common], help="OEE per machine and shift")
    par = sub.add_parser("pareto", parents=[common], help="loss Pareto")
    par.add_argument("--by", choices=("reason", "category"), default="reason")
    par.add_argument("--top", type=int, metavar="N", help="show the first N rows")
    sub.add_parser("check", parents=[common], help="list data findings only")
    return p


def _date(text):
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"bad date {text!r}, expected YYYY-MM-DD") from None


def _emit(text, out):
    if out:
        try:
            Path(out).write_text(text, encoding="utf-8", newline="\n")
        except OSError as e:
            raise InputError(f"cannot write {out}: {e.strerror}") from None
    else:
        sys.stdout.write(text)


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.command == "pareto" and args.top is not None and args.top < 1:
            raise InputError("--top must be 1 or more")
        inp = Inputs(read_states(args.states), read_counts(args.counts), read_products(args.products))
        cfg = read_shifts(args.shifts)
        an = analyze(inp, cfg, _date(args.d_from), _date(args.d_to), args.machine)
        if args.command == "check":
            _emit(check_output(an.findings, args.format), args.out)
        else:
            if an.results:  # no results means the shift calendar is invalid
                if args.command == "report":
                    text = {"text": report_text, "csv": report_csv, "json": report_json}[args.format](an)
                else:
                    text = pareto_output(an, args.by, args.top, args.format)
                _emit(text, args.out)
            if not (args.command == "report" and args.format == "json" and an.results):
                for f in an.findings:  # report JSON already carries the findings
                    print(f.text(), file=sys.stderr)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 1 if an.has_error else 0
