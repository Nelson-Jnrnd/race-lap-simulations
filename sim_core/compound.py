class Compound:
    def __init__(self, name, base_grip, initial_degradation_rate, degradation_rate_change):
        '''
        Parameters
        ----------
        base_grip
            The friction coefficient of the new tire at its reference load. It goes above 1 for racing tires.
        initial_degradation_rate, degradation_rate_change
            The grip lost per unit of stress, and how much this loss grows with the stress. A fast lap of
        Budapest is about 6 units of stress.
        '''
        self.name = name
        self.base_grip = base_grip
        self.initial_degradation_rate = initial_degradation_rate
        self.degradation_rate_change = degradation_rate_change

# The degradation is an estimate: each tire loses about 6% of its grip in 18, 28 and 40 laps of Budapest
soft_compound = Compound(name="Soft", base_grip=1.99, initial_degradation_rate=0.00045, degradation_rate_change=0.00001)
medium_compound = Compound(name="Medium", base_grip=1.97, initial_degradation_rate=0.0003, degradation_rate_change=0.0000038)
hard_compound = Compound(name="Hard", base_grip=1.94, initial_degradation_rate=0.0002, degradation_rate_change=0.0000019)
