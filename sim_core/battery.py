from sim_core.utils import ms_to_kph

def power_limit_2026(speed):
    '''Most electric power (W) allowed by the 2026 F1 rules at a speed in m/s. It drops from 290 km/h and
    ends at 345 km/h.'''
    speed = ms_to_kph(speed)
    kilowatts = 1800 - 5 * speed if speed < 340 else 6900 - 20 * speed
    return 1000 * max(0, min(350, kilowatts))

class Battery:
    def __init__(self, power_limit=power_limit_2026, harvest_power=350e3, capacity=4e6, harvest_limit=8.5e6, efficiency=0.95):
        '''
        Parameters
        ----------
        power_limit
            A function that gives the most power (W) of the electric motor at a speed in m/s.
        harvest_power
            The most power (W) that the motor can take from the rear wheels to charge the battery.
        capacity
            The usable energy of the full battery in Joule. A flying lap starts with a full battery.
        harvest_limit
            The most energy in Joule that can be charged in one lap.
        efficiency
            The share of the energy kept each time it goes in or out of the battery.
        '''
        self.power_limit = power_limit
        self.harvest_power = harvest_power
        self.capacity = capacity
        self.harvest_limit = harvest_limit
        self.efficiency = efficiency

    def charge_over_lap(self, power, durations):
        '''Follows the energy in the battery (J) through a lap.

        Parameters
        ----------
        power
            The power (W) at the wheels for each step of the lap: positive when the motor pushes the car,
        negative when it charges the battery.
        durations
            The duration of each step in seconds.

        Returns
        -------
            the charge at the end of each step. It goes below 0 when the lap needs too much energy.
        '''
        charge, harvested, charges = self.capacity, 0, []
        for watts, duration in zip(power, durations):
            if watts >= 0:
                charge -= watts * duration / self.efficiency
            else:
                energy = min(min(-watts, self.harvest_power) * duration * self.efficiency,
                             self.capacity - charge, self.harvest_limit - harvested)
                charge += energy
                harvested += energy
            charges.append(charge)
        return charges
