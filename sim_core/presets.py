'''Ready-made cars, adjusted on the telemetry of real qualifying laps (see `scripts/fit_car.py`).

The values are what the simulation needs to match the real speeds, not team data. They also cover what the
model leaves out: the power, for example, is the mean one at the wheels, after all the losses.
'''
from copy import copy

from sim_core.aerodynamics import Floor, FrontWing, RearWing, quadratic_profile
from sim_core.battery import Battery
from sim_core.car import Car
from sim_core.compound import soft_compound
from sim_core.engine import Engine
from sim_core.tire import Tire

# Results of scripts/fit_car.py
FIT_2024 = dict(power=0.7946, downforce_area=5.908, drag_area=1.641, open_drag=0.7821, grip=soft_compound.base_grip,
                load_sensitivity=0.2125, brake_force=27930, front_downforce=0.4)
# Other sets of values fit the 2026 laps almost as well: more downforce with less grip, for example
FIT_2026 = dict(power=0.4959, downforce_area=6.736, drag_area=1.668, open_drag=0.717, grip=1.702,
                brake_force=23790)

def f1_torque_curve(rpm):
    '''Torque (Nm) with a peak of 670 Nm at 8500 RPM, which gives about 740 kW at 12000 RPM.'''
    return max(0, 670 - 6.67e-6 * (rpm - 8500) ** 2)

# Share of the drag of the wings that stays whatever their downforce. The rest grows with the square of the
# downforce. It was chosen so that the car with the wings of the 2024 pole lap of Monza has the right drag
FIXED_WING_DRAG = 0.2

def _aero_parts(downforce_area, drag_area, open_drag, open_front_wing, wing_level):
    '''The parts of a car with the given total downforce and drag areas (Cl*A and Cd*A in m^2).
    `open_drag` is the share of the drag of the whole car left once the wings are open. These three values are
    for a `wing_level` of 1. This level multiplies the downforce of both wings, not the one of the floor.'''
    lift, drag = downforce_area / 5, drag_area / 1.404
    front_wing = FrontWing(
        mainplane=FrontWing.MainPlane(quadratic_profile(0.9 * lift), quadratic_profile(0.15 * drag), base_weight=5),
        flaps=FrontWing.Flaps(quadratic_profile(0.7 * lift), quadratic_profile(0.15 * drag), base_weight=3),
        endplates=FrontWing.EndPlates(
            quadratic_profile(0.05 * lift), quadratic_profile(0.03 * drag),
            drag_reduction_percent=0.2, tire_wear_reduction_percent=0.1, tire_temp_reduction_percent=0.1,
            base_weight=2),
    )
    front_wing.flaps.set_angle(25)
    rear_wing = RearWing(quadratic_profile(1.4 * lift), quadratic_profile(0.5 * drag), base_weight=10)
    # The drag of the floor includes the wheels and the bodywork
    floor = Floor(quadratic_profile(2.3 * lift), quadratic_profile(0.7 * drag), base_weight=30)

    movable = [rear_wing, front_wing] if open_front_wing else [rear_wing]
    movable_drag = sum(part.get_drag(200) for part in movable)
    total_drag = sum(part.get_drag(200) for part in (front_wing, rear_wing, floor))
    left = 1 - (1 - open_drag) * total_drag / movable_drag
    for part in movable:
        part.set_open_position(downforce=0.5, drag=left)

    drag_level = FIXED_WING_DRAG + (1 - FIXED_WING_DRAG) * wing_level ** 2
    for part in (front_wing.mainplane, front_wing.flaps, front_wing.endplates, rear_wing):
        part.downforce = part.downforce.scaled(wing_level)
        part.drag = part.drag.scaled(drag_level)
    return [front_wing, rear_wing, floor]

def _tire(compound, grip, load_sensitivity):
    '''A tire whose compound is as much above or below the soft one as in `compound.py`.'''
    compound = copy(compound)
    compound.base_grip *= grip / soft_compound.base_grip
    return Tire(compound, load_sensitivity)

def _engine(power, ratio_gears):
    return Engine(
        ratio_gears=ratio_gears,
        ratio_differential=5,
        torque_output=lambda rpm: power * f1_torque_curve(rpm),
        min_rpm=4000,
        max_rpm=12200,
        idle_rpm=4000)

def f1_car_2024(compound=soft_compound, power=FIT_2024['power'], downforce_area=FIT_2024['downforce_area'],
                drag_area=FIT_2024['drag_area'], open_drag=FIT_2024['open_drag'], grip=FIT_2024['grip'],
                load_sensitivity=FIT_2024['load_sensitivity'], brake_force=FIT_2024['brake_force'],
                front_downforce=FIT_2024['front_downforce'], wing_level=1):
    '''A 2024 F1 car. Its rear wing opens in the DRS zones. The engine includes the electric motor.
    `wing_level` sets the angle of the wings: see `sim_core/setup.py`.'''
    return Car(
        mass=755,  # 805 kg with the parts: 798 kg at least by the rules, and some fuel
        radius_wheel=0.36,
        engine=_engine(power, [3.3, 2.65, 2.07, 1.69, 1.43, 1.24, 1.08, 0.97]),
        tire=_tire(compound, grip, load_sensitivity),
        aero_parts=_aero_parts(downforce_area, drag_area, open_drag, open_front_wing=False, wing_level=wing_level),
        max_brake_force=brake_force,
        front_downforce=front_downforce,
    )

def f1_car_2026(compound=soft_compound, harvest_limit=8.5e6, power=FIT_2026['power'],
                downforce_area=FIT_2026['downforce_area'], drag_area=FIT_2026['drag_area'],
                open_drag=FIT_2026['open_drag'], grip=FIT_2026['grip'], brake_force=FIT_2026['brake_force'], wing_level=1):
    '''A 2026 F1 car: lighter, with less downforce, wings that open on the straights at both ends, and
    a 350 kW motor whose battery can't last the whole lap. `harvest_limit` is the most energy (J) that the
    rules let it charge in one lap, which changes with the track.'''
    return Car(
        mass=726,  # 776 kg with the parts: 768 kg at least by the rules, and some fuel
        radius_wheel=0.36,
        engine=_engine(power, [3.23, 2.44, 1.99, 1.67, 1.39, 1.22, 1.05, 0.94]),
        tire=_tire(compound, grip, FIT_2024['load_sensitivity']),
        aero_parts=_aero_parts(downforce_area, drag_area, open_drag, open_front_wing=True, wing_level=wing_level),
        max_brake_force=brake_force,
        battery=Battery(harvest_limit=harvest_limit),
        wheelbase=3.4,
        track_width=1.55,
        front_downforce=FIT_2024['front_downforce'],
    )

f1_car = f1_car_2024
