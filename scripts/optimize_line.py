'''Finds the fastest line of a track for the 2024 car, and writes it to `data/<track>-fastline.csv`.

    python -m scripts.optimize_line Budapest

It starts from the TUMFTM racing line, which is the least curved one, and moves it sideways until the lap
time stops dropping. It takes about a minute per track. Needs scipy, which the simulation itself doesn't use.
'''
import sys
from multiprocessing import Pool

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize

from sim_core.lap import make_envelopes, simulate_lap
from sim_core.presets import f1_car_2024
from sim_core.telemetry import DATA, load_track
from sim_core.track import Track

EDGE_MARGIN = 0  # m, between the middle of the car and the edge of the track: half of the car may use the kerb
STAGES = ((60, 20), (30, 30), (20, 20))  # m between the points that move, and number of steps
SMALL_MOVE = 0.05  # m, to measure the effect of each point on the lap time

def _normals(points):
    '''Unit vectors to the left of a closed line.'''
    direction = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    return np.column_stack((-direction[:, 1], direction[:, 0]))

class LineProblem:
    '''The lap time as a function of how far the line moves to the left, at points spread along the track.'''

    def __init__(self, name):
        self.name = name
        self.raceline = load_track(name, 2024, line='raceline')
        self.points = np.column_stack((self.raceline.x, self.raceline.y))
        self.normals = _normals(self.points)
        self.car = f1_car_2024()
        self.envelopes = make_envelopes(self.car)

        # Room on each side, from the closest point of the center line
        center = np.loadtxt(DATA / f'{name}-track.csv', delimiter=',', skiprows=1)
        closest = np.linalg.norm(self.points[:, None] - center[None, :, :2], axis=2).argmin(axis=1)
        width_right, width_left = center[closest, 2], center[closest, 3]
        offset = ((self.points - center[closest, :2]) * _normals(center[:, :2])[closest]).sum(axis=1)
        self.most_left = np.maximum(width_left - offset - EDGE_MARGIN, 0)
        self.most_right = np.minimum(-(width_right + offset - EDGE_MARGIN), 0)

    def set_spacing(self, spacing):
        count = round(self.raceline.length / spacing)
        self.knots = np.arange(count) * self.raceline.length / count
        self.low = np.interp(self.knots, self.raceline.distance, self.most_right)
        self.high = np.interp(self.knots, self.raceline.distance, self.most_left)

    def moves(self, x):
        '''How far each point of the line moves, with the values `x` of the knots.'''
        curve = CubicSpline(np.append(self.knots, self.raceline.length), np.append(x, x[0]), bc_type='periodic')
        return np.clip(curve(self.raceline.distance), self.most_right, self.most_left)

    def line(self, x):
        return self.points + self.normals * self.moves(x)[:, None]

    def track(self, x):
        track = Track(*self.line(x).T)
        along = np.append(track.distance, track.length)
        zones = np.interp(self.raceline.open_zones, np.append(self.raceline.distance, self.raceline.length), along)
        track.set_open_zones(zones.tolist())
        return track

    def lap_time(self, x):
        return simulate_lap(self.car, self.track(x), envelopes=self.envelopes).time

def _start_worker(name, spacing):
    # Each process makes its own problem, because a car can't be sent from one process to another
    global worker_problem
    worker_problem = LineProblem(name)
    worker_problem.set_spacing(spacing)

def _worker_lap_time(x):
    return worker_problem.lap_time(x)

def optimize(problem):
    '''The moves of the line that give the fastest lap found.'''
    moves = np.zeros(len(problem.points))
    for spacing, steps in STAGES:
        problem.set_spacing(spacing)
        start = np.clip(np.interp(problem.knots, problem.raceline.distance, moves), problem.low, problem.high)
        with Pool(initializer=_start_worker, initargs=(problem.name, spacing)) as pool:
            def time_and_slope(x):
                small = np.where(x + SMALL_MOVE <= problem.high, SMALL_MOVE, -SMALL_MOVE)
                times = np.array(pool.map(_worker_lap_time, [x, *(x + np.diag(small))], chunksize=8))
                return times[0], (times[1:] - times[0]) / small

            result = minimize(time_and_slope, start, jac=True, method='L-BFGS-B',
                              bounds=list(zip(problem.low, problem.high)), options={'maxiter': steps, 'maxfun': 2 * steps})
        moves = problem.moves(result.x)
        print(f'one point every {spacing} m: {result.fun:.2f} s', flush=True)
    return result.x

if __name__ == '__main__':
    for name in sys.argv[1:]:
        problem = LineProblem(name)
        before = simulate_lap(problem.car, problem.raceline, envelopes=problem.envelopes).time
        print(f'{name}: {before:.2f} s on the TUMFTM line', flush=True)
        best = optimize(problem)
        np.savetxt(DATA / f'{name}-fastline.csv', np.column_stack((problem.line(best), problem.raceline.distance)),
                   delimiter=',', header='x_m,y_m,raceline_m', comments='', fmt='%.3f')
