"""Shared test helpers."""
import contextlib
import io as stdio
from datetime import date
from pathlib import Path

from oee_calculator.io import Count, Inputs, State, parse_ts, read_counts, read_products, read_shifts, read_states
from oee_calculator.oee import analyze
from oee_calculator.shifts import ShiftConfig, ShiftDef
from oee_calculator.cli import main

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
DEFECTS = SAMPLES / "defects"
CFG = ShiftConfig(-360, (
    ShiftDef("DAY", 360, 840, ((600, 630),)),
    ShiftDef("SWING", 840, 1320, ()),
    ShiftDef("NIGHT", 1320, 360, ((120, 150),)),
))
PRODUCTS = {"DEMO-P100": 30.0, "DEMO-P200": 45.0}
M = "DEMO-M01"


def ts(text):
    """ts('11-02 07:15') is 2026-11-02 07:15 at UTC-06:00."""
    day, clock = text.split()
    return parse_ts(f"2026-{day}T{clock}:00-06:00")


def st(t, state, reason="", machine=M, line=0):
    return State(ts(t), machine, state, reason, line)


def ct(t, total, good, product="DEMO-P100", machine=M, line=0):
    return Count(ts(t), machine, product, total, good, line)


def run(states, counts=(), products=None, d_from=date(2026, 11, 2), d_to=date(2026, 11, 2), cfg=CFG):
    inp = Inputs(list(states), list(counts), PRODUCTS if products is None else products)
    return analyze(inp, cfg, d_from, d_to)


def shift(an, name, machine=M):
    return next(r for r in an.results if r.machine == machine and r.shift == name)


def ids(an):
    return {f.id for f in an.findings}


def sample_inputs(folder=SAMPLES):
    return Inputs(read_states(folder / "states.csv"), read_counts(folder / "counts.csv"),
                  read_products(folder / "products.csv"))


def sample_analysis(folder=SAMPLES):
    return analyze(sample_inputs(folder), read_shifts(folder / "shifts.json"))


def cli(*args, folder=SAMPLES):
    """Run the CLI on a sample folder. Return (exit code, stdout, stderr)."""
    argv = list(args[:1]) + ["--states", str(folder / "states.csv"), "--counts", str(folder / "counts.csv"),
                             "--shifts", str(folder / "shifts.json"), "--products", str(folder / "products.csv")]
    argv += list(args[1:])
    out, err = stdio.StringIO(), stdio.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()
