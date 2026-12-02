"""OEE formulas and the analysis that ties the input files together."""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field

from . import checks
from .intervals import build_pieces, summarize
from .io import InputError
from .shifts import instances, local_date, validate

EPS = 1e-9


@dataclass
class Raw:
    """Additive times (minutes) and counts. Sum Raw objects, then call metrics()."""
    st: float = 0.0
    pst: float = 0.0
    dt: float = 0.0
    ipt: float = 0.0
    git: float = 0.0
    total: int = 0
    good: int = 0
    dt_by_reason: dict = field(default_factory=dict)

    def add(self, o):
        self.st += o.st
        self.pst += o.pst
        self.dt += o.dt
        self.ipt += o.ipt
        self.git += o.git
        self.total += o.total
        self.good += o.good
        for k, v in o.dt_by_reason.items():
            self.dt_by_reason[k] = self.dt_by_reason.get(k, 0.0) + v

    def add_count(self, c, ideal_cycle_s):
        self.total += c.total
        self.good += c.good
        self.ipt += c.total * ideal_cycle_s / 60.0
        self.git += c.good * ideal_cycle_s / 60.0


@dataclass(frozen=True)
class Metrics:
    """None means n/a."""
    ppt: float
    rt: float
    a: object = None
    p: object = None
    q: object = None
    oee: object = None          # A x P x Q
    oee_direct: object = None   # GIT / PPT, the headline value
    loss_avail: object = None
    loss_perf: object = None
    loss_qual: object = None

    @property
    def headline(self):
        return self.oee_direct


def metrics(raw):
    ppt = raw.st - raw.pst
    rt = ppt - raw.dt
    if ppt < EPS:
        return Metrics(ppt, rt)  # PPT = 0: everything is n/a, no loss reported
    a = rt / ppt
    q = raw.good / raw.total if raw.total else None
    losses = dict(loss_avail=raw.dt, loss_perf=rt - raw.ipt, loss_qual=raw.ipt - raw.git)
    if rt < EPS:
        return Metrics(ppt, rt, a, None, q, 0.0, 0.0, **losses)
    p = raw.ipt / rt
    oee = a * p * q if q is not None else None
    return Metrics(ppt, rt, a, p, q, oee, raw.git / ppt, **losses)


@dataclass
class Result:
    machine: str
    date: object  # None for a machine total
    shift: str
    raw: Raw
    metrics: Metrics
    unknown: float = 0.0


@dataclass
class Analysis:
    results: list = field(default_factory=list)   # machine by machine, in time order
    totals: dict = field(default_factory=dict)    # machine -> Result (times summed, then divided)
    findings: list = field(default_factory=list)

    @property
    def has_error(self):
        return any(f.severity == "error" for f in self.findings)


def analyze(inp, cfg, d_from=None, d_to=None, machine=None):
    """Compute one Result per machine and shift instance, plus findings."""
    shift_issues = checks.shift_findings(validate(cfg))
    if shift_issues:
        return Analysis(findings=shift_issues)  # no valid calendar: nothing to compute
    by_state, by_count = defaultdict(list), defaultdict(list)
    for s in sorted(inp.states, key=lambda s: s.ts):  # stable: file order kept for equal times
        by_state[s.machine].append(s)
    for c in sorted(inp.counts, key=lambda c: c.ts):
        by_count[c.machine].append(c)
    if machine is not None and machine not in by_state:
        raise InputError(f"machine {machine!r} has no state rows")
    machines = [machine] if machine is not None else sorted(by_state)
    if not machines:
        raise InputError("no state rows")
    stamps = [s.ts for m in machines for s in by_state[m]]
    first, last = min(stamps), max(stamps)
    default_from, default_to = d_from is None, d_to is None
    d_from = d_from or local_date(first, cfg.offset)
    d_to = d_to or local_date(last, cfg.offset)
    if d_to < d_from:
        raise InputError("--to is before --from")
    insts = instances(cfg, d_from, d_to)
    # Without --from or --to, keep only shifts that touch the span of the state rows.
    if default_from:
        insts = [i for i in insts if i.end > first]
    if default_to:
        insts = [i for i in insts if i.start <= last]
    if not insts:
        raise InputError("no shifts in the report window")
    w0, w1 = insts[0].start, insts[-1].end
    starts = [i.start for i in insts]
    out = Analysis()
    found = out.findings
    for m in machines:
        rows = by_state[m]
        times = [r.ts for r in rows]
        found += checks.state_findings(m, [r for r in rows if w0 <= r.ts < w1], cfg.offset)
        ok, f = checks.screen_counts(m, [c for c in by_count[m] if w0 < c.ts <= w1],
                                     inp.products, cfg.offset)
        found += f
        found += checks.count_state_findings(m, ok, rows, times, cfg.offset)
        raws = [Raw() for _ in insts]
        for c in ok:
            # A count marks the end of its interval. A count on a shift start goes to the earlier shift.
            raws[bisect_left(starts, c.ts) - 1].add_count(c, inp.products[c.product])
        total = Raw()
        unknown = 0.0
        for inst, raw in zip(insts, raws):
            t = summarize(build_pieces(rows, times, inst, w1), inst)
            raw.st = t.known
            raw.pst = t.break_min + t.planned_min + t.idle_min
            raw.dt = sum(t.dt_by_reason.values())
            raw.dt_by_reason = dict(t.dt_by_reason)
            res = Result(m, inst.date, inst.name, raw, metrics(raw), max(t.unknown, 0.0))
            out.results.append(res)
            found += checks.time_findings(m, inst, t, cfg.offset)
            found += checks.result_findings(res)
            total.add(raw)
            unknown += res.unknown
        out.totals[m] = Result(m, None, "TOTAL", total, metrics(total), unknown)
    out.findings = checks.sort_findings(found)
    return out
