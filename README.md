# oee-calculator

[![ci](https://github.com/andrew-myers-collab/oee-calculator/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/oee-calculator/actions/workflows/ci.yml)

Overall equipment effectiveness (OEE) is often computed in spreadsheets with a different definition at each site, so two numbers called "OEE" cannot be compared. This tool reads machine state logs and production counts, computes availability, performance, quality, and OEE per machine and shift with one stated set of formulas, and prints a loss Pareto that shows where the lost time went. Python 3.12 or later, standard library only.

## Quick start

```
python -m oee_calculator report --states samples/states.csv --counts samples/counts.csv --shifts samples/shifts.json --products samples/products.csv
```

Other commands take the same four input files:

```
python -m oee_calculator pareto <inputs> --machine DEMO-M01 --by reason --top 5
python -m oee_calculator check  <inputs>
```

Options for all commands: `--from DATE`, `--to DATE` (shift start dates, `YYYY-MM-DD`), `--machine M`, `--format text|csv|json`, `--out FILE`. Without `--from` and `--to`, the report covers the shifts that touch the span of the state rows. Exit codes: 0 ok, 1 a check of severity error fired, 2 usage or file error. Findings go to stderr for `report` and `pareto`.

Run the tests: `python -m unittest discover -s tests -t .`
Rebuild the sample files: `python tools/gen_samples.py`

## Input files

| File | Columns | Notes |
|---|---|---|
| states CSV | `timestamp,machine,state,reason` | One row per state change. A state lasts until the next row of the same machine. `state` is `RUN`, `DOWN`, `PLANNED`, or `IDLE`. `reason` is required for `DOWN` and `PLANNED`. The last row closes at the end of the report window. |
| counts CSV | `timestamp,machine,product,total,good` | Increments per interval, not running totals. The timestamp is the end of the interval. |
| products CSV | `product,ideal_cycle_s` | Seconds per unit at the ideal rate, greater than 0. |
| shifts JSON | `utc_offset`, `shifts[]` with `name`, `start`, `end`, `breaks` | A shift whose end is before its start crosses midnight and belongs to the date it starts. Shifts must cover 24 hours without overlap. |

Timestamps are ISO 8601 with a UTC offset.

## Formulas

All times are in minutes. Minutes are kept as floats and rounded to one decimal only when printed.

| Symbol | Name | Definition |
|---|---|---|
| ST | Shift time | shift end - shift start (minus unknown time, see OEE010) |
| PST | Planned stop time | break time + time in `PLANNED` + time in `IDLE` |
| PPT | Planned production time | ST - PST |
| DT | Unplanned downtime | time in `DOWN`, outside breaks |
| RT | Run time | PPT - DT |
| IPT | Ideal production time | sum over products of total count x ideal_cycle_s / 60 |
| GIT | Good ideal time | sum over products of good count x ideal_cycle_s / 60 |
| A | Availability | RT / PPT |
| P | Performance | IPT / RT |
| Q | Quality | good / total, all products |
| OEE | OEE (product form) | A x P x Q |
| OEE_direct | OEE (headline) | GIT / PPT |

Loss times add up to PPT - GIT:

- Availability loss = DT, split by `reason`.
- Performance loss = RT - IPT, category "Speed and minor stops".
- Quality loss = IPT - GIT, category "Scrap and rework".

Zero rules: PPT = 0 gives n/a for A, P, Q, OEE and reports no loss. RT = 0 gives P n/a and OEE 0. Total count = 0 gives Q n/a. A machine total sums the times and counts of its shifts, then divides. It never averages shift OEE values.

Time inside a shift break is planned stop time, whatever state the log shows. A count belongs to the shift that contains its timestamp. A count exactly on a shift start belongs to the earlier shift.

## ISO 22400-2 names

This table maps the terms for orientation only. The tool does not claim conformance with ISO 22400-2.

| This tool | ISO 22400-2:2014 (with Amd 1:2017) |
|---|---|
| PPT | planned busy time (PBT) |
| RT | actual production time (APT) |
| IPT | planned run time per item x produced quantity |
| A = RT / PPT | Availability = APT / PBT |
| P = IPT / RT | Effectiveness = (PRI x PQ) / APT |
| Q = good / total | Quality ratio = GQ / PQ |
| OEE = A x P x Q | OEE index = Availability x Effectiveness x Quality ratio |

## Checks

| ID | Severity | Fires when |
|---|---|---|
| OEE001 | error | P is above 1.0. The ideal cycle is too slow or the counts are wrong. Values are not capped. |
| OEE002 | warning | A, P, Q, or OEE is outside 0..1 for another reason. |
| OEE010 | error | Minutes in a shift before the machine's first state row. They are left out of ST and PPT. The minutes are printed. |
| OEE011 | error | Two state rows for one machine have the same timestamp. |
| OEE012 | error | A count row has good > total, or a negative value. |
| OEE013 | error | A count row names a product that is not in the products file. |
| OEE014 | info | The state is RUN during a break. The time counts as planned. |
| OEE015 | error | A `DOWN` or `PLANNED` row has an empty reason. |
| OEE016 | warning | Counts are logged while the machine state is `DOWN` or `PLANNED`. |
| SHF001 | error | The shifts do not tile 24 hours. |
| SHF002 | error | A break is outside its shift. |

Count rows that fire OEE012 or OEE013 are left out of the sums. If SHF001 or SHF002 fires, the tool prints the findings and computes nothing.

## Sample output

Demo (`report` on `samples/`). The first row is the reference shift. The 21:40 to 22:20 stop on `DEMO-M01` is split 20 minutes into SWING and 20 into NIGHT. Exit code 0.

```
DEMO-M01  2026-11-02 DAY    PPT 450.0  A 90.0%  P 86.4%  Q 95.0%  OEE 73.9%  good 665/700
DEMO-M01  2026-11-02 SWING  PPT 480.0  A 95.8%  P 83.3%  Q 97.0%  OEE 77.4%  good 743/766
DEMO-M01  2026-11-02 NIGHT  PPT 450.0  A 95.6%  P 85.9%  Q 96.1%  OEE 78.9%  good 710/739
DEMO-M01  2026-11-03 DAY    PPT 450.0  A 93.3%  P 83.3%  Q 96.9%  OEE 75.3%  good 678/700
DEMO-M01  2026-11-03 SWING  PPT 480.0  A 95.8%  P 85.9%  Q 96.1%  OEE 79.1%  good 759/790
DEMO-M01  2026-11-03 NIGHT  PPT 450.0  A 94.4%  P 89.1%  Q 98.2%  OEE 82.6%  good 743/757
DEMO-M01  TOTAL             PPT 2760.0  A 94.2%  P 85.6%  Q 96.5%  OEE 77.9%  good 4298/4452
DEMO-M02  2026-11-02 DAY    PPT 450.0  A 93.3%  P 82.5%  Q 97.0%  OEE 74.7%  good 448/462
DEMO-M02  2026-11-02 SWING  PPT 480.0  A 100.0%  P 86.2%  Q 95.7%  OEE 82.5%  good 528/552
DEMO-M02  2026-11-02 NIGHT  PPT 450.0  A 97.8%  P 89.0%  Q 93.0%  OEE 79.8%  good 613/659
DEMO-M02  2026-11-03 DAY    PPT 450.0  A 96.7%  P 86.2%  Q 95.8%  OEE 79.8%  good 479/500
DEMO-M02  2026-11-03 SWING  PPT 420.0  A 100.0%  P 88.8%  Q 98.6%  OEE 87.5%  good 490/497
DEMO-M02  2026-11-03 NIGHT  PPT 450.0  A 90.0%  P 80.0%  Q 97.0%  OEE 69.8%  good 419/432
DEMO-M02  TOTAL             PPT 2700.0  A 96.3%  P 85.5%  Q 96.0%  OEE 79.0%  good 2977/3102

Top 5 losses by reason, all machines and shifts
Speed and minor stops     750.0 min   63.6%  cum  63.6%  ###############################
Scrap and rework          168.8 min   14.3%  cum  77.9%  #######
JAM-INFEED                 70.0 min    5.9%  cum  83.9%  ##
CHANGEOVER                 50.0 min    4.2%  cum  88.1%  ##
SENSOR-FAULT               45.0 min    3.8%  cum  91.9%  #
```

Category Pareto for one machine (`pareto --machine DEMO-M01 --by category`):

```
Loss Pareto by category (minutes)
Speed and minor stops     374.0 min   61.2%  cum  61.2%  ##############################
Availability loss         160.0 min   26.2%  cum  87.4%  #############
Scrap and rework           77.0 min   12.6%  cum 100.0%  ######
```

`check` on `samples/defects/` lists one finding per planted defect and exits 1:

```
OEE001 error   DEMO-M01 2026-11-02 DAY: performance 123.5% is above 100%: check ideal cycle time and counts
OEE011 error   DEMO-M01 2026-11-02 08:00: two state rows at the same time (lines 3 and 4)
OEE012 error   DEMO-M01 2026-11-02 08:00: count row line 3: total 50, good 60
OEE013 error   DEMO-M01 2026-11-02 12:00: product 'DEMO-P999' is not in the products file (line 4)
OEE014 info    DEMO-M01 2026-11-02 DAY: RUN during a break for 30.0 min, counted as planned
OEE015 error   DEMO-M01 2026-11-02 09:00: DOWN row without a reason (line 6)
```

## Design notes

- **IDLE is planned.** `IDLE` means no orders. The tool counts it as planned stop time, so it lowers PPT and does not lower availability. A site that wants idle time as a loss must log it as `DOWN` with a reason.
- **OEE_direct is the headline.** With one product, GIT / PPT and A x P x Q are equal. With mixed products, Q = good / total weights every unit the same, while GIT weights each unit by its ideal cycle time. The tool reports both and prints OEE_direct as `OEE`. CSV and JSON carry both (`oee` is A x P x Q).
- **No capping.** P above 100% stays above 100% and fires OEE001. Capping would hide a wrong ideal cycle time or a wrong count. A negative loss (P above 100%) is left out of the Pareto rows, and the Pareto percentages use the total of the rows shown.
- **Split at shift edges.** Every state interval is cut at shift starts, shift ends, and break edges, so a stop that crosses a shift change counts in both shifts.
- **Sum, then divide.** Totals add the times and counts first. A simple average of shift OEE values gives a different and wrong answer.
- **Unknown reasons.** Reason codes come from the data. A `DOWN` row with no reason appears as `(blank)`.
- **Output.** CSV minutes and percentages are rounded to one decimal. JSON values are not rounded.

## Limits

- One fixed UTC offset per file. Daylight saving changes are not handled.
- Counts are increments per interval, not running totals.
- No small-stop threshold. Short stops that the log shows as `RUN` stay in performance loss.
- A count that falls outside every shift in the report window is ignored.
- No TEEP, utilization, labor efficiency, cost of losses, or charts. No real-time collection.

All data is synthetic.

## References

- ISO 22400-2:2014, Automation systems and integration, KPIs for manufacturing operations management, Part 2: Definitions and descriptions, with Amd 1:2017. Source of the KPI names and the OEE index structure.
- S. Nakajima, Introduction to TPM: Total Productive Maintenance, Productivity Press, 1988. Source of the six big losses grouping.

## License

MIT. See `LICENSE`.
