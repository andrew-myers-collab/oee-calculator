"""Data checks. Each check returns Finding objects."""
from bisect import bisect_left
from dataclasses import dataclass

from .shifts import fmt_local

SEVERITY = {
    "OEE001": "error", "OEE002": "warning", "OEE010": "error", "OEE011": "error",
    "OEE012": "error", "OEE013": "error", "OEE014": "info", "OEE015": "error",
    "OEE016": "warning", "SHF001": "error", "SHF002": "error",
}
EPS = 1e-9


@dataclass(frozen=True)
class Finding:
    id: str
    machine: str
    where: str
    message: str

    @property
    def severity(self):
        return SEVERITY[self.id]

    def as_dict(self):
        return {"id": self.id, "severity": self.severity, "machine": self.machine,
                "where": self.where, "message": self.message}

    def text(self):
        who = " ".join(x for x in (self.machine, self.where) if x)
        return f"{self.id} {self.severity:<7} {who}: {self.message}"


def shift_findings(pairs):
    return [Finding(code, "", "", msg) for code, msg in pairs]


def state_findings(machine, rows, offset):
    """OEE011 same timestamp twice. OEE015 DOWN or PLANNED without a reason."""
    out = []
    for prev, cur in zip(rows, rows[1:]):
        if cur.ts == prev.ts:
            out.append(Finding("OEE011", machine, fmt_local(cur.ts, offset),
                               f"two state rows at the same time (lines {prev.line} and {cur.line})"))
    for r in rows:
        if r.state in ("DOWN", "PLANNED") and not r.reason:
            out.append(Finding("OEE015", machine, fmt_local(r.ts, offset),
                               f"{r.state} row without a reason (line {r.line})"))
    return out


def screen_counts(machine, counts, products, offset):
    """Return (valid counts, findings). OEE012 bad numbers. OEE013 unknown product."""
    ok, out = [], []
    for c in counts:
        where = fmt_local(c.ts, offset)
        bad = False
        if c.total < 0 or c.good < 0 or c.good > c.total:
            out.append(Finding("OEE012", machine, where,
                               f"count row line {c.line}: total {c.total}, good {c.good}"))
            bad = True
        if c.product not in products:
            out.append(Finding("OEE013", machine, where,
                               f"product {c.product!r} is not in the products file (line {c.line})"))
            bad = True
        if not bad:
            ok.append(c)
    return ok, out


def count_state_findings(machine, counts, rows, times, offset):
    """OEE016: a count whose interval ended in a DOWN or PLANNED state."""
    out = []
    for c in counts:
        i = bisect_left(times, c.ts) - 1  # last state row before the count time
        if i >= 0 and rows[i].state in ("DOWN", "PLANNED"):
            out.append(Finding("OEE016", machine, fmt_local(c.ts, offset),
                               f"counts logged while state is {rows[i].state}"))
    return out


def time_findings(machine, inst, times, offset):
    """OEE010 unknown time. OEE014 RUN during a break."""
    out = []
    where = f"{inst.date} {inst.name}"
    if times.unknown > EPS:
        out.append(Finding("OEE010", machine, where,
                           f"{times.unknown:.1f} min before the first state row left out of ST and PPT"))
    if times.run_in_break > EPS:
        out.append(Finding("OEE014", machine, where,
                           f"RUN during a break for {times.run_in_break:.1f} min, counted as planned"))
    return out


def _outside(x):
    return x is not None and (x < 0 or x > 1)


def result_findings(res):
    """OEE001 P above 1.0. OEE002 another value outside 0..1. Values are never capped."""
    m = res.metrics
    out = []
    where = f"{res.date} {res.shift}"
    p_high = m.p is not None and m.p > 1.0
    if p_high:
        out.append(Finding("OEE001", res.machine, where,
                           f"performance {m.p * 100:.1f}% is above 100%: check ideal cycle time and counts"))
    names = [("availability", m.a), ("quality", m.q)]
    if not p_high:
        names += [("performance", m.p), ("OEE", m.oee), ("OEE direct", m.oee_direct)]
    for name, v in names:
        if _outside(v):
            out.append(Finding("OEE002", res.machine, where, f"{name} {v * 100:.1f}% is outside 0..100%"))
    return out


def sort_findings(findings):
    return sorted(findings, key=lambda f: (f.id, f.machine, f.where, f.message))
