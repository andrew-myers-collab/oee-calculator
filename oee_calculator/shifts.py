"""Shift calendar: definitions, validation, and dated shift instances.

All times are minutes. Absolute times count minutes since 1970-01-01 00:00 UTC.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

DAY = 1440
_EPOCH_DATE = date(1970, 1, 1)
_EPOCH = datetime(1970, 1, 1)


def parse_hhmm(text):
    """Return minutes after midnight for HH:MM. Raise ValueError if bad."""
    m = re.fullmatch(r"(\d{2}):(\d{2})", str(text).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError(f"bad time {text!r}, expected HH:MM")
    return int(m.group(1)) * 60 + int(m.group(2))


def parse_offset(text):
    """Return the UTC offset in minutes for +HH:MM or -HH:MM."""
    m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", str(text).strip())
    if not m or int(m.group(3)) > 59:
        raise ValueError(f"bad utc_offset {text!r}, expected +HH:MM or -HH:MM")
    minutes = int(m.group(2)) * 60 + int(m.group(3))
    return -minutes if m.group(1) == "-" else minutes


@dataclass(frozen=True)
class ShiftDef:
    name: str
    start: int  # minutes after local midnight
    end: int
    breaks: tuple = ()  # ((start, end), ...) in minutes after local midnight

    @property
    def duration(self):
        # A shift that ends before it starts crosses midnight.
        return (self.end - self.start) % DAY or DAY

    def break_spans(self):
        """Return (offset from shift start, length) for each break."""
        return [((a - self.start) % DAY, (b - a) % DAY) for a, b in self.breaks]


@dataclass(frozen=True)
class ShiftConfig:
    offset: int  # UTC offset in minutes
    shifts: tuple


@dataclass(frozen=True)
class ShiftInstance:
    date: date  # the local date on which the shift starts
    name: str
    start: float
    end: float
    breaks: tuple  # ((abs start, abs end), ...)

    @property
    def minutes(self):
        return self.end - self.start


def validate(cfg):
    """Return a list of (code, message). SHF001: no 24 h tile. SHF002: bad break."""
    out = []
    ordered = sorted(cfg.shifts, key=lambda s: s.start)
    total = sum(s.duration for s in ordered)
    tiled = bool(ordered) and total == DAY
    for i, s in enumerate(ordered):
        nxt = ordered[(i + 1) % len(ordered)]
        if (s.start + s.duration) % DAY != nxt.start:
            tiled = False
    if not tiled:
        out.append(("SHF001", f"shifts do not tile 24 hours without overlap (total {total} min)"))
    for s in cfg.shifts:
        for (off, length), (a, b) in zip(s.break_spans(), s.breaks):
            if length == 0 or off + length > s.duration:
                out.append(("SHF002", f"break {a // 60:02d}:{a % 60:02d}-{b // 60:02d}:{b % 60:02d} "
                                      f"is outside shift {s.name}"))
    return out


def local_midnight(d, offset):
    return (d - _EPOCH_DATE).days * DAY - offset


def local_date(ts, offset):
    return _EPOCH_DATE + timedelta(days=int((ts + offset) // DAY))


def fmt_local(ts, offset):
    """Format an absolute time as local 'YYYY-MM-DD HH:MM'."""
    return (_EPOCH + timedelta(minutes=ts + offset)).strftime("%Y-%m-%d %H:%M")


def instances(cfg, d_from, d_to):
    """Return all shift instances that start on dates d_from..d_to, sorted by start."""
    out = []
    d = d_from
    while d <= d_to:
        mid = local_midnight(d, cfg.offset)
        for sh in cfg.shifts:
            s = mid + sh.start
            br = tuple((s + off, s + off + ln) for off, ln in sh.break_spans())
            out.append(ShiftInstance(d, sh.name, s, s + sh.duration, br))
        d += timedelta(days=1)
    out.sort(key=lambda i: i.start)
    return out
