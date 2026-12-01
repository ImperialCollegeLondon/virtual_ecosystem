---
jupytext:
  formats: md:myst
  text_representation:
    extension: .md
    format_name: myst
    format_version: 0.13
    jupytext_version: 1.19.7
kernelspec:
  display_name: Python 3 (ipykernel)
  language: python
  name: python3
language_info:
  codemirror_mode:
    name: ipython
    version: 3
  file_extension: .py
  mimetype: text/x-python
  name: python
  nbconvert_exporter: python
  pygments_lexer: ipython3
  version: 3.12
---

# The abiotic model

## Required variables

The tables below show the variables that are required to initialise the abiotic model
and then update it at each time step.

<!-- markdownlint-disable-next-line MD033-->
* <a
  href="../../using_the_ve/variables/variables.html?models=abiotic&roles=vars_required_for_init">Variables
  required to initialise the abiotic model.</a>

<!-- markdownlint-disable-next-line MD033-->
* <a
  href="../../using_the_ve/variables/variables.html?models=abiotic&roles=vars_required_for_update">Variables
  required to update the abiotic model.</a>

## Model overview

The abiotic model simulates the exchange of energy, water, and heat between the land
surface, vegetation canopy, soil, and atmosphere. These processes regulate
microclimate conditions that directly influence ecosystem dynamics.

To ensure numerical stability and capture sub-daily variability, the model operates on
a reconstructed **mean diurnal cycle**, derived from monthly mean input data.

## Temporal resolution strategy

### The mean diurnal cycle

Calculating abiotic processes at coarse temporal resolution (e.g. monthly) can introduce
numerical instability and obscure important sub-daily dynamics. To address this, the
model simulates a single representative (average) day for each month. From monthly mean
inputs, a full diurnal cycle is reconstructed, allowing processes to be resolved at
hourly time steps.

The resulting hourly values are then used to derive monthly means and ranges of state
variables required by other models.

The hourly records are also retained in the data object as variables with a ``_hourly``
suffix and a separate ``hour`` dimension, numbered from 0 to 23. These represent the
model's reconstructed day for the current update, not 24 additional simulation time
steps. Variables held constant during the hourly loop, including wind speed,
atmospheric pressure, atmospheric CO2, and absorbed longwave radiation, are not
duplicated across the hour dimension. The unsuffixed variables continue to contain the
existing update-interval means.

### Diurnal cycle reconstruction

Monthly mean climate variables at reference height above the canopy are converted into
hourly values over a 24-hour period using simplified, physically motivated assumptions.

**Air temperature** follows a sinusoidal diurnal cycle, with the timing of its maximum
determined from the daily solar geometry. The sine wave is scaled over the hourly
samples so that its maximum minus minimum equals the prescribed daily temperature range,
with the monthly mean at its midpoint.

**Incoming shortwave radiation** is distributed over daylight using the Liu and Jordan
hourly irradiation model evaluated by {cite:t}`tham_estimation_2010`. It uses the
sunset hour angle to define daylight and a solar-hour-angle profile to estimate each
hour's share of the daily total. The profile is sampled at hourly midpoints, clipped to
non-negative values, and normalised before distributing the monthly mean shortwave
absorption across hours, layers, and grid cells. Thus, for days with daylight, the
hourly values preserve the input daily mean when averaged over 24 hours.
**Incoming longwave radiation** is assumed to be constant throughout the day.

```{note}
Daylength is calculated from latitude and an approximate solar declination for the
midpoint of each month, using the standard sunset-hour-angle relationship. Sunrise and
sunset are symmetric around local solar noon. Polar day and polar night are handled
explicitly; there is no 6-to-18-hour daylength clamp. Solar noon is assumed to be
12:00, without longitude or time-zone corrections.

The mean latitude of the grid has to be provided to the model configuration. In the
future, this will be determined internally from the input model data projection and
extent.
```

**Relative humidity** is computed assuming constant atmospheric vapour pressure.
Saturation vapour pressure depends on temperature, actual vapour pressure is derived
from monthly mean humidity, and hourly humidity is computed from their ratio. Values are
constrained between 0 and 100%.

**Evapotranspiration** and **soil evaporation** are distributed using the same
normalised daylight profile as shortwave radiation. In polar night, the profile is zero,
so these hourly fluxes are zero.

### Numerical workflow

At each Virtual Ecosystem model time step, a sequence of steps is executed as
illustrated in {numref}`abiotic_workflow`.

:::{figure} ../../_static/images/abiotic_workflow.svg
:name: abiotic_workflow
:alt: Abiotic workflow
:class: bg-primary
:width: 600px

Numerical workflow of the abiotic model, starting with initialisation (yellow), followed
by 24 runs of the hourly loop (green), and closed with post-processing (blue).
Static variables are variables that are updated by the abiotic model but held
constant during the diurnal cycle. This currently includes atmospheric pressure and
$\ce{CO2}$ and the wind profiles.
State variables refer to all variables that are updated hourly by the abiotic model.
This includes vertical profiles of air temperature, relative humidity, soil temperature,
and energy fluxes, for full list see [list of updated variables](#updated-variables).
canopy and air temperature are solved in an iterative loop until both variables
converge. If no convergence is reached, the last best guess is returned.
The aggregation step at the end returns mean values of the representative day.
:::

## Energy balance framework

The exchange of energy between the Earth's surface or canopy and the surrounding
atmosphere involves five important categories of processes:

* *Absorption* and *emission* of electromagnetic radiation by the surface/canopy
* *Thermal conduction* of heat energy within the ground
* *Turbulent transfer* of heat energy towards or away from the surface within the
  atmosphere
* *Evaporation*, *transpiration*, and *condensation* of water
* *Primary productivity*

Each of these processes can be associated with an energy flux density, which is the rate
of transfer of energy normal to a surface of unit area (in $\mathrm{W\,m^{-2}}$).

The energy balance of a surface layer of finite depth and unit horizontal area can be
written as:

$$\frac{dQ}{dt} = R_N - G - H - L_v E - PP$$

where each term is later expanded for the [canopy](#canopy-energy-balance), and
[soil surface](#soil-energy-balance).

**Variable definitions:**

$Q$:
Total heat energy stored in the surface layer.

$R_N$:
Net surface irradiance (commonly referred to as the net radiation). It
represents the gain of energy by the surface from radiation. It is a positive number
when it is towards the surface. This includes long- and shortwave radiation.

$G$:
Ground Heat Flux. It is the loss of energy by heat conduction through the
lower boundary. It is a positive number when it is directed away from the surface into
ground. The value at the surface is denoted $G_{0}$.

$H$:
Sensible Heat Flux. It represents the loss of energy by the
surface by heat transfer to the atmosphere. It is positive when directed
away from the surface into the atmosphere.

$L_v E$:
Latent Heat Flux. It represents a loss of energy from the
surface due to evaporation and/or transpiration. ($L_v$ is the specific latent heat
of evaporation,
units $\mathrm{J\,kg^{-1}}$ and E is the evaporation rate, with units
$\mathrm{kg\,m^{-2}\,s^{-1}}$).

$PP$:
Primary productivity, represents the energy that plants use to photosynthesize.

## Radiative forcing

### Net radiation

The net radiation $R_N$ ($\mathrm{W\,m^{-2}}$) at the leaf or soil surface is
calculated as:

$$R_N = S_0 \cdot (1 - \alpha) + LW_{down} - \epsilon_{s} \sigma T^{4}$$

where:

$S_0$:
Incoming shortwave radiation ($\mathrm{W\,m^{-2}}$)

$\alpha$:
Surface albedo, the fraction of shortwave radiation reflected (–)

$LW_{down}$:
Incoming longwave radiation ($\mathrm{W\,m^{-2}}$)

$\epsilon_s$:
Surface emissivity, the efficiency of longwave radiation emission (–)

$\sigma$:
Stefan–Boltzmann constant ($5.67 \times 10^{-8}\,\mathrm{W\,m^{-2}\,K^{-4}}$)

$T$:
Surface temperature (°C)

Shortwave radiation $S_0$ and longwave radiation $LW_{down}$ are progressively
attenuated through the canopy, as leaves absorb a portion of the incoming radiation.
We account for the fact that some of the absorbed shortwave radiation is used by the
plants to photosyntheses and is therefore not available for the generation of heat
fluxes.

The plants model provides light use efficiency (LUE) in grams of carbon fixed per mole
of photons. The abiotic model converts absorbed broadband shortwave radiation to photon
flux using ``dsr_to_ppfd`` (default 2.04 $\mu$mol photons J$^{-1}$ of broadband
shortwave), the same broadband-shortwave-to-PPFD conversion used by the plant model.
It then converts the LUE-based carbon assimilation to chemical energy using
``photosynthetic_energy_content_of_carbon`` (default 39,000 J gC$^{-1}$). This
photosynthetic energy is subtracted from absorbed PAR when calculating the energy
available for heat in the canopy energy balance. Missing or non-estimable LUE in other
layers contributes no photosynthetic energy.

```{Note}
In the future, we aim to implement a more advance radiative transfer scheme, including:
- the effects of topography on sun angle, and
- the contribution of diffuse radiation.
```

## Canopy processes

### Canopy energy balance

Given that the time increments of the model are one hour,
we can assume that below-canopy heat and vapour exchange attain steady state and heat
storage in the canopy does not need to be simulated explicitly
{cite:p}`maclean_microclimc_2021`.

Under steady-state, the balance equation $\frac{dQ}{dt}$ for the leaves in each canopy
layer is as follows:

```{math}
    & \frac{dQ}{dt} \\
    & = R_N - H_l - L_v E_l - PP\\
    & = R_{\text{abs}} - \epsilon_{l} \sigma T_{l}^{4} -
    \frac{\rho_a c_p}{r_a}(T_{l} - T_{a})
    - L_v g_{v} \frac {e_{l} - e_{a}}{p_{a}} - PP\\
    & = 0
```

where:

$R_{\text{abs}}$:
Shortwave and longwave radiation absorbed by the canopy ($\mathrm{W\,m^{-2}}$)

$R_{\text{em}}$:
Emitted longwave radiation from the canopy ($\mathrm{W\,m^{-2}}$)

$H_{l}$:
Sensible heat flux from the canopy to the air ($\mathrm{W\,m^{-2}}$)

$L_v E_{l}$:
Latent heat flux associated with transpiration from the canopy to the air
($\mathrm{W\,m^{-2}}$)

$\epsilon_{l}$:
Emissivity of the leaf (-), typically close to 1

$\sigma$:
Stefan–Boltzmann constant ($5.67 \times 10^{-8}\,\mathrm{W\,m^{-2}\,K^{-4}}$)

$T_{l}$:
Temperature of the leaf (°C)

$T_{a}$:
Temperature of the air surrounding the leaf (°C)

$L_v$:
Latent heat of vapourisation of water ($\mathrm{kJ\,kg^{-1}}$)

$e_{l}$:
Effective vapour pressure of the leaf (kPa)

$e_{a}$:
Vapour pressure of air (kPa)

$p_{a}$:
Atmospheric pressure (kPa)

$g_{v}$:
Conductance for vapour loss from the leaves ($\mathrm{mol\,m^{-2}\,s^{-1}}$) as a
function of the stomatal conductance $g_{c}$ ($\mathrm{s\,m^{-1}}$)

$PP$:
Primary productivity, represents the energy that plants use to photosynthesize

### Temperature solution

A challenge in solving the canopy energy balance is the strong nonlinear dependence of
radiative and turbulent fluxes on leaf temperature. In particular, emitted longwave
radiation scales with the fourth power of temperature, while sensible heat flux depends
linearly on the temperature difference between the canopy and the surrounding air.

To solve for the leaf temperature that satisfies the energy balance

```{math}
\frac{dQ}{dt}=0,
```

we apply a secant method, a derivative-free root-finding approach. This avoids the need
to explicitly evaluate the derivative of the energy balance (as in Newton method) while
retaining fast convergence.

However, canopy and air temperatures are coupled through the sensible heat flux, so the
leaf temperature cannot be solved fully independently of the surrounding air
temperature. We therefore use a two-level iterative solution. For a given estimate of
air temperature, the secant method is used to solve for the canopy temperature that
satisfies the energy balance. The air temperature is then updated from the resulting
sensible heat flux. This procedure is repeated until successive estimates of both canopy
and air temperature change by less than a prescribed tolerance.

### Air-canopy temperature coupling

After each canopy temperature solve, the air temperature in the
adjacent canopy layer is updated to reflect its coupling with the leaf temperature
following {cite:t}`bonan_climate_2019`:

The sensible heat flux between canopy and air is

$$H = \frac{\rho_{a} c_{p}}{r_{a}}(T_{l} - T_{a})$$

and the air temperature evolves as

$$T_{a}^{\text{new}} = T_{a}^{\text{old}} + \frac{H}{\rho_{a} c_{p} z}$$

where:

$T_a$:
Air temperature, (°C)

$z$:
Thickness of the air layer we are updating, (m)

This update is part of the outer coupling iteration: canopy temperature is solved for
fixed air temperature, air temperature is then updated from the canopy sensible heat
flux, and the process is repeated until both variables converge.

The surface air temperature is diagnosed separately from the soil and canopy-bottom
conductances and temperatures, assuming equilibrium between the soil and canopy
fluxes. This is necessary because the surface layer is too thin to be updated based
on fluxes over a 1-hour timestep, and a purely flux-based update would produce
unrealistic surface air temperatures.

Finally, we consider vertical mixing between all vegetation layers and heat is
transferred to the air above the canopy.

```{note}
Advection of heat above the canopy is currently not implemented. For time intervals
$\geq 1 \text{ h}$, excess heat is assumed to be removed locally, and horizontal heat
transfer is not considered.
```

## Soil processes

### Soil energy balance

The energy balance at the soil surface is solved by partitioning net radiation $R_N$
into different fluxes.

The **sensible heat flux** from the soil surface is given by:

$$H_{s} = \frac {\rho_{a} c_{p} (T_{s} - T_{a})}{r_{a}}$$

where:

$T_s$:
Soil surface temperature (°C)

$T_a$:
Air temperature in the bottom atmospheric layer (°C)

$r_a$:
Aerodynamic resistance of the soil surface ($\mathrm{s\,m^{-1}}$)

$\rho_{a}$:
Air density ($\mathrm{kg\,m^{-3}}$)

$c_{p}$:
Specific heat capacity of air at constant pressure ($\mathrm{J\,kg^{-1}\,K^{-1}}$)

The aerodynamic resistance of the soil surface is given by
{cite:p}`barton_parameterization_1979`:

$$r_{a} = \frac{1}{C_{E} u}$$

where:

$u$:
Horizontal wind speed at the bottom air layer ($\mathrm{m\,s^{-1}}$)

$C_E$:
Drag coefficient for evaporation (–)

The **latent heat flux** is derived by conversion of surface evaporation as
calculated by the hydrology model.

The **ground heat flux** is calculated as the residual of the energy balance at the
soil surface:

$$G = R_N - H_s - L_v E_s$$

Here, $G$ is positive downward into the soil. $H_s$ and $L_v E_s$ are positive when
heat is transferred away from the soil surface to the air or through evaporation,
respectively. The absorbed radiation term includes the longwave radiation absorbed by
the soil surface; no separate understorey conductive-heat term is applied here.
In the model's reported sensible- and latent-heat-flux arrays, these outward fluxes are
stored as negative values; the positive outward magnitudes are used in this residual.

### Soil temperature update

After the energy fluxes at the land surface have been partitioned, we simulate how heat
is transported vertically through the soil profile by updating the temperature of each
soil layer over time. This is done using an explicit finite-volume approach to the
one-dimensional heat-conduction equation. Moisture influences temperature evolution
through both the soil volumetric heat capacity and thermal conductivity.

The **soil volumetric heat capacity** $C_{\mathrm{vol}}$ ($\mathrm{J,m^{-3},K^{-1}}$)
determines how much energy is required to change soil temperature and is represented as:

$$C_{\mathrm{vol}}=\rho_b c_s + \theta\rho_w c_w$$

where:

$\rho_b$: Dry soil bulk density ($\mathrm{kg,m^{-3}}$)

$c_s$: Specific heat capacity of soil solids ($\mathrm{J,kg^{-1},K^{-1}}$)

$\theta$: Volumetric soil moisture ($\mathrm{m^{3},m^{-3}}$)

$\rho_w$: Water density ($\mathrm{kg,m^{-3}}$)

$c_w$: Specific heat capacity of water ($\mathrm{J,kg^{-1},K^{-1}}$)

The heat capacity of soil air is neglected.

The **soil thermal conductivity** $k_s$ ($\mathrm{W,m^{-1},K^{-1}}$) is estimated
following a Johansen-style unfrozen-soil parameterisation
{cite:p}`johansen_thermal_1977`, using the Kersten number $K_{e}$, which scales
between the dry ($k_\mathrm{dry}$) and saturated ($k_\mathrm{sat}$)
conductivity limits.

The saturated volumetric water content ($\theta_{s}$) is taken equal to the porosity and
the degree of saturation ($S_r$) is:

$$S_r = \operatorname{clip}\left(\frac{\theta}{\theta_s},0,1\right), \quad \theta_s>0$$

The Kersten number $K_{e}$ depends on soil texture:

```{math}
    K_{e} =
    \begin{cases}
        \kappa \log_{10}(S_r) + 1, & \text{coarse-textured soils} \\
        \log_{10}(S_r) + 1,        & \text{fine-textured soils}
    \end{cases}
```

where $\kappa$ is the ``coarse_kersten_factor`` parameter.
{cite:t}`johansen_thermal_1977` gives $\kappa = 0.7$ for coarse mineral soils.

Thermal conductivity is then obtained by linear interpolation between the
dry and saturated limits:

```{math}
k_s = K_e \left( k_\mathrm{sat} - k_\mathrm{dry} \right)
+ k_\mathrm{dry}
```

```{note}
This formulation is for unfrozen mineral soils. As an implementation modification,
$K_e$ is set to zero for $S_r \leq 0.1$ and clipped to $[0,1]$. This cutoff can cause a
discontinuity for coarse-textured soils at $S_r=0.1$.
```

#### Temperature update scheme

Let $T_i^t$ represent the temperature (°C) of soil layer $i$ at time $t$.
The soil column is
discretized into $n$ layers of thickness $\Delta z_i$ (m), and time advances in steps
of $\Delta t$ (s). Heat fluxes at interfaces are positive downward. The one-dimensional
heat equation that the scheme discretizes is:

```{math}
C_{\mathrm{vol}}\frac{\partial T}{\partial t} =
\frac{\partial}{\partial z}\left(k_s\frac{\partial T}{\partial z}\right)
```

It combines Fourier's law (heat flows from warmer to cooler regions, opposite to the
temperature gradient) with conservation of energy; see the standard heat-transfer
derivation in
{cite:t}`incropera_fundamentals_2007`. Between the centres of adjacent layers $i$ and
$i+1$, the conductive heat flux is:

```{math}
q_{i+1/2} =
- \frac{T_{i+1}^t - T_i^t}
{\frac{\Delta z_i}{2k_{s,i}} + \frac{\Delta z_{i+1}}{2k_{s,i+1}}}
```

The denominator is the sum of the half-layer thermal resistances. It allows adjacent
layers to have different thicknesses and conductivities. The same interface flux is
used in the update for both neighbouring layers:

```{math}
T_i^{t+\Delta t} = T_i^t +
\frac{\Delta t}{C_{\mathrm{vol},i}\Delta z_i}
\left(q_{i-1/2} - q_{i+1/2}\right)
```

At the upper boundary, $q_{-1/2}=G$ is the ground heat flux into the soil. At the lower
boundary, $q_{n-1/2}=0$, so no heat crosses the base of the soil profile. Consequently,
internal fluxes cancel when the layer heat changes are summed: the only net change in
column heat is the energy supplied at the surface. This shared-flux finite-volume
formulation conserves energy between neighbouring layers.

All interface fluxes are calculated from the temperature profile at the previous
substep, with soil properties held fixed during that substep, so this is an explicit
update. The substep is limited using

```{math}
\Delta t_{\mathrm{sub}} \leq
\frac{1}{2}\min_i
\left(
\frac{C_{\mathrm{vol},i}\Delta z_i}
{\sum_j G_{ij}}
\right)
```

where $G_{ij}$ is the conductance per unit area between layers $i$ and $j$:

```{math}
G_{ij} =
\left(
\frac{\Delta z_i}{2k_{s,i}} +
\frac{\Delta z_j}{2k_{s,j}}
\right)^{-1}
```

Its units are $\mathrm{W\,m^{-2}\,K^{-1}}$. The factor of $1/2$ is an additional
conservative stability margin; without it, the positivity limit is approximately
$\Delta t \leq \min_i(C_{\mathrm{vol},i}\Delta z_i/\sum_jG_{ij})$. The implementation
automatically subcycles longer timesteps when needed.

In simple terms, heat flows from a warmer layer into a cooler neighbour, spreading
surface heating down the soil. Because the current lower boundary does not allow heat
out of the modeled column, this prevents heat from accumulating only in the top layer,
but does not remove net energy from the whole soil profile. Longer simulations with a
persistent net energy imbalance would need a deeper soil column or a specified
deep-soil temperature boundary.

## Atmospheric moisture

Evapotranspiration and soil evaporation are initially provided in millimetres of water
depth. These values are converted to a mass of water per unit volume of air
($\mathrm{kg\, m^{-3}}$) then added to the relevant atmospheric
layers: canopy evapotranspiration is distributed across the layers surrounding the
vegetation, while soil evaporation is added to the lowest layer near the surface.

Using the updated water mass, specific humidity is recalculated for each layer by
dividing the total water mass by the volume of air in that layer. Then, the new specific
humidity is vertically mixed between layers and ventilated at the top of the canopy to
make sure that water does not accumulate unrealistcally in the canopy but stays connected
to the atmosphere above. To maintain physical realism, additional redistribution steps
are taken where necessary until all layers in the canopy are within realistic bounds.
The resulting change in specific humidity is then used to compute the new vapour pressure
, relative humidity, and vapour pressure deficit. Access water is allocated to
condensation which is added to the surface precipitation in the next time step.

```{note}
Advection of water above the canopy is currently not implemented as everything is
removed with time interval >= 1h and horizontal transfer is not considered.
```

## Turbulence and wind

The wind profile determines the exchange of heat, water, and $\ce{CO_{2}}$ between soil
and atmosphere below the canopy as well as the exchange with the atmosphere above the
canopy. The wind speed above the canopy is provided as an input to the model at each
time step.

This section describes the implementation of wind profiles within the canopy, friction
velocity, aerodynamic resistance, vertical mixing rates, and ventilation rate used to
model turbulent mixing with air above the canopy.

The **zero-plane displacement height** $d$ (m) is a concept used in micrometeorology to
describe the flow of air near the ground or over surfaces like a forest canopy or crops.
It represents the height above the actual ground where the wind speed is theoretically
reduced to zero due to the obstruction caused by the roughness elements (like trees
or buildings).

$d$ is estimated as a function of canopy height $h_{c}$ (m), leaf area index $LAI$
 $\mathrm{m\,m^{-1}}$, and a scaling parameter $\beta_{d}$ after
 {cite:t}`maclean_microclimc_2021`:

```{math}
d = h_c \left( 1 - \frac{1 - \exp\left(-\sqrt{\beta_d \cdot \text{LAI}}\,\right)}
{\sqrt{\beta_d \cdot \text{LAI}}} \right)
```

This ensures $d \to 0$ in the absence of vegetation and approaches a fraction of
canopy height in dense vegetation.

The **roughness length** $z_0$ (m) determines the height above the ground where the wind
speed theoretically becomes zero under neutral atmospheric conditions. It is influenced
by the drag imposed by both the substrate and the vegetation canopy. The roughness
length is computed as (after {cite:t}`maclean_microclimc_2021`):

$$z_{m} = (h_c − d) exp⁡(−\kappa \frac{1}{R} − C_d)$$

with

$$R = \sqrt{C_s + \frac{C_r LAI}{2}}$$

where $C_{s}$ is the substrate surface roughness length, $C_{r}$ is the roughness
element (vegetation) drag coefficient, $C_{d}$ is the roughness sublayer depth parameter,
$\kappa$ is the von Karman constant, and $LAI$ is the leaf area index
($\mathrm{m\,m^{-1}}$).

The **wind speed** ($\mathrm{m\,s^{-1}}$) at any height $z$ (m) is computed using the
logarithmic wind profile under neutral conditions (based on
{cite:t}`holmes_wind_2019`):

```{math}
u(z) = u_{\text{ref}} \cdot \frac{\ln\left( \frac{z - d}{z_0} \right)}
{\ln\left( \frac{z_{\text{ref}} - d}{z_0} \right)}
```

where $u(z)$ is wind speed at height $z$, $u_{\text{ref}}$ is reference wind speed at
height $z_{\text{ref}}$, $d$ is the zero-plane displacement height, $z_{m}$ is the
roughness length.

Minimum wind speed is enforced below the canopy to avoid unrealistically low turbulent
transport.

**Friction velocity** $u_{*}$ ($\mathrm{m\,s^{-1}}$) quantifies the shear stress
imposed by wind near the surface and is calculated from the wind speed profile
(based on {cite:t}`holmes_wind_2019`):

$$u_* = \frac{\kappa \cdot u(z)}{\ln\left( \frac{z - d}{z_0} \right)}$$

Friction velocity is used to estimate turbulence strength and mixing coefficients.

The **aerodynamic resistance** $r_a$ ($\mathrm{s\,m^{-1}}$) quantifies the resistance to
vertical transfer of scalars (heat, water vapour) between surface and air
(based on {cite:t}`jansson_coupled_2004`):

```{math}
r_a = \frac{1}{g_a} = \frac{\left[ \ln\left( \frac{z - d}{z_0} \right) \right]^2}
{\kappa^2 \cdot u(z)}
```

Separate values are computed for:

* Canopy resistance, using wind speeds within the canopy layer.
* Soil resistance, passed as an external input from the hydrology model.

```{note}
We currently distinguish between daytime and night time values or aerodynamic resistance
. The calculation above are true for daytime conditions; during nighttime, values are
set to a constant value which can be defined in the model configuration. This will be
updated once the nighttime wind speed can be calculated reliably.
```

The **eddy diffusivity** or **turbulent mixing coefficients** for heat ($k_H$) and
momentum ($k_M$) ($\mathrm{m^{2}\,s^{-1}}$) are used to mix water and energy in the
canopy. Inside the canopy, turbulence is strongly damped by vegetation drag, and a
simple linear profile like used for the top of the canopy like
$k_{H,M} = \kappa u^{*}(z-d)$ {cite:p}`raupach_coherent_1996`
does not match observed eddy diffusivity well. Instead, empirical profiles based on
measurements are used, and these often take parabolic or other non-linear forms like:

$$k_{H,M}(z)=\kappa u^{*}z(1-zh)^{2}$$

where $\kappa$ is the von Karman constant (dimensionless), $u_{*}$ is
the friction velocity ($\mathrm{m\,s^{-1}}$), $z$ is the height (m) for which
coefficients are calculated, and $h_c$ is the canopy height (m).

This particular form goes to zero at both z=0 and z=h and peaks somewhere within the
canopy.

The **ventilation rate** $v$ represents the rate of air exchange above the
canopy and is defined as (after {cite:t}`wolfe_forest_2011`):

$$v = \frac{1}{r_a \cdot h}$$

Where $r_a$ is the aerodynamic resistance from the top canopy layer and $h$ is the
vertical scale of exchange, or characteristic height, here canopy height (m).

This rate is used to estimate convective removal of heat and water vapour from the
canopy.

## Snow and ice (design note)

```{note}
This section is a design note; snow and freezing processes are currently not
implemented.
```

To run the Virtual Ecosystem in seasonal environments, we need to introduce a set of
processes that allow for below zero degree conditions. This includes effects on both
microclimate and hydrology. For clarity, the full set of processes is described here
although some processes will be implemented in the hydrology model.

First, the snow submodule needs to include a minimum set of **above-ground processes**
so that snow and below zero temperatures affect precipitation phase (rain vs snow),
water storage at the surface, melting, surface roughness and wind
profiles, surface albedo and absorbed shortwave radiation, surface energy
partitioning, and hydrologic liquid-water input from melted snow.

Most snow models use a multi-layer approach with snow accumulating at the top, becoming
more compact and dark as it ages (leading to albedo changes), and melting from the lower
layers (e.g. {cite:t}`maclean_ecologist_2026`, {cite:t}`jennings_spatial_2018`,
{cite:t}`kearney_how_2020`).
For simplicity, the first version of our snow model uses a single layer approach. This
layer will cover the current surface layer so that the effects of surface vegetation
on the energy balance are reduced. Note: the precise treatment of sub-canopy snow
interception and surface vegetation masking is not yet finalised.

Workflow:

Hydrology model runs snow mass balance:

* Partition precipitation into $P_{r}$​ and $P_{s}$
* Update snow mass balance $\Delta S$
* Update snow density $\rho_{s}$​ and depth $D_{s}$
* Calculate melt $M$ and rain-on-snow melt $M_{r}$​
* Pass liquid water to surface water store

Abiotic model runs snow energy balance:

* Adjust canopy structure for snow burial
* Solve snow surface energy balance for $T_{s}$​
* Calculate conductive flux $G$ to soil
* Update soil temperature profile
* Pass sublimation flux $E$ back to atmosphere

The second step is a frozen-soil module that uses snow cover to alter
**below-ground** conditions and processes, including soil thermal conditions,
infiltration and runoff, soil evaporation, and plant uptake when soils are frozen.
This part will be described in more detail in
[M2.1.1](https://github.com/ImperialCollegeLondon/virtual_ecosystem/issues/1715).

```{admonition} Warm climate behaviour
No configuration flags are required to enable or disable snow processes. Instead, snow
dynamics emerge naturally from air temperature: when temperatures remain above freezing,
the snowfall fraction $f_{s}=0$, no snow water equivalent accumulates ($S=0$), and snow
depth $D_{s}=0$ throughout. Under these conditions, all snow-related terms disappear
from the energy balance and hydrology equations, and the model behaviour is identical to
the pre-snow implementation. Snow processes activate automatically whenever subfreezing
temperatures occur, and are entirely absent in warm-climate simulations without any code
changes or configuration.
```

### Snow mass balance

The **snow mass balance** will be introduced in the `hydrology` model at the start of
the daily loop. The first step is to partition total precipitation ($P$, $\mathrm{mm}$)
into rainfall ($P_{r}$) and snow ($P_{s}$)

$$P_{s} = f_{s} P, \qquad  P_{r} = (1-f_{S})P$$

where $f_{s}$ is the fraction of snow, expressed as a function of air temperature
($T_{a}$):

$$
f_{s} =
\begin{cases}
1 & T_{a} \leq T_{s}\\
0 & T_{a} \geq T_{r}\\
\frac{T_{r}-T_{a}}{T_{r}-T_{s}} & T_{s} < T_{a} < T_{r}
\end{cases}
$$

where $T_{s} = 0\,^{\circ}\mathrm{C}$ is the temperature below which all precipitation
falls as snow, and $T_{r} = 2\,^{\circ}\mathrm{C}$ is the temperature above which all
precipitation falls as rain {cite:p}`jennings_spatial_2018`. Between these thresholds,
precipitation is partitioned linearly.

The rainfall fraction $P_{r}$ is treated as "normal" precipitation input by the hydrology
model. The snow fraction $P_{s}$ accumulates at the surface as snow water equivalent
($S$, $\mathrm{mm}$) in a single layer.

The change in snow water equivalent is calculated at each daily timestep as:

$$\Delta S = P_{s} - M - E - M_{r}$$

$M$ is melt from the snow layer, $E$ is sublimation (positive upward only),
and $M_{r}$ is rain-induced melt (all in $\mathrm{mm}$)
({cite:t}`anderson_apoint_1976`, {cite:t}`kearney_how_2020`,
{cite:t}`maclean_ecologist_2026`).

#### Snow melt and Sublimation

Melt is calculated from the energy available to warm the snowpack to $0\,^{\circ}\mathrm{C}$,
expressed as a fraction of the latent heat required for phase change.
Temperature-driven melt is calculated as:

$$M = \min \left(S, \frac{c_{ice} \max(T_{s}, 0)}{L_{f}} S \right)$$

where $c_{ice}$ ($\mathrm{J\,kg^{-1}, K^{-1}}$) is the heat capacity of ice, and $L_{f}$
($\mathrm{J\,kg^{-1}}$) is the latent heat of fusion of ice. The $⁡min$ operator ensures
that melt cannot exceed the available snow water equivalent.

The snowmelt generated by rainfall is calculated as:

$$M_{r} = k_{r}T_{a}P_{r}$$

with $k_{r} = 0.0125$ {cite:p}`kearney_how_2020`.

Sublimation follows the rain-driven melt approach using an empirical sublimation rate.
We currently consider only positive values towards the atmosphere.

#### Snow depth and density

The snow depth ($D_{s}$, $\mathrm{m}$) is defined as the ratio between snow water
equivalent and snow density:

$$D_{s} = \frac{S}{\rho_{s}}$$

Snow density ($\rho_{s}$, $\mathrm{kg\,m^{-3}}$) is calculated as a function of snow
depth and snow age following {cite:t}`maclean_ecologist_2026`:

$$\rho_{s} = (\rho_{max} - \rho_{0})(1-\exp(-k_{d} D_{s} -k_{a}t_{s}))+\rho_0$$

Here $\rho_0$​ is the density of freshly fallen snow and $\rho_max$​ is the maximum
density the snowpack can reach (both in $\mathrm{kg\,m^{-3}}$). The coefficients
$k_d$ ​($\mathrm{m^{-1}}$) and $k_a$​ ($\mathrm{day^{-1}}$) capture the compaction of
snow under its own weight and through gradual metamorphism over time, and $t_{s}$​ is
snow age in days {cite:p}`sturm_estimating_2010`. {cite:t}`maclean_ecologist_2026`
provide parameter values for several snow climate classes in their supplementary
materials.

```{note}
$\rho{s}$​ depends on $D_{s}$​, which itself depends on $\rho{s}$​. This
circularity is resolved by using the snow depth from the previous timestep when
computing density at each new timestep.
```

#### Hydrology outputs

The liquid water generated from snowmelt ($M + M_{r}​$) is added to the surface water
variable, from which the hydrology model proceeds unchanged as described in the
documentation.

The sublimation flux ($E$) will be accumulated and added to the lowest atmospheric
layer in the next call of the abiotic model, depending on its sign.

The following additional variables will be produced and added to `data`:

* snow fraction of precipitation, (mm)
* liquid water fraction of precipitation, (mm)
* snow water equivalent, (mm)
* snow height, (m)
* snow density, ($\mathrm{kg\,m^{-3}}$)
* snow melt from energy balance, (mm)
* snow melt from rainfall, (mm)

### Snow energy balance

The snow surface temperature is obtained by solving the surface energy balance, using
the same framework applied to vegetated surfaces described above. The implementation
follows {cite:t}`kearney_how_2020` and {cite:t}`maclean_ecologist_2026`, building on
{cite:t}`anderson_apoint_1976`. The net energy flux at the snow surface determines both
the snow surface temperature and the conductive heat flux into the soil below. For this
to be initiated, snow has to be present when the abiotic model is called, so there needs
to be a boolean indicator implemented.

**Shortwave radiation** absorbed at the snow surface is determined by snow albedo
($\alpha_s$; between 0 and 0.97​), which declines as the snowpack ages due to grain
metamorphism and deposition of debris. Snow albedo is expressed as a function of snow
age ($t_{s}$, here in days):

$$\alpha_{s} = \frac{-9.8740 \ln(t_{s}) + 78.3434}{100}$$

following regressions derived from {cite:t}`anderson_apoint_1976`. Fresh snow is highly
reflective ($\alpha_{s} = 0.8-0.9$), and albedo decreases progressively with age. This has
a strong influence on the surface energy balance and therefore on melt rates.

**Longwave emission** from the snow surface assumes a fixed emissivity of
$\epsilon = 0.99$, such that emitted longwave radiation ($R_{em,s}, \mathrm{W\,m^{-2}}$)
is:

$$R_{em,s}=\epsilon \sigma T_{s}^{4}$$

where $\sigma$ is the Stefan-Boltzmann constant and $T_{s}$​ is snow surface temperature
($K$). Incoming longwave radiation from the canopy and atmosphere above is calculated as
for other surfaces.

**Sensible heat** exchange between the snow surface and the air above is calculated using
the same aerodynamic resistance formulation as for other surfaces in the model. However,
the roughness length and zero-plane displacement height are adjusted to account for the
presence of snow.

Where snow depth ($D_{s}$​) is less than canopy height ($h_{c}$), the exposed canopy
height is reduced to $h_{c}-D_{s}$​, and leaf area index is scaled proportionally. The
zero-plane displacement height ($d, \mathrm{m}$) and roughness length for momentum
($z_{m}, \mathrm{m}$​) are then recalculated for the reduced canopy following the standard
formulations described [above](#turbulence-and-wind).

Where snow depth meets or exceeds vegetation height, the surface is treated as bare
snow, with:

$$d=0, \qquad z_{m}=0.002 \exp(\Psi_{h})$$

where $\Psi_{h}$ is a diabatic correction coefficient for momentum. The aerodynamic
resistance to heat transfer ($r_{a}​, \mathrm{s\,m^{-1}}$) is then
calculated using the adjusted values of $d$ and $z_{m}$​​.

**Latent heat** exchange at the snow surface is calculated without a surface resistance.
The snowpack is treated as freely evaporating, with water vapour flux driven entirely by
the vapour pressure gradient between the snow surface and the air above, and modulated by
aerodynamic resistance $r_{a}$​.

### Snow surface temperature

The net energy flux at the snow surface ($R_N$, $\mathrm{W\,m^{-2}}$) is the sum of
absorbed shortwave radiation, net longwave radiation, and turbulent sensible and latent
heat fluxes. In our simple one layer approach, the single snow layer is treated as a
thermal slab with a conductive flux ($G,\mathrm{W\, m^{−2}}$) to the soil surface below:

$$G=k_{\mathrm{snow}} D_{s} (T_{s} − T_{soil})$$

where $k_{\mathrm{snow}}$ ($\mathrm{W\,m^{-1}\,K^{-1}}$) is the thermal conductivity of
snow, and $T_{soil}$​ ($K$) is the temperature of the topsoil layer. The snow surface
temperature is then obtained by solving the energy balance:

$$R_N = G$$

Snow thermal conductivity is calculated from snow density as:

$$k_{\mathrm{snow}} = 0.0442 \exp(5.151 \rho_{s})$$

following {cite:t}`anderson_apoint_1976`. Denser, older snow conducts heat more
efficiently than fresh powder, so $k_{\mathrm{snow}}$ increases as the snowpack compacts
over time.

```{note}
Note that this slab conductance approach is a deliberate simplification consistent with
the single-layer snow model. It captures the insulating effect of snow on the soil below;
a shallower or denser snowpack conducts more heat to the soil, while a deep, low-density
snowpack effectively decouples the soil from the atmosphere above.
```

The following additional variables will be produced and added to `data`:

* snow albedo, (unitless)

## Generated variables

The calculations described above result in the following variables being calculated and
saved within the data object, and then updated

<!-- markdownlint-disable-next-line MD033-->
* <a
  href="../../using_the_ve/variables/variables.html?models=abiotic&roles=vars_populated_by_init">Variables
  generated by abiotic model initialisation.</a>

<!-- markdownlint-disable-next-line MD033-->
* <a
  href="../../using_the_ve/variables/variables.html?models=abiotic&roles=vars_populated_by_first_update">Variables
  generated by the first abiotic model update.</a>

## Updated variables

The link below provides the complete set of model variables that are updated at each model
step.

<!-- markdownlint-disable-next-line MD033-->
* <a
  href="../../using_the_ve/variables/variables.html?models=abiotic&roles=vars_updated">Variables
  updated by the abiotic model.</a>
