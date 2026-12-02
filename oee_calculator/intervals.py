"""Turn state rows into pieces that sit inside one shift and are either in or out of a break."""
from bisect import bisect_right
from dataclasses import dataclass, field

BLANK = "(blank)"


@dataclass(frozen=True)
class Piece:
    start: float
    end: float
    state: str
    reason: str
    in_break: bool

    @property
    def minutes(self):
        return self.end - self.start


@dataclass
class ShiftTimes:
    known: float = 0.0  # minutes with a known state (ST without unknown time)
    break_min: float = 0.0
    planned_min: float = 0.0  # PLANNED state outside breaks
    idle_min: float = 0.0
    dt_by_reason: dict = field(default_factory=dict)  # DOWN outside breaks
    run_min: float = 0.0
    run_in_break: float = 0.0
    unknown: float = 0.0  # minutes before the first state row


def _split(lo, hi, row, breaks):
    """Split [lo, hi) at break edges. Mark each piece as in or out of a break."""
    cuts = {lo, hi}
    for a, b in breaks:
        cuts.update(x for x in (a, b) if lo < x < hi)
    cuts = sorted(cuts)
    return [Piece(a, b, row.state, row.reason, any(x <= a and b <= y for x, y in breaks))
            for a, b in zip(cuts, cuts[1:])]


def build_pieces(rows, times, inst, window_end):
    """Return the pieces of one machine inside one shift instance.

    rows are the machine's state rows sorted by time. times is [r.ts for r in rows].
    The last row ends at window_end.
    """
    out = []
    i = max(bisect_right(times, inst.start) - 1, 0)
    while i < len(rows) and rows[i].ts < inst.end:
        end = rows[i + 1].ts if i + 1 < len(rows) else window_end
        lo, hi = max(rows[i].ts, inst.start), min(end, inst.end)
        if hi > lo:
            out.extend(_split(lo, hi, rows[i], inst.breaks))
        i += 1
    return out


def summarize(pieces, inst):
    t = ShiftTimes()
    for p in pieces:
        m = p.minutes
        t.known += m
        if p.in_break:
            t.break_min += m  # a break is planned stop time, whatever the logged state
            if p.state == "RUN":
                t.run_in_break += m
        elif p.state == "RUN":
            t.run_min += m
        elif p.state == "PLANNED":
            t.planned_min += m
        elif p.state == "IDLE":
            t.idle_min += m
        else:
            key = p.reason or BLANK
            t.dt_by_reason[key] = t.dt_by_reason.get(key, 0.0) + m
    t.unknown = inst.minutes - t.known
    return t
