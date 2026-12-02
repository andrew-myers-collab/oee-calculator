"""Loss Pareto: minutes by downtime reason or loss category."""
from dataclasses import dataclass

CAT_AVAIL = "Availability loss"
CAT_PERF = "Speed and minor stops"
CAT_QUAL = "Scrap and rework"


@dataclass(frozen=True)
class ParetoRow:
    name: str
    minutes: float
    pct: float
    cum_pct: float

    @property
    def bar(self):
        return "#" * int(self.pct // 2)  # one # per 2%, rounded down


def loss_items(results, by="reason"):
    """Return {name: minutes}. Shifts with PPT = 0 report no loss and are skipped."""
    acc = {}

    def add(name, v):
        acc[name] = acc.get(name, 0.0) + v

    for r in results:
        m = r.metrics
        if m.loss_avail is None:
            continue
        if by == "category":
            add(CAT_AVAIL, m.loss_avail)
        else:
            for reason, v in r.raw.dt_by_reason.items():
                add(reason, v)
        add(CAT_PERF, m.loss_perf)
        add(CAT_QUAL, m.loss_qual)
    return acc


def table(items, top=None):
    """Sort by minutes descending, ties by name. Rows with no loss are left out.

    Percentages use the total of the rows kept. A negative loss (P above 100%)
    is a gain, so it is not a loss row.
    """
    kept = sorted(((n, v) for n, v in items.items() if v > 1e-9), key=lambda x: (-x[1], x[0]))
    total = sum(v for _, v in kept)
    rows, run = [], 0.0
    for name, v in kept:
        run += v
        rows.append(ParetoRow(name, v, v / total * 100, run / total * 100))
    return rows[:top] if top else rows


def render_text(rows):
    if not rows:
        return ["(no loss)"]
    w = max(len(r.name) for r in rows)
    return [f"{r.name:<{w}}  {r.minutes:8.1f} min  {r.pct:5.1f}%  cum {r.cum_pct:5.1f}%  {r.bar}"
            for r in rows]
