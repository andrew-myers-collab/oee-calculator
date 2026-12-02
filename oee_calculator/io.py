"""Read the four input files. Raise InputError for any bad input."""
import csv
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .shifts import ShiftConfig, ShiftDef, parse_hhmm, parse_offset

STATES = ("RUN", "DOWN", "PLANNED", "IDLE")
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class InputError(Exception):
    """An input file is missing, unreadable, or invalid."""


@dataclass(frozen=True)
class State:
    ts: float
    machine: str
    state: str
    reason: str
    line: int


@dataclass(frozen=True)
class Count:
    ts: float
    machine: str
    product: str
    total: int
    good: int
    line: int


@dataclass
class Inputs:
    states: list = field(default_factory=list)
    counts: list = field(default_factory=list)
    products: dict = field(default_factory=dict)  # product -> ideal cycle, seconds


def parse_ts(text, where="timestamp"):
    """Parse ISO 8601 with offset. Return minutes since the UTC epoch."""
    try:
        dt = datetime.fromisoformat(str(text).strip())
    except ValueError:
        raise InputError(f"{where}: bad timestamp {text!r}") from None
    if dt.tzinfo is None:
        raise InputError(f"{where}: timestamp {text!r} has no UTC offset")
    return (dt - _EPOCH).total_seconds() / 60.0


def _rows(path, columns):
    try:
        fh = open(path, newline="", encoding="utf-8-sig")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    with fh:
        reader = csv.DictReader(fh)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"{path}: missing column(s) {', '.join(missing)}")
        for row in reader:
            yield reader.line_num, {c: (row.get(c) or "").strip() for c in columns}


def read_states(path):
    out = []
    for line, r in _rows(path, ("timestamp", "machine", "state", "reason")):
        where = f"{path} line {line}"
        if r["state"] not in STATES:
            raise InputError(f"{where}: state {r['state']!r} is not one of {', '.join(STATES)}")
        if not r["machine"]:
            raise InputError(f"{where}: empty machine")
        out.append(State(parse_ts(r["timestamp"], where), r["machine"], r["state"], r["reason"], line))
    return out


def _int(text, where, name):
    try:
        return int(text)
    except ValueError:
        raise InputError(f"{where}: {name} {text!r} is not an integer") from None


def read_counts(path):
    out = []
    for line, r in _rows(path, ("timestamp", "machine", "product", "total", "good")):
        where = f"{path} line {line}"
        out.append(Count(parse_ts(r["timestamp"], where), r["machine"], r["product"],
                         _int(r["total"], where, "total"), _int(r["good"], where, "good"), line))
    return out


def read_products(path):
    out = {}
    for line, r in _rows(path, ("product", "ideal_cycle_s")):
        where = f"{path} line {line}"
        try:
            cycle = float(r["ideal_cycle_s"])
        except ValueError:
            raise InputError(f"{where}: ideal_cycle_s {r['ideal_cycle_s']!r} is not a number") from None
        if not cycle > 0:
            raise InputError(f"{where}: ideal_cycle_s must be greater than 0")
        if r["product"] in out:
            raise InputError(f"{where}: duplicate product {r['product']!r}")
        out[r["product"]] = cycle
    return out


def read_shifts(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    except json.JSONDecodeError as e:
        raise InputError(f"{path}: invalid JSON: {e}") from None
    try:
        offset = parse_offset(data["utc_offset"])
        shifts = []
        for s in data["shifts"]:
            breaks = tuple((parse_hhmm(a), parse_hhmm(b)) for a, b in s.get("breaks", []))
            shifts.append(ShiftDef(str(s["name"]), parse_hhmm(s["start"]), parse_hhmm(s["end"]), breaks))
    except (KeyError, TypeError, ValueError) as e:
        raise InputError(f"{path}: invalid shifts file: {e}") from None
    if not shifts:
        raise InputError(f"{path}: no shifts defined")
    return ShiftConfig(offset, tuple(shifts))
