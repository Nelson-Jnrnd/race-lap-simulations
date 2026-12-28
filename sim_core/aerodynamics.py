from typing import Callable
from sim_core.utils import AIR_DENSITY, kph_to_ms, speed_membership

def quadratic_profile(coef_area: float) -> 'AerodynamicProfile':
    '''Aerodynamic force of 1/2 * rho * coef_area * v^2, where coef_area is Cl*A or Cd*A in m^2.'''
    return AerodynamicProfile(lambda speed: 0.5 * AIR_DENSITY * coef_area * speed ** 2)

class AerodynamicProfile:
    def __init__(self, baseline: Callable[[float], float], coef_low_speed: float = 1, coef_medium_speed: float = 1, coef_high_speed: float = 1):
        self.baseline = baseline
        self.coef_low_speed = coef_low_speed
        self.coef_medium_speed = coef_medium_speed
        self.coef_high_speed = coef_high_speed
    
    def scaled(self, factor: float) -> 'AerodynamicProfile':
        '''The same profile with all its forces multiplied by `factor`.'''
        return AerodynamicProfile(lambda speed: factor * self.baseline(speed), self.coef_low_speed, self.coef_medium_speed, self.coef_high_speed)

    def output(self, speed):
        low_membership, medium_membership, high_membership = speed_membership(speed)
        out = self.baseline(kph_to_ms(speed))
        return out * self.coef_low_speed * low_membership + out * self.coef_medium_speed * medium_membership + out * self.coef_high_speed * high_membership

class AerodynamicComponent:
    def __init__(self, downforce: AerodynamicProfile, drag: AerodynamicProfile, base_weight: float, coef_weight: float = 1):
        self.downforce = downforce
        self.drag = drag
        self.base_weight = base_weight
        self.coef_weight = coef_weight
        self.open_downforce = 1
        self.open_drag = 1

    def set_open_position(self, downforce: float, drag: float):
        '''Makes the part movable: once open, it keeps only these shares (0 to 1) of its downforce and drag.'''
        self.open_downforce = downforce
        self.open_drag = drag

    def get_downforce(self, speed: float, is_open: bool = False):
        return self.downforce.output(speed) * (self.open_downforce if is_open else 1)

    def get_drag(self, speed: float, is_open: bool = False):
        return self.drag.output(speed) * (self.open_drag if is_open else 1)

    def get_mass(self):
        return self.base_weight * self.coef_weight

class RearWing(AerodynamicComponent):
    pass

class Floor(AerodynamicComponent):
    pass

class FrontWing:
    class MainPlane(AerodynamicComponent):
        def __init__(self, downforce: AerodynamicProfile, drag: AerodynamicProfile, base_weight: float, coef_weight: float = 1):
            super().__init__(downforce, drag, base_weight, coef_weight)
    
    class Flaps(AerodynamicComponent):
        stall_angle: float = 40
        def __init__(self, downforce: AerodynamicProfile, drag: AerodynamicProfile, base_weight: float, coef_weight: float = 1, angle_range: tuple = (0, 60)):
            super().__init__(downforce, drag, base_weight, coef_weight)
            self.angle_range = angle_range
            self.angle = angle_range[0]
        def set_angle(self, angle: float):
            if angle < self.angle_range[0] or angle > self.angle_range[1]:
                raise Exception(f"Angle must be between {self.angle_range[0]} and {self.angle_range[1]}")
            self.angle = angle
        def get_downforce(self, speed: float, is_open: bool = False):
            if self.angle <= self.stall_angle:
                return super().get_downforce(speed, is_open) * (self.angle + 5) / self.angle_range[-1]
            else:
                return super().get_downforce(speed, is_open) * (self.stall_angle + 5 - 1.5 * (self.angle - self.stall_angle)) / self.angle_range[-1]
        def get_drag(self, speed: float, is_open: bool = False):
            return super().get_drag(speed, is_open) * (self.angle + 5) / self.angle_range[-1]
    
    class EndPlates(AerodynamicComponent):
        def __init__(self, downforce: AerodynamicProfile, drag: AerodynamicProfile, drag_reduction_percent: float, tire_wear_reduction_percent: float, tire_temp_reduction_percent: float, base_weight: float, coef_weight: float = 1):
            super().__init__(downforce, drag, base_weight, coef_weight)
            self.drag_reduction_percent = drag_reduction_percent
            self.tire_wear_reduction_percent = tire_wear_reduction_percent
            self.tire_temp_reduction_percent = tire_temp_reduction_percent

        def get_downforce(self, speed: float, is_open: bool = False):
            return super().get_downforce(speed, is_open)
        
        def get_drag(self, speed: float, is_open: bool = False):
            return super().get_drag(speed, is_open)

    def __init__(self, mainplane: MainPlane, flaps: Flaps, endplates: EndPlates):
        self.mainplane = mainplane
        self.flaps = flaps
        self.endplates = endplates

    def set_open_position(self, downforce: float, drag: float):
        for part in (self.mainplane, self.flaps, self.endplates):
            part.set_open_position(downforce, drag)
    
    def get_downforce(self, speed: float, is_open: bool = False):
        return self.mainplane.get_downforce(speed, is_open) + self.flaps.get_downforce(speed, is_open) + self.endplates.get_downforce(speed, is_open)
    
    def get_drag(self, speed: float, is_open: bool = False):
        return (self.mainplane.get_drag(speed, is_open) + self.flaps.get_drag(speed, is_open) + self.endplates.get_drag(speed, is_open)) * (1 - self.endplates.drag_reduction_percent)

    def get_mass(self):
        return self.mainplane.get_mass() + self.flaps.get_mass() + self.endplates.get_mass()
