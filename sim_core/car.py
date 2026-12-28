from copy import deepcopy

import numpy as np

from sim_core.utils import AIR_DENSITY, GRAVITY, ms_to_kph

class Car:
    def __init__(self, mass, radius_wheel, engine, tire, aero_parts=(), max_brake_force=40000, battery=None,
                 wheelbase=3.6, track_width=1.6, center_height=0.3, front_weight=0.46, front_downforce=0.45,
                 front_roll_stiffness=0.55):
        '''The function initializes the attributes of an object and calls the reset method.
        
        Parameters
        ----------
        mass
            The mass of the car in kilograms, driver and fuel included, without its aerodynamic parts.
        radius_wheel
            The radius of the wheels in meters.
        engine
            The engine used by the car. It drives the rear wheels.
        tire
            A tire like the four of the car. Each wheel gets its own copy, which wears separately.
        aero_parts
            The aerodynamic parts (front wing, rear wing, floor...). Each one gives a downforce and a drag
        for a speed in km/h, and a mass.
        max_brake_force
            The most force that the brakes can apply, in Newton.
        battery
            The battery and its electric motor, or None when the engine already includes all the power.
        wheelbase, track_width
            The distance in meters between the axles, and between the left and right wheels.
        center_height
            The height of the center of mass in meters.
        front_weight, front_downforce
            The share of the weight and of the downforce carried by the front axle.
        front_roll_stiffness
            The share of the sideways load transfer that goes through the front axle.
        '''
        self.mass = mass
        self.radius_wheel = radius_wheel
        self.engine = engine
        self.tires = [deepcopy(tire) for _ in range(4)]  # front left, front right, rear left, rear right
        self.aero_parts = list(aero_parts)
        self.max_brake_force = max_brake_force
        self.battery = battery
        self.wheelbase = wheelbase
        self.track_width = track_width
        self.center_height = center_height
        self.front_weight = front_weight
        self.front_downforce = front_downforce
        self.front_roll_stiffness = front_roll_stiffness
        self.reset()

    def reset(self):
        '''The `reset` function stops the car and calls the `reset` method of the `engine` object. The tires
        keep their wear.
        
        '''
        self.speed = 0
        self.acceleration = 0
        self.__throttle = 0
        self.engine.reset()

    def get_mass(self):
        return self.mass + sum(part.get_mass() for part in self.aero_parts)

    def get_weight(self):
        return self.get_mass() * GRAVITY

    def get_downforce(self, speed, air_density=AIR_DENSITY, is_open=False):
        '''Total downforce in Newton at a speed in m/s. `is_open` opens the movable parts.'''
        return air_density / AIR_DENSITY * sum(part.get_downforce(ms_to_kph(speed), is_open) for part in self.aero_parts)

    def get_drag(self, speed, air_density=AIR_DENSITY, is_open=False):
        '''Total drag in Newton at a speed in m/s. `is_open` opens the movable parts.'''
        return air_density / AIR_DENSITY * sum(part.get_drag(ms_to_kph(speed), is_open) for part in self.aero_parts)

    def get_tire_loads(self, downforce, longitudinal=0, lateral=0):
        '''The load in Newton on each tire: front left, front right, rear left, rear right.

        Parameters (numbers or arrays)
        ----------
        downforce
            The total downforce in Newton.
        longitudinal
            The acceleration in m/s^2. It moves load to the rear axle, and braking (negative) to the front.
        lateral
            The sideways acceleration in m/s^2, positive when turning left. It moves load to the outside tires.
        '''
        mass = self.get_mass()
        total = self.get_weight() + downforce
        front = self.get_weight() * self.front_weight + downforce * self.front_downforce
        front = np.clip(front - mass * longitudinal * self.center_height / self.wheelbase, 0, total)
        rear = total - front

        transfer = mass * lateral * self.center_height / self.track_width
        # A tire that leaves the ground can't give more load to the other side
        front_transfer = np.clip(transfer * self.front_roll_stiffness, -front / 2, front / 2)
        rear_transfer = np.clip(transfer * (1 - self.front_roll_stiffness), -rear / 2, rear / 2)
        return np.array([front / 2 - front_transfer, front / 2 + front_transfer,
                         rear / 2 - rear_transfer, rear / 2 + rear_transfer])

    def get_axle_grips(self, downforce, longitudinal=0, lateral=0):
        '''The most force in Newton that the front and the rear axles can transmit, in any direction.'''
        loads = self.get_tire_loads(downforce, longitudinal, lateral)
        grips = [tire.get_grip_force(load) for tire, load in zip(self.tires, loads)]
        return grips[0] + grips[1], grips[2] + grips[3]

    def wear_tires(self, downforce, front_force, rear_force, longitudinal, lateral, delta_t, temperature=90, surface_grip=0.8):
        '''Wears each tire for `delta_t` seconds. An axle shares its longitudinal force, and the lateral
        force, between its two tires like their loads.

        '''
        loads = self.get_tire_loads(downforce, longitudinal, lateral)
        lateral_force = self.get_mass() * lateral
        for axle, (force, share) in enumerate(((front_force, self.front_weight), (rear_force, 1 - self.front_weight))):
            pair = loads[2 * axle:2 * axle + 2]
            for tire, load in zip(self.tires[2 * axle:2 * axle + 2], pair):
                part = load / pair.sum()
                tire.update(force * part, lateral_force * share * part, load, temperature, surface_grip, delta_t)

    def accelerate(self, delta_t):
        '''Moves the car forward in a straight line for `delta_t` seconds with the current throttle. It
        updates the speed, the engine RPM and the wear of the tires. The battery isn't used.
        
        '''
        self.engine.update_rpm(self.radius_wheel, self.speed)
        downforce = self.get_downforce(self.speed)
        # The load moves to the rear with the acceleration of the last step
        traction = min(self.force_wheel(), self.get_axle_grips(downforce, self.acceleration)[1])
        self.acceleration = (traction - self.get_drag(self.speed)) / self.get_mass()

        self.speed = max(0, self.speed + self.acceleration * delta_t)
        self.wear_tires(downforce, 0, traction, self.acceleration, 0, delta_t)
        self.engine.update_rpm(self.radius_wheel, self.speed)

    def brake(self, delta_t, ratio=1):
        '''Brakes in a straight line for `delta_t` seconds. `ratio` is the pressure on the pedal, from 0 to 1.

        '''
        downforce = self.get_downforce(self.speed)
        front_grip, rear_grip = self.get_axle_grips(downforce, self.acceleration)
        braking = min(self.max_brake_force * ratio, front_grip + rear_grip)
        self.acceleration = -(braking + self.get_drag(self.speed)) / self.get_mass()

        self.speed = max(0, self.speed + self.acceleration * delta_t)
        front_share = front_grip / (front_grip + rear_grip)
        self.wear_tires(downforce, braking * front_share, braking * (1 - front_share), self.acceleration, 0, delta_t)
        self.engine.update_rpm(self.radius_wheel, self.speed)

    def force_wheel(self):
        return self.engine.force_wheel(self.radius_wheel, self.__throttle)
    
    def set_throttle(self, ratio):
        self.__throttle = ratio
