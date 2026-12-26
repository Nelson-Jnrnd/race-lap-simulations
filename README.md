# Race simulation
This repository simulates a race car and computes a realistic lap time, from a physics model of the engine, the aerodynamics, the tires and the brakes.

With the F1-like car of `sim_core/presets.py`, the lap times are close to the real pole positions:

| Track | Simulated lap | Median pole | Difference |
| --- | --- | --- | --- |
| Budapest | 1:16.6 | 1:16.0 | +0.7% |
| Silverstone | 1:25.6 | 1:26.1 | -0.6% |
| Catalunya (with the chicane) | 1:16.9 | 1:17.7 | -1.0% |
| Suzuka | 1:25.8 | 1:28.8 | -3.4% |
| Spielberg | 1:04.8 | 1:04.4 | +0.7% |

The poles are the dry ones from 2021 to 2026 (see `data/README.md`). The tire grip was adjusted on Budapest only.

```python
from sim_core.lap import simulate_lap
from sim_core.presets import f1_car
from sim_core.track import Track

lap = simulate_lap(f1_car(), Track.from_csv('data/Budapest-raceline.csv'))
print(lap.time)
```

## Setup

```
pip install -r requirements-dev.txt
python -m pytest
```

The notebooks show each part of the model: `lap_sim` (full lap), `tracks_sim` (comparison with the real poles), `car_sim` (straight line), `engine_sim`, `tire_sim` and `downforce_sim_new`.

## Track simulation

Taking track information gathered from GPS data in a project of TUMFTM to calculate and simulate forces acting on the vehicle.
Source of the data: https://github.com/TUMFTM/racetrack-database

We use the width of the track given in the data points in the racetrack database to recreate the left and right track limit lines.
![budapest_example](fig/budapest.svg)

Then we use the formula for the curvature of a curve at a particular point based on the radius of the circle that best approximates the curve at that point. The formula is used to calculate the curvature of the track at each point. The curvature could be then used to calculate the lateral forces acting on the vehicle.

## Lap simulation

The lap is solved in three steps on the racing line, in `sim_core/lap.py`:

1. **Corner speed.** In a corner of curvature $\kappa$, the tires must provide the lateral force $m v^2 \kappa$. The highest speed is the one where this force equals the grip $\mu(N) \times N$, with the load $N = m g + D(v)$.
2. **Forward pass.** From the slowest corner, the car accelerates as much as the engine, the drag and the remaining grip allow.
3. **Backward pass.** The car brakes early enough to reach each corner at its speed.

The grip is shared between turning and braking or accelerating:

$$
F_{long} \leq \sqrt{(\mu(N) \times N)^2 - (m v^2 \kappa)^2}
$$

![speed](fig/budapest_speed.svg)

![telemetry](fig/budapest_telemetry.svg)

### Limits of the model

- The car is a point of mass: there is no weight transfer, no difference between the four tires and no suspension.
- The track is flat, and the car always follows the same racing line. In a quick test, the slopes alone change the lap of Suzuka by only 0.1 s, so they do not explain the gap there.
- The car data are estimates. The load sensitivity was chosen to keep the fast corners around 6 g or less.

## Car simulation
To calculate the speed at which the cars travel around the track somewhat realistically, we need a simplified physics engine for the car.

Should we separate the car performance for the simulation in parts we could have :

- Engine Power
- Weight
- Downforce
- Tire Grip
- Braking

### Characteristics

#### Power Unit

The engine, the main driving force of the car, will affect the acceleration and the top speed. Although both of those characteristic will rely on other factors such as the weight and the drag coefficient.

##### RPM

The engine's RPM is related to the car's speed, the current gear ratio, and the final drive ratio of the car's differential. The relationship can be expressed as:

$$
RPM=\frac{v\times R_g[i]\times R_d\times 60}{2\pi \times r_{wheel}}
$$

Where $v$ is the speed, $R_g$ is the ratio of the gear selected, $R_d$ is the ratio of the differential and $r_{wheel}$ is the radius of the wheels.

##### Torque Output

Engines have a specific torque curve, which is a graph of the engine's torque output at different RPMs. This curve can be used to determine the engine's force output at different speeds.

A quadratic function can represent this:

$$
T_{engine}(RPM)=a\times RPM^2+b\times RPM+c
$$

Where $a$, $b$ and $c$ are constant that define the torque curve. We can adjust them depending on the engine characteristics.

![torque_output](fig/engine_torque_curve.svg)

This is the example of a torque curve using the following formula. The parabolic nature of the function requires that we limit the rpms (5500 to 6000 for this example).  

##### Gear Ratio

The car has $N$ gears in it’s transmission, each multiplying the torque output by a specific amount. For exemple of a transmission with 6 gears we can have : 

$$
R_g=[3.5, 2.8, 2.1, 1.7, 1.3, 1]
$$

![performance_by_gear](fig/engine_performance_all_gear.svg)

Here is the simulated engine performance for a 700 kg car (drag ignored). The performances of the different gears seems to be working as intended.

##### Wheel Torque

The torque transferred to the wheels is the engine torque multiplied by the selected gear ratio and the differential ratio :

$$
T_{wheel}=T_{engine}\times R_g[i] \times R_d \times P_t
$$

Where $P_t$ is the throttle pressure between 0 and 1.

##### Wheel Force

Then, the force transferred from the wheel to the ground depends on the radius of the wheel : 

$$
F_{wheel}=\frac{T_{wheel}}{r_{wheel}}
$$

![wheel_force](fig/wheel_forces.svg)

This graph shows an example of the forces applied on the wheels over a 100 seconds acceleration.

#### Weight

More complex cars and stronger power units are usually heavier. The increased weight will make the car more “laggy” and decrease the rate at which it can both accelerate, decelerate and turn.

This will be modelled obviously as $w$, the weight of the car in kg.

#### Downforce

The force generated by the aerodynamic elements of the car. It is noted $D$ and is measured in Newton. The force generated by the aerodynamic elements increases with speed, we define $D$ as a polynomial function to represent cars that have better downforce at different ranges.

$$
D(v)=a\times v^2 + b\times v + c
$$

Where $a$, $b$ and $c$ are constants that define the aerodynamic profile of the car and $v$ is the speed.

- A car optimised for high-speed corners might have a higher *a* coefficient. While a car optimised for medium-speed corners might have a higher *b* coefficient.

#### Tire Grip

The tires have a certain amount of grip it can provide to the car before it starts slipping. This limits the car ability to accelerate, decelerate and turn.

It is noted $\mu$, the friction coefficient. It goes above 1 for racing tires. It can vary depending on factors such as tire compound, tire life, tire temperature, track surface etc.

##### Tire Compound



| Soft | Medium | Hard |
| --- | --- | --- |
| 1.99 | 1.97 | 1.94 |

##### Load Sensitivity

A tire gives more grip under more load, but the friction coefficient drops. It is modelled by:

$$
\mu(N)=\mu_0 \times \left(\frac{N}{N_0}\right)^{-s}
$$

Where $\mu_0$ is the coefficient of the compound at the reference load $N_0$ (8000 N on the four tires) and $s$ is the load sensitivity (0.15). Without it, the car reached 8 g in the fast corners of Silverstone. It now stays at 5.7 g.

##### Tire Temperature

The tires wear faster away from 90 °C. The temperature is constant for now: it doesn't change with the driving, and it doesn't change the grip.

##### Tire Wear

As the tires wear, the grip decreases, slowly at first and then faster. Each compound loses about 6% of its grip in 18 (soft), 28 (medium) and 40 (hard) laps of Budapest. These rates are estimates.

##### Others

TODO weather, track surface, …

#### Drag Force

Drag is the force opposing the motion of the car moving through the air. It affects the acceleration and the top speed. Noted $F_d$ it can be modelled by the equation :

$$
F_d=\frac{\rho \times A \times C_d \times v^2}{2}
$$

Where $\rho$ is the air density, $A$ is the size of the car geometry., $C_d$ is the drag coefficient and $v$ is the speed.

### Performance

#### Acceleration

The acceleration, noted $a$, is the rate at which the car’s speed increases. It's directly proportional to the forces applied to the car and inversely proportional to the car's weight.

$$
a=\frac{F}{w}
$$

We calculate $F$ the longitudinal forces on the car as $F_{wheel}-F_{d}$. $F_{wheel}$ can't exceed 60% of the grip, because only the rear wheels are driven.

#### Braking Performance

The force needed to stop a car is affected by it’s weight and the grip. Heavier cars require more force to stop, and cars with better grip can brake more effectively. The deceleration is:

$$
d=\frac{\min(F_{brake}, \mu(N) \times (w \times G + D)) + F_d}{w}
$$

Where $F_{brake}$ is the most force that the brakes can apply, $G$ is the gravitational acceleration (9.81) and $D$ is the downforce.

#### Grip Max Force
There is a maximum force that can be applied to a tire before it starts slipping. This value depends on the grip coefficient of the tire and the one of the surface the car is on.
It's given by :

$$
F_{friction}=μ\times F_{normal}
$$

$\mu$ is the coefficient of friction of the surface and $F_{normal}$ is the perpendicular force applied on the wheels (the weight of the car plus the downforce).
https://www.engineeringtoolbox.com/tractive-effort-d_1783.html

Here $\mu$ is the grip of the car, a combination of the grip allowed by the surface and the tires.


