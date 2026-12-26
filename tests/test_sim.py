from math import pi
from pathlib import Path

import numpy as np
import pytest

from sim_core.autoTransmission import AutoTransmission
from sim_core.compound import hard_compound, medium_compound, soft_compound
from sim_core.lap import simulate_lap, wear_tires
from sim_core.presets import f1_car
from sim_core.tire import Tire
from sim_core.track import Track

DATA = Path(__file__).parent.parent / 'data'
BUDAPEST = DATA / 'Budapest-raceline.csv'

@pytest.fixture(scope='module')
def budapest():
    return Track.from_csv(BUDAPEST)

def circle(radius, count=400):
    angle = np.linspace(0, 2 * pi, count, endpoint=False)
    return Track(radius * np.cos(angle), radius * np.sin(angle))

def test_wheel_force_uses_gear_and_differential():
    car = f1_car()
    engine = car.engine
    engine._set_rpm(8500)
    assert engine.force_wheel(0.36, 1) == pytest.approx(670 * 3.2 * 5 / 0.36)
    assert engine.force_wheel(0.36, 0.5) == pytest.approx(670 * 3.2 * 5 / 0.36 / 2)

def test_no_torque_above_max_rpm():
    car = f1_car()
    car.engine.update_rpm(car.radius_wheel, 90)  # far too fast for the first gear
    assert car.engine.force_wheel(car.radius_wheel, 1) == 0

def test_best_gear_goes_up_with_speed():
    car = f1_car()
    gears = [car.engine.best_gear(car.radius_wheel, speed)[0] for speed in range(5, 90)]
    assert gears == sorted(gears)
    assert (gears[0], gears[-1]) == (1, 8)

def test_straight_line_performance():
    car = f1_car()
    transmission = AutoTransmission(car.engine, 12500, 8000)
    car.set_throttle(1)
    reached = None
    for tick in range(6000):
        car.accelerate(0.01)
        transmission.update()
        if reached is None and car.speed * 3.6 >= 100:
            reached = (tick + 1) * 0.01
    assert 2.2 < reached < 3
    assert 320 < car.speed * 3.6 < 360

def test_braking_stops_the_car_and_never_reverses():
    car = f1_car()
    car.speed = 300 / 3.6
    seconds = 0
    while car.speed > 0:
        car.brake(0.01)
        seconds += 0.01
    assert 1.5 < seconds < 3

def test_car_mass_includes_its_parts():
    car = f1_car()
    assert car.get_mass() == 750 + 10 + 10 + 30

def test_flap_stall_is_continuous():
    flaps = f1_car().aero_parts[0].flaps
    downforce = []
    for angle in np.arange(0, 60.1, 0.5):
        flaps.set_angle(angle)
        downforce.append(flaps.get_downforce(200))
    assert np.argmax(downforce) == 80  # 40 degrees
    assert np.abs(np.diff(downforce)).max() < 0.03 * max(downforce)

def test_tire_wear_does_not_depend_on_time_step():
    grips = []
    for delta_t in (0.1, 0.01):
        tire = Tire(soft_compound)
        for _ in range(round(100 / delta_t)):
            tire.update(3000, -5000, 8000, 90, 0.8, delta_t)
        grips.append(tire.get_grip())
    assert grips[0] == pytest.approx(grips[1])
    assert grips[0] < soft_compound.base_grip

def test_curvature_of_a_circle():
    track = circle(50)
    assert track.curvature == pytest.approx(np.full(400, 1 / 50))
    assert track.length == pytest.approx(2 * pi * 50, rel=1e-3)

def test_circle_is_driven_at_the_grip_limit():
    car = f1_car()
    lap = simulate_lap(car, circle(50))
    speed = lap.corner_speed[0]
    assert car.get_mass() * speed ** 2 / 50 == pytest.approx(car.get_grip_force(speed), rel=1e-3)
    # The drag has to be compensated, so the car stays a little under the limit
    assert 0.97 * speed < lap.speed.min() <= speed

def test_budapest_lap_time_and_limits(budapest):
    '''The pole positions from 2021 to 2026 go from 1:15.2 to 1:17.4.'''
    car = f1_car()
    lap = simulate_lap(car, budapest)
    assert 75 < lap.time < 78
    assert (lap.speed <= lap.corner_speed + 1e-9).all()

    # The tires never give more than their grip, up to the error of the 5 m steps
    drag = np.array([car.get_drag(speed) for speed in lap.speed])
    grip = np.array([car.get_grip_force(speed) for speed in lap.speed])
    longitudinal = car.get_mass() * lap.longitudinal_acceleration + drag
    lateral = car.get_mass() * lap.lateral_acceleration
    assert (np.hypot(longitudinal, lateral) / grip).max() < 1.1

def test_lap_does_not_depend_on_the_start_point(budapest):
    moved = Track(np.roll(budapest.x, 300), np.roll(budapest.y, 300))
    assert simulate_lap(f1_car(), moved).time == pytest.approx(simulate_lap(f1_car(), budapest).time)

def test_car_changes_have_the_expected_effect(budapest):
    base = simulate_lap(f1_car(), budapest).time
    heavier = f1_car()
    heavier.mass += 10
    assert 0.1 < simulate_lap(heavier, budapest).time - base < 0.5

    stronger = f1_car()
    stronger.engine.torque_output = lambda rpm, torque=stronger.engine.torque_output: 1.03 * torque(rpm)
    assert simulate_lap(stronger, budapest).time < base

def test_compounds_and_wear(budapest):
    times = [simulate_lap(f1_car(c), budapest).time for c in (soft_compound, medium_compound, hard_compound)]
    assert times == sorted(times)

    car = f1_car()
    lap = simulate_lap(car, budapest)
    for _ in range(18):
        wear_tires(car, budapest, lap)
    assert 0.92 < car.tire.get_grip() / soft_compound.base_grip < 0.96

def test_grip_coefficient_drops_with_the_load():
    tire = Tire(soft_compound)
    assert tire.get_grip_force(8000) == pytest.approx(8000 * soft_compound.base_grip)
    assert tire.get_grip_force(8000) < tire.get_grip_force(16000) < 2 * tire.get_grip_force(8000)
    assert Tire(soft_compound, load_sensitivity=0).get_grip_force(16000) == pytest.approx(16000 * soft_compound.base_grip)

@pytest.mark.parametrize('name', ['Budapest', 'Silverstone', 'Catalunya', 'Suzuka', 'Spielberg'])
def test_lap_times_stay_close_to_the_real_poles(name):
    '''The tire grip was only adjusted on Budapest. The other tracks check the model.'''
    data = np.genfromtxt(DATA / 'poles.csv', delimiter=',', names=True, dtype=None, encoding='utf-8')
    pole = np.median(data['pole_s'][data['track'] == name])
    lap = simulate_lap(f1_car(), Track.from_csv(DATA / f'{name}-raceline.csv'))
    assert lap.time == pytest.approx(pole, rel=0.04)
    assert np.abs(lap.lateral_acceleration).max() < 6.5 * 9.81
