# Track data

The `*-track.csv` files (center line and widths) and the `*-raceline.csv` files (racing lines) come from the
[TUMFTM racetrack database](https://github.com/TUMFTM/racetrack-database), licensed under LGPL-3.0
(see `LICENSE-LGPL-3.0.txt`).

The `*-fastline.csv` files are made from them by `scripts/optimize_line.py`, and keep the same license. `raceline_m` is the distance
of each point along the original racing line.

`poles.csv` holds the dry pole positions from 2021 to 2026, from the [Jolpica F1 API](https://github.com/jolpica/jolpica-f1).
Silverstone 2022 is left out because it was wet. Catalunya stops in 2022 because the racing line has the chicane that
was removed in 2023.

`telemetry/` holds the speed, pedals and gear of real pole laps, from the [OpenF1 API](https://openf1.org), licensed under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). **This license doesn't allow commercial use**, and
these files keep it. Changes made: the position of the car was matched with the `*-raceline.csv` line, which gives
`distance_m` with an error of a few meters, and the air density of `laps.csv` was computed from the weather. Samples marked
as invalid by the source were removed. Suzuka 2026 is left out because too many are missing. Monza is only there for 2024.

`drs_zones.csv` holds where the DRS was open on the 2024 pole laps, from the same source and under the same license.
