'''The limits of the car: how much it can turn, accelerate and brake at each speed.'''
from math import asin, pi

import numpy as np

SPEEDS = np.arange(1.0, 121.0)  # m/s, one row of the tables per m/s
# Shares of the highest lateral acceleration. They get closer near 1, where the limits change fast
LATERAL_SHARES = np.sin(np.linspace(0, pi / 2, 21))
MAX_ACCELERATION = 100  # m/s^2, above what any car reaches

def _largest(is_possible, shape):
    '''The largest value from 0 to MAX_ACCELERATION that is possible, for each cell of a table.'''
    low, high = np.zeros(shape), np.full(shape, float(MAX_ACCELERATION))
    for _ in range(18):
        middle = (low + high) / 2
        possible = is_possible(middle)
        low, high = np.where(possible, middle, low), np.where(possible, high, middle)
    return low

class Envelope:
    '''Limits of a car for one air density, with its movable aerodynamic parts closed or open.

    The two axles have to share the lateral force like the weight, otherwise the car would spin. Each axle
    has its own grip, which depends on the load of its two tires. The load moves with the acceleration.
    '''

    def __init__(self, car, air_density, is_open=False):
        self.mass = car.get_mass()
        self.drag = np.array([car.get_drag(speed, air_density, is_open) for speed in SPEEDS])
        downforce = np.array([car.get_downforce(speed, air_density, is_open) for speed in SPEEDS])

        # Tires that are not worn alike make the car different in left (0) and right (1) corners
        self.max_lateral = np.array([self._max_lateral(car, downforce, side) for side in (1, -1)])
        self.traction, self.braking = [], []
        for side, max_lateral in zip((1, -1), self.max_lateral):
            traction, braking = self._longitudinal(car, downforce, side * max_lateral[:, None] * LATERAL_SHARES)
            self.traction.append(traction.tolist())
            self.braking.append(braking.tolist())
        self._max_lateral_rows = self.max_lateral.tolist()

    def _reserves(self, car, downforce, longitudinal, lateral):
        '''Force left on each axle once it turns, negative when the axle slides.'''
        def reserve(grip, share):
            turning = self.mass * np.abs(lateral) * share
            return np.sign(grip - turning) * np.sqrt(np.abs(grip ** 2 - turning ** 2))
        front, rear = car.get_axle_grips(downforce, longitudinal, lateral)
        return reserve(front, car.front_weight), reserve(rear, 1 - car.front_weight)

    def _max_lateral(self, car, downforce, side):
        def is_possible(lateral):
            front, rear = self._reserves(car, downforce, 0, side * lateral)
            return (front >= 0) & (rear >= self.drag)  # the rear tires still have to beat the drag
        return _largest(is_possible, SPEEDS.shape)

    def _longitudinal(self, car, downforce, lateral):
        downforce, drag = downforce[:, None], self.drag[:, None]

        def can_accelerate(acceleration):
            front, rear = self._reserves(car, downforce, acceleration, lateral)
            return (front >= 0) & (rear >= self.mass * acceleration + drag)

        def can_brake(deceleration):
            front, rear = self._reserves(car, downforce, -deceleration, lateral)
            force = self.mass * deceleration - drag
            return (front >= 0) & (rear >= 0) & (front + rear >= force) & (force <= car.max_brake_force)

        return _largest(can_accelerate, lateral.shape), _largest(can_brake, lateral.shape)

    def corner_speed(self, curvature):
        '''The highest speed (m/s) for each signed curvature (1/m).'''
        speeds = []
        for max_lateral in self.max_lateral:
            max_curvature = np.minimum.accumulate(max_lateral / SPEEDS ** 2)
            speeds.append(np.interp(np.abs(curvature), max_curvature[::-1], SPEEDS[::-1]))
        return np.where(curvature >= 0, *speeds)

    def limit(self, table, speed, curvature):
        '''The value of the `traction` or `braking` table (m/s^2, drag included) at a speed on a curve.'''
        side = 0 if curvature >= 0 else 1
        position = min(max(speed - 1, 0), len(SPEEDS) - 1.001)
        row = int(position)
        weight = position - row
        max_lateral = self._max_lateral_rows[side]
        share = speed ** 2 * abs(curvature) / (max_lateral[row] * (1 - weight) + max_lateral[row + 1] * weight)
        position = asin(min(share, 1)) / (pi / 2) * (len(LATERAL_SHARES) - 1)
        column = min(int(position), len(LATERAL_SHARES) - 2)
        across = position - column
        slow, fast = table[side][row], table[side][row + 1]
        return ((slow[column] * (1 - across) + slow[column + 1] * across) * (1 - weight)
                + (fast[column] * (1 - across) + fast[column + 1] * across) * weight)
