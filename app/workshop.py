'''What the application asks to the simulation. It runs in the browser with Pyodide, so it only needs numpy.

Every function takes and returns plain values that can be turned into JSON. All the laps of a track are given
at the same points, the ones of its fastest line, so that they can be compared point by point.
'''
import numpy as np

from sim_core.compound import hard_compound, medium_compound, soft_compound
from sim_core.lap import make_envelopes, simulate_lap
from sim_core.presets import FIT_2024, FIT_2026, f1_car_2024, f1_car_2026
from sim_core.setup import WING_LEVELS, fastest_level
from sim_core.telemetry import DATA, HARVEST_LIMITS, _read, load_real_lap, load_track, room_around
from sim_core.track import Track, normals
from sim_core.utils import AIR_DENSITY, GRAVITY

TRACKS = ('Budapest', 'Catalunya', 'Monza', 'Silverstone', 'Spielberg', 'Suzuka')
COMPOUNDS = {'soft': soft_compound, 'medium': medium_compound, 'hard': hard_compound}
CARS = {2024: (f1_car_2024, FIT_2024), 2026: (f1_car_2026, FIT_2026)}
DEFAULT_HARVEST = 8.5  # MJ
MIN_DROP = 3  # m/s, that the car loses before a corner of the list
MIN_GAP = 70  # m, between two corners of the list: a tight chicane is only one

_tracks = {}
_envelopes = {}

class _TrackData:
    '''What doesn't change between two laps of the same track and season.'''

    def __init__(self, name, season):
        self.track = load_track(name, season)
        self.points = np.column_stack((self.track.x, self.track.y))
        self.normals = self.track.normals()
        self.lowest, self.highest = room_around(name, self.track)
        try:
            self.real = load_real_lap(name, season)
        except IndexError:  # no telemetry for this season
            self.real = None
        self.air_density = self.real.air_density if self.real else AIR_DENSITY
        self.harvest = HARVEST_LIMITS.get(name, DEFAULT_HARVEST * 1e6) / 1e6
        self.name = name

    def least_curved_moves(self):
        '''How far the line of TUMFTM is from the fastest one, at each point.'''
        line = Track.from_csv(DATA / f'{self.name}-raceline.csv')
        distance = _read(DATA / f'{self.name}-fastline.csv')['raceline_m']
        along = np.append(line.distance, line.length)
        points = np.column_stack([np.interp(distance, along, np.append(values, values[0])) for values in (line.x, line.y)])
        return ((points - self.points) * self.normals).sum(axis=1)

    def moved(self, moves):
        '''The track with a line moved to the left by `moves` at each point.'''
        if moves is None:
            return self.track
        moves = np.clip(np.asarray(moves, dtype=float), self.lowest, self.highest)
        track = Track(*(self.points + self.normals * moves[:, None]).T)
        track.is_open = self.track.is_open
        return track

def _load(name, season):
    if (name, season) not in _tracks:
        _tracks[name, season] = _TrackData(name, season)
    return _tracks[name, season]

def _car(setup, harvest):
    build, fit = CARS[setup['season']]
    options = {name: fit[name] * setup.get(key, 100) / 100 for name, key in
               (('power', 'power'), ('downforce_area', 'downforce'), ('drag_area', 'drag'), ('grip', 'grip'))}
    if setup['season'] == 2026:
        options['harvest_limit'] = harvest * 1e6
    car = build(compound=COMPOUNDS[setup.get('compound', 'soft')], wing_level=setup.get('wing', 1), **options)
    if setup.get('mass'):
        car.mass += setup['mass'] - car.get_mass()
    return car

def _drive(setup):
    '''The lap of a setup, with the car and the track used.'''
    data = _load(setup['track'], setup['season'])
    harvest = data.harvest if setup.get('harvest') is None else setup['harvest']
    car = _car(setup, harvest)
    track = data.moved(setup.get('moves'))
    # The limits of the car don't depend on the line nor on the battery: moving the line is then much faster
    key = (data.air_density, *(setup.get(name) for name in ('season', 'power', 'downforce', 'drag', 'grip', 'mass', 'wing', 'compound')))
    if key not in _envelopes:
        _envelopes.clear()
        _envelopes[key] = make_envelopes(car, data.air_density)
    return simulate_lap(car, track, data.air_density, _envelopes[key], setup.get('plan')), car, track, data

def _slow_points(speed, distance):
    '''The points where the car is the slowest in each corner that slows it by MIN_DROP or more.'''
    count, corners = len(speed), []
    start = int(np.argmax(speed))
    low = high = start
    for k in range(count + 1):
        i = (start + k) % count
        if speed[i] < speed[low]:
            low = i
        if speed[i] > speed[low] + MIN_DROP:
            if speed[high] > speed[low] + MIN_DROP:
                corners.append(low)
                high = low = i
        if speed[i] > speed[high]:
            high = low = i
    kept = []
    for corner in sorted(corners):
        if kept and distance[corner] - distance[kept[-1]] < MIN_GAP:
            kept[-1] = min(kept[-1], corner, key=lambda point: speed[point])
        else:
            kept.append(corner)
    return kept

def _rounded(values, digits):
    return np.round(np.asarray(values, dtype=float), digits).tolist()

def list_tracks():
    laps = _read(DATA / 'telemetry' / 'laps.csv')
    real = [(str(lap['track']), int(lap['season'])) for lap in laps]
    return [{'name': name, 'real': [season for season in CARS if (name, season) in real],
             'harvest': HARVEST_LIMITS.get(name, DEFAULT_HARVEST * 1e6) / 1e6} for name in TRACKS]

def describe_track(name, season):
    '''The shape of a track, its corners, and its real pole lap if there is one.'''
    data = _load(name, season)
    track = data.track
    center = np.loadtxt(DATA / f'{name}-track.csv', delimiter=',', skiprows=1)
    side = normals(center[:, :2])
    lap = _drive({'track': name, 'season': season})[0]
    result = {
        'length': round(track.length, 1),
        'distance': _rounded(track.distance, 1), 'step': _rounded(track.step, 3),
        'x': _rounded(track.x, 2), 'y': _rounded(track.y, 2),
        'normals': _rounded(data.normals, 4), 'lowest': _rounded(data.lowest, 2), 'highest': _rounded(data.highest, 2),
        'left': _rounded(center[:, :2] + side * center[:, 3:4], 2), 'right': _rounded(center[:, :2] - side * center[:, 2:3], 2),
        'leastCurved': _rounded(np.clip(data.least_curved_moves(), data.lowest, data.highest), 2),
        'corners': _slow_points(lap.speed, track.distance),
        'mass': round(_car({'season': season}, data.harvest).get_mass()), 'harvest': data.harvest, 'real': None,
    }
    if data.real:
        order = np.argsort(data.real.distance)
        speed = np.interp(track.distance, data.real.distance[order], data.real.speed[order], period=track.length)
        # The speed is measured a few times per second only, so its lap time isn't exactly the real one
        duration = 2 * track.step / (speed + np.roll(speed, -1))
        duration *= data.real.time / duration.sum()
        result['real'] = {'time': data.real.time, 'speed': _rounded(speed * 3.6, 1),
                          'elapsed': _rounded(np.cumsum(duration) - duration, 3)}
    return result

def run_lap(setup):
    '''The lap of a setup, with everything that the views show.'''
    lap, car, track, data = _drive(setup)
    downforce = np.where(lap.is_open, [car.get_downforce(speed, data.air_density, True) for speed in lap.speed],
                         [car.get_downforce(speed, data.air_density) for speed in lap.speed])
    loads = car.get_tire_loads(downforce, lap.longitudinal_acceleration, lap.lateral_acceleration)
    pushed = (lap.electric_power.clip(min=0) * lap.duration).sum()
    return {
        'time': round(lap.time, 3), 'length': round(track.length, 1),
        'elapsed': _rounded(np.cumsum(lap.duration) - lap.duration, 3),
        'speed': _rounded(lap.speed * 3.6, 1), 'gear': [int(gear) for gear in lap.gear],
        'longitudinal': _rounded(lap.longitudinal_acceleration / GRAVITY, 2),
        'lateral': _rounded(lap.lateral_acceleration / GRAVITY, 2),
        'loads': _rounded(loads / 1000, 2),  # kN: front left, front right, rear left, rear right
        'open': [bool(value) for value in lap.is_open],
        'power': _rounded(lap.electric_power / 1000, 0), 'charge': _rounded(lap.charge / 1e6, 3),
        'plan': _rounded(lap.motor_plan, 2), 'pushed': round(float(pushed) / 1e6, 2),
        'x': _rounded(track.x, 2), 'y': _rounded(track.y, 2),
    }

def lap_time(setup):
    return round(_drive(setup)[0].time, 3)

def wing_levels(count):
    return _rounded(np.linspace(WING_LEVELS[0], WING_LEVELS[-1], count), 3)

def best_wing(levels, times):
    return round(fastest_level(levels, times), 2)
