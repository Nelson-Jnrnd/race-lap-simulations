'''Real laps to compare the simulation with.'''
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sim_core.track import Track

DATA = Path(__file__).parent.parent / 'data'
POSITION_ERROR = 8  # m, on each side
# Most energy (J) that the 2026 cars could charge in a qualifying lap, set by the FIA for each track
HARVEST_LIMITS = {'Budapest': 9e6, 'Silverstone': 7.5e6, 'Spielberg': 6e6}

@dataclass
class RealLap:
    time: float  # s
    air_density: float  # kg/m^3
    distance: np.ndarray  # m, along the racing line of the simulation
    speed: np.ndarray  # m/s
    throttle: np.ndarray  # %
    gear: np.ndarray

def _read(path):
    return np.genfromtxt(path, delimiter=',', names=True, dtype=None, encoding='utf-8')

def load_real_lap(name, season):
    '''The pole lap of a track in a season, for the files of `data/telemetry`.'''
    laps = _read(DATA / 'telemetry' / 'laps.csv')
    lap = laps[(laps['track'] == name) & (laps['season'] == season)][0]
    samples = np.sort(_read(DATA / 'telemetry' / f'{name}-{season}.csv'), order='distance_m')
    return RealLap(float(lap['lap_s']), float(lap['air_density']), samples['distance_m'], samples['speed_kph'] / 3.6,
                   samples['throttle'], samples['gear'])

def load_track(name, season):
    '''A track with the zones where the cars of a season may open their wings.

    Until 2025 these are the DRS zones. Since 2026 they are on every long straight.
    '''
    track = Track.from_csv(DATA / f'{name}-raceline.csv')
    zones = _read(DATA / 'drs_zones.csv')
    zones = zones[zones['track'] == name]
    if season >= 2026 or len(zones) == 0:
        track.set_open_zones(track.find_straights())
    else:
        track.set_open_zones([(float(zone['start_m']), float(zone['end_m'])) for zone in zones])
    return track

def speed_differences(lap, track, real):
    '''Simulated speed minus real speed (m/s) at each sample of the real lap.

    The real position is only known within a few meters, which matters a lot under braking. So each sample
    is compared with the closest simulated speed within POSITION_ERROR.
    '''
    distance = np.append(lap.distance, track.length)
    speed = np.append(lap.speed, lap.speed[0])
    differences = np.array([np.interp((real.distance + offset) % track.length, distance, speed) - real.speed
                            for offset in np.linspace(-POSITION_ERROR, POSITION_ERROR, 5)])
    return differences[np.abs(differences).argmin(axis=0), np.arange(len(real.speed))]
