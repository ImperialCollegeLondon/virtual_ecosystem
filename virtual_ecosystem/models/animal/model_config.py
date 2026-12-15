"""The `models.animal.constants` module contains a set of dataclasses containing
constants" (fitting relationships taken from the literature) required by the broader
:mod:`~virtual_ecosystem.models.animal` module

"""  # noqa: D205, D415

import operator
from functools import reduce
from typing import Annotated, Literal

from pydantic import (
    Field,
    PlainSerializer,
    PlainValidator,
)

from virtual_ecosystem.core.configuration import (
    FILEPATH_PLACEHOLDER,
    Configuration,
    ModelConfigurationRoot,
)
from virtual_ecosystem.models.animal.animal_traits import (
    DietType,
    MetabolicType,
    TaxaType,
    VerticalOccupancy,
)

TEMPERATURE: float = 37.0  # Toy temperature for setting up metabolism [C].

DENSITY_SCALING_METHODS = Literal["damuth", "madingley"]


def deserialise_diet_type(diet: str) -> DietType:
    """Deserialise string diet terms to DietType.

    For standard ``Enum`` types, pydantic correctly serialises and deserialise a string
    representation, but DietType is a ``Flag``, which has underlying numeric values. If
    these are seriliased and deserialised as with an ``Enum``, then users would need to
    use numeric diet codes in the configuration.

    This function takes a string such as "CARNIVORE" or "FRUIT|SEEDS" and returns the
    appropriate DietType.
    """

    return reduce(operator.or_, [DietType[d] for d in diet.split("|")])


def serialise_diet_type(diet: DietType) -> str:
    """Serialise DietType Flag value to string.

    This shim simply exports the ``DietType._name_`` attribute, which is a string
    representation of the Flag value.
    """

    # The _name_ value _can_ be None, but I don't think will be in this use case.
    return diet._name_  # type: ignore[return-value]


DietTypeSer = Annotated[
    DietType,
    PlainSerializer(serialise_diet_type),
    PlainValidator(deserialise_diet_type),
]
"""Custom data type to serialise and deserialise DietType Flag values."""


def deserialise_vertical_occupancy(occupancy: str) -> VerticalOccupancy:
    """Deserialise string vertical occupancy terms to VerticalOccupancy.

    For standard ``Enum`` types, pydantic correctly serialises and deserialises a
    string representation, but VerticalOccupancy is a ``Flag``, which has underlying
    numeric values. If these are serialised and deserialised as with an ``Enum``, then
    users would need to use numeric occupancy codes in the configuration.

    This function takes a string such as "SOIL" or "SOIL|GROUND" and returns the
    appropriate VerticalOccupancy.
    """

    return reduce(operator.or_, [VerticalOccupancy[o] for o in occupancy.split("|")])


def serialise_vertical_occupancy(occupancy: VerticalOccupancy) -> str:
    """Serialise VerticalOccupancy Flag value to string.

    This shim simply exports the ``VerticalOccupancy._name_`` attribute, which is a
    string representation of the Flag value.
    """

    return occupancy._name_  # type: ignore[return-value]


VerticalOccupancySer = Annotated[
    VerticalOccupancy,
    PlainSerializer(serialise_vertical_occupancy),
    PlainValidator(deserialise_vertical_occupancy),
]
"""Custom data type to serialise and deserialise VerticalOccupancy Flag values."""


class AnimalConstants(Configuration):
    """Dataclass to store all constants related to animals.

    TODO: Remove unused constants.

    """

    BOLTZMANN_CONSTANT: float = 8.617333262145e-5  # Boltzmann constant [eV/K]

    density_scaling_method: DENSITY_SCALING_METHODS = "madingley"
    """The density scaling method to use within a simulation."""

    total_heterotroph_biomass_density_kg_m2: float = 0.151  # Madingley global median
    """Total heterotroph biomass density in the system, used for normalizing density."""

    _ELEMENTAL_MASS_NOISE_TOLERANCE = 1e-10
    """The value used for clamping negative mass movement created by fp errors."""

    _GROWTH_WASTE_TOLERANCE = 1e-12
    """Relative tolerance for clamping floating point noise in growth waste."""

    def get_population_density_terms(
        self, taxa: TaxaType, diet: DietType
    ) -> tuple[float, ...]:
        """Return scaling terms for the specified density scaling method.

        Args:
            taxa: The TaxaType of the functional group (used for damuth).
            diet: The DietType of the functional group (used for damuth).

        Returns:
            A tuple (exponent, scalar) for the scaling law.
        """

        return (
            self.damuths_law_terms[taxa][diet]
            if self.density_scaling_method == "damuth"
            else self.madingley_biomass_scaling_terms
        )

    damuths_law_terms: dict[TaxaType, dict[DietTypeSer, tuple[float, float]]] = Field(
        default_factory=lambda: {
            TaxaType.MAMMAL: {
                DietType.HERBIVORE: (-0.75, 4.23),
                DietType.CARNIVORE: (-0.75, 1.00),
                DietType.OMNIVORE: (-0.75, 3.00),
            },
            TaxaType.BIRD: {
                DietType.HERBIVORE: (-0.75, 5.00),
                DietType.CARNIVORE: (-0.75, 2.00),
                DietType.OMNIVORE: (-0.75, 3.00),
            },
            TaxaType.INVERTEBRATE: {
                DietType.HERBIVORE: (-0.75, 5.00),
                DietType.CARNIVORE: (-0.75, 2.00),
                DietType.OMNIVORE: (-0.75, 3.00),
            },
            TaxaType.AMPHIBIAN: {
                DietType.HERBIVORE: (-0.75, 5.00),
                DietType.CARNIVORE: (-0.75, 2.00),
                DietType.OMNIVORE: (-0.75, 3.00),
            },
            TaxaType.REPTILE: {
                DietType.HERBIVORE: (-0.75, 5.00),
                DietType.CARNIVORE: (-0.75, 2.00),
                DietType.OMNIVORE: (-0.75, 3.00),
            },
        }
    )
    """Damuth Law terms, structured by taxonomic type and broad diet category."""

    madingley_biomass_scaling_terms: tuple[float, float] = (0.6, 300000.0)
    """Biomass scaling terms from the Madingley model."""

    metabolic_scaling_coefficients: tuple[float, float] = (
        0.037,  # Es
        0.69,  # Ea
    )
    r"""Metabolic rate scaling coefficients.
    
    These are the coefficients of Madingley style scaling of metabolic rate with  mass
    and temperature, assuming a power-law relationship with mass and an exponential
    relationship with temperature. The three values are:

    * :math:`E_s` - energy to mass conversion constant (g/kJ)
    * :math:`E_a` - aggregate activation energy of metabolic reactions
    """

    metabolic_rate_terms: dict[MetabolicType, dict[str, tuple[float, float]]] = Field(
        default_factory=lambda: {
            MetabolicType.ENDOTHERMIC: {
                "basal": (4.19e10, 0.69),
                "field": (9.08e11, 0.7),
            },
            MetabolicType.ECTOTHERMIC: {
                "basal": (4.19e10, 0.69),
                "field": (1.49e11, 0.88),
            },
        }
    )
    """Parameters from Madingley, mass-based metabolic rates"""

    energy_density: dict[str, float] = Field(
        default_factory=lambda: {
            "meat": 7000.0,
            "plant": 18200000.0,
        }
    )
    """Energy densities of different food sources [J/g]"""

    # TODO: rework these efficiencies to be interaction-specific, not trait based
    conversion_efficiency: dict[DietTypeSer, float] = Field(
        default_factory=lambda: {
            DietType.HERBIVORE: 0.5,  # Madingley terrestrial herbivore
            DietType.CARNIVORE: 0.8,  # Madingley terrestrial carnivore
            # Madingley omnivores use 0.4 on plants and 0.64 on animals; VE has one
            # value per broad diet, so this is a single compromise value for now.
            DietType.OMNIVORE: 0.6,
        }
    )
    """Conversion (assimilation) efficiencies by broad diet categories [unitless].

    The fraction of ingested mass that is assimilated. Herbivore and carnivore values
    are Madingley's terrestrial assimilation efficiencies (Harfoot et al. 2014,
    ``CohortFunctionalGroupDefinitions.csv``). Madingley omnivores use 0.4 on plants
    and 0.64 on animals. VE has one value per broad diet, so omnivores use 0.6 until
    efficiencies are set per food channel.
    """

    mechanical_efficiency: dict[DietTypeSer, float] = Field(
        default_factory=lambda: {
            DietType.HERBIVORE: 0.9,  # Toy value
            DietType.CARNIVORE: 0.8,  # Toy value
            DietType.OMNIVORE: 0.85,  # Toy value
        }
    )
    """Mechanical efficiencies by broad diet categories."""

    prey_mass_scaling_terms: dict[
        MetabolicType, dict[TaxaType, tuple[float, float]]
    ] = Field(
        default_factory=lambda: {
            MetabolicType.ENDOTHERMIC: {
                TaxaType.MAMMAL: (1.0, 1.0),  # Toy values
                TaxaType.BIRD: (1.0, 1.0),  # Toy values
            },
            MetabolicType.ECTOTHERMIC: {
                TaxaType.INVERTEBRATE: (1.0, 1.0),
                TaxaType.AMPHIBIAN: (1.0, 1.0),
                TaxaType.REPTILE: (1.0, 1.0),
            },  # Toy values
        }
    )
    """Prey mass scaling terms by metabolic type."""

    body_composition_terms: dict[TaxaType, dict[str, float]] = Field(
        default_factory=lambda: {
            # Placeholder adult whole-body values. C_dry, N_dry and P_dry are fractions
            # of dry mass; water_fraction is water / wet mass. Body stoichiometry and
            # the wet CNP conversion are both derived from this table by
            # BodyComposition, so there is no separate stoichiometry table to drift.
            # Vertebrate N and P from the non-fish vertebrate meta-analysis
            # (N ~10.5%, P ~1.9% of dry mass) unless noted.
            TaxaType.MAMMAL: {  # snowshoe hare: C 43.6, N 11.2, P 3.0 (% dry)
                "C_dry": 0.436,
                "N_dry": 0.112,
                "P_dry": 0.030,
                "water_fraction": 0.65,
            },
            TaxaType.BIRD: {  # C by difference: 60.0 - 10.5 - 1.9; ~60% water
                "C_dry": 0.476,
                "N_dry": 0.105,
                "P_dry": 0.019,
                "water_fraction": 0.60,
            },
            TaxaType.REPTILE: {  # C ASSUMED ~40%; weakest-supported row
                "C_dry": 0.400,
                "N_dry": 0.105,
                "P_dry": 0.019,
                "water_fraction": 0.70,
            },
            TaxaType.AMPHIBIAN: {  # C by difference: 55.0 - 10.5 - 1.9; Rana pipiens
                "C_dry": 0.426,  # ~82% water
                "N_dry": 0.105,
                "P_dry": 0.019,
                "water_fraction": 0.80,
            },
            TaxaType.INVERTEBRATE: {  # insects: C ~50, N ~9.3, P ~0.8; ~70% water
                "C_dry": 0.500,
                "N_dry": 0.093,
                "P_dry": 0.008,
                "water_fraction": 0.70,
            },
        }
    )
    """Whole-body elemental composition by taxon, C, N and P as fractions of dry
    mass and water as a fraction of wet mass. Body C:N:P proportions and the wet:CNP
    mass conversion are both derived from this in BodyComposition."""

    birth_mass_threshold: float = 1.5
    """Mass threshold for reproduction"""
    flow_to_reproductive_mass_threshold: float = 1.0
    """Ratio of body mass to adult mass above which growth is allocated to
    reproductive mass (Madingley eq. 8; 1.0 matches Madingley)."""
    dispersal_mass_threshold: float = 0.8
    """Mass threshold for dispersal."""
    energy_percentile_threshold: float = 0.5
    """Energy threshold for initiating migration."""

    # Madingley Foraging Parameters

    tau_f: float = 0.5  # tau_f
    """Proportion of time for which functional group is active."""

    # Trophic parameters

    alpha_0_herb: float = 1.0e-11  # ha/(day*g) [Madingley]
    """Effective rate per unit mass at which a herbivore searches its environment."""
    alpha_0_pred: float = 1.0e-6  # ha/(day*g) [Madingley]
    """Effective rate per unit mass at which a predator searches its environment."""

    b_herb: float = 0.7  # unitless [Madingley]
    """Herbivore exponent of the power-law function relating the handling time of
      autotroph matter to herbivore mass."""

    b_pred: float = 0.7  # unitless [Madingley]
    """Carnivore exponent of the power-law relationship between the handling time of
      prey and the ratio of prey to predator body mass."""

    M_herb_ref: float = 1.0  # g [Madingley]
    """Reference mass for herbivore handling time."""

    h_herb_0: float = 0.7  # days [Madingley]
    """Time [d] that it would take a herbivore of body mass equal to the reference mass,
    to handle one gram of autotroph biomass"""

    M_pred_ref: float = 1.0  # g toy value TODO: find real value
    """The reference value for predator mass."""
    sigma_opt_pred_prey: float = 0.7  # sigma_opt_pred-prey [Madingley]
    """Standard deviation of the normal distribution describing realized attack rates
    around the optimal predator-prey body mass ratio."""
    theta_opt_min_f: float = 0.01  # theta_opt_min_f [Madingley]
    """The minimum optimal prey-predator body mass ratio."""
    theta_opt_f: float = 0.1  # theta_opt_f [Madingley]
    """The mean optimal prey-predator body mass ratio, from which actual cohort optima
    are drawn."""
    sigma_opt_f: float = 0.02  # sigma_opt_f [Madingley]
    """The standard deviation of optimal predator-prey mass ratios among cohorts."""
    N_sigma_opt_pred_prey: float = 3.0  # N_sigma_opt_pred-prey [Madingley]
    """The standard deviations of the realized attack rates around the optimal
    predator-prey body mass ratio for which to calculate predator specific cumulative
    prey densities."""
    h_pred_0: float = 0.5  # days [Madingley]
    """Time [d] that it would take a predator of body mass equal to the reference mass,
    to handle a prey individual of body mass equal to one gram."""

    # Activity parameters
    m_tol: float = 1.6  # m_tol_terrestrial [Madingley]
    """Slope of the relationship between monthly temperature variability and the upper
    critical temperature limit relative to annual mean temperature, for terrestrial
    ectothermic functional groups."""

    c_tol: float = 6.61  # c_tol_terrestrial [Madingley] (degrees C)
    """Intercept of the relationship between monthly temperature variability and the
    upper critical temperature limit relative to annual mean temperature, for
    terrestrial ectothermic functional groups."""

    m_tsm: float = 1.53  # m_tsm [Madingley]
    """Slope of the relationship between monthly temperature variability and the optimal
    temperature relative to annual mean temperature, for terrestrial ectothermic
    functional groups."""

    c_tsm: float = 1.51  # c_tsm [Madingley] (degrees C)
    """Intercept of the relationship between monthly temperature variability and the
    optimal temperature relative to annual mean temperature, for terrestrial
    ectothermic functional groups."""

    # Placeholder climate inputs for activity window computation.
    # TODO: replace with dynamic per-cell values from the abiotic model once the
    # required variables ( annual mean temperature, annual
    # temperature SD) are exposed via the data object.

    placeholder_annual_temp_terms: dict[VerticalOccupancySer, dict[str, float]] = Field(
        # ------------------------------------------------------------------------------
        # Placeholder reference climate for the ectotherm activity window (Madingley
        # eqs. 42-47). These are NOT the temperatures cohorts experience at runtime;
        # they are the *annual reference climate each functional group is adapted to*,
        # and they set where a group's thermal tolerance window sits. Runtime
        # microclimate temperatures are supplied separately, per cohort, by
        #  get_mean_territory_climate.
        #
        # How the window is derived from these terms (sd = temp_sd, mean = mean_temp):
        #     T_opt      = mean + 1.53*sd + 1.51
        #     T_max_crit = mean + 1.60*sd + 6.61
        #     T_min_crit = T_opt - (T_max_crit - T_opt) / 3  ==  mean + 1.51*sd - 0.19
        # The intercepts (1.51, 6.61) place the ENTIRE active band ABOVE the reference
        # mean: with sd = 1, T_opt sits ~3C above mean and T_min_crit ~1.3C above it.
        # So the reference mean is not the centre of the active band - the animal is
        # adapted to be active at temperatures WARMER than its annual mean (basking).
        #
        # Consequence for tuning: a cohort is active only when its experienced daily
        # cycle overlaps [T_min_crit, T_max_crit]. With sd = 1 the cold-edge condition
        #  is experienced_T + diurnal_range/2  >  reference_mean + 1.32
        # i.e. the reference mean must sit ROUGHLY 1.5C BELOW the temperature the cohort
        # experiences, not equal to it. Setting mean_temp at or above the experienced
        # temperature pushes T_min_crit above ambient and yields a zero window.
        #
        # Per-stratum offsets (mean_temp = measured stratum mean - offset):
        #   - canopy/ground use a ~1.5C offset, giving fractional (~0.5) windows that
        #     vary smoothly with cell temperature via the real diurnal range.
        #   - soil uses a LARGER offset (~3C). Soil has near-zero diurnal range, so its
        #     window is effectively binary (mean inside band -> ~1, below T_min -> 0)
        #     with no diurnal peak to lift marginal cohorts. The extra offset seats the
        #     mean comfortably inside the band so soil fauna read a robust 1 rather than
        #     flickering at the cold edge. Multi-stratum cohorts
        #     (e.g. soil_ground_canopy) average these terms, so soil's larger offset
        #     also protects the combined groups, which inherit soil's suppressed
        #     temperature and diurnal range.
        #
        # Current values are anchored to an observed microclimate (approx. per-stratum
        # means: soil 19.5, ground 21.5, canopy 24.5 C) and are toy placeholders. They
        # hold only for that microclimate and must be replaced once the abiotic model
        # exposes real per-stratum annual temperature statistics.
        # ------------------------------------------------------------------------------
        default_factory=lambda: {
            VerticalOccupancy.CANOPY: {
                "mean_temp": 23.0,
                "temp_sd": 1.0,
            },  # μ 24.5 - 1.5
            VerticalOccupancy.GROUND: {
                "mean_temp": 20.0,
                "temp_sd": 1.0,
            },  # μ 21.5 - 1.5
            VerticalOccupancy.SOIL: {"mean_temp": 16.5, "temp_sd": 1.0},  # μ 19.5 - 3.0
        }
    )
    """Placeholder per-stratum annual reference temperature terms for the ectotherm
    activity window, keyed by vertical occupancy.

    Each stratum provides two terms in degrees Celsius: ``mean_temp``, the annual mean
    temperature the functional group is adapted to, and ``temp_sd``, the standard
    deviation of monthly temperatures across the climatological year. They are consumed
    by :func:`~virtual_ecosystem.models.animal.scaling_functions.activity_window` to
    derive a group's thermal tolerance window
    (``T_opt``, ``T_min_crit``, ``T_max_crit``),
    against which each cohort's experienced microclimate is compared to set
    ``sigma_f_t``. For multi-stratum groups the terms are averaged across occupied
    strata at :class:`~virtual_ecosystem.models.animal.functional_group.FunctionalGroup`
    construction.

    These are toy placeholders anchored to an observed microclimate and should be
    replaced once the abiotic model supplies real per-stratum annual statistics. See the
    inline comment above for the derivation and the reasoning behind the per-stratum
    offsets.
    """

    thermal_habitat_selection: bool = True
    """Whether dispersal responds to the per-cell thermal microclimate.

    When ``False``, the thermal suitability grid is never built and cohort dispersal
    uses the uniform destination choice over the reachable set. Endothermic cohorts
    are unaffected by this setting either way, as their activity window is 1.0 in
    every cell.
    """

    thermal_dispersal_threshold: float = 0.25
    """Activity window fraction below which a cohort attempts thermal escape.

    A cohort whose ``sigma_f_t`` falls below this value has a probability of
    dispersing that ramps linearly with the severity of the shortfall, mirroring the
    treatment of starvation-driven dispersal.
    """

    thermal_selection_exponent: float = 2.0
    """Exponent applied to cell suitability when weighting destination choice.

    Higher values concentrate dispersal into the most suitable reachable cells. A
    value of 0.0 recovers uniform selection and is useful as a sensitivity control.
    """

    thermal_suitability_floor: float = 0.01
    """Minimum weight assigned to a reachable cell during destination selection.

    Prevents a degenerate all-zero weight set when every reachable cell is thermally
    lethal, in which case the cohort still disperses but selects blindly.
    """

    # Madingley dispersal parameters

    M_disp_ref: float = 1.0  # M_disp_ref [Madingley] [g]
    """The reference mass for calculating diffusive juvenile dispersal in grams."""

    V_disp: float = 0.0278  # V_disp [Madingley] [km/month]
    """Diffusive dispersal speed on an individual of body-mass equal to M_disp_ref
      in km/month."""

    o_disp: float = 0.48  # o_disp [Madingley] [unitless]
    """Power law exponent for the scaling relationship between body-mass and dispersal
    distance as mediated by a reference mass, M_disp_ref."""

    beta_responsive_bodymass: float = 0.8  # Beta_responsive_bodymass [unitless]
    """Ratio of current body-mass to adult body-mass at which starvation-response
    dispersal is attempted."""

    # Madingley reproductive parameters
    semelparity_mass_loss: float = 0.5  # chi [Madingley] [unitless]
    """The proportion of non-reproductive mass lost in semelparous reproduction."""

    # Madingley mortality parameters
    u_bg: float = 10.0**-3.0  # u_bg [Madingley] [day^-1]
    """The constant background mortality faced by all animal."""

    lambda_se: float = 3.0 * 10.0**-3.0  # lambda_se [Madingley] [day^-1]
    """The instantaneous rate of senescence mortality at the point of maturity."""

    lambda_max: float = 1.0  # lambda_max [Madingley] [day^-1]
    """The maximum possible instantaneous fractional starvation mortality rate."""

    J_st: float = 0.6  # J_st [Madingley] [unitless]
    """Determines the inflection point of the logistic function describing ratio of the
    realised mortality rate to the maximum rate."""

    zeta_st: float = 0.05  # zeta_st [Madingley] [unitless]
    """The scaling parameter of the logistic function describing the ratio of the 
    realised starvation mortality rate to the maximum starvation mortality rate."""

    metamorph_mortality: float = 0.1  # toy [unitless]
    """The mortality proportion inflicted on a larval cohort undergoing
    metamorphosis. """

    carbon_respiration_proportion: float = 0.9  # toy [unitless]
    """The proportion of carbon metabolic wastes that are carbonaceous and respired to
    the atmosphere as opposed to excreted."""

    decay_rate_excrement: float = 0.25
    """Rate at which excrement decays due to microbial activity [day^-1].
    
    In reality this should not be constant, but as a simplifying assumption it is.
    """

    scavenging_rate_excrement: float = 0.25
    """Rate at which excrement is scavenged by animals [day^-1].

    Used along with :attr:`AnimalConstants.decay_rate_excrement` to calculate the split
    of excrement between scavengable excrement and flow into the soil. In reality this
    should be a constant, but as a simplifying assumption it is.
    """

    decay_rate_carcasses: float = 0.0625
    """Rate at which carcasses decay due to microbial activity [day^-1].
    
    In reality this should not be constant, but as a simplifying assumption it is.
    """

    scavenging_rate_carcasses: float = 0.25
    """Rate at which carcasses are scavenged by animals [day^-1].

    Used along with :attr:`AnimalConstants.decay_rate_carcasses` to calculate the split
    of carcass biomass between scavengable carcass biomass and flow into the soil. In
    reality this should be a constant, but as a simplifying assumption it is.
    """

    migration_mortality: float = 0.1  # toy
    """Proportion of mortality that occurs on return from a migration [unitless]."""

    aquatic_mortality: float = 0.1  # toy
    """Proportion of mortality that occurs on return from aquatic status [unitless]."""

    aquatic_residence_time: float = 60.0  # toy
    """Amount of time a new cohort spends living in aquatic environment [days]."""

    migration_residence_time: float = 60.0  # toy
    """Amount of time a migrated cohort spends away [days]."""

    seasonal_migration_probability: float = 0.083  # approx 1 seasonal migration per yr.
    """The probability a seasonal migration event occurs per time step (month)."""

    territory_size_terms: dict[MetabolicType, dict[TaxaType, tuple[float, float]]] = (
        Field(
            default_factory=lambda: {
                MetabolicType.ENDOTHERMIC: {
                    TaxaType.MAMMAL: (
                        -6.09,
                        1.13,
                    ),  # Ofstad et al. (2016), ungulates, closed habitat
                    TaxaType.BIRD: (
                        -6.09,
                        1.13,
                    ),  # Ofstad et al. (2016), ungulates, closed habitat
                },
                MetabolicType.ECTOTHERMIC: {
                    TaxaType.INVERTEBRATE: (
                        -6.09,
                        1.13,
                    ),  # Ofstad et al. (2016), ungulates, closed habitat
                    TaxaType.AMPHIBIAN: (
                        -6.09,
                        1.13,
                    ),  # Ofstad et al. (2016), ungulates, closed habitat
                    TaxaType.REPTILE: (
                        -6.09,
                        1.13,
                    ),  # Ofstad et al. (2016), ungulates, closed habitat
                },
            }
        )
    )
    """Territory size scaling terms (intercept, exponent) by metabolic and taxa type.

    Tuple entries are (intercept, exponent) for the log-log relationship:
        ln(territory_ha) = intercept + exponent * ln(BM_g)

    All entries currently use the Ofstad et al. (2016) closed-habitat ungulate
    parameters as a placeholder. The data team should replace these with
    taxon-specific fits as they become available.

    Units follow Ofstad et al. (2016) electronic supplementary material, table S4,
    which fits home range in ln-hectare against body mass in ln-gram. Figure 2 of
    the paper plots km² against kg for display only, so the intercept must not be
    read off that scale.

    Ofstad's model also includes a group size term, 0.30 * ln(group size). It is
    omitted here, which is equivalent to a group size of one.

    Reference:
        Ofstad EG et al. 2016 Proc. R. Soc. B 283: 20161234.
        https://doi.org/10.1098/rspb.2016.1234
    """


class AnimalExportConfig(Configuration):
    """Configuration for animal cohort data export.

    This lightweight configuration is intended to be embedded inside
    :class:`AnimalConfiguration` and mirrors the pattern used for the plants
    exporter configuration.

    Attributes:
        enabled: Whether animal cohort export is active.
        cohort_attributes: Optional subset of cohort attributes to export. If
            empty, all available attributes are written.
        float_format: Float format string used when writing numeric data.
    """

    enabled: bool = False
    cohort_attributes: tuple[str, ...] = ()
    float_format: str = "%0.5f"


class ResourcePoolExportConfig(Configuration):
    """Configuration for resource pool data export.

    Attributes:
        enabled: Whether resource pool export is active.
        float_format: Float format string used when writing numeric data.
    """

    enabled: bool = False
    float_format: str = "%0.5f"


class AnimalConfiguration(ModelConfigurationRoot):
    """Root configuration class for the animal model."""

    functional_group_definitions_path: FILEPATH_PLACEHOLDER
    "A file path to a data file of animal functional group definitions"

    constants: AnimalConstants = AnimalConstants()
    """The constants class for the animal model."""

    cohort_data_export: AnimalExportConfig = Field(
        default_factory=AnimalExportConfig,
        description="Export settings for animal cohort CSV output.",
    )
    resource_pool_export: ResourcePoolExportConfig = Field(
        default_factory=ResourcePoolExportConfig,
        description="Export settings for resource pool CSV output.",
    )
