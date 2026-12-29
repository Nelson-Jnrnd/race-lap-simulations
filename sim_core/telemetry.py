'''Real laps to compare the simulation with.'''
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sim_core.track import Track, normals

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

def _move_to_line(name, distance, line):
    '''Converts distances along the TUMFTM racing line into distances along another line of the track.'''
    if line == 'raceline':
        return distance
    points = _read(DATA / f'{name}-{line}.csv')
    track = Track(points['x_m'], points['y_m'])
    # `raceline_m` is the distance of each point along the TUMFTM line, whose last step closes the lap
    raceline = Track.from_csv(DATA / f'{name}-raceline.csv')
    return np.interp(distance, np.append(points['raceline_m'], raceline.length), np.append(track.distance, track.length))

def load_real_lap(name, season, line='fastline'):
    '''The pole lap of a track in a season, for the files of `data/telemetry`.'''
    laps = _read(DATA / 'telemetry' / 'laps.csv')
    lap = laps[(laps['track'] == name) & (laps['season'] == season)][0]
    samples = np.sort(_read(DATA / 'telemetry' / f'{name}-{season}.csv'), order='distance_m')
    return RealLap(float(lap['lap_s']), float(lap['air_density']), _move_to_line(name, samples['distance_m'], line),
                   samples['speed_kph'] / 3.6, samples['throttle'], samples['gear'])

def load_track(name, season, line='fastline'):
    '''A track with the zones where the cars of a season may open their wings.

    `line` is 'fastline', the fastest line found by `scripts/optimize_line.py`, or 'raceline', the least
    curved one of TUMFTM. Until 2025 the zones are the DRS zones. Since 2026 they are on every long straight.
    '''
    track = Track.from_csv(DATA / f'{name}-{line}.csv')
    zones = _read(DATA / 'drs_zones.csv')
    zones = zones[zones['track'] == name]
    if season >= 2026 or len(zones) == 0:
        track.set_open_zones(track.find_straights())
    else:
        start, end = (_move_to_line(name, zones[column], line) for column in ('start_m', 'end_m'))
        track.set_open_zones(list(zip(start.tolist(), end.tolist())))
    return track

def room_around(name, line, margin=0):
    '''How far each point of a line can move to the left (m), from the lowest move to the highest.

    A negative move goes to the right. The middle of the car stays `margin` meters inside the track.
    '''
    points = np.column_stack((line.x, line.y))
    center = np.loadtxt(DATA / f'{name}-track.csv', delimiter=',', skiprows=1)
    # Room on each side, from the closest point of the center line
    closest = np.linalg.norm(points[:, None] - center[None, :, :2], axis=2).argmin(axis=1)
    width_right, width_left = center[closest, 2], center[closest, 3]
    offset = ((points - center[closest, :2]) * normals(center[:, :2])[closest]).sum(axis=1)
    return np.minimum(-(width_right + offset - margin), 0), np.maximum(width_left - offset - margin, 0)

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
