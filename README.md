# Race simulation
This repository simulates a race car and computes a realistic lap time, from a physics model of the engine, the aerodynamics, the tires and the brakes.

Two cars of `sim_core/presets.py` are adjusted on the telemetry of real pole laps. Only Budapest and Silverstone were used to adjust them. The other tracks check the model:

| Season | Track | Simulated lap | Real pole | Difference | Speed error along the lap |
| --- | --- | --- | --- | --- | --- |
| 2024 | Budapest (adjusted) | 1:15.3 | 1:15.2 | +0.1% | 8 km/h |
| 2024 | Silverstone (adjusted) | 1:25.6 | 1:25.8 | -0.3% | 7 km/h |
| 2024 | Suzuka | 1:26.7 | 1:28.2 | -1.7% | 9 km/h |
| 2024 | Spielberg | 1:05.8 | 1:04.3 | +2.3% | 12 km/h |
| 2026 | Budapest (adjusted) | 1:17.2 | 1:17.2 | -0.1% | 7 km/h |
| 2026 | Silverstone (adjusted) | 1:28.2 | 1:28.1 | +0.1% | 9 km/h |
| 2026 | Spielberg | 1:06.4 | 1:06.1 | +0.4% | 11 km/h |

On Catalunya with its old chicane, where there is no telemetry, the 2024 car does 1:15.0. The median pole of 2021 and 2022 is 1:17.7, so it is 3.5% too fast.

The speed error is the root mean square of the difference with the real speed. The point mass model used before had 14 to 21 km/h on the 2024 laps.

```python
from sim_core.lap import simulate_lap
from sim_core.presets import f1_car_2026
from sim_core.telemetry import load_track

lap = simulate_lap(f1_car_2026(), load_track('Budapest', 2026))
print(lap.time)
```

## Setup

```
pip install -r requirements-dev.txt
python -m pytest
```

The notebooks show each part of the model: `lap_sim` (full lap), `tracks_sim` (comparison with the real telemetry), `battery_sim` (movable wings and battery), `line_sim` (fastest line), `wing_sim` (wing level for each track), `car_sim` (straight line), `engine_sim`, `tire_sim` and `downforce_sim_new`. `python -m scripts.fit_car 2024` adjusts a car again, and `python -m scripts.optimize_line Budapest` finds the line of a track again (both need `scipy`).

## Application

```
python -m scripts.build_app
```

This opens a workshop in the browser, in French, where the simulation runs again at each change:

- **Atelier**: wings, power, downforce, drag, grip, mass and tires, with the whole lap, the load of each tire and a replay against another lap and the real pole.
- **Tour en 3D**: the lap seen from behind the car, on board, beside the track or from above, against another lap or the real pole, with the load of each tire and the forces. The track is flat.
- **Virages**: the speed and the time won or lost in each corner, against a lap kept as the reference. The 2024 and 2026 cars can be compared.
- **Trajectoire**: the racing line can be moved by hand.
- **Batterie**: where the 2026 car pushes and charges can be painted on the lap.
- **Vrais tours**: the simulated lap against the real pole.

`app/workshop.py` holds what the page asks to the simulation. It runs in the browser with [Pyodide](https://pyodide.org), so there is no server to install. `scripts/build_app.py` downloads Pyodide and [three.js](https://threejs.org) once, and writes the whole application in `build/app`, a folder that any web server can serve. It needs only the standard library of Python. The real laps shown in the application can't be used commercially (see `data/README.md`).

`simulate_lap(car, track, motor_plan=plan)` follows a plan of the electric motor made by hand.

## Track simulation

Taking track information gathered from GPS data in a project of TUMFTM to calculate and simulate forces acting on the vehicle.
Source of the data: https://github.com/TUMFTM/racetrack-database

We use the width of the track given in the data points in the racetrack database to recreate the left and right track limit lines.
![budapest_example](fig/budapest.svg)

Then we use the formula for the curvature of a curve at a particular point based on the radius of the circle that best approximates the curve at that point. The formula is used to calculate the curvature of the track at each point. The curvature could be then used to calculate the lateral forces acting on the vehicle.

## Lap simulation

The lap is solved in three steps on the racing line, in `sim_core/lap.py`:

1. **Corner speed.** In a corner of curvature $\kappa$, the tires must provide the lateral force $m v^2 \kappa$. The front and rear axles share it like the weight. The highest speed is the one where the first axle reaches its grip.
2. **Forward pass.** From the slowest corner, the car accelerates as much as the power, the drag and the remaining grip of the rear axle allow.
3. **Backward pass.** The car brakes early enough to reach each corner at its speed, with the remaining grip of the four tires.

Each axle shares its grip between turning and braking or accelerating:

$$
F_{long} \leq \sqrt{F_{grip}^2 - F_{lat}^2}
$$

The curvature is the mean one within 20 m of each point, because a car can't change its direction at once.

![speed](fig/budapest_speed.svg)

![telemetry](fig/budapest_telemetry.svg)

### Fastest line

The car follows the fastest line found by `scripts/optimize_line.py`. It starts from the least curved line of TUMFTM and moves it sideways, at a point every 20 m, as long as the lap time drops. The middle of the car can go up to the edge of the track, so half of the car may use the kerb. The GPS of the real pole laps shows about the same limit.

With the same car, this line is 1.6 to 3.2 s faster than the least curved one on the five first tracks. `load_track(name, season, line='raceline')` gives the old line.

![lines](fig/budapest_lines.svg)

### Load on each tire

The load of a tire comes from the weight, the downforce and the acceleration of the car (`Car.get_tire_loads`). With $h$ the height of the center of mass, $L$ the wheelbase and $t$ the distance between the left and right wheels:

$$
\Delta N_{front \to rear} = \frac{m \times a_{long} \times h}{L} \qquad \Delta N_{inside \to outside} = \frac{m \times a_{lat} \times h}{t}
$$

As the friction coefficient drops with the load, moving load from one tire to another costs grip. Each tire also wears on its own.

![tire_loads](fig/budapest_tire_loads.svg)

### Movable wings and battery

The wings open in the DRS zones in 2024, and on every straight of 250 m or more in 2026. They close where the car needs its grip to turn.

In 2026, a 350 kW motor helps the engine up to 290 km/h, then less and less until 345 km/h. The battery holds 4 MJ and starts the lap full. It is charged by the brakes, and by the engine when it gives more than the car can use. The simulation computes how much time one more Joule saves at each point of the lap, and uses the energy where it saves the most: at the exit of the corners.

![battery](fig/silverstone_battery.svg)

### Wing level

More wing gives more grip in the corners and more drag on the straights. `find_wing_level` in `sim_core/setup.py` tries many levels and gives the fastest one. Level 1 is the car adjusted on the telemetry. The level multiplies the downforce of both wings, and most of their drag grows with its square.

| Track (2024 car) | Fastest level | Level closest to the real speeds | Lap at level 1 | Lap at the fastest level | Real pole |
| --- | --- | --- | --- | --- | --- |
| Monza | 0.77 | 0.75 | 1:19.7 | 1:19.3 | 1:19.3 |
| Silverstone | 0.95 | 0.95 | 1:25.6 | 1:25.6 | 1:25.8 |
| Suzuka | 0.98 | 0.95 | 1:26.7 | 1:26.7 | 1:28.2 |
| Spielberg | 1.20 (the limit) | 1.15 | 1:05.8 | 1:05.7 | 1:04.3 |
| Budapest | 1.20 (the limit) | 1.05 | 1:15.3 | 1:14.6 | 1:15.2 |

![wing_levels](fig/wing_levels.svg)

```python
from sim_core.presets import f1_car_2024
from sim_core.setup import find_wing_level

level = find_wing_level(f1_car_2024, load_track('Monza', 2024))
car = f1_car_2024(wing_level=level)
```

The highest level, 1.2, is an assumption. Without it, Budapest would ask for 1.36, far above what the telemetry shows. The drag curve of the wings was chosen on Monza, so the good top speed there is not an independent check.

### Limits of the model

- The simulation is still too slow in some fast corners, mostly at Spielberg, and too fast in some hairpins.
- The fastest line of the simulation isn't closer to the GPS position of the real cars than the least curved one: both are about 2 to 3 m away on average, and the GPS itself has an error of a few meters. The lines were made for the 2024 car.
- The cars were adjusted with the same wings at Budapest and Silverstone, and the laps of the first table use these wings everywhere. The rest of the setup never changes.
- The dimensions of the car, its balance and the gaps between the compounds are estimates. For the 2026 car, other sets of values fit almost as well.
- The driver is perfect, the suspension doesn't move and the track is flat. In a quick test, the slopes alone change the lap of Suzuka by only 0.1 s.
- The plan for the battery is approximate: other plans can be about 0.1 s faster. Real drivers also charge the battery at the end of the straights more than the simulation does.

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
| 1.985 | 1.965 | 1.935 |

##### Load Sensitivity

A tire gives more grip under more load, but the friction coefficient drops. It is modelled by:

$$
\mu(N)=\mu_0 \times \left(\frac{N}{N_0}\right)^{-s}
$$

Where $\mu_0$ is the coefficient of the compound at the reference load $N_0$ (2000 N) and $s$ is the load sensitivity (0.21). The 2024 car reaches 5.6 g in the fastest corner of Silverstone and 5.8 g at Suzuka.

##### Tire Temperature

The tires wear faster away from 90 °C. The temperature is constant for now: it doesn't change with the driving, and it doesn't change the grip.

##### Tire Wear

As the tires wear, the grip decreases, slowly at first and then faster. The tires lose about 6% of their grip in 18 (soft), 28 (medium) and 40 (hard) laps of Budapest, and the rear left one the most. These rates are estimates.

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

We calculate $F$ the longitudinal forces on the car as $F_{wheel}-F_{d}$. $F_{wheel}$ can't exceed the grip of the rear tires, which grows when the load moves to the rear.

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


