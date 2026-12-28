from math import pi
from pathlib import Path

import numpy as np
import pytest

from sim_core.autoTransmission import AutoTransmission
from sim_core.battery import Battery, power_limit_2026
from sim_core.compound import hard_compound, medium_compound, soft_compound
from sim_core.lap import simulate_lap, wear_tires
from sim_core.presets import f1_car, f1_car_2026
from sim_core.setup import WING_LEVELS, find_wing_level
from sim_core.telemetry import HARVEST_LIMITS, load_real_lap, load_track, speed_differences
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
    force = engine.torque_output(8500) * engine.ratio_gears[0] * engine.ratio_differential / 0.36
    assert engine.force_wheel(0.36, 1) == pytest.approx(force)
    assert engine.force_wheel(0.36, 0.5) == pytest.approx(force / 2)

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
    transmission = AutoTransmission(car.engine, 12000, 8000)
    car.set_throttle(1)
    reached = None
    for tick in range(6000):
        car.accelerate(0.01)
        transmission.update()
        if reached is None and car.speed * 3.6 >= 100:
            reached = (tick + 1) * 0.01
    assert 2.2 < reached < 3
    assert 290 < car.speed * 3.6 < 330  # without DRS

def test_braking_stops_the_car_and_never_reverses():
    car = f1_car()
    car.speed = 300 / 3.6
    seconds = 0
    while car.speed > 0:
        car.brake(0.01)
        seconds += 0.01
    assert 1.5 < seconds < 3.3

def test_car_mass_includes_its_parts():
    car = f1_car()
    assert car.get_mass() == 755 + 10 + 10 + 30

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
    lateral = speed ** 2 / 50
    front, rear = car.get_axle_grips(car.get_downforce(speed), 0, lateral)
    use = [car.get_mass() * lateral * share / grip for share, grip in ((car.front_weight, front), (1 - car.front_weight, rear))]
    assert max(use) == pytest.approx(1, rel=0.01)
    # The drag has to be compensated, so the car stays a little under the limit
    assert 0.97 * speed < lap.speed.min() <= speed

def test_each_axle_stays_under_its_grip(budapest):
    car = f1_car()
    lap = simulate_lap(car, budapest)
    assert (lap.speed <= lap.corner_speed + 1e-9).all()

    # The tires never give more than their grip, up to the error of the 5 m steps
    worst = 0
    for speed, longitudinal, lateral in zip(lap.speed, lap.longitudinal_acceleration, lap.lateral_acceleration):
        front, rear = car.get_axle_grips(car.get_downforce(speed), longitudinal, lateral)
        force = car.get_mass() * longitudinal + car.get_drag(speed)
        turning = car.get_mass() * lateral
        if force > 0:
            worst = max(worst, np.hypot(force, turning * (1 - car.front_weight)) / rear)
        else:
            worst = max(worst, np.hypot(force, turning) / (front + rear))
    assert 0.95 < worst < 1.1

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
        wear_tires(car, lap)
    grips = [tire.get_grip() / soft_compound.base_grip for tire in car.tires]
    assert 0.92 < np.mean(grips) < 0.96
    # Budapest turns more to the right, and the rear tires also accelerate the car
    front_left, front_right, rear_left, rear_right = grips
    assert rear_left < rear_right < front_left < front_right
    assert simulate_lap(car, budapest).time > lap.time + 1

def test_grip_coefficient_drops_with_the_load():
    tire = Tire(soft_compound)
    assert tire.get_grip_force(2000) == pytest.approx(2000 * soft_compound.base_grip)
    assert tire.get_grip_force(2000) < tire.get_grip_force(4000) < 2 * tire.get_grip_force(2000)
    assert Tire(soft_compound, load_sensitivity=0).get_grip_force(4000) == pytest.approx(4000 * soft_compound.base_grip)

def test_loads_move_but_their_sum_stays():
    car = f1_car()
    total = car.get_weight() + 10000
    still = car.get_tire_loads(10000)
    braking = car.get_tire_loads(10000, longitudinal=-40)
    left_turn = car.get_tire_loads(10000, lateral=30)
    for loads in (still, braking, left_turn, car.get_tire_loads(10000, lateral=200)):
        assert loads.sum() == pytest.approx(total)
        assert (loads >= 0).all()
    assert braking[:2].sum() - still[:2].sum() == pytest.approx(car.get_mass() * 40 * car.center_height / car.wheelbase)
    assert (left_turn[[1, 3]] > left_turn[[0, 2]]).all()  # the right tires carry more

def test_load_transfer_costs_grip():
    car = f1_car()
    assert sum(car.get_axle_grips(10000, lateral=30)) < sum(car.get_axle_grips(10000))

def test_worn_left_tires_only_slow_the_right_turns():
    track = circle(50)
    mirror = Track(track.x, -track.y)
    car = f1_car()
    fresh = simulate_lap(car, track).time
    assert simulate_lap(car, mirror).time == pytest.approx(fresh)
    for tire in (car.tires[0], car.tires[2]):
        tire.cumulative_stress = 20
    left, right = simulate_lap(car, track).time, simulate_lap(car, mirror).time
    assert fresh < left < right

def test_open_zones_can_go_over_the_start_line():
    track = Track(circle(50).x, circle(50).y, open_zones=[(300, 10)])
    assert track.is_open[0] and track.is_open[-1] and not track.is_open[200]

def test_drs_makes_the_lap_faster():
    track = load_track('Budapest', 2024)
    with_drs = simulate_lap(f1_car(), track)
    assert with_drs.is_open.any() and not with_drs.is_open.all()
    track.set_open_zones([])
    assert 0.2 < simulate_lap(f1_car(), track).time - with_drs.time < 0.8

def test_2026_power_limit():
    '''Values published for the 2026 rules.'''
    speeds = {200: 350, 290: 350, 338: 110, 340: 100, 342: 60, 345: 0, 360: 0}
    for speed, kilowatts in speeds.items():
        assert power_limit_2026(speed / 3.6) == pytest.approx(1000 * kilowatts, abs=1)

def test_battery_respects_its_limits():
    battery = Battery(capacity=4e6, harvest_limit=1e6, efficiency=0.9)
    assert battery.charge_over_lap([-350e3], [10])[-1] == 4e6  # already full
    assert battery.charge_over_lap([90e3], [10])[-1] == pytest.approx(3e6)
    assert battery.charge_over_lap([180e3, -350e3], [10, 60])[-1] == pytest.approx(3e6)  # 2 MJ out, 1 MJ in

@pytest.mark.parametrize('name', ['Budapest', 'Silverstone', 'Spielberg'])
def test_battery_is_used_where_it_helps(name):
    track = load_track(name, 2026)
    lap = simulate_lap(f1_car_2026(), track)
    assert 0 <= lap.charge.min() < 0.3e6  # nearly all the energy is used
    assert lap.charge.max() <= 4e6
    limits = np.array([power_limit_2026(speed) for speed in lap.speed])
    assert (lap.electric_power <= limits * 1.02 + 2000).all()

    empty = f1_car_2026()
    empty.battery.capacity = 0
    empty.battery.harvest_limit = 0
    assert simulate_lap(empty, track).time > lap.time + 3
    # A limit below what the brakes alone can charge costs time
    assert simulate_lap(f1_car_2026(harvest_limit=2e6), track).time > lap.time

@pytest.mark.parametrize('name, season, max_time_error, max_speed_error', [
    # The cars were adjusted on Budapest and Silverstone. The other tracks check the model
    ('Budapest', 2024, 0.01, 8), ('Silverstone', 2024, 0.01, 8), ('Suzuka', 2024, 0.03, 9), ('Spielberg', 2024, 0.03, 13),
    ('Budapest', 2026, 0.01, 8), ('Silverstone', 2026, 0.01, 10), ('Spielberg', 2026, 0.01, 11),
])
def test_laps_stay_close_to_the_real_telemetry(name, season, max_time_error, max_speed_error):
    track, real = load_track(name, season), load_real_lap(name, season)
    car = f1_car_2026(harvest_limit=HARVEST_LIMITS[name]) if season == 2026 else f1_car()
    lap = simulate_lap(car, track, real.air_density)
    assert lap.time == pytest.approx(real.time, rel=max_time_error)
    assert 3.6 * np.sqrt((speed_differences(lap, track, real) ** 2).mean()) < max_speed_error

@pytest.mark.parametrize('name', ['Budapest', 'Silverstone', 'Suzuka', 'Spielberg', 'Catalunya', 'Monza'])
@pytest.mark.parametrize('season, build', [(2024, f1_car), (2026, f1_car_2026)])
def test_fast_line_beats_the_least_curved_one(name, season, build):
    '''The lines were made for the 2024 car. They have to help the other one too.'''
    least_curved = simulate_lap(build(), load_track(name, season, line='raceline')).time
    assert simulate_lap(build(), load_track(name, season)).time < least_curved - 1

@pytest.mark.parametrize('name', ['Budapest', 'Silverstone', 'Suzuka', 'Spielberg', 'Catalunya', 'Monza'])
def test_fast_line_stays_on_the_track(name):
    line = load_track(name, 2024)
    center = np.loadtxt(DATA / f'{name}-track.csv', delimiter=',', skiprows=1)
    x, y, width_right, width_left = center.T
    direction = np.array([np.roll(x, -1) - np.roll(x, 1), np.roll(y, -1) - np.roll(y, 1)])
    direction /= np.linalg.norm(direction, axis=0)
    closest = np.hypot(line.x[:, None] - x, line.y[:, None] - y).argmin(axis=1)
    left = direction[0, closest] * (line.y - y[closest]) - direction[1, closest] * (line.x - x[closest])
    # The middle of the car stays inside, up to the precision of the widths
    assert (left <= width_left[closest] + 0.3).all()
    assert (left >= -width_right[closest] - 0.3).all()

def test_real_laps_follow_the_line():
    '''A sample keeps its place on the track when the line changes.'''
    old, new = load_track('Suzuka', 2024, line='raceline'), load_track('Suzuka', 2024)
    before, after = load_real_lap('Suzuka', 2024, line='raceline').distance, load_real_lap('Suzuka', 2024).distance
    places = [[np.interp(distance, track.distance, values) for values in (track.x, track.y)]
              for track, distance in ((old, before), (new, after))]
    assert np.hypot(*np.subtract(*places)).max() < 12  # m, the width of the track

def test_catalunya_lap_time():
    '''No telemetry was used for this track. Its poles are the ones of 2021 and 2022.'''
    lap = simulate_lap(f1_car(), load_track('Catalunya', 2024))
    assert lap.time == pytest.approx(77.7, rel=0.04)

def test_wing_level_trades_downforce_for_drag():
    low, normal, high = (f1_car(wing_level=level) for level in (0.6, 1, 1.2))
    assert low.get_downforce(80) < normal.get_downforce(80) < high.get_downforce(80)
    assert low.get_drag(80) < normal.get_drag(80) < high.get_drag(80)
    # The more wing the car has, the more drag it pays for the same downforce
    cost = [(b.get_drag(80) - a.get_drag(80)) / (b.get_downforce(80) - a.get_downforce(80)) for a, b in ((low, normal), (normal, high))]
    assert cost[0] < cost[1]
    assert f1_car_2026(wing_level=0.6).get_drag(80) < f1_car_2026().get_drag(80)

def test_wing_level_suits_the_track():
    levels = {name: find_wing_level(f1_car, load_track(name, 2024), load_real_lap(name, 2024).air_density)
              for name in ('Monza', 'Silverstone', 'Suzuka', 'Budapest')}
    assert levels['Monza'] < 0.85 < levels['Silverstone'] < 1.05 < levels['Budapest'] <= WING_LEVELS[-1]
    assert levels['Monza'] < levels['Suzuka'] < levels['Budapest']

def test_wing_level_of_monza_matches_the_telemetry():
    track, real = load_track('Monza', 2024), load_real_lap('Monza', 2024)
    level = find_wing_level(f1_car, track, real.air_density)
    errors, times = [], []
    for car in (f1_car(), f1_car(wing_level=level)):
        lap = simulate_lap(car, track, real.air_density)
        times.append(lap.time)
        errors.append(3.6 * np.sqrt((speed_differences(lap, track, real) ** 2).mean()))
    assert times[1] < times[0]
    assert times[1] == pytest.approx(real.time, rel=0.01)
    assert errors[1] < 9 < errors[0]
