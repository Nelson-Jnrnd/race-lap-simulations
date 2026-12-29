'''The setup of the car for each track.'''
import numpy as np

from sim_core.lap import simulate_lap
from sim_core.utils import AIR_DENSITY

# The highest level is an assumption: the size of the real wings is limited, and no telemetry used here suggests
# much more than 1.15 for the 2024 car. Without this limit, Budapest would ask for 1.36
WING_LEVELS = np.linspace(0.5, 1.2, 15)
FIT_WIDTH = 0.2  # on each side of the best level

def wing_lap_times(build_car, track, air_density=AIR_DENSITY, levels=WING_LEVELS):
    '''The lap time (s) for each wing level. `build_car` takes a `wing_level`, like the cars of `presets.py`.'''
    return np.array([simulate_lap(build_car(wing_level=level), track, air_density).time for level in levels])

def fastest_level(levels, times):
    '''The wing level that gives the fastest lap, from the lap times of a few levels.

    The lap time is nearly flat around the best level, so a parabola through the closest levels finds it
    better than the lowest time.
    '''
    levels, times = np.asarray(levels), np.asarray(times)
    best = levels[times.argmin()]
    near = np.abs(levels - best) <= FIT_WIDTH + 1e-9
    curve, slope, _ = np.polyfit(levels[near], times[near], 2)
    if curve <= 0:
        return float(best)
    return float(np.clip(-slope / (2 * curve), levels[near].min(), levels[near].max()))

def find_wing_level(build_car, track, air_density=AIR_DENSITY, levels=WING_LEVELS):
    '''The wing level that gives the fastest lap.

    More wing gives more grip in the corners and more drag on the straights.
    '''
    return fastest_level(levels, wing_lap_times(build_car, track, air_density, levels))
