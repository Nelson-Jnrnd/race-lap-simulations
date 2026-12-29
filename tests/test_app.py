import json

import numpy as np
import pytest

from app import workshop
from sim_core.lap import simulate_lap
from sim_core.presets import f1_car_2024, f1_car_2026
from sim_core.telemetry import load_real_lap, load_track
from scripts.build_app import model_files

def test_base_laps_are_the_ones_of_the_simulation():
    for season, build in ((2024, f1_car_2024), (2026, lambda: f1_car_2026(harvest_limit=6e6))):
        lap = simulate_lap(build(), load_track('Spielberg', season), load_real_lap('Spielberg', season).air_density)
        assert workshop.run_lap({'track': 'Spielberg', 'season': season})['time'] == pytest.approx(lap.time, abs=1e-3)

def test_each_setting_changes_the_lap_the_right_way():
    setup = {'track': 'Budapest', 'season': 2024, 'mass': 805}
    normal = workshop.lap_time(setup)
    for change in ({'power': 103}, {'downforce': 103}, {'drag': 97}, {'grip': 103}, {'mass': 795}):
        assert workshop.lap_time({**setup, **change}) < normal
    assert normal < workshop.lap_time({**setup, 'compound': 'medium'}) < workshop.lap_time({**setup, 'compound': 'hard'})
    # The limits of the car are kept from one lap to the next: the first setup must still give the same lap
    assert workshop.lap_time(setup) == normal

@pytest.mark.parametrize('name', workshop.TRACKS)
def test_every_track_can_be_shown(name):
    for season in (2024, 2026):
        track, lap = workshop.describe_track(name, season), workshop.run_lap({'track': name, 'season': season})
        json.dumps((track, lap), allow_nan=False)
        count = len(track['distance'])
        assert {len(lap[key]) for key in ('speed', 'elapsed', 'gear', 'open', 'power', 'charge', 'plan', 'x', 'y')} == {count}
        assert {len(tire) for tire in lap['loads']} == {count}
        assert 5 <= len(track['corners']) <= 15
        assert np.diff(np.array(track['distance'])[track['corners']]).min() >= workshop.MIN_GAP
    known = {item['name']: item['real'] for item in workshop.list_tracks()}
    assert (track['real'] is not None) == (2026 in known[name])

def test_real_lap_has_the_real_time():
    track = workshop.describe_track('Silverstone', 2024)
    assert track['real']['time'] == 85.819
    assert 84 < track['real']['elapsed'][-1] < 85.819

def test_line_can_be_moved_but_stays_on_the_track():
    track = workshop.describe_track('Suzuka', 2024)
    setup = {'track': 'Suzuka', 'season': 2024}
    fastest = workshop.lap_time(setup)
    assert workshop.lap_time({**setup, 'moves': [0] * len(track['x'])}) == pytest.approx(fastest, abs=0.01)
    # Close to the line of TUMFTM, whose points are not at the same places
    curved = simulate_lap(f1_car_2024(), load_track('Suzuka', 2024, line='raceline'), load_real_lap('Suzuka', 2024).air_density)
    assert workshop.lap_time({**setup, 'moves': track['leastCurved']}) == pytest.approx(curved.time, abs=0.3)
    far = workshop.run_lap({**setup, 'moves': [100] * len(track['x'])})
    moves = np.hypot(np.subtract(far['x'], track['x']), np.subtract(far['y'], track['y']))
    assert moves == pytest.approx(track['highest'], abs=0.02)

def test_best_wing_from_single_laps():
    levels = workshop.wing_levels(15)
    times = [workshop.lap_time({'track': 'Monza', 'season': 2024, 'wing': level}) for level in levels]
    assert workshop.best_wing(levels, times) == pytest.approx(0.77, abs=0.02)

def test_plan_of_the_motor_can_be_made_by_hand():
    track, car = load_track('Budapest', 2026), f1_car_2026()
    best = simulate_lap(car, track)
    # The plan that was found gives the same lap when it is followed
    assert simulate_lap(car, track, motor_plan=best.motor_plan).time == best.time
    count = len(track.x)
    never, always = (simulate_lap(car, track, motor_plan=np.full(count, mode)) for mode in (0, 1))
    assert (never.electric_power <= 0).all()
    assert never.time > always.time + 3
    # The motor stops when the battery is empty
    assert always.charge.min() >= 0
    assert always.time > best.time - 0.1
    assert always.motor_plan.min() == 0

def test_application_holds_the_simulation():
    files = model_files()
    assert {'app/workshop.py', 'sim_core/lap.py', 'data/Monza-track.csv', 'data/telemetry/laps.csv'} <= files.keys()
