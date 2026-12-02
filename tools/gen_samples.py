"""Write the synthetic sample files. No random numbers: the output is the same each run.

Run from any folder: python tools/gen_samples.py
"""
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = datetime(2026, 11, 2, tzinfo=timezone(timedelta(hours=-6)))
SHIFTS = {"utc_offset": "-06:00", "shifts": [
    {"name": "DAY", "start": "06:00", "end": "14:00", "breaks": [["10:00", "10:30"]]},
    {"name": "SWING", "start": "14:00", "end": "22:00", "breaks": []},
    {"name": "NIGHT", "start": "22:00", "end": "06:00", "breaks": [["02:00", "02:30"]]},
]}
PRODUCTS = [("DEMO-P100", 30), ("DEMO-P200", 45)]
SHIFT_LIST = [("DAY", 360), ("SWING", 840), ("NIGHT", 1320)]  # name, start minute of day; 480 min each
T0, T1 = 360, 360 + 2 * 1440  # 2026-11-02 06:00 to 2026-11-04 06:00, in minutes from local midnight


def at(day, hh, mm):
    return day * 1440 + hh * 60 + mm


def iso(minute):
    return (BASE + timedelta(minutes=minute)).isoformat()


# (start, end, state, reason) per machine. Everything else is RUN, except breaks.
EVENTS = {
    "DEMO-M01": [
        (at(0, 8, 15), at(0, 8, 45), "DOWN", "JAM-INFEED"),
        (at(0, 11, 0), at(0, 11, 15), "DOWN", "CHANGEOVER"),
        (at(0, 21, 40), at(0, 22, 20), "DOWN", "MATERIAL-WAIT"),  # crosses SWING to NIGHT
        (at(1, 9, 30), at(1, 10, 0), "DOWN", "JAM-INFEED"),
        (at(1, 16, 0), at(1, 16, 20), "DOWN", "CHANGEOVER"),
        (at(2, 4, 0), at(2, 4, 25), "DOWN", "TOOL-CHANGE"),
    ],
    "DEMO-M02": [
        (at(0, 9, 20), at(0, 9, 50), "DOWN", "MOTOR-FAULT"),
        (at(0, 23, 0), at(0, 23, 10), "DOWN", "JAM-INFEED"),
        (at(1, 7, 0), at(1, 7, 15), "DOWN", "CHANGEOVER"),
        (at(1, 18, 0), at(1, 19, 0), "IDLE", ""),
        (at(2, 0, 30), at(2, 1, 15), "DOWN", "SENSOR-FAULT"),
    ],
}

# Hourly counts for the reference shift DEMO-M01 2026-11-02 DAY: total 700, good 665.
REF_TOTAL = [100, 105, 55, 100, 50, 80, 105, 105]
REF_GOOD = [95, 100, 52, 95, 48, 76, 100, 99]


def state_minutes(events):
    st = {m: ("RUN", "") for m in range(T0, T1)}
    for d in (0, 1):
        for a, b in ((d * 1440 + 600, d * 1440 + 630), ((d + 1) * 1440 + 120, (d + 1) * 1440 + 150)):
            for m in range(a, b):
                st[m] = ("PLANNED", "BREAK")
    for a, b, s, r in events:
        for m in range(a, b):
            st[m] = (s, r)
    return st


def shift_of(minute):
    """Return (day index, shift index) for a count time. A time on a shift start is the earlier shift."""
    for d in (0, 1):
        for si, (_, start) in enumerate(SHIFT_LIST):
            s = d * 1440 + start
            if s < minute <= s + 480:
                return d, si
    raise ValueError(minute)


def main():
    states, counts = [], []
    for mi, machine in enumerate(sorted(EVENTS)):
        st = state_minutes(EVENTS[machine])
        prev = None
        for m in range(T0, T1):
            if st[m] != prev:
                states.append((iso(m), machine, st[m][0], st[m][1]))
                prev = st[m]
        # Count boundaries: every hour, and every time RUN stops.
        bounds = sorted({m for m in range(T0 + 60, T1 + 1, 60)} |
                        {m for m in range(T0 + 1, T1) if st[m - 1][0] == "RUN" and st[m][0] != "RUN"})
        last = T0
        for b in bounds:
            run = sum(1 for m in range(last, b) if st[m][0] == "RUN")
            last, (d, si) = b, shift_of(b)
            if machine == "DEMO-M01" and d == 0 and si == 0:
                continue  # the reference shift gets explicit counts below
            if run == 0:
                continue
            if machine == "DEMO-M01":
                product = "DEMO-P100"
            elif d == 0 and si == 2 and b <= at(1, 2, 0):
                product = "DEMO-P100"  # NIGHT 2026-11-02 makes both products
            else:
                product = "DEMO-P200"
            rate = 2.0 if product == "DEMO-P100" else 60 / 45
            k = (mi + d + si) % 4
            total = round(run * rate * (0.80 + 0.03 * k))
            scrap = 0.15 if (machine == "DEMO-M02" and d == 0 and si == 2 and product == "DEMO-P200") \
                else 0.02 + 0.01 * ((mi + d + si) % 3)
            counts.append((iso(b), machine, product, total, total - round(total * scrap)))
    for h, (t, g) in enumerate(zip(REF_TOTAL, REF_GOOD)):
        counts.append((iso(at(0, 7 + h, 0)), "DEMO-M01", "DEMO-P100", t, g))
    counts.sort(key=lambda r: (r[0], r[1]))  # all times share one offset, so text order is time order
    write(ROOT / "samples", states, counts)
    write_defects(ROOT / "samples" / "defects")


def write(folder, states, counts):
    folder.mkdir(parents=True, exist_ok=True)
    table(folder / "states.csv", ["timestamp", "machine", "state", "reason"], states)
    table(folder / "counts.csv", ["timestamp", "machine", "product", "total", "good"], counts)
    table(folder / "products.csv", ["product", "ideal_cycle_s"], PRODUCTS)
    (folder / "shifts.json").write_text(json.dumps(SHIFTS, indent=2) + "\n", encoding="utf-8")


def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write_defects(folder):
    """One machine, one day. Each planted defect fires one check."""
    m = "DEMO-M01"
    states = [
        (iso(at(0, 6, 0)), m, "RUN", ""),
        (iso(at(0, 8, 0)), m, "DOWN", "JAM-INFEED"),
        (iso(at(0, 8, 0)), m, "DOWN", "JAM-INFEED"),  # OEE011 duplicate timestamp
        (iso(at(0, 8, 30)), m, "RUN", ""),             # RUN through the 10:00 break: OEE014
        (iso(at(0, 9, 0)), m, "DOWN", ""),             # OEE015 no reason
        (iso(at(0, 9, 15)), m, "RUN", ""),
        (iso(at(0, 14, 0)), m, "PLANNED", "END-OF-RUN"),
    ]
    counts = [
        (iso(at(0, 7, 0)), m, "DEMO-P100", 100, 95),
        (iso(at(0, 8, 0)), m, "DEMO-P100", 50, 60),    # OEE012 good > total
        (iso(at(0, 12, 0)), m, "DEMO-P999", 10, 10),   # OEE013 unknown product
        (iso(at(0, 14, 0)), m, "DEMO-P100", 900, 880),  # OEE001 count too high, P above 100%
    ]
    write(folder, states, counts)


if __name__ == "__main__":
    main()
