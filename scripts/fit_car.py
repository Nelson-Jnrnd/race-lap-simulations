'''Finds the car values of `sim_core/presets.py` that give the speeds of the real pole laps.

    python -m scripts.fit_car 2024

It uses the lines of `scripts/optimize_line.py`, which were made for the 2024 car: run both again, one after the
other, when the model changes. The car is adjusted on Budapest and Silverstone only. The other tracks check the result.
Needs scipy, which the simulation itself doesn't use.
'''
import sys

import numpy as np
from scipy.optimize import least_squares

from sim_core.lap import simulate_lap
from sim_core.presets import FIT_2024, FIT_2026, f1_car_2024, f1_car_2026
from sim_core.telemetry import HARVEST_LIMITS, load_real_lap, load_track, speed_differences

FITTED = ('Budapest', 'Silverstone')
CHECKED = {2024: ('Suzuka', 'Spielberg'), 2026: ('Spielberg',)}

# Lowest and highest value of each parameter
BOUNDS = {
    'power': (0.4, 1.1), 'downforce_area': (2.5, 11), 'drag_area': (0.7, 2.4), 'open_drag': (0.65, 0.98),
    'grip': (1.2, 2.6), 'load_sensitivity': (0, 0.35), 'brake_force': (20000, 60000), 'front_downforce': (0.4, 0.5),
}

def simulate(name, season, values):
    track, real = load_track(name, season), load_real_lap(name, season)
    if season >= 2026:
        car = f1_car_2026(harvest_limit=HARVEST_LIMITS[name], **values)
    else:
        car = f1_car_2024(**values)
    lap = simulate_lap(car, track, real.air_density)
    return lap, real, speed_differences(lap, track, real) * 3.6

def fit(season):
    start = FIT_2026 if season >= 2026 else FIT_2024
    names = list(start)
    scale = np.array([start[name] for name in names])

    def residuals(x):
        parts = []
        for track in FITTED:
            lap, real, differences = simulate(track, season, dict(zip(names, x * scale)))
            # 10 km/h of error everywhere counts as much as 2% on the lap time
            parts += [differences / np.sqrt(len(differences)) / 10, [50 * (lap.time / real.time - 1)]]
        return np.concatenate(parts)

    low, high = np.array([BOUNDS[name] for name in names]).T / scale
    result = least_squares(residuals, np.ones(len(names)), bounds=(low, high), diff_step=0.01, loss='soft_l1', max_nfev=15)
    return {name: float(value) for name, value in zip(names, result.x * scale)}

if __name__ == '__main__':
    season = int(sys.argv[1])
    values = fit(season)
    print({name: float(f'{value:.4g}') for name, value in values.items()})
    for track in FITTED + CHECKED[season]:
        lap, real, differences = simulate(track, season, values)
        print(f'{track:12} {"fitted" if track in FITTED else "checked":8} lap {lap.time:.2f} s, real {real.time:.2f} s '
              f'({100 * (lap.time / real.time - 1):+.1f}%), speed error {np.sqrt((differences ** 2).mean()):.1f} km/h, '
              f'top speed {3.6 * lap.speed.max():.0f} km/h, real {3.6 * real.speed.max():.0f} km/h')
