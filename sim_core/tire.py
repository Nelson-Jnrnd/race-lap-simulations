class Tire:
    def __init__(self, compound, load_sensitivity=0.15, reference_load=2000):
        '''
        Parameters
        ----------
        compound : Compound
        load_sensitivity
            How fast the friction coefficient drops when the load grows. At 0.15, the coefficient loses about
        10% each time the load doubles. 0 gives a constant coefficient.
        reference_load
            The load in Newton on one tire at which the coefficient is the one of the compound.
        '''
        self.compound = compound
        self.load_sensitivity = load_sensitivity
        self.reference_load = reference_load
        self.current_grip = compound.base_grip
        self.cumulative_stress = 0  # Cumulative stress the tire has experienced

    def get_grip(self):
        # Calculate the current grip based on cumulative stress and degradation rates from the compound
        degradation = (self.compound.initial_degradation_rate * self.cumulative_stress + 
                       0.5 * self.compound.degradation_rate_change * self.cumulative_stress**2)
        self.current_grip = max(self.compound.base_grip - degradation, 0)  # Ensure grip doesn't go negative
        return self.current_grip

    def get_grip_force(self, load):
        '''The most force in Newton that the tire can transmit under a load in Newton (a number or an array).
        It grows with the load, but slower than the load.

        '''
        return self.get_grip() * self.reference_load ** self.load_sensitivity * load ** (1 - self.load_sensitivity)

    def __apply_stress(self, stress):
        # Increase the cumulative stress based on the stress applied during a simulation step
        self.cumulative_stress += stress / 1000

    def __calculate_stress(self, longitudinal_force, lateral_force, vertical_force, temperature, surface_grip):
        # Forces are in N and count the same in both directions (braking or accelerating, left or right)
        longitudinal_force, lateral_force = abs(longitudinal_force), abs(lateral_force)

        # Constants for each force type
        k_longitudinal = 0.1
        k_lateral = 0.2
        k_vertical = 0.05

        # Temperature effect (assuming optimal_temperature is the ideal tire temperature)
        optimal_temperature = 90  # in Celsius, for example
        temperature_factor = 1 + (temperature - optimal_temperature)**2 * 0.001

        # Surface grip effect
        grip_factor = 1 + surface_grip  # assuming surface_grip is a value between 0 (low grip) and 1 (high grip)

        # Calculate stress from each force
        stress_longitudinal = k_longitudinal * longitudinal_force
        stress_lateral = k_lateral * lateral_force
        stress_vertical = k_vertical * vertical_force

        # Combine stresses
        total_stress = (stress_longitudinal + stress_lateral + stress_vertical) * temperature_factor * grip_factor

        return total_stress / 100
    
    def update(self, longitudinal_force, lateral_force, vertical_force, temperature, surface_grip, delta_t):
        '''Wears the tire for `delta_t` seconds under the given forces (N) and temperature (Celsius).

        '''
        stress = self.__calculate_stress(
            longitudinal_force,
            lateral_force,
            vertical_force,
            temperature,
            surface_grip
        )
        self.__apply_stress(stress * delta_t)
        

    def reset(self):
        # Reset the tire to its initial state (useful for simulations with new tires)
        self.current_grip = self.compound.base_grip
        self.cumulative_stress = 0
