"""The `models.animal.functional_group` module contains a class that organizes
constants and rate equations used by AnimalCohorts in the
:mod:`~virtual_ecosystem.models.animal` module.
"""  # noqa: D205

from collections.abc import Iterable
from math import isnan
from pathlib import Path
from statistics import mean

import pandas as pd

from virtual_ecosystem.core.logger import LOGGER
from virtual_ecosystem.models.animal.animal_traits import (
    DevelopmentStatus,
    DevelopmentType,
    DietType,
    ExcretionType,
    MetabolicType,
    MigrationType,
    ReproductiveEnvironment,
    ReproductiveType,
    TaxaType,
    VerticalOccupancy,
)
from virtual_ecosystem.models.animal.cnp import BodyComposition
from virtual_ecosystem.models.animal.model_config import AnimalConstants


class FunctionalGroup:
    """This is a class of animal functional groups.

    The goal of this class is to collect the correct constants and scaling relationships
    needed by an animal cohort such that they are accessed at initialization and stored
    in the AnimalCohort object as attributes. This should result in a system where an
    animal cohort can be auto-generated with a few keywords and numbers but that this
    procedure only need run once, at initialization, and that all further references to
    constants and scaling relationships are accessed through attributes of the
    AnimalCohort in question.

    """

    def __init__(
        self,
        name: str,
        taxa: str,
        diet: str,
        metabolic_type: str,
        reproductive_environment: str,
        reproductive_type: str,
        development_type: str,
        development_status: str,
        offspring_functional_group: str,
        excretion_type: str,
        migration_type: str,
        vertical_occupancy: str,
        birth_mass: float,
        adult_mass: float,
        density_individuals_m2: float | None = None,
        t_opt: float | None = None,
        t_max_crit: float | None = None,
        t_min_crit: float | None = None,
        theta_opt_mean: float | None = None,
        theta_opt_sd: float | None = None,
        theta_opt_min: float | None = None,
        sigma_opt_pred_prey: float | None = None,
        constants: AnimalConstants = AnimalConstants(),
    ) -> None:
        """The constructor for the FunctionalGroup class.

        TODO: Remove unused attributes.
        TODO: density test

        """

        self.name = name
        """The name of the functional group."""
        self.taxa = TaxaType(taxa)
        """The taxa of the functional group."""
        self.diet = DietType.parse(diet)
        """The diet of the functional group."""
        self.metabolic_type = MetabolicType(metabolic_type)
        """The metabolic type of the functional group."""
        self.reproductive_environment = ReproductiveEnvironment(
            reproductive_environment
        )
        """The reproductive environment used by the functional group."""
        self.reproductive_type = ReproductiveType(reproductive_type)
        """The reproductive type of the functional group."""
        self.development_type = DevelopmentType(development_type)
        """The development type of the functional group."""
        self.development_status = DevelopmentStatus(development_status)
        """The development status of the functional group."""
        self.offspring_functional_group = offspring_functional_group
        """The offspring type produced by this functional group in reproduction or 
            metamorphosis."""
        self.excretion_type = ExcretionType(excretion_type)
        """The excretion type of the functional group."""
        self.migration_type = MigrationType(migration_type)
        """The migration type of the functional group."""
        self.vertical_occupancy = VerticalOccupancy.parse(vertical_occupancy)
        """The vertical occupancy type of the functional group."""
        self.birth_mass = birth_mass
        """The mass of the functional group at birth."""
        self.adult_mass = adult_mass
        """The mass of the functional group at adulthood."""
        self.density_individuals_m2 = density_individuals_m2
        """Optional empirical density in individuals per m² for initialization."""
        self.t_opt = _none_or_float(t_opt)
        """Optional optimal activity temperature for ectotherms [°C]."""
        self.t_max_crit = _none_or_float(t_max_crit)
        """Optional upper critical temperature for ectotherms [°C]."""
        self.t_min_crit = _none_or_float(t_min_crit)
        """Optional lower critical temperature for ectotherms [°C]."""
        self.constants = constants
        """Animal constants."""
        self.theta_opt_mean = _float_or_default(theta_opt_mean, constants.theta_opt_f)
        """Mean of the normal distribution from which each cohort's optimal
            prey-predator body mass ratio (theta) is drawn at creation [-]. Defaults
            to Madingley's terrestrial value (``AnimalConstants.theta_opt_f``).
            Per-group values are a VE extension: Madingley gives every terrestrial
            cohort a theta around 0.1, which rules out insectivory by small
            vertebrates."""
        self.theta_opt_sd = _float_or_default(theta_opt_sd, constants.sigma_opt_f)
        """Standard deviation of the theta draw [-]. Defaults to
            ``AnimalConstants.sigma_opt_f``. Not to be confused with
            :attr:`sigma_opt_pred_prey`, the width of the feeding kernel."""
        self.theta_opt_min = _float_or_default(theta_opt_min, constants.theta_opt_min_f)
        """Lower bound applied to the theta draw, theta = max(theta_opt_min, draw) [-].
            Defaults to ``AnimalConstants.theta_opt_min_f`` (0.01), so a group with a
            mean below 0.01 must also set this column."""
        self.sigma_opt_pred_prey = _float_or_default(
            sigma_opt_pred_prey, constants.sigma_opt_pred_prey
        )
        """Width of the predator's feeding kernel in log body-mass ratio [-]. Used
            for both the prey mass-bin width and the capture-success term w_bar.
            Defaults to ``AnimalConstants.sigma_opt_pred_prey``."""
        if self.sigma_opt_pred_prey <= 0:
            raise ValueError(f"{name}: sigma_opt_pred_prey must be > 0.")
        if self.theta_opt_min <= 0:
            raise ValueError(f"{name}: theta_opt_min must be > 0 (theta is logged).")
        if self.theta_opt_sd < 0:
            raise ValueError(f"{name}: theta_opt_sd must be >= 0.")
        if self.theta_opt_mean < self.theta_opt_min:
            LOGGER.warning(
                "%s: theta_opt_mean (%g) is below theta_opt_min (%g); "
                "every theta draw will be clipped to the minimum.",
                name,
                self.theta_opt_mean,
                self.theta_opt_min,
            )
        reference_mean, reference_sd = _resolve_reference_annual_climate(
            self.vertical_occupancy,
            self.constants.placeholder_annual_temp_terms,
        )
        self.reference_annual_mean_temp = reference_mean
        """Annual mean temperature the functional group is adapted to [°C], averaged
            across occupied strata. Placeholder fallback for deriving ectotherm thermal
            tolerances when ``t_opt``/``t_max_crit``/``t_min_crit`` are not all set."""
        self.reference_annual_temp_sd = reference_sd
        """Standard deviation of annual temperature the functional group is adapted to
            [°C], averaged across occupied strata. See
            :attr:`reference_annual_mean_temp`."""
        self.broad_diet: DietType = self.diet.coarse_category()
        """The broad trophic category, herbivore, carnivore, omnivore."""
        self.body_composition = BodyComposition(
            **self.constants.body_composition_terms[self.taxa]
        )
        """Fixed whole body composition of the functional group, elemental dry-mass
            fractions and water content."""
        self.cnp_proportions = self.body_composition.cnp_proportions
        """The proportions of carbon/nitrogen/phosphorus in CNP mass, derived from
            :attr:`body_composition`, e.g. {"C": 0.75, "N": 0.19, "P": 0.05}."""
        self.metabolic_rate_terms = self.constants.metabolic_rate_terms[
            self.metabolic_type
        ]
        """The coefficient and exponent of metabolic rate."""
        self.population_density_terms = self.constants.get_population_density_terms(
            self.taxa, self.broad_diet
        )
        """The coefficient and exponent terms for the population density scaling."""
        self.conversion_efficiency = self.constants.conversion_efficiency[
            self.broad_diet
        ]
        """The conversion efficiency of the functional group based on diet."""
        self.mechanical_efficiency = self.constants.mechanical_efficiency[
            self.broad_diet
        ]
        """The mechanical transfer efficiency of a functional group based on diet."""
        self.prey_scaling = self.constants.prey_mass_scaling_terms[self.metabolic_type][
            self.taxa
        ]
        """The predator-prey mass ratio scaling relationship."""
        # Taxonomic convenience flags
        self.is_invertebrate: bool = self.taxa == TaxaType("invertebrate")
        """Whether the functional group is an invertebrate."""

        self.is_vertebrate: bool = self.taxa in {
            TaxaType("bird"),
            TaxaType("mammal"),
            TaxaType("amphibian"),
            TaxaType("reptile"),
        }
        """Whether the functional group is a vertebrate."""


def _resolve_reference_annual_climate(
    vertical_occupancy: VerticalOccupancy,
    placeholder_annual_temp_terms: dict[VerticalOccupancy, dict[str, float]],
) -> tuple[float, float]:
    """Average the placeholder annual temperature terms across occupied strata.

    The annual mean temperature and its standard deviation that a functional group
    is adapted to are taken as the unweighted mean, across the strata the group
    occupies, of the per-stratum placeholder terms. This mirrors the unweighted
    stratum averaging applied to the *experienced* climate in
    :meth:`~virtual_ecosystem.models.animal.animal_cohorts.AnimalCohort.get_stratum_climate`,
    keeping the reference and experienced climates on the same footing.

    Note:
        Averaging the standard deviation across strata is a placeholder
        simplification, not a statistically rigorous pooling of variances. It is
        harmless while the per-stratum values are equal, but is the first term to
        revisit once strata carry genuinely different variability.

    Args:
        vertical_occupancy: The combined vertical occupancy flag of the functional
            group, spanning one or more atomic strata.
        placeholder_annual_temp_terms: Per-stratum placeholder terms keyed by atomic
            :class:`~virtual_ecosystem.models.animal.animal_traits.VerticalOccupancy`
            member, each providing ``"mean_temp"`` and ``"temp_sd"`` [°C].

    Returns:
        A tuple of (reference annual mean temperature, reference annual temperature
        standard deviation), each averaged across the occupied strata [°C].

    Raises:
        ValueError: If ``vertical_occupancy`` contains no recognised atomic strata.
    """
    strata = list(vertical_occupancy)
    if not strata:
        raise ValueError(
            f"No recognised vertical occupancy strata in: {vertical_occupancy}"
        )

    means = [placeholder_annual_temp_terms[stratum]["mean_temp"] for stratum in strata]
    sds = [placeholder_annual_temp_terms[stratum]["temp_sd"] for stratum in strata]

    return mean(means), mean(sds)


def import_functional_groups(
    fg_csv_file: Path, constants: AnimalConstants
) -> list[FunctionalGroup]:
    """The function to import pre-defined functional groups.

    This function is a first-pass of how we might import pre-defined functional groups,
    the specific options of which can be found in functional_group.py.
    This allows a user to set out a basic outline of functional groups that accept our
    definitions of parameters and scaling relationships based on those traits.

    TODO: A structure for user-selection of which traits to employ.
    TODO: density test

    Args:
        fg_csv_file: The location of the csv file holding the functional group
            definitions.
        constants:  An object providing animal model constants.

    Returns:
        A list of the FunctionalGroup instances created by the import.

    """

    try:
        fg_data = pd.read_csv(fg_csv_file, na_values=["None"])
    except FileNotFoundError:
        msg = f"Animal functional group definition file not found: {fg_csv_file!s}"
        LOGGER.error(msg)
        raise
    except pd.errors.ParserError:
        msg = f"Cannot parse animal functional group definition file: {fg_csv_file!s}"
        LOGGER.error(msg)
        raise

    required_headers = {
        "name",
        "taxa",
        "diet",
        "metabolic_type",
        "reproductive_environment",
        "reproductive_type",
        "development_type",
        "development_status",
        "offspring_functional_group",
        "excretion_type",
        "migration_type",
        "vertical_occupancy",
        "birth_mass",
        "adult_mass",
    }

    missing_headers = required_headers.difference(fg_data.columns)
    if missing_headers:
        raise ValueError(
            "Missing required headers in animal functional group definition file:"
            + ",".join(missing_headers)
        )

    # Set individual densities if not provided
    if "density_individuals_m2" not in fg_data:
        fg_data["density_individuals_m2"] = None

    # Set optional columns to None if not provided; FunctionalGroup resolves defaults
    for col in (
        "t_opt",
        "t_max_crit",
        "t_min_crit",
        "theta_opt_mean",
        "theta_opt_sd",
        "theta_opt_min",
        "sigma_opt_pred_prey",
    ):
        if col not in fg_data:
            fg_data[col] = None

    # Build the functional group list - ignore mypy moaning about unpacking column
    # headers from pandas: they are all strings
    functional_group_list: list[FunctionalGroup] = [
        FunctionalGroup(constants=constants, **row)  # type: ignore [misc]
        for row in fg_data.to_dict(orient="records")
    ]

    return functional_group_list


def get_functional_group_by_name(
    functional_groups: Iterable[FunctionalGroup], name: str
) -> FunctionalGroup:
    """Retrieve a FunctionalGroup by its name from a tuple of FunctionalGroup instances.

    Args:
        functional_groups: Tuple of FunctionalGroup instances.
        name: The name of the FunctionalGroup to retrieve.

    Returns:
        The FunctionalGroup instance with the matching name.

    Raises:
        ValueError: If no FunctionalGroup with the given name is found.
    """
    for fg in functional_groups:
        if fg.name == name:
            return fg
    raise ValueError(f"No FunctionalGroup with name '{name}' found.")


def _none_or_float(value: float | None) -> float | None:
    """Convert NaN to None, passing through valid floats and None unchanged.

    Args:
        value: A float value or None, potentially NaN.

    Returns:
        None if the value is None or NaN, otherwise the original float.
    """
    if value is None or (isinstance(value, float) and isnan(value)):
        return None
    return value


def _float_or_default(value: float | None, default: float) -> float:
    """Return value as a float, or default if value is None or NaN.

    Args:
        value: A float value or None, potentially NaN.
        default: The value to use when ``value`` is missing.

    Returns:
        ``float(value)`` if set, otherwise ``default``.
    """
    resolved = _none_or_float(value)
    return default if resolved is None else float(resolved)
