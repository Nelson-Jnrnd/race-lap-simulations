from sim_core.utils import GRAVITY, ms_to_kph

class Car:
    def __init__(self, mass, radius_wheel, engine, tire, aero_parts=(), max_brake_force=40000, drive_grip_share=0.6):
        '''The function initializes the attributes of an object and calls the reset method.
        
        Parameters
        ----------
        mass
            The mass of the car in kilograms, driver and fuel included, without its aerodynamic parts.
        radius_wheel
            The radius of the wheels in meters.
        engine
            The engine used by the car.
        tire
            The tires of the car. The four tires are modelled as one.
        aero_parts
            The aerodynamic parts (front wing, rear wing, floor...). Each one gives a downforce and a drag
        for a speed in km/h, and a mass.
        max_brake_force
            The most force that the brakes can apply, in Newton.
        drive_grip_share
            The share of the total grip that the driven wheels can use to accelerate. It is below 1 because
        only the rear wheels are driven.
        '''
        self.mass = mass
        self.radius_wheel = radius_wheel
        self.engine = engine
        self.tire = tire
        self.aero_parts = list(aero_parts)
        self.max_brake_force = max_brake_force
        self.drive_grip_share = drive_grip_share
        self.reset()

    def reset(self):
        '''The `reset` function stops the car and calls the `reset` method of the `engine` object. The tires
        keep their wear.
        
        '''
        self.speed = 0
        self.__throttle = 0
        self.engine.reset()

    def get_mass(self):
        return self.mass + sum(part.get_mass() for part in self.aero_parts)

    def get_weight(self):
        return self.get_mass() * GRAVITY

    def get_downforce(self, speed):
        '''Total downforce in Newton at a speed in m/s.'''
        return sum(part.get_downforce(ms_to_kph(speed)) for part in self.aero_parts)

    def get_drag(self, speed):
        '''Total drag in Newton at a speed in m/s.'''
        return sum(part.get_drag(ms_to_kph(speed)) for part in self.aero_parts)

    def get_grip_force(self, speed):
        '''The most force in Newton that the tires can transmit, in any direction, at a speed in m/s.'''
        return self.tire.get_grip_force(self.get_weight() + self.get_downforce(speed))

    def accelerate(self, delta_t):
        '''Moves the car forward in a straight line for `delta_t` seconds with the current throttle. It
        updates the speed, the engine RPM and the wear of the tires.
        
        '''
        self.engine.update_rpm(self.radius_wheel, self.speed)
        traction = min(self.force_wheel(), self.drive_grip_share * self.get_grip_force(self.speed))
        vertical_force = self.get_weight() + self.get_downforce(self.speed)
        net_force = traction - self.get_drag(self.speed)

        self.speed = max(0, self.speed + net_force / self.get_mass() * delta_t)
        self.tire.update(traction, 0, vertical_force, temperature=90, surface_grip=0.8, delta_t=delta_t)
        self.engine.update_rpm(self.radius_wheel, self.speed)

    def brake(self, delta_t, ratio=1):
        '''Brakes in a straight line for `delta_t` seconds. `ratio` is the pressure on the pedal, from 0 to 1.

        '''
        braking = min(self.max_brake_force * ratio, self.get_grip_force(self.speed))
        vertical_force = self.get_weight() + self.get_downforce(self.speed)
        net_force = braking + self.get_drag(self.speed)

        self.speed = max(0, self.speed - net_force / self.get_mass() * delta_t)
        self.tire.update(braking, 0, vertical_force, temperature=90, surface_grip=0.8, delta_t=delta_t)
        self.engine.update_rpm(self.radius_wheel, self.speed)

    def force_wheel(self):
        return self.engine.force_wheel(self.radius_wheel, self.__throttle)
    
    def set_throttle(self, ratio):
        self.__throttle = ratio
