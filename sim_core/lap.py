from dataclasses import dataclass
from math import sqrt

import numpy as np

from sim_core.envelope import SPEEDS, Envelope
from sim_core.utils import AIR_DENSITY

BATTERY_ROUNDS = 8
CHARGING_SHARES = (0, 0.25, 0.5, 0.75, 1)

@dataclass
class Lap:
    time: float  # s
    distance: np.ndarray  # m, from the start line
    speed: np.ndarray  # m/s
    corner_speed: np.ndarray  # m/s, the most that the grip allows at each point
    gear: np.ndarray
    longitudinal_acceleration: np.ndarray  # m/s^2, negative when braking
    lateral_acceleration: np.ndarray  # m/s^2, positive when turning left
    duration: np.ndarray  # s, from each point to the next one
    is_open: np.ndarray  # True where the movable wings are open
    electric_power: np.ndarray  # W, positive when the battery pushes the car, negative when it charges
    charge: np.ndarray  # J, energy left in the battery
    motor_plan: np.ndarray  # from 1 where the motor pushes with all its power, to -1 where it charges from the engine

def make_envelopes(car, air_density=AIR_DENSITY):
    '''The limits of a car with its movable wings closed, then open.'''
    return Envelope(car, air_density), Envelope(car, air_density, is_open=True)

class _Solver:
    '''Holds what doesn't change between two passes on the same lap.'''

    def __init__(self, car, track, air_density, envelopes=None):
        self.car = car
        self.mass = car.get_mass()
        self.step = track.step
        self.curvature = track.curvature
        self.count = len(track.step)
        self.steps, self.curvatures = track.step.tolist(), track.curvature.tolist()

        closed, opened = envelopes or make_envelopes(car, air_density)
        self.closed, self.opened = closed, opened
        self.corner_speed = closed.corner_speed(track.curvature)
        # Open wings give less grip, so they stay closed where the car needs it to turn
        self.is_open = track.is_open & (opened.corner_speed(track.curvature) > 1.05 * self.corner_speed.clip(max=0.95 * SPEEDS[-1]))
        self.accelerating = [opened if is_open else closed for is_open in self.is_open]
        self.drag_rows = {id(envelope): envelope.drag.tolist() for envelope in (closed, opened)}

        self.gears, drive = zip(*(car.engine.best_gear(car.radius_wheel, speed) for speed in SPEEDS))
        self.drive = list(drive)
        # The slowest point is never limited by its neighbours, so one pass from there covers the whole lap
        self.slowest = int(np.argmin(self.corner_speed))

    @staticmethod
    def _read(row, speed):
        position = min(max(speed - 1, 0), len(row) - 1.001)
        index = int(position)
        return row[index] + (row[index + 1] - row[index]) * (position - index)

    def solve(self, modes, push_limits=None, harvest_power=0):
        '''Finds the speed at each point.

        `modes` tells what the electric motor does at each point, from 1 to push with all the power (W)
        of `push_limits`, given for each of SPEEDS, to -1 to take `harvest_power` (W) from the engine.
        '''
        speed = self.corner_speed.tolist()
        reachable = [0.0] * self.count
        by_power = [False] * self.count
        modes = modes.tolist()

        for i in ((k + self.slowest) % self.count for k in range(self.count)):
            following = (i + 1) % self.count
            v, envelope = speed[i], self.accelerating[i]
            push = self._read(self.drive, v)
            if modes[i] > 0:
                push += modes[i] * self._read(push_limits, v) / v
            elif modes[i] < 0:
                push += modes[i] * min(push, harvest_power / v)
            power = (push - self._read(self.drag_rows[id(envelope)], v)) / self.mass
            grip = envelope.limit(envelope.traction, v, self.curvatures[i])
            by_power[i] = power < grip
            reachable[i] = sqrt(max(v ** 2 + 2 * min(power, grip) * self.steps[i], 1))
            speed[following] = min(speed[following], reachable[i])

        for i in ((self.slowest - 1 - k) % self.count for k in range(self.count)):
            v = speed[(i + 1) % self.count]
            braking = self.closed.limit(self.closed.braking, v, self.curvatures[(i + 1) % self.count])
            speed[i] = min(speed[i], sqrt(v ** 2 + 2 * braking * self.steps[i]))

        speed = np.array(speed)
        # The power only counts where the car really reached the next point by accelerating
        by_power = np.array(by_power) & (np.roll(speed, -1) >= np.array(reachable) - 1e-6)
        return _Run(self, speed, by_power)

class _Run:
    '''One pass on the lap: the speeds, and the forces that they need.'''

    def __init__(self, solver, speed, by_power):
        following = np.roll(speed, -1)
        self.speed = speed
        self.by_power = by_power  # True where the power limits the car, and not the grip
        self.longitudinal = (following ** 2 - speed ** 2) / (2 * solver.step)
        self.durations = 2 * solver.step / (speed + following)
        self.time = float(self.durations.sum())
        self.is_open = solver.is_open & (by_power | (self.longitudinal >= 0))
        self.drag = np.where(self.is_open, np.interp(speed, SPEEDS, solver.opened.drag),
                             np.interp(speed, SPEEDS, solver.closed.drag))
        # Power in W that goes through the tires, negative when braking
        self.wheel_power = (solver.mass * self.longitudinal + self.drag) * speed
        self.engine_power = np.interp(speed, SPEEDS, solver.drive) * speed

    def electric_power(self, battery):
        '''Power of the motor (W) at each point. It covers what the engine can't give. The brakes and the
        unused power of the engine charge the battery.'''
        needed = self.wheel_power - self.engine_power
        needed[np.abs(needed) < 1] = 0
        return needed.clip(min=-battery.harvest_power)

def _solve_with_battery(solver, battery):
    '''The best lap for several amounts of energy taken from the engine to charge the battery. The most
    that the rules allow isn't always the fastest, as it also slows the car.'''
    return min((_plan_battery(solver, battery, share) for share in CHARGING_SHARES), key=lambda found: found[0].time)

def _plan_battery(solver, battery, charging_share):
    '''Finds where to use the energy of the battery and where to charge it.

    A Joule saves more time at low speed and at the start of a long straight. The time saved by a Joule at
    each point, and what it really costs to the battery, are computed on the last lap. The motor should push
    where the time saved for this cost is above a threshold, and take power from the engine where it is
    below, at the end of the straights. The threshold is the
    lowest one for which the battery never gets empty. As the plan changes the values, each round only
    goes a part of the way to the new plan (Frank-Wolfe algorithm).

    `charging_share` is the share of the energy that the rules still let the car charge, once the brakes
    and the corners have charged the battery.
    '''
    limits = np.array([battery.power_limit(speed) for speed in SPEEDS])

    def drive(modes):
        run = solver.solve(modes, limits.tolist(), battery.harvest_power)
        power = run.electric_power(battery)
        return run, power, np.array(battery.charge_over_lap(power, run.durations))

    def find_threshold(is_enough, high, steps):
        low = 0
        for _ in range(steps):
            middle = (low + high) / 2
            low, high = (low, middle) if is_enough(middle) else (middle, high)
        return high

    modes = np.zeros(solver.count)
    for round_ in range(BATTERY_ROUNDS):
        run, power, _ = drive(modes)
        by_power, durations = run.by_power, run.durations
        values, spared = _value_of_energy(solver, battery, run, power)
        push_cost, charge_gain = 1 / battery.efficiency - spared, battery.efficiency - spared
        part = 2 / (round_ + 2)
        push = np.interp(run.speed, SPEEDS, limits)
        harvest = np.minimum(battery.harvest_power, run.engine_power)

        # Charging from the engine is only useful up to the limit of the rules, and first where it costs least
        others = np.where(by_power, 0, power)
        left = battery.harvest_limit + battery.efficiency * (others.clip(max=0) * durations).sum()
        order = np.argsort(values / charge_gain)
        may_charge = np.zeros(solver.count, dtype=bool)
        may_charge[order] = np.cumsum((by_power * harvest * durations * battery.efficiency)[order]) <= charging_share * left

        def blend(threshold):
            plan = np.where(values > threshold * push_cost, 1, np.where((values < threshold * charge_gain) & may_charge, -1, 0))
            return modes + part * (plan - modes)

        def is_enough(threshold):
            planned = blend(threshold)
            planned = np.where(by_power, np.where(planned > 0, planned * push, planned * harvest), others)
            return min(battery.charge_over_lap(planned, durations)) >= 0

        modes = blend(find_threshold(is_enough, (values / push_cost).max(), 14))

    # The last plan was made for the lap before: push a little less or more, to use exactly what the battery has
    def shift(less):
        return np.where(modes > -1, (modes + 0.5 - less).clip(-1, 1), modes) if less < 0.5 else (modes + 0.5 - less).clip(-1, 1)
    less = find_threshold(lambda less: drive(shift(less))[2].min() >= 0, 2.5, 9)
    return *drive(shift(less)), shift(less)

def _follow_plan(solver, battery, plan):
    '''The lap with a motor plan made by hand. Where the battery gets empty, the motor stops pushing until
    it is charged again.'''
    limits = [battery.power_limit(speed) for speed in SPEEDS]
    modes = np.clip(np.asarray(plan, dtype=float), -1, 1)
    while True:
        run = solver.solve(modes, limits, battery.harvest_power)
        power = run.electric_power(battery)
        charge = np.array(battery.charge_over_lap(power, run.durations))
        empty = np.flatnonzero((charge < 0) & (modes > 0))
        if len(empty) == 0:
            return run, power, charge, modes
        # What comes later depends on this first point, so it is only checked on the next pass
        charging = np.flatnonzero(power[empty[0]:] < 0)
        end = empty[0] + charging[0] if len(charging) else solver.count
        modes[empty[0]:end] = modes[empty[0]:end].clip(max=0)

def _value_of_energy(solver, battery, run, electric_power):
    '''What one more Joule at the wheels changes, at each point of a lap.

    Returns
    -------
        the time saved on the rest of the straight (s), and the energy that the battery gets back later (J):
    a faster car spends less time using it, and brakes for longer.
    '''
    step, mass, speed = solver.step, solver.mass, run.speed
    limits = np.array([battery.power_limit(v) for v in SPEEDS])
    # How the electric power changes with the speed (W per m/s), where the rules limit it
    slope = np.where(electric_power > 0, np.interp(speed, SPEEDS, np.gradient(limits, SPEEDS)), 0)
    stored = np.where(electric_power > 0, 1 / battery.efficiency, battery.efficiency)

    # Everything below is for a small gain on v^2
    kept = 1 - step * (run.wheel_power / speed + 2 * run.drag - slope) / (mass * speed ** 2)
    saved = 0.5 * step / speed ** 3
    spared = 0.5 * step * stored * (electric_power / speed - slope) / speed ** 2
    braking = np.roll(run.longitudinal, -1) < 0
    longer_braking = battery.efficiency * battery.harvest_power / (2 * speed * np.interp(speed, SPEEDS, [row[0] for row in solver.closed.braking[0]]))

    time_gain, energy_gain = 0, 0
    times, energies = np.zeros(solver.count), np.zeros(solver.count)
    for k in range(2 * solver.count):  # twice, because a straight can go over the first point
        i = (-1 - k) % solver.count
        times[i], energies[i] = 2 / mass * time_gain, 2 / mass * energy_gain
        if run.by_power[i]:
            time_gain = saved[i] + kept[i] * time_gain
            energy_gain = spared[i] + kept[i] * energy_gain
        else:
            time_gain, energy_gain = saved[i], longer_braking[i] if braking[i] else 0
    return times, energies.clip(max=0.9 * battery.efficiency)

def simulate_lap(car, track, air_density=AIR_DENSITY, envelopes=None, motor_plan=None):
    '''Computes the fastest flying lap of a car on a racing line, with the current state of its tires.

    The car always uses all of its grip. The lap is solved in three steps: the speed limit of every corner,
    then a forward pass that limits the acceleration, then a backward pass that brakes early enough for each
    corner. With a battery, the lap is solved several times to find the best use of its energy. The lap
    doesn't change the car: see `wear_tires`.

    Parameters
    ----------
    car : Car
    track : Track
    air_density
        In kg/m^3. Warm air and altitude make it lower, which gives less downforce and less drag.
    envelopes
        The result of `make_envelopes` for this car and this air density. It saves time when the same car
        drives many laps.
    motor_plan
        What the electric motor does at each point of the track, from 1 to push with all the power that the
        rules allow, to -1 to charge the battery from the engine. By default, the best plan is searched.

    Returns
    -------
    Lap
    '''
    solver = _Solver(car, track, air_density, envelopes)
    if car.battery is None:
        run = solver.solve(np.zeros(solver.count))
        electric_power = charge = modes = np.zeros(solver.count)
    elif motor_plan is not None:
        run, electric_power, charge, modes = _follow_plan(solver, car.battery, motor_plan)
    else:
        run, electric_power, charge, modes = _solve_with_battery(solver, car.battery)

    return Lap(
        time=run.time,
        distance=track.distance,
        speed=run.speed,
        corner_speed=solver.corner_speed,
        gear=np.array(solver.gears)[np.searchsorted(SPEEDS, run.speed).clip(max=len(SPEEDS) - 1)],
        longitudinal_acceleration=run.longitudinal,
        lateral_acceleration=run.speed ** 2 * track.curvature,
        duration=run.durations,
        is_open=run.is_open,
        electric_power=electric_power,
        charge=charge,
        motor_plan=modes,
    )

def wear_tires(car, lap, temperature=90, surface_grip=0.8, air_density=AIR_DENSITY):
    '''Wears the four tires of the car as much as the given lap does.'''
    for i, speed in enumerate(lap.speed):
        longitudinal, lateral = lap.longitudinal_acceleration[i], lap.lateral_acceleration[i]
        downforce = car.get_downforce(speed, air_density, lap.is_open[i])
        force = car.get_mass() * longitudinal + car.get_drag(speed, air_density, lap.is_open[i])
        front_share = 0
        if force < 0:
            front, rear = car.get_axle_grips(downforce, longitudinal, lateral)
            front_share = front / (front + rear)
        car.wear_tires(downforce, force * front_share, force * (1 - front_share), longitudinal, lateral,
                       lap.duration[i], temperature, surface_grip)
