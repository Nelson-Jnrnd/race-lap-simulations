class Compound:
    def __init__(self, name, base_grip, initial_degradation_rate, degradation_rate_change):
        '''
        Parameters
        ----------
        base_grip
            The friction coefficient of the new tire at its reference load. It goes above 1 for racing tires.
        initial_degradation_rate, degradation_rate_change
            The grip lost per unit of stress, and how much this loss grows with the stress. A fast lap of
        Budapest is about 1 to 2 units of stress for each tire.
        '''
        self.name = name
        self.base_grip = base_grip
        self.initial_degradation_rate = initial_degradation_rate
        self.degradation_rate_change = degradation_rate_change

# The grip of the soft tire comes from scripts/fit_car.py, the gaps between the compounds are estimates.
# The degradation is an estimate too: the tires lose about 6% of their grip in 18, 28 and 40 laps of Budapest
soft_compound = Compound(name="Soft", base_grip=1.985, initial_degradation_rate=0.00152, degradation_rate_change=0.000124)
medium_compound = Compound(name="Medium", base_grip=1.965, initial_degradation_rate=0.00101, degradation_rate_change=0.000047)
hard_compound = Compound(name="Hard", base_grip=1.935, initial_degradation_rate=0.00068, degradation_rate_change=0.0000236)
