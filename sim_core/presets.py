'''A ready-made car with the orders of magnitude of a modern F1 car.

The values are estimates, not team data. The grip of the tires was adjusted so that the lap of Budapest
falls in the range of the recent pole positions.
'''
from sim_core.aerodynamics import Floor, FrontWing, RearWing, quadratic_profile
from sim_core.car import Car
from sim_core.compound import soft_compound
from sim_core.engine import Engine
from sim_core.tire import Tire

def f1_torque_curve(rpm):
    '''Torque (Nm) with a peak of 670 Nm at 8500 RPM, which gives about 740 kW at 12000 RPM.'''
    return max(0, 670 - 6.67e-6 * (rpm - 8500) ** 2)

def f1_car(compound=soft_compound):
    front_wing = FrontWing(
        mainplane=FrontWing.MainPlane(quadratic_profile(0.9), quadratic_profile(0.15), base_weight=5),
        flaps=FrontWing.Flaps(quadratic_profile(0.7), quadratic_profile(0.15), base_weight=3),
        endplates=FrontWing.EndPlates(
            quadratic_profile(0.05), quadratic_profile(0.03),
            drag_reduction_percent=0.2, tire_wear_reduction_percent=0.1, tire_temp_reduction_percent=0.1,
            base_weight=2),
    )
    front_wing.flaps.set_angle(25)

    return Car(
        mass=750,
        radius_wheel=0.36,
        engine=Engine(
            ratio_gears=[3.2, 2.6, 2.15, 1.8, 1.53, 1.32, 1.15, 1.0],
            ratio_differential=5,
            torque_output=f1_torque_curve,
            min_rpm=4000,
            max_rpm=13000,
            idle_rpm=4000),
        tire=Tire(compound),
        aero_parts=[
            front_wing,
            RearWing(quadratic_profile(1.4), quadratic_profile(0.5), base_weight=10),
            # The drag of the floor includes the wheels and the bodywork
            Floor(quadratic_profile(2.3), quadratic_profile(0.7), base_weight=30),
        ],
    )
