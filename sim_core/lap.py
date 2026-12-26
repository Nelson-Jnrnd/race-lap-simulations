from dataclasses import dataclass

import numpy as np

# Speeds (m/s) at which the forces on the car are computed before the lap
SPEEDS = np.arange(0.5, 130, 0.1)

@dataclass
class Lap:
    time: float  # s
    distance: np.ndarray  # m, from the start line
    speed: np.ndarray  # m/s
    corner_speed: np.ndarray  # m/s, the most that the grip allows at each point
    gear: np.ndarray
    longitudinal_acceleration: np.ndarray  # m/s^2, negative when braking
    lateral_acceleration: np.ndarray  # m/s^2, positive when turning left

def simulate_lap(car, track):
    '''Computes the fastest flying lap of a car on a racing line, with the current state of its tires.

    The car is a point of mass that always uses all of its grip. The lap is solved in three steps: the
    speed limit of every corner, then a forward pass that limits the acceleration, then a backward pass
    that brakes early enough for each corner. The lap doesn't change the car: see `wear_tires`.

    Parameters
    ----------
    car : Car
    track : Track

    Returns
    -------
    Lap
    '''
    mass = car.get_mass()
    curvature = np.abs(track.curvature)
    step = track.step
    count = len(step)

    grip = np.array([car.get_grip_force(speed) for speed in SPEEDS])
    drag = np.array([car.get_drag(speed) for speed in SPEEDS])
    gears, drive = zip(*(car.engine.best_gear(car.radius_wheel, speed) for speed in SPEEDS))
    drive = np.array(drive)

    # The tightest curvature that the car can follow at each speed, then the speed for each curvature
    max_curvature = np.minimum.accumulate(grip / (mass * SPEEDS ** 2))
    corner_speed = np.interp(curvature, max_curvature[::-1], SPEEDS[::-1])

    def available_grip(speed, i):
        '''Grip left for braking or accelerating once the car turns.'''
        lateral = mass * speed ** 2 * curvature[i]
        return np.sqrt(max(np.interp(speed, SPEEDS, grip) ** 2 - lateral ** 2, 0))

    speed = corner_speed.copy()
    # The slowest point is never limited by its neighbours, so one pass from there covers the whole lap
    slowest = int(np.argmin(corner_speed))

    for i in (np.arange(count) + slowest) % count:
        following = (i + 1) % count
        traction = min(np.interp(speed[i], SPEEDS, drive), car.drive_grip_share * available_grip(speed[i], i))
        acceleration = (traction - np.interp(speed[i], SPEEDS, drag)) / mass
        reachable = np.sqrt(max(speed[i] ** 2 + 2 * acceleration * step[i], SPEEDS[0] ** 2))
        speed[following] = min(speed[following], reachable)

    for i in (slowest - 1 - np.arange(count)) % count:
        following = (i + 1) % count
        braking = min(car.max_brake_force, available_grip(speed[following], following))
        deceleration = (braking + np.interp(speed[following], SPEEDS, drag)) / mass
        speed[i] = min(speed[i], np.sqrt(speed[following] ** 2 + 2 * deceleration * step[i]))

    next_speed = np.roll(speed, -1)
    return Lap(
        time=float((2 * step / (speed + next_speed)).sum()),
        distance=track.distance,
        speed=speed,
        corner_speed=corner_speed,
        gear=np.array(gears)[np.searchsorted(SPEEDS, speed).clip(max=len(SPEEDS) - 1)],
        longitudinal_acceleration=(next_speed ** 2 - speed ** 2) / (2 * step),
        lateral_acceleration=speed ** 2 * track.curvature,
    )

def wear_tires(car, track, lap, temperature=90, surface_grip=0.8):
    '''Wears the tires of the car as much as the given lap does.'''
    mass = car.get_mass()
    durations = 2 * track.step / (lap.speed + np.roll(lap.speed, -1))
    for speed, longitudinal, lateral, duration in zip(
            lap.speed, lap.longitudinal_acceleration, lap.lateral_acceleration, durations):
        car.tire.update(
            mass * longitudinal + car.get_drag(speed),
            mass * lateral,
            car.get_weight() + car.get_downforce(speed),
            temperature, surface_grip, duration)
