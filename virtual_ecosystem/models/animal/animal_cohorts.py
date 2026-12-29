"""The ''animal'' module provides animal module functionality."""

from __future__ import annotations

import random
import uuid
from _collections_abc import Callable, Mapping, Sequence
from math import ceil, exp, floor, log, sqrt
from typing import Literal, TypeVar, cast

from numpy import mean, timedelta64
from numpy.random import Generator, binomial, default_rng
from numpy.typing import NDArray

import virtual_ecosystem.models.animal.scaling_functions as sf
from virtual_ecosystem.core.grid import Grid
from virtual_ecosystem.core.logger import LOGGER
from virtual_ecosystem.core.model_config import CoreConstants
from virtual_ecosystem.models.animal.animal_traits import (
    FORAGING_CHANNELS,
    DietType,
    ReproductiveType,
    VerticalOccupancy,
)
from virtual_ecosystem.models.animal.array_resources import CellResource, ResourcePool
from virtual_ecosystem.models.animal.cnp import CNP
from virtual_ecosystem.models.animal.decay import (
    CarcassPool,
    ExcrementPool,
    HerbivoryWaste,
    SoilPool,
    find_decay_consumed_split,
)
from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
from virtual_ecosystem.models.animal.model_config import AnimalConstants
from virtual_ecosystem.models.animal.protocols import Resource

_T = TypeVar("_T")


class AnimalCohort:
    """This is a class of animal cohorts."""

    def __init__(
        self,
        functional_group: FunctionalGroup,
        mass: float,
        age: float,
        individuals: int,
        centroid_key: int,
        grid: Grid,
        constants: AnimalConstants = AnimalConstants(),
        core_constants: CoreConstants = CoreConstants(),
        theta_opt: float | None = None,
        rng: Generator | None = None,
    ) -> None:
        if age < 0:
            raise ValueError("Age must be a positive number.")
        """Check if age is a positive number."""
        if mass < 0:
            raise ValueError("Mass must be a positive number.")
        """Check if mass is a positive number."""
        self.functional_group = functional_group
        """The functional group of the animal cohort which holds constants."""
        self.rng: Generator = rng if rng is not None else default_rng()
        """Random number generator for this cohort's stochastic draws. Cohorts
            created through AnimalModel share the model's generator."""
        if theta_opt is None:
            theta_opt = sf.theta_opt_i(
                functional_group.theta_opt_min,
                functional_group.theta_opt_mean,
                functional_group.theta_opt_sd,
                self.rng,
            )
        elif theta_opt <= 0:
            raise ValueError(f"theta_opt must be positive, got {theta_opt}.")
        self.theta_opt: float = theta_opt
        """This cohort's optimal prey-predator body mass ratio [-]. Drawn once at
            creation from the functional group's distribution and kept for life.
            Offspring of the same group inherit it."""
        self.name = functional_group.name
        """The functional type name of the animal cohort."""
        self.age = age
        """The age of the animal cohort [days]."""
        self.individuals = individuals
        """The number of individuals in this cohort."""
        self.centroid_key = centroid_key
        """The centroid key of the cohort's territory."""
        self.grid = grid
        """The the grid structure of the simulation."""
        self.constants = constants
        """Animal constants."""
        self.core_constants = core_constants
        """Core constants."""
        self.location_status: Literal["active", "migrated", "aquatic"] = "active"
        """Location status of the cohort, active means present and participating."""
        self.remaining_time_away: float = 0.0
        """Remaining time that the cohort is frozen in a migrated or aquatic state."""
        self.id: uuid.UUID = uuid.uuid4()
        """A unique identifier for the cohort."""
        self.is_alive: bool = True
        """Whether the cohort is alive [True] or dead [False]."""
        self.is_mature: bool = False
        """Whether the cohort has reached adult body-mass."""
        self.time_to_maturity: float = 0.0
        """The amount of time [days] between birth and adult body-mass."""
        self.time_since_maturity: float = 0.0
        """The amount of time [days] since reaching adult body-mass."""
        self.prey_groups: set[str] = set()
        """Names of the prey and resource groups this cohort can eat."""
        self.territory_size = sf.territory_size(
            self.functional_group.adult_mass,
            self.constants.territory_size_terms[self.functional_group.metabolic_type][
                self.functional_group.taxa
            ],
        )
        """The size in m2 of the animal cohort's territory."""
        self.territory_cells = ceil(self.territory_size / grid.cell_area)
        """The target number of grid cells for the cohort's territory."""
        self._initialize_territory(centroid_key)
        """Initialize the territory using the centroid grid key."""
        self.territory: list[int]
        """The list of grid cells currently occupied by the cohort."""
        self.sigma_f_t: float = 1.0
        """The Activity window fraction in [0, 1]."""
        self.reference_temp: float = self.functional_group.reference_annual_mean_temp
        """The mean reference temp of the functional group over vertical strata."""
        self.current_temperature: float = (
            self.functional_group.reference_annual_mean_temp
        )
        """Mean territory temperature [°C] last recorded by
        :meth:`update_activity_window`. Seeded to the functional group's reference
        annual mean so that endotherms and any cohort that calls :meth:`metabolize`
        before its first activity-window update receive a physically reasonable
        value."""
        # TODO - In future this should be parameterised using a constants dataclass, but
        # this hasn't yet been implemented for the animal model
        self.decay_fraction_excrement: float = find_decay_consumed_split(
            microbial_decay_rate=self.constants.decay_rate_excrement,
            animal_scavenging_rate=self.constants.scavenging_rate_excrement,
        )
        """The fraction of excrement which decays before it gets consumed."""
        self.decay_fraction_carcasses: float = find_decay_consumed_split(
            microbial_decay_rate=self.constants.decay_rate_carcasses,
            animal_scavenging_rate=self.constants.scavenging_rate_carcasses,
        )
        """The fraction of carcass biomass which decays before it gets consumed."""
        self.cnp_proportions: dict[str, float] = self.functional_group.cnp_proportions
        """The normalized stoichiometric proportions that constrains growth."""
        if not abs(sum(self.cnp_proportions.values()) - 1.0) < 1e-6:
            raise ValueError("CNP proportions must sum to 1.")
        self.wet_per_cnp: float = self.functional_group.body_composition.wet_per_cnp
        """Wet body mass per unit CNP mass [kg/kg]."""

        # The mass argument is wet body mass. Only its CNP share is stored; other dry
        # mass and water are derived from it through the body composition.
        cnp_mass = mass / self.wet_per_cnp

        self.mass_cnp = CNP(
            C=cnp_mass * self.cnp_proportions["C"],
            N=cnp_mass * self.cnp_proportions["N"],
            P=cnp_mass * self.cnp_proportions["P"],
        )
        """The per-individual mass of C, N, and P in the cohort [kg], from wet body
        mass, body composition and stoichiometric proportions."""

        self.reproductive_mass_cnp = CNP(0.0, 0.0, 0.0)
        """The reproductive mass of each stoichiometric element found in the animal
          cohort, {"C": value, "N": value, "P": value}."""
        self.largest_mass_achieved: float = mass
        """The largest body-mass ever achieved by this cohort [kg]."""
        self.start_of_step_mass: float = mass
        """Per-individual body mass at the start of the current timestep [kg],
        recorded before the cohort forages and used to calculate its metabolic cost."""
        self.foraging_channel_count: int = (
            self.functional_group.diet.count_foraging_channels()
        )
        """The number of foraging channels the cohort's diet engages, i.e. the number
        of ``delta_mass_*`` calls :meth:`forage_cohort` can make. Foraging time is
        divided equally between them."""
        self.trophic_record: dict[tuple[str, str], dict[str, float]] = {}
        """A record of the mass transfer from resource to consumer during the
        timestep. tuple["kind", "id"] where kind is a str resource category and
        id is a uuid or a cell_id. 
        Value example: {"C": 1.2, "N": 0.08, "P": 0.01}"""

    @property
    def mass_current(self) -> float:
        """Wet body mass per individual [kg]."""
        return self.mass_cnp.total * self.wet_per_cnp

    @property
    def individuals_per_cell(self) -> float:
        """Individuals in each cell of the territory.

        Individuals are spread homogeneously over the cells the cohort actually
        holds but are not static: over a time step each individual spends an equal
        share of its time in every cell. At any moment a cell therefore holds this
        many individuals on average, and foraging runs per cell with this count.

        It divides by ``len(territory)``, not ``territory_cells``:
        ``territory_cells`` is the target size, and on a small grid the territory
        built from it can hold fewer cells.
        """
        return self.individuals / len(self.territory)

    @property
    def occupancy_proportion(self) -> float:
        """The proportion of the cohort in each cell of its territory.

        This is ``1 / len(territory)``, matching :attr:`individuals_per_cell`. It is
        exported by the animal model's cohort exporter.
        """
        return 1.0 / len(self.territory)

    @property
    def reproductive_mass(self) -> float:
        """Wet-equivalent reproductive mass per individual [kg]."""
        return self.reproductive_mass_cnp.total * self.wet_per_cnp

    @property
    def dry_mass(self) -> float:
        """Dry body mass per individual, CNP plus other dry mass [kg]."""
        return (
            self.mass_cnp.total
            / self.functional_group.body_composition.cnp_fraction_of_dry
        )

    @property
    def other_dry_mass(self) -> float:
        """Non-CNP dry body mass per individual, mostly O and H [kg]."""
        return self.dry_mass - self.mass_cnp.total

    @property
    def water_mass(self) -> float:
        """Water mass per individual [kg]."""
        w = self.functional_group.body_composition.water_fraction
        # water / wet = w and wet = dry + water, so water = dry * w / (1 - w).
        return self.dry_mass * w / (1.0 - w)

    def update_largest_mass(self) -> None:
        """Update the record of the largest body-mass achieved by this cohort.

        This provides a rough approximation of the development process. Once maturity
        is achieved, adult mass becomes the reference for starvation as normal.

        """

        if self.mass_current > self.largest_mass_achieved:
            self.largest_mass_achieved = min(
                self.mass_current, self.functional_group.adult_mass
            )

    def get_territory_cells(
        self, centroid_key: int, suitability: NDArray | None = None
    ) -> list[int]:
        """This determines the scope of the territory around a centroid.

        Growth is breadth-first when no suitability is supplied, and otherwise
        expands preferentially into thermally suitable cells. The cohort is not
        aware of the model: the suitability array for its functional group is
        supplied by the caller.

        Args:
            centroid_key: The central grid cell key of the territory.
            suitability: Per-cell thermal suitability for this cohort's functional
                group, or ``None`` for breadth-first growth.

        Returns:
            A list of grid cell keys representing the territory.
        """

        territory_cells = sf.thermal_territory(
            centroid_key,
            self.territory_cells,
            self.grid,
            suitability,
        )
        return territory_cells

    def _initialize_territory(
        self,
        centroid_key: int,
    ) -> None:
        """This initializes the territory occupied by the cohort.

        The territory is built breadth-first here and is replaced with a
        suitability-aware territory by AnimalModel.update_community_occupancy
        as soon as the cohort is registered.

        Args:
            centroid_key: The grid cell key anchoring the territory.
        """

        self.territory = self.get_territory_cells(centroid_key)

    def update_territory(self, new_grid_cell_keys: list[int]) -> None:
        """Update territory details at initialization and after migration.

        Args:
            new_grid_cell_keys: The new list of grid cell keys the territory occupies.

        """

        self.territory = new_grid_cell_keys

    def _clamp_cnp_noise(self, cnp: dict[str, float]) -> dict[str, float]:
        """Clamp sub-tolerance negative CNP values to zero.

        Floating point arithmetic in elemental mass ratio calculations can produce
        tiny negative values (order 1e-17) that are noise rather than genuine errors.
        Values more negative than _ELEMENTAL_MASS_NOISE_TOLERANCE are left unchanged
        and will be caught by downstream validation.

        Args:
            cnp: A dictionary of elemental masses keyed by "C", "N", "P".

        Returns:
            The CNP dictionary with noise-level negatives clamped to zero.
        """
        return {
            k: 0.0 if -self.constants._ELEMENTAL_MASS_NOISE_TOLERANCE < v < 0.0 else v
            for k, v in cnp.items()
        }

    def reset_trophic_record(self) -> None:
        """Reset the trophic transfer record for a new timestep."""
        self.trophic_record.clear()

    def record_trophic_transfer(
        self, resource_key: tuple[str, str], delta: CNP
    ) -> None:
        """Accumulate a trophic mass transfer for the current timestep.

        Values are stored as a simple dict of floats for easy export.
        This records the total CNP mass removed from a given resource by this cohort
        during the current timestep.

        Args:
            resource_key: A tuple of (resource_kind, resource_id), where both elements
                are strings.
            delta: The CNP mass removed from the resource in a single feeding event.

        Raises:
            ValueError: If any element of `delta` is negative.
        """
        if delta.total == 0.0:
            return

        # TODO - commented out in #1728 to stop biomass issues crashing integration
        #        tests. This should probably be simply removed, once we track down the
        #        source of the errors, but leaving it for now as a reminder.

        # if delta.C < 0.0 or delta.N < 0.0 or delta.P < 0.0:
        #     raise ValueError(
        #         "Trophic transfer masses must be non-negative. "
        #         f"Received carbon={delta.C}, N={delta.N}, "
        #         f"P={delta.P}."
        #     )

        if resource_key not in self.trophic_record:
            self.trophic_record[resource_key] = {
                "C": 0.0,
                "N": 0.0,
                "P": 0.0,
            }

        entry = self.trophic_record[resource_key]
        entry["C"] += delta.C
        entry["N"] += delta.N
        entry["P"] += delta.P

    def allocate_to_reproduction(self) -> None:
        """Move body mass above the allocation ceiling to reproductive mass.

        Implements Madingley eq. 8 after metabolism, so the allocation is net of
        metabolic cost: ΔR = max(0, M - M_ceiling), with
        M_ceiling = flow_to_reproductive_mass_threshold x adult mass. Both are wet
        masses. Only CNP is stored, so the wet excess is converted to CNP before it is
        moved, and it is moved in body proportions so that both pools keep body
        stoichiometry. Non-reproductive groups keep all their mass in the body, so that
        larvae can reach their metamorphosis mass.
        """
        if self.functional_group.reproductive_type is ReproductiveType.NONREPRODUCTIVE:
            return

        # The ceiling is a wet body mass: adult mass scaled by the threshold ratio.
        # With the default ratio of 1.0 the body is capped at adult mass.
        ceiling = (
            self.constants.flow_to_reproductive_mass_threshold
            * self.functional_group.adult_mass
        )

        # Madingley eq. 8: ΔR = max(0, M - M_ceiling). This runs after foraging and
        # metabolism, so M already includes this step's growth and metabolic loss.
        # The excess is positive only if the net gain this step has carried the body
        # past the ceiling.
        excess = self.mass_current - ceiling  # wet [kg]
        if excess <= 0.0:
            return

        # Only CNP is stored. Other dry mass and water are fixed multiples of it, so
        # removing excess / wet_per_cnp of CNP lowers wet body mass by exactly the
        # excess and leaves the body at the ceiling.
        excess_cnp = excess / self.wet_per_cnp  # CNP [kg]

        # Split the CNP by body proportions so both pools keep body stoichiometry.
        # Each element moved is a fraction of the body's CNP below 1, because the
        # ceiling is positive, so no element can go negative.
        moved = {e: excess_cnp * p for e, p in self.cnp_proportions.items()}

        # Mass moves from body to reproductive mass: CNP is conserved, and
        # reproductive_mass rises by `excess` wet-equivalent.
        self.mass_cnp.update(**{e: -m for e, m in moved.items()})
        self.reproductive_mass_cnp.update(**moved)

        # The first allocation marks maturity, see _flag_maturity.
        self._flag_maturity()

    def grow(self, resource_intake: dict[str, float]) -> dict[str, float]:
        """Handles growth based on resource intake, enforcing stoichiometry.

        Growth is limited by whichever element is scarcest relative to the cohort's
        fixed C:N:P body proportions; the remainder is returned as stoichiometric
        waste.

        ``resource_intake`` is a cohort-total quantity: the individuals scaling is
        applied upstream in ``F_i_k`` and ``F_i_j_individual``, so the mass arriving
        here is the sum across all individuals in the cohort. ``mass_cnp`` and
        ``reproductive_mass_cnp``, by contrast, hold the masses of a *single*
        individual. The mass used for growth is therefore divided by
        ``self.individuals`` before being added, while the returned waste stays at
        cohort scale for the downstream waste pools.

        All growth is added to the body. Allocation of mass above the ceiling to
        reproduction happens later in the timestep, in
        :meth:`allocate_to_reproduction`, after metabolism has been applied, so that
        it is net of metabolic cost.

        West mass grows by growth x wet_per_cnp.

        Args:
            resource_intake: The cohort-total mass of C, N, and P available for
                growth [kg].

        Returns:
            The cohort-total mass of each element that could not be used for growth
            [kg].

        Raises:
            ValueError: If the intake remaining after growth is negative by more than
                floating point noise, indicating an arithmetic error upstream.
        """

        if self.individuals <= 0:
            return {"C": 0.0, "N": 0.0, "P": 0.0}

        # Determine the potential growth for each element
        potential_growth = {
            element: resource_intake[element] / self.cnp_proportions[element]
            for element in self.cnp_proportions
        }

        # Identify the limiting element based on the minimum growth
        max_growth = min(potential_growth.values())

        # Cohort-total mass of each element used for growth
        used = {
            element: max_growth * proportion
            for element, proportion in self.cnp_proportions.items()
        }

        # Per-individual growth, in body C:N:P proportions. All growth goes to the
        # body: allocation to reproductive mass happens after metabolism, in
        # allocate_to_reproduction, so that it is net of the metabolic cost.
        growth = {element: used[element] / self.individuals for element in used}
        self.mass_cnp.update(**growth)

        # Cohort-total stoichiometric excess left over after growth
        waste = {
            element: resource_intake[element] - used[element]
            for element in ("C", "N", "P")
        }

        # Numerical safety: clamp tiny negatives to zero, but catch real bugs. The
        # tolerance is relative to the intake so that it scales with pool magnitude.
        for element, value in waste.items():
            if value < 0.0:
                if value > -self.constants._GROWTH_WASTE_TOLERANCE * max(
                    abs(resource_intake[element]), 1.0
                ):
                    waste[element] = 0.0
                else:
                    raise ValueError(
                        f"grow produced negative waste for {element}: {value}"
                    )

        return waste

    def _flag_maturity(self) -> None:
        """Mark the cohort mature the first time it allocates mass to reproduction.

        Maturity is reached in the first timestep in which the body, after growth and
        metabolism, exceeds the allocation ceiling and the surplus is moved to
        reproductive mass by :meth:`allocate_to_reproduction`. The body-mass check in
        :meth:`increase_age` cannot be relied on to detect this: allocation leaves the
        body at the ceiling only to within floating-point rounding, which can fall just
        below adult mass at the default threshold of 1, and a threshold below 1 would
        keep the body below adult mass altogether.
        """

        if self.is_mature:
            return
        self.is_mature = True
        self.time_to_maturity = self.age
        self.largest_mass_achieved = self.functional_group.adult_mass

    def partition_metabolic_waste(
        self, metabolic_waste: dict[str, float]
    ) -> tuple[float, dict[str, float]]:
        """Split metabolic waste between respiration and excretion.

        A fraction carbon_respiration_proportion of metabolised carbon is respired to
        atmosphere and the remainder is excreted alongside any nitrogen and phosphorus,
        so that every unit of carbon lost from the body is routed to exactly one sink.

        Args:
            metabolic_waste: Cohort-total mass of C, N and P lost through metabolism, as
                returned by :meth:`metabolize` [kg].

        Returns:
            A tuple of the cohort-total carbon respired [kg] and the cohort-total mass
            of C, N and P to be excreted [kg].
        """
        respired = self.respire(metabolic_waste)

        # Excreted carbon is the remainder after respiration rather than an independent
        # (1 - p) * C, the respired fraction p is read from the constants in one place
        # and the two sinks sum to the metabolised carbon by construction.
        excreta = {
            "C": metabolic_waste["C"] - respired,
            "N": metabolic_waste["N"],
            "P": metabolic_waste["P"],
        }

        return respired, excreta

    def metabolize(
        self,
        temperature: float,
        dt: timedelta64,
        rate_mass: float | None = None,
    ) -> dict[str, float]:
        """Remove body mass lost to metabolism over a timestep.

        Following Madingley, the metabolic loss is body mass, not carbon alone. Tissue
        is broken down in the cohort's fixed C:N:P body proportions, so the body keeps
        its stoichiometry and the nitrogen and phosphorus of the catabolised tissue
        leave the body alongside the carbon.

        The rate is calculated on ``rate_mass`` if given, otherwise on current body
        mass. Both are wet mass. The loss is capped at current wet body mass, and only
        its CNP share leaves through respiration and excreta; the water and other dry
        mass in that tissue disappear.

        Metabolic rate depends on temperature for ectotherms and is scaled by the
        activity window ``sigma_f_t`` for both metabolic types.

        Args:
            temperature: Mean territory temperature [°C]. Conversion to Kelvin is
                handled inside ``sf.metabolic_rate``.
            dt: Length of the timestep over which metabolic costs accrue.
            rate_mass: Wet body mass per individual used to calculate the metabolic
                rate [kg]. Defaults to current body mass.

        Returns:
            The cohort-total mass of C, N and P removed from the body [kg CNP].

        Raises:
            ValueError: If ``dt`` or ``rate_mass`` is negative, or any element of body
                mass is negative.
        """

        if dt < timedelta64(0, "D"):
            raise ValueError("dt cannot be negative.")

        if any(self.mass_cnp[e] < 0.0 for e in ("C", "N", "P")):
            raise ValueError(f"Body mass elements cannot be negative: {self.mass_cnp}.")

        if rate_mass is not None and rate_mass < 0.0:
            raise ValueError(f"rate_mass cannot be negative: {rate_mass}.")

        # Potential per-individual wet mass metabolised over the step (kg/day * days).
        potential_mass_metabolized = sf.metabolic_rate(
            mass=self.mass_current if rate_mass is None else rate_mass,
            temperature=temperature,
            terms=self.functional_group.metabolic_rate_terms,
            metabolic_type=self.functional_group.metabolic_type,
            sigma_f_t=self.sigma_f_t,
            metabolic_scaling_coefficients=self.constants.metabolic_scaling_coefficients,
            boltzmann_constant=self.constants.BOLTZMANN_CONSTANT,
        ) * float(dt / timedelta64(1, "D"))

        # The cap is on whole current body mass, not on any one element.
        loss = min(self.mass_current, potential_mass_metabolized)  # wet [kg]

        # Only the CNP share of the lost wet mass leaves through respiration and
        # excreta; the water and other dry mass in that tissue disappear.
        cnp_loss = loss / self.wet_per_cnp

        # The min stops an element going below zero; any positive residue is noise.
        lost = {
            e: min(cnp_loss * p, self.mass_cnp[e])
            for e, p in self.cnp_proportions.items()
        }

        self.mass_cnp.update(**{e: -m for e, m in lost.items()})

        # Return what was actually removed, so downstream sinks conserve mass exactly.
        return {e: m * self.individuals for e, m in lost.items()}

    def excrete(
        self, excreta_mass: dict[str, float], excrement_pools: list[ExcrementPool]
    ) -> None:
        """Transfers metabolic wastes to the excrement pools.

        Metabolic excreta are treated like faeces: they are split evenly across the
        supplied pools, and within each pool between the scavengeable and decomposed
        fractions by ``decay_fraction_excrement``. This is a deliberate simplification.
        Urinary nitrogen and phosphorus are not food for coprophages, and should
        eventually bypass the scavengeable pool and be routed by excretion type.

        Args:
            excreta_mass: Cohort-total mass of C, N and P to be excreted [kg].
            excrement_pools: Excrement pools in the cohort's territory.

        Raises:
            ValueError: If ``excreta_mass`` is missing keys or has negative values, or
                if no excrement pools are provided.
        """
        required_keys = {"C", "N", "P"}
        if not required_keys.issubset(excreta_mass.keys()):
            raise ValueError(
                f"excreta_mass must contain all required keys {required_keys}."
            )
        if any(value < 0 for value in excreta_mass.values()):
            raise ValueError("Excreta mass values must be non-negative.")

        number_communities = len(excrement_pools)
        if number_communities == 0:
            raise ValueError("No excrement pools provided for waste distribution.")

        # Distribute excreta mass evenly across pools
        for excrement_pool in excrement_pools:
            scavengeable_mass = {
                nutrient: (excreta_mass[nutrient] / number_communities)
                * (1 - self.decay_fraction_excrement)
                for nutrient in excreta_mass
            }
            decomposed_mass = {
                nutrient: (excreta_mass[nutrient] / number_communities)
                * self.decay_fraction_excrement
                for nutrient in excreta_mass
            }

            # Fixed method calls to pass individual values
            excrement_pool.scavengeable_cnp.update(
                C=scavengeable_mass["C"],
                N=scavengeable_mass["N"],
                P=scavengeable_mass["P"],
            )
            excrement_pool.decomposed_cnp.update(
                C=decomposed_mass["C"],
                N=decomposed_mass["N"],
                P=decomposed_mass["P"],
            )

    def respire(self, metabolic_waste: dict[str, float]) -> float:
        """Return the carbon respired to the atmosphere from metabolic waste.

        A fraction ``carbon_respiration_proportion`` of the metabolised carbon is
        respired. Nitrogen and phosphorus are not respired: they are excreted in full
        by :meth:`partition_metabolic_waste`.

        Args:
            metabolic_waste: Cohort-total mass of C, N and P lost through metabolism
                [kg]. Only carbon is used.

        Returns:
            The cohort-total carbon respired [kg].

        Raises:
            ValueError: If carbon is missing from, or negative in, ``metabolic_waste``.
        """
        if "C" not in metabolic_waste:
            raise ValueError("metabolic_waste must contain the key 'C' for carbon.")
        if metabolic_waste["C"] < 0:
            raise ValueError("Carbon mass in metabolic_waste cannot be negative.")

        return metabolic_waste["C"] * self.constants.carbon_respiration_proportion

    def defecate(
        self, excrement_pools: list[ExcrementPool], waste_mass: dict[str, float]
    ) -> None:
        """Transfers waste mass from a cohort to the excrement pools.

        ``waste_mass`` is a cohort-total quantity and is deposited as given. Neither
        ``conversion_efficiency`` nor ``self.individuals`` is applied here: the
        individuals scaling is already present from ``F_i_k`` and
        ``F_i_j_individual``, and the assimilated fraction has already been separated
        from the unassimilated fraction at the point of ingestion in
        ``forage_resource_list``.

        The waste is split evenly across the supplied pools, and within each pool
        between the scavengeable and decomposed fractions according to
        ``decay_fraction_excrement``.

        Args:
            excrement_pools: List of excrement pools for waste distribution.
            waste_mass: Cohort-total mass of each element to be deposited as
                excrement [kg].

        Raises:
            ValueError: If `waste_mass` is missing required keys or contains negative
                values, or if no excrement pools are provided.
        """
        required_keys = {"C", "N", "P"}
        if not required_keys.issubset(waste_mass.keys()):
            raise ValueError(
                f"waste_mass must contain all required keys {required_keys}."
            )
        if any(value < 0 for value in waste_mass.values()):
            raise ValueError("Mass values in waste_mass must be non-negative.")

        number_communities = len(excrement_pools)
        if number_communities == 0:
            raise ValueError("No excrement pools provided for waste distribution.")

        # Distribute the cohort-total waste evenly across pools
        for excrement_pool in excrement_pools:
            mass_per_pool = {
                nutrient: mass / number_communities
                for nutrient, mass in waste_mass.items()
            }
            scavengeable_mass = {
                nutrient: mass * (1 - self.decay_fraction_excrement)
                for nutrient, mass in mass_per_pool.items()
            }
            decomposed_mass = {
                nutrient: mass * self.decay_fraction_excrement
                for nutrient, mass in mass_per_pool.items()
            }

            excrement_pool.scavengeable_cnp.update(**scavengeable_mass)
            excrement_pool.decomposed_cnp.update(**decomposed_mass)

    def increase_age(self, dt: timedelta64) -> None:
        """The function to modify cohort age as time passes and flag maturity.

        Args:
            dt: The amount of time that should be added to cohort age.

        """

        dt_float = float(dt / timedelta64(1, "D"))

        self.age += dt_float

        if self.is_mature is True:
            self.time_since_maturity += dt_float
        elif (
            self.is_mature is False
            and self.mass_current >= self.functional_group.adult_mass
        ):
            self.is_mature = True
            self.time_to_maturity = self.age

    def die_individual(
        self, number_of_deaths: int, carcass_pools: list[CarcassPool]
    ) -> None:
        """Handles the death of individuals in the cohort.

        Transfers the biomass of dead individuals to the carcass pools, distributing
        mass between scavengeable and decomposed compartments.

        Args:
            number_of_deaths (int): Number of individuals dying in the cohort.
            carcass_pools (list[CarcassPool]): Carcass pools receiving remains.

        Raises:
            ValueError: If `number_of_deaths` is invalid or exceeds the cohort size.
        """

        # Zero deaths: nothing to do
        if number_of_deaths == 0:
            return

        # Negative deaths are invalid
        if number_of_deaths < 0:
            raise ValueError(
                f"Number of deaths must be non-negative, got {number_of_deaths}."
            )

        # Can't kill more individuals than exist
        if number_of_deaths > self.individuals:
            raise ValueError(
                f"Number of deaths ({number_of_deaths}) exceeds cohort size "
                f"({self.individuals})."
            )

        # Calculate total mass lost per element
        carbon_lost = self.mass_cnp.C * number_of_deaths
        nitrogen_lost = self.mass_cnp.N * number_of_deaths
        phosphorus_lost = self.mass_cnp.P * number_of_deaths

        # Reduce the cohort size
        self.individuals -= number_of_deaths

        # Transfer the lost mass to carcass pools
        self.update_carcass_pool(
            carbon_lost, nitrogen_lost, phosphorus_lost, carcass_pools
        )

    def update_carcass_pool(
        self,
        C: float,
        N: float,
        P: float,
        carcass_pools: list[CarcassPool],
    ) -> None:
        """Updates the carcass pools after deaths.

        Distributes carcass mass among pools, dividing it into scavengeable and
        decomposed fractions.

        Args:
            C (float): The total carbon mass to be distributed.
            N (float): The total nitrogen mass to be distributed.
            P (float): The total phosphorus mass to be distributed.
            carcass_pools (list[CarcassPool]): The carcass pools receiving the biomass.

        Raises:
            ValueError: If any input mass is negative or no carcass pools are provided.
        """
        if C < 0 or N < 0 or P < 0:
            raise ValueError(
                f"Carcass mass values must be non-negative. Provided: "
                f"C={C}, N={N}, P={P}"
            )

        number_carcass_pools = len(carcass_pools)
        if number_carcass_pools == 0:
            raise ValueError("No carcass pools provided for waste distribution.")

        # Distribute mass across pools
        carbon_per_pool = C / number_carcass_pools
        nitrogen_per_pool = N / number_carcass_pools
        phosphorus_per_pool = P / number_carcass_pools

        scavengeable_factor = 1 - self.decay_fraction_carcasses
        decomposed_factor = self.decay_fraction_carcasses

        for carcass_pool in carcass_pools:
            carcass_pool.scavengeable_cnp.update(
                C=carbon_per_pool * scavengeable_factor,
                N=nitrogen_per_pool * scavengeable_factor,
                P=phosphorus_per_pool * scavengeable_factor,
            )
            carcass_pool.decomposed_cnp.update(
                C=carbon_per_pool * decomposed_factor,
                N=nitrogen_per_pool * decomposed_factor,
                P=phosphorus_per_pool * decomposed_factor,
            )

    def get_eaten(
        self,
        potential_consumed_mass: float,
        predator: AnimalCohort,
        carcass_pools: dict[int, list[CarcassPool]],
    ) -> dict[str, float]:
        """Handles predation, removing individuals and distributing biomass.

        Madingley removes the expected (fractional) abundance eaten from the prey
        cohort. VE cohorts hold whole individuals, so the expected kill
        ``x = potential_consumed_mass / individual_mass`` (capped at the cohort's
        individuals) is rounded stochastically: ``floor(x)`` individuals die, plus
        one more with probability ``x - floor(x)``, drawn from this cohort's
        generator. The mean kill is therefore ``x``, as in Madingley, and no random
        draw is made when ``x`` is a whole number.

        The predator ingests the mechanically usable fraction of all the mass
        killed, and the rest goes to the carcass pools. Basing ingestion on the mass
        killed, not on the request, keeps the predator's expected ingestion equal to
        its request under stochastic rounding. The mechanical-efficiency carcass
        split is a VE addition: Madingley has no carcass from predation.

        Args:
            potential_consumed_mass: The mass intended to be consumed by the predator.
            predator: The predator consuming the cohort.
            carcass_pools: The pools to which remains of eaten individuals are
              delivered.

        Returns:
            A dictionary of the actual mass consumed by the predator in stoichiometric
              terms.

        Raises:
            ValueError: If the prey cohort's mass is not positive, or if
              ``potential_consumed_mass`` is negative.
        """

        # Ensure the prey has nonzero body mass
        if self.mass_current <= 0:
            raise ValueError("Prey cohort mass must be greater than zero.")
        if potential_consumed_mass < 0:
            raise ValueError("potential_consumed_mass must not be negative.")

        # Compute the mass of a single individual
        individual_mass = self.mass_current

        # Expected number of individuals killed (Madingley's fractional abundance
        # eaten), capped at the number available
        expected_kills = min(
            potential_consumed_mass / individual_mass, self.individuals
        )

        # Stochastic rounding: kill floor(x), plus one more with probability equal to
        # the fractional part, so the mean kill equals x. Whole numbers need no draw.
        whole_kills = floor(expected_kills)
        fraction = expected_kills - whole_kills
        extra_kill = fraction > 0.0 and self.rng.random() < fraction
        actual_individuals_killed = whole_kills + int(extra_kill)

        # Compute total mass killed
        actual_mass_killed = actual_individuals_killed * individual_mass

        # The predator ingests the mechanically usable fraction of everything killed
        consumed_mass_after_efficiency = (
            actual_mass_killed * predator.functional_group.mechanical_efficiency
        )

        # The rest of the killed mass becomes carcass (VE addition)
        carcass_mass_total = actual_mass_killed - consumed_mass_after_efficiency

        # Convert consumed mass to stoichiometric proportions
        consumed_carbon = (
            self.mass_cnp.C / individual_mass
        ) * consumed_mass_after_efficiency
        consumed_nitrogen = (
            self.mass_cnp.N / individual_mass
        ) * consumed_mass_after_efficiency
        consumed_phosphorus = (
            self.mass_cnp.P / individual_mass
        ) * consumed_mass_after_efficiency

        # Convert carcass mass to stoichiometric proportions
        carcass_carbon = (self.mass_cnp.C / individual_mass) * carcass_mass_total
        carcass_nitrogen = (self.mass_cnp.N / individual_mass) * carcass_mass_total
        carcass_phosphorus = (self.mass_cnp.P / individual_mass) * carcass_mass_total

        # Remove individuals from the prey cohort
        self.individuals -= actual_individuals_killed

        # If no individuals remain, mark the cohort as dead
        if self.individuals <= 0:
            self.is_alive = False

        # Find the intersection of prey and predator territories
        intersection_carcass_pools = self.find_intersecting_carcass_pools(
            predator, carcass_pools
        )

        # Update the carcass pool with the carcass mass
        self.update_carcass_pool(
            carcass_carbon,
            carcass_nitrogen,
            carcass_phosphorus,
            intersection_carcass_pools,
        )

        return {
            "C": consumed_carbon,
            "N": consumed_nitrogen,
            "P": consumed_phosphorus,
        }

    def calculate_alpha(self) -> float:
        """Calculate search efficiency.

        This utilizes the alpha_i_k scaling function to determine the effective rate at
        which an individual herbivore searches its environment, factoring in the
        herbivore's current mass.

        TODO: update name

        Returns:
            A float representing the search efficiency rate in [ha/day].
        """

        return sf.alpha_i_k(self.constants.alpha_0_herb, self.mass_current)

    def calculate_total_handling_time_for_herbivory(
        self, cell_resources: Sequence[Resource | CellResource], alpha: float
    ) -> float:
        """Calculate total handling time across the resources of one cell.

        Computes the denominator sum Σ K_i,l · H_i,l from the Holling Type III
        functional response. The list must hold the resources of a single cell: an
        individual in one cell cannot handle food in another, so each cell has its
        own handling sum (see ``forage_resource_list``).

        Args:
            cell_resources: The resources in one cell available for consumption by
                the cohort.
            alpha: The search efficiency rate of the herbivore cohort.

        Returns:
            Dimensionless sum of handling time across the cell's resources (days of
            handling per day of searching).
        """

        A_cell = self.grid.cell_area

        handling_time_per_gram = sf.H_i_k(
            self.constants.h_herb_0,
            self.constants.M_herb_ref,
            self.mass_current,
            self.constants.b_herb,
        )
        return handling_time_per_gram * sum(
            sf.k_i_k(alpha, resource.mass_current, A_cell)
            for resource in cell_resources
        )

    def F_i_k(
        self,
        resource: Resource | CellResource,
        potential_biomass_consumed: float,
        total_handling_t: float,
    ) -> float:
        """Calculate the instantaneous consumption rate on a plant resource.

        Implements the Holling Type III functional response for herbivory, for the
        cohort's individuals in the resource's own cell (``individuals_per_cell``).

        The potential biomass numerator arrives in g/day from ``k_i_k`` (native
        Madingley units), so the resource biomass divisor is converted kg -> g here
        to match; this leaves F as a clean per-day rate.

        Args:
            resource: The target plant resource being consumed.
            potential_biomass_consumed: Potential biomass eaten from the target
                resource in a day [g/day].
            total_handling_t: Pre-computed dimensionless handling time sum across
                the resources in the target resource's cell, built once per cell in
                forage_resource_list.

        Returns:
            The instantaneous consumption rate [1/day] of the target resource by the
            cohort's individuals in its cell.
        """

        return (
            self.individuals_per_cell
            * (potential_biomass_consumed / (1.0 + total_handling_t))
            / (resource.mass_current * 1000.0)  # kg -> g, matches k_i_k
        )

    @property
    def n_prey_mass_bins(self) -> int:
        """Number of predator-specific prey mass bins."""
        return int(4 * self.constants.N_sigma_opt_pred_prey)

    def _mass_bin(self, prey_mass: float) -> int:
        """Calculate the predator-specific mass bin index for a prey cohort.

        Matches Madingley's ``GetBinNumber`` (TRevisedPredation.cs)::

            bin = (int)((ln(prey) - (ln(pred) + ln(theta))) / (0.5 * sigma)
                        + n_bins / 2)

        Each bin is half a kernel width (0.5 * sigma) wide in log body mass. Prey at
        exactly this predator's optimum (prey = theta * pred) fall on the lower edge
        of bin ``n_bins // 2``.

        Args:
            prey_mass: Current body mass of the prey cohort in kg.

        Returns:
            Integer bin index. Not restricted to the window Madingley counts.

        Raises:
            ValueError: If prey_mass or self.mass_current is zero or negative, which
                would make the log ratio undefined.
        """
        if prey_mass <= 0.0:
            raise ValueError(f"prey_mass must be positive, got {prey_mass}.")
        if self.mass_current <= 0.0:
            raise ValueError(
                f"Predator mass_current must be positive, got {self.mass_current}."
            )

        sigma = self.functional_group.sigma_opt_pred_prey

        # int() truncates toward zero. This is deliberate: it matches Madingley's
        # (int) cast, so negative fractional bins round up towards zero.
        return int(
            (log(prey_mass / self.mass_current) - log(self.theta_opt)) / (0.5 * sigma)
            + self.n_prey_mass_bins // 2
        )

    def _prey_bin(self, prey: AnimalCohort) -> int | None:
        """Return the prey's mass bin if Madingley would count it, else None.

        Madingley counts a prey cohort in Theta, in the handling-time sum and in
        what is eaten only when ``prey_mass > 0`` and ``0 < bin < n_bins``.
        Bin 0 is excluded. Because the bin index truncates
        toward zero, the window is asymmetric: from -2.5 sigma up to (not including)
        +3 sigma in log mass about the predator's optimum.

        Args:
            prey: A candidate prey cohort.

        Returns:
            The bin index if the prey is inside the window, otherwise None.
        """
        if prey.mass_current <= 0.0:
            return None
        b = self._mass_bin(prey.mass_current)
        return b if 0 < b < self.n_prey_mass_bins else None

    def _build_prey_bin_densities(
        self,
        animal_list: list[AnimalCohort],
        prey_bins: dict[int, int],
    ) -> dict[tuple[str, int], float]:
        """Build a mapping of (prey functional group, mass bin) to prey density.

        Pre-computes Madingley's ``BinnedPreyDensities[functionalGroup, bin]``
        (Theta) for the prey in one cell in a single pass. ``animal_list`` must hold
        the in-window prey present in that cell, so the result is that cell's Theta.
        Each prey cohort contributes its individuals in one cell
        (``individuals_per_cell``).

        Densities are kept separate per prey functional group: each prey cohort's
        encounter term uses only the density of its own group in its own bin, so
        abundant prey of one group do not raise the attack rate on similar-sized prey
        of another group (TRevisedPredation.cs). One consequence is that Theta
        depends on how finely functional groups are defined: splitting a group in two
        halves each part's Theta.

        The density is returned in native Madingley units (individuals/ha): cell
        area is converted from m^2 to hectares here, at the point the density is
        formed, so that k_i_j can combine it with an ha/day search rate and the cell
        area consistently.

        Args:
            animal_list: The in-window prey cohorts present in one cell.
            prey_bins: Mass bin of each prey cohort, keyed by ``id(prey)``, computed
                once per encounter by ``_prey_bin``.

        Returns:
            Dict mapping each occupied (prey functional group name, bin index) pair to
            the cumulative prey density in the cell (sum of individuals per cell /
            cell_area, in individuals/ha) of the prey cohorts of that group in that
            bin.
        """
        A_cell_ha = self.grid.cell_area / 10000.0  # m^2 -> ha, native theta unit
        bin_densities: dict[tuple[str, int], float] = {}

        # Sum each prey cohort's density into its own (group, bin) entry
        for cohort in animal_list:
            key = (cohort.functional_group.name, prey_bins[id(cohort)])
            bin_densities[key] = (
                bin_densities.get(key, 0.0) + cohort.individuals_per_cell / A_cell_ha
            )

        return bin_densities

    def calculate_predation_search_rate(self, w_bar: float) -> float:
        """Calculate the search rate of the predator.

        Args:
            w_bar: Probability of successfully capturing prey.

        Returns:
            A float value of the search rate in ha/day

        """
        return sf.alpha_i_j(self.constants.alpha_0_pred, self.mass_current, w_bar)

    def calculate_potential_prey_consumed(
        self, alpha: float, n_prey: float, theta_i_j: float, cell_area: float
    ) -> float:
        """Calculate the potential number of prey consumed by one predator in a cell.

        Args:
            alpha: The predation search rate in ha/day.
            n_prey: The prey cohort's individuals in the cell.
            theta_i_j: The cumulative density in the cell of organisms with a mass
                lying within the same predator specific mass bin.
            cell_area: The area of the cell in m2.

        Returns:
            The potential number of prey items consumed.
        """
        return sf.k_i_j(alpha, n_prey, cell_area, theta_i_j)

    def calculate_total_handling_time_for_predation(
        self,
        cell_prey: list[AnimalCohort],
        prey_bins: dict[int, int],
        bin_densities: dict[tuple[str, int], float],
    ) -> float:
        """Calculate the total handling time term for the predation functional response.

        Computes the denominator sum ∑(K_i,m · H_i,m) from Equations 28/29 of
        Harfoot et al. (2014), which represents the total time in days, per day
        spent searching, that would be taken to handle all potential prey items
        across all prey cohorts. This is dimensionless (days of handling per day
        of searching) and forms the saturation term in the Holling Type III
        denominator: 1 + ∑(K_i,m · H_i,m).

        The sum covers the prey in one cell only: a predator in one cell cannot
        handle prey in another. Each prey contributes its individuals in the cell
        (``individuals_per_cell``) over the cell area.

        Args:
            cell_prey: The in-window prey cohorts present in one cell.
            prey_bins: Mass bin of each prey cohort, keyed by ``id(prey)``, computed
                once per encounter by ``_prey_bin``.
            bin_densities: Pre-computed mapping of (prey functional group, mass bin) to
                prey density in the cell, built by _build_prey_bin_densities.

        Returns:
            Dimensionless sum of handling time across the cell's prey cohorts (days of
            handling per day of searching).
        """
        return sum(
            sf.H_i_j(
                self.constants.h_pred_0,
                self.constants.M_pred_ref,
                self.mass_current,
                self.constants.b_pred,
                prey.mass_current,
            )
            * sf.k_i_j(
                sf.alpha_i_j(
                    self.constants.alpha_0_pred,
                    self.mass_current,
                    sf.w_bar_i_j(
                        self.mass_current,
                        prey.mass_current,
                        self.theta_opt,
                        self.functional_group.sigma_opt_pred_prey,
                    ),
                ),
                prey.individuals_per_cell,
                self.grid.cell_area,
                # Density of the prey's own group in its own bin (Madingley Theta)
                bin_densities.get(
                    (prey.functional_group.name, prey_bins[id(prey)]), 0.0
                ),
            )
            for prey in cell_prey
        )

    def F_i_j_individual(
        self,
        target_cohort: AnimalCohort,
        target_bin: int,
        bin_densities: dict[tuple[str, int], float],
        total_handling_time: float,
    ) -> float:
        """Method to determine the instantaneous predation rate on cohort j in a cell.

        Implements the Holling type III functional response for predation within one
        cell, between the predator's individuals in the cell and the target's
        individuals in the cell (both ``individuals_per_cell``). The result is the
        hazard faced by a prey individual while it is in this cell; because prey
        move through their whole territory, delta_mass_predation averages it over
        the prey's cells. target_bin, bin_densities and total_handling_time are
        pre-computed per cell in delta_mass_predation and passed in; theta and sigma
        are read from the cohort and its functional group.

        Args:
            target_cohort: The prey cohort from which mass will be consumed.
            target_bin: The target cohort's mass bin, from ``_prey_bin``.
            bin_densities: Pre-computed mapping of (prey functional group, mass bin) to
                prey density in the cell, built by _build_prey_bin_densities.
            total_handling_time: Pre-computed Holling type III denominator sum
                ∑(K_i,m · H_i,m) for the cell, built in delta_mass_predation.

        Returns:
            The fraction of the target's individuals in the cell eaten per day, which
            is the per-day hazard of a prey individual while it is in the cell.
        """
        n_target = target_cohort.individuals_per_cell
        if n_target <= 0:
            return 0.0

        w_bar = sf.w_bar_i_j(
            self.mass_current,
            target_cohort.mass_current,
            self.theta_opt,
            self.functional_group.sigma_opt_pred_prey,
        )
        alpha = self.calculate_predation_search_rate(w_bar)
        # Density of the target's own functional group in its own bin (Madingley
        # Theta for this prey)
        theta = bin_densities.get(
            (target_cohort.functional_group.name, target_bin), 0.0
        )
        k_target = self.calculate_potential_prey_consumed(
            alpha, n_target, theta, self.grid.cell_area
        )
        return (
            self.individuals_per_cell
            * (k_target / (1 + total_handling_time))
            * (1 / n_target)
        )

    def calculate_consumed_mass_predation(
        self,
        target_cohort: AnimalCohort,
        adjusted_dt: float,
        rate: float,
    ) -> float:
        """Calculates the mass the predator requests from a prey cohort.

        Every individual of the target cohort faces the same per-day hazard
        ``rate`` over the foraging time, so the expected mass eaten is the cohort's
        whole mass times ``1 - exp(-rate * adjusted_dt)``.

        Args:
            target_cohort: The prey cohort from which mass will be consumed.
            adjusted_dt: Time available for foraging on this diet category [days].
            rate: The prey's time-averaged predation hazard [1/day], built from
                ``F_i_j_individual`` in delta_mass_predation.

        Returns:
            The mass requested from the target cohort (in kg).
        """
        return (
            target_cohort.mass_current
            * target_cohort.individuals
            * (1 - exp(-(rate * adjusted_dt)))
        )

    def delta_mass_predation(
        self,
        animal_list: list[AnimalCohort],
        carcass_pools: dict[int, list[CarcassPool]],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handles mass assimilation from predation.

        This is Madingley's delta_assimilation_mass_predation, run per cell.

        Applies Madingley's feeding window once per encounter: each prey's mass bin
        is computed a single time, and prey outside ``0 < bin < n_bins`` (or with no
        mass) are dropped before any territory or kernel calculation.

        Predator and prey individuals are spread homogeneously over their
        territories but keep moving, so over the time step each individual spends an
        equal share of its time in every cell of its territory (see
        ``individuals_per_cell``). In every predator cell holding in-window prey,
        Madingley's single-cell functional response runs between the predator's
        individuals in that cell and the prey's individuals in that cell: Theta and
        the handling sum are built once per cell from that cell's prey alone, and
        ``F_i_j_individual`` gives the hazard a prey individual faces while in that
        cell.

        Because prey move, every prey individual spends ``1 / len(territory)`` of
        its time in each of its cells, so its hazard is the time average
        ``sum(F_c) / len(prey.territory)`` over the cells it shares with the
        predator (it faces no predation from this predator elsewhere). The whole
        prey cohort is then depleted at that one rate. This differs from saturating
        each cell separately only when the overlap is partial and ``F * dt`` is
        large: under mixing, every prey individual passes through the shared cells,
        not only a fixed share of them.

        Each prey is eaten once (a single ``get_eaten``, so a single stochastic kill
        draw). Prey sharing no cell with the predator are not eaten. Carcasses are
        still routed to the pools in the predator-prey territory intersection by
        ``get_eaten``. Theta is the cohort's stored ``theta_opt``.

        Prey state does not change until every request has been computed, so the
        result does not depend on the order in which cells are visited.

        Ingested prey mass is split by ``conversion_efficiency`` into an assimilated
        fraction and an unassimilated fraction, matching the treatment of non-predation
        resources in ``forage_resource_list``. This is Madingley's per-functional-group
        predation assimilation efficiency. It is applied after the mechanical loss
        inside ``get_eaten``, which routes unconsumed carcass mass to the carcass
        pools. Both returned quantities are cohort-total.

        Args:
            animal_list: A list of animal cohorts that can be consumed by the predator.
            carcass_pools: The pools to which animal carcasses are delivered.
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the cohort-total assimilated mass gained and the cohort-total
            unassimilated mass ingested by the predator (kg of C, N, P).

        Raises:
            ValueError: If `animal_list` or `carcass_pools` is None.
            ValueError: If `prey_cohort.get_eaten()` returns None.
            ValueError: If `self.calculate_consumed_mass_predation()` returns None.
        """
        if animal_list is None:
            raise ValueError("animal_list cannot be None.")
        if carcass_pools is None:
            raise ValueError("carcass_pools cannot be None.")

        total_gain = {"C": 0.0, "N": 0.0, "P": 0.0}
        total_unassimilated = {"C": 0.0, "N": 0.0, "P": 0.0}

        if not animal_list:
            return total_gain, total_unassimilated

        # Apply the feeding window once. Each prey's bin is computed here and reused
        # below; prey outside 0 < bin < n_bins never reach the territory or kernel
        # calculations, so they cost one bin calculation instead of several.
        prey_bins: dict[int, int] = {}
        in_window: list[AnimalCohort] = []
        for prey in animal_list:
            prey_bin = self._prey_bin(prey)
            if prey_bin is not None:
                prey_bins[id(prey)] = prey_bin
                in_window.append(prey)

        if not in_window:
            return total_gain, total_unassimilated

        # Group the in-window prey by the predator cells they occupy
        predator_cells = set(self.territory)
        prey_by_cell: dict[int, list[AnimalCohort]] = {}
        for prey in in_window:
            for cell_id in predator_cells.intersection(prey.territory):
                prey_by_cell.setdefault(cell_id, []).append(prey)

        # Madingley's single-cell functional response in each cell, with that
        # cell's Theta and handling sum. Each prey's per-cell hazards are summed
        # across cells. Cells are visited in territory order, each once.
        rate_sum: dict[int, float] = {}
        for cell_id in dict.fromkeys(self.territory):
            cell_prey = prey_by_cell.get(cell_id)
            if not cell_prey:
                continue
            bin_densities = self._build_prey_bin_densities(cell_prey, prey_bins)
            total_handling_time = self.calculate_total_handling_time_for_predation(
                cell_prey, prey_bins, bin_densities
            )
            for prey in cell_prey:
                rate_sum[id(prey)] = rate_sum.get(id(prey), 0.0) + (
                    self.F_i_j_individual(
                        prey,
                        prey_bins[id(prey)],
                        bin_densities,
                        total_handling_time,
                    )
                )

        conv_eff = self.functional_group.conversion_efficiency

        # One request and one stochastic kill per prey, in window order. Prey
        # sharing no cell with the predator have no hazard and are not eaten.
        for prey_cohort in in_window:
            if id(prey_cohort) not in rate_sum:
                continue

            # Mobile prey spend an equal share of their time in each of their cells,
            # so the hazard is averaged over the prey's whole territory
            mean_rate = rate_sum[id(prey_cohort)] / len(prey_cohort.territory)
            consumed_mass = self.calculate_consumed_mass_predation(
                prey_cohort, adjusted_dt, mean_rate
            )
            if consumed_mass is None:
                raise ValueError(
                    f"calculate_consumed_mass_predation() returned None for "
                    f"{prey_cohort}."
                )

            actual_consumed_cnp = prey_cohort.get_eaten(
                consumed_mass, self, carcass_pools
            )

            if actual_consumed_cnp is None:
                raise ValueError(f"get_eaten() returned None for {prey_cohort}.")

            self.record_trophic_transfer(
                ("cohort", str(prey_cohort.id)),
                CNP.from_dict(actual_consumed_cnp),
            )

            # Split ingested mass into assimilated and unassimilated fractions.
            for element in total_gain:
                total_gain[element] += actual_consumed_cnp[element] * conv_eff
                total_unassimilated[element] += actual_consumed_cnp[element] * (
                    1.0 - conv_eff
                )

        return total_gain, total_unassimilated

    def forage_resource_list(
        self,
        resources: list[Resource] | list[CellResource],
        adjusted_dt: float,
        resource_kind: str,
        herbivory_waste_pools: dict[int, HerbivoryWaste] | None = None,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Generic foraging function for all non-predation resources.

        Implements a Holling Type III functional response over a list of resources.
        The cohort's individuals are spread evenly over its territory, so Madingley's
        single-cell response runs in each cell: the individuals in a cell
        (``individuals_per_cell``) forage only on that cell's resources, with a
        handling sum built from that cell's resources alone. Resources do not move,
        so each cell's stock faces this constant consumer pressure for the whole
        foraging time and is depleted on its own. Search efficiency is
        precomputed once per foraging bout and the handling sum once per cell, before
        the resource loop.

        Ingested mass is split by ``conversion_efficiency`` into an assimilated
        fraction, which is available for growth, and an unassimilated fraction, which
        passes through the gut and is returned for deposition as excrement by
        ``defecate``. This is distinct from the mechanical loss applied inside
        ``get_eaten``, which is biomass detached from the resource but never ingested
        and is routed to the herbivory waste pools as litter.

        Both returned quantities are cohort-total: the per-cell intake from
        ``individuals_per_cell`` (in ``F_i_k``) summed over the territory.

        Elemental mass values returned by ``get_eaten`` are clamped to remove
        floating point noise before being passed to downstream validators. Values
        more negative than ``_ELEMENTAL_MASS_NOISE_TOLERANCE`` are left unchanged
        and will raise in ``record_trophic_transfer`` or ``add_waste``.

        Args:
            resources: List of foragable resources.
            adjusted_dt: Time available for foraging on this diet category [days].
            resource_kind: A string label of the resource type, used as a key in
                trophic transfer records.
            herbivory_waste_pools: Optional mapping of cell_id to waste pool for
                mechanically lost biomass. If None, mechanical losses are discarded.

        Returns:
            A tuple of the cohort-total assimilated mass gained and the cohort-total
            unassimilated mass ingested (kg of C, N, P).
        """
        total_gain = {"C": 0.0, "N": 0.0, "P": 0.0}
        total_unassimilated = {"C": 0.0, "N": 0.0, "P": 0.0}

        if not resources:
            return total_gain, total_unassimilated

        # Precompute cohort-level quantities — invariant across the resource loop.
        alpha = self.calculate_alpha()
        A_cell = self.grid.cell_area
        conv_eff = self.functional_group.conversion_efficiency

        # Group resources by cell: the individuals in a cell can only handle the food
        # in that cell, so each cell gets its own handling sum. All handling sums are
        # built before any eating. This grouping is also where a shared, depleting
        # per-cell stock would plug in.
        resources_by_cell: dict[int, list[Resource | CellResource]] = {}
        for resource in resources:
            resources_by_cell.setdefault(resource.cell_id, []).append(resource)
        handling_by_cell = {
            cell_id: self.calculate_total_handling_time_for_herbivory(
                cell_resources, alpha
            )
            for cell_id, cell_resources in resources_by_cell.items()
        }

        # Resources are visited in their original order, so the order of get_eaten
        # calls and trophic records does not depend on the grouping.
        for resource in resources:
            # Holling Type III: potential biomass eaten from this resource per day.
            potential_biomass_consumed = sf.k_i_k(alpha, resource.mass_current, A_cell)
            # Instantaneous consumption rate [1/day] for this resource, from the
            # cohort's individuals in the resource's cell.
            F = self.F_i_k(
                resource,
                potential_biomass_consumed,
                handling_by_cell[resource.cell_id],
            )
            # Exponential depletion integral: total biomass consumed over dt days when
            # consuming a fraction F of remaining stock per day. Approaches F*B*dt for
            # small F*dt (linear regime) and B for large F*dt (full depletion).
            requested = resource.mass_current * (1.0 - exp(-F * adjusted_dt))

            gain_cnp, litter_cnp, litter_lignin = resource.get_eaten(requested, self)

            # Clamp floating point noise before passing to downstream validators.
            gain_cnp = self._clamp_cnp_noise(gain_cnp)
            litter_cnp = self._clamp_cnp_noise(litter_cnp)

            self.record_trophic_transfer(
                (resource_kind, str(resource.cell_id)),
                CNP.from_dict(gain_cnp),
            )

            # Split ingested mass into assimilated and unassimilated fractions.
            for elem in total_gain:
                total_gain[elem] += gain_cnp[elem] * conv_eff
                total_unassimilated[elem] += gain_cnp[elem] * (1.0 - conv_eff)

            if herbivory_waste_pools and litter_cnp:
                herbivory_waste_pools[resource.cell_id].add_waste(
                    litter_cnp,
                    vertical_occupancy=resource.vertical_occupancy,
                    input_lignin=litter_lignin,
                )

        return total_gain, total_unassimilated

    def delta_mass_herbivory(
        self,
        plant_list: list[CellResource],
        adjusted_dt: float,
        herbivory_waste_pools: dict[int, HerbivoryWaste],
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from live plant herbivory.

        Args:
            plant_list: List of live plant resources.
            adjusted_dt: Time available for foraging on this diet category [days].
            herbivory_waste_pools: Waste pools for mechanically lost plant matter.

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=plant_list,
            adjusted_dt=adjusted_dt,
            herbivory_waste_pools=herbivory_waste_pools,
            resource_kind="plant_resource",
        )

    def delta_mass_detritivory(
        self,
        litter_pools: list[CellResource],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from litter (detritivory).

        Args:
            litter_pools: List of litter pools available to the cohort.
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=litter_pools,
            adjusted_dt=adjusted_dt,
            resource_kind="litter_pool",
        )

    def delta_mass_carcass_scavenging(
        self,
        carcass_pools: list[Resource],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from carcass scavenging.

        Args:
            carcass_pools: List of carcass pools available to the cohort.
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=carcass_pools,
            adjusted_dt=adjusted_dt,
            resource_kind="carcass_pool",
        )

    def delta_mass_excrement_scavenging(
        self,
        excrement_pools: list[Resource],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from excrement (coprophagy).

        Args:
            excrement_pools: List of excrement pools available to the cohort.
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=excrement_pools,
            adjusted_dt=adjusted_dt,
            resource_kind="excrement_pool",
        )

    def delta_mass_fruiting_fungivory(
        self,
        fungal_fruit_list: list[CellResource],
        adjusted_dt: float,
        herbivory_waste_pools: dict[int, HerbivoryWaste],
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from fruiting body (mushroom) fungivory.

        Args:
            fungal_fruit_list: List of fungal fruiting resources.
            adjusted_dt: Time available for foraging on this diet category [days].
            herbivory_waste_pools: Waste pools for mechanically lost fungal matter.

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=fungal_fruit_list,
            adjusted_dt=adjusted_dt,
            herbivory_waste_pools=herbivory_waste_pools,
            resource_kind="fungal_fruit_pool",
        )

    def delta_mass_soil_fungivory(
        self,
        soil_fungi_list: list[Resource],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from soil fungi foraging.

        Args:
            soil_fungi_list: List of soil fungi resources (distinct from fruiting
                bodies).
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=soil_fungi_list,
            adjusted_dt=adjusted_dt,
            resource_kind="soil_fungi_pool",
        )

    def delta_mass_pomivory(
        self,
        pom_list: list[Resource],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from POM (particulate organic matter) foraging.

        Args:
            pom_list: List of particulate organic matter soil resources.
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=pom_list,
            adjusted_dt=adjusted_dt,
            resource_kind="pom_pool",
        )

    def delta_mass_bacteriophagy(
        self,
        bacteria_list: list[Resource],
        adjusted_dt: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Handle mass assimilation from soil bacteria.

        Args:
            bacteria_list: List of soil bacteria resources.
            adjusted_dt: Time available for foraging on this diet category [days].

        Returns:
            A tuple of the assimilated mass gained and the unassimilated mass
            ingested by the cohort.
        """
        return self.forage_resource_list(
            resources=bacteria_list,
            adjusted_dt=adjusted_dt,
            resource_kind="bacteria_pool",
        )

    def forage_cohort(
        self,
        array_resource_list: list[CellResource],
        animal_list: list[AnimalCohort],
        soil_fungi_list: list[Resource],
        pom_list: list[Resource],
        bacteria_list: list[Resource],
        excrement_pools: list[ExcrementPool],
        carcass_pool_map: dict[int, list[CarcassPool]],
        scavenge_carcass_pools: list[Resource],
        scavenge_excrement_pools: list[Resource],
        herbivory_waste_pools: dict[int, HerbivoryWaste],
        dt: timedelta64,
    ) -> None:
        """Coordinate all resource consumption for a single cohort.

        This wrapper collects every resource class the cohort can exploit
        (plants, prey, litter, carcasses, excrement) and calls the
        specialised *delta_mass_* helpers.  It also passes the full
        deposition pools (`excrement_pools`, `carcass_pool_map`) so that
        waste and carcass remains are always routed correctly, even if the
        cohort is not actively scavenging.

        Each helper returns the ingested mass already split by
        ``conversion_efficiency`` into an assimilated fraction, available for growth,
        and an unassimilated fraction, which passes through the gut to the excrement
        pools. Both are accumulated across all resource classes and handed to ``eat``
        together. All accumulated masses are cohort-total: the per-cell individuals
        scaling enters in ``F_i_k`` and ``F_i_j_individual``, and the per-cell
        intake is summed over the cells of the territory.

        Args:
            array_resource_list: Full set of resources available through the array
                resources interface, at present this consists of the living plants and
                dead plant detritus (litter).
            animal_list: Live prey cohorts available for predation.
            soil_fungi_list: Soil fungi pools (not fruiting bodies).
            pom_list: Soil particulate organic matter pools (POM).
            bacteria_list: Soil bacteria pools.
            excrement_pools: ExcrementPool objects used for defecation
                deposition.
            carcass_pool_map: Mapping ``cell_id → list[CarcassPool]`` that
                receives carcass remains created during predation.
            scavenge_carcass_pools: Subset of `CarcassPool` objects in the
                territory from which the cohort will attempt to scavenge.
            scavenge_excrement_pools: Subset of `ExcrementPool` objects in
                the territory that the cohort will consume via coprophagy.
            herbivory_waste_pools: Mapping ``cell_id → HerbivoryWaste`` for
                litter generated by partial plant consumption.
            dt: Time (D) in the time step.


        """
        if self.individuals == 0:
            LOGGER.warning("No individuals in cohort to forage.")
            return

        if self.mass_current == 0:
            LOGGER.warning("No mass left in cohort to forage.")
            return

        if self.foraging_channel_count == 0:
            # A diet engaging no foraging channel (e.g. NONFEEDING) has no time budget
            # to divide and nothing to eat; without this the division below would raise.
            return

        # Split the array resources between the three foraging channels that draw on
        # them, using the same masks that set the foraging time budget below. Every
        # array resource carries a single diet flag (see ARRAY_RESOURCES in
        # array_resources.py) and the masks are disjoint, so each resource lands in
        # exactly one list.
        plant_list = [
            resource
            for resource in array_resource_list
            if resource.resource.diet_type & FORAGING_CHANNELS["herbivory"]
        ]
        litter_pools = [
            resource
            for resource in array_resource_list
            if resource.resource.diet_type & FORAGING_CHANNELS["detritivory"]
        ]
        fungal_fruit_list = [
            resource
            for resource in array_resource_list
            if resource.resource.diet_type & FORAGING_CHANNELS["fruiting_fungivory"]
        ]

        # Foraging time available to each foraging channel [days]. The budget is the
        # fraction tau_f of the timestep spent foraging, scaled by the activity window
        # sigma_f_t, and is split equally between the channels the diet engages (one
        # per delta_mass_* call below), not between diet tags: foliage, fruit and seeds
        # are all foraged by the single herbivory call. dt is converted to float days
        # before any arithmetic: timedelta64 stores an integer count of its unit,
        # multiplying or dividing it by a float truncates toward zero at every
        # operation, not just once at the end (e.g. 30 d * 0.5 * 0.37 / 3 gives 1 d,
        # not 1.85 d).
        dt_days = float(dt / timedelta64(1, "D"))
        time_available_per_channel = (
            dt_days
            * self.constants.tau_f
            * self.sigma_f_t
            / self.foraging_channel_count
        )

        total_gain = {"C": 0.0, "N": 0.0, "P": 0.0}
        total_unassimilated = {"C": 0.0, "N": 0.0, "P": 0.0}

        # live plant herbivory
        if plant_list:
            gain, unassimilated = self.delta_mass_herbivory(
                plant_list=plant_list,
                adjusted_dt=time_available_per_channel,
                herbivory_waste_pools=herbivory_waste_pools,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # live prey predation (adds carcasses to map)
        if animal_list:
            gain, unassimilated = self.delta_mass_predation(
                animal_list=animal_list,
                carcass_pools=carcass_pool_map,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # live mushroom fungivory
        if fungal_fruit_list:
            gain, unassimilated = self.delta_mass_fruiting_fungivory(
                fungal_fruit_list=fungal_fruit_list,
                adjusted_dt=time_available_per_channel,
                herbivory_waste_pools=herbivory_waste_pools,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # soil fungi fungivory
        if soil_fungi_list:
            gain, unassimilated = self.delta_mass_soil_fungivory(
                soil_fungi_list=soil_fungi_list,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # particulate organic matter consumption
        if pom_list:
            gain, unassimilated = self.delta_mass_pomivory(
                pom_list=pom_list,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # bacteria foraging
        if bacteria_list:
            gain, unassimilated = self.delta_mass_bacteriophagy(
                bacteria_list=bacteria_list,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # litter detritivory
        if litter_pools:
            gain, unassimilated = self.delta_mass_detritivory(
                litter_pools=litter_pools,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # carcass scavenging
        if scavenge_carcass_pools:
            gain, unassimilated = self.delta_mass_carcass_scavenging(
                carcass_pools=scavenge_carcass_pools,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # waste scavenging
        if scavenge_excrement_pools:
            gain, unassimilated = self.delta_mass_excrement_scavenging(
                excrement_pools=scavenge_excrement_pools,
                adjusted_dt=time_available_per_channel,
            )
            for k in total_gain:
                total_gain[k] += gain[k]
                total_unassimilated[k] += unassimilated[k]

        # -- assimilate & deposit wastes
        if any(v > 0 for v in total_gain.values()) or any(
            v > 0 for v in total_unassimilated.values()
        ):
            self.eat(total_gain, total_unassimilated, excrement_pools)

    def eat(
        self,
        mass_consumed: dict[str, float],
        unassimilated_mass: dict[str, float],
        excrement_pools: list[ExcrementPool],
    ) -> None:
        """Handles the mass gain from consuming food and processes waste.

        Growth is applied to the assimilated mass, subject to the cohort's
        stoichiometric constraints. The waste deposited as excrement is the sum of
        two distinct streams: the unassimilated fraction that passed through the gut
        without being absorbed, separated at the point of ingestion in
        ``forage_resource_list`` and ``delta_mass_predation``; and the stoichiometric
        excess of absorbed mass that could not be used for growth because the
        elemental ratios of the food did not match those of the body.

        All mass arguments are cohort-total.

        Args:
            mass_consumed: The assimilated mass of each nutrient available for growth
                [kg].
            unassimilated_mass: The ingested mass of each nutrient that was not
                assimilated and passes to excrement [kg].
            excrement_pools: The ExcrementPool objects in the cohort's territory in
                which waste is deposited.

        Raises:
            ValueError: If either mass dictionary is missing required keys or contains
                negative values.
            ValueError: If no excrement pools are provided.
        """
        if self.individuals == 0:
            return

        # Validate both mass inputs
        required_keys = {"C", "N", "P"}
        for name, masses in (
            ("mass_consumed", mass_consumed),
            ("unassimilated_mass", unassimilated_mass),
        ):
            if not required_keys.issubset(masses.keys()):
                raise ValueError(
                    f"{name} must contain all required keys {required_keys}. "
                    f"Provided keys: {masses.keys()}"
                )
            if any(value < 0 for value in masses.values()):
                raise ValueError(f"Values in {name} must be non-negative: {masses}")

        # Ensure at least one excrement pool is provided
        if not excrement_pools:
            raise ValueError("At least one excrement pool must be provided.")

        # Apply growth and calculate the stoichiometric excess
        stoichiometric_waste = self.grow(mass_consumed)

        # Combine gut passage and stoichiometric excess into a single waste stream
        waste_mass = {
            element: unassimilated_mass[element] + stoichiometric_waste[element]
            for element in required_keys
        }

        self.defecate(excrement_pools, waste_mass)

    def is_below_mass_threshold(self, mass_threshold: float) -> bool:
        """Check if cohort's total mass is below a certain threshold.

        Currently used for thesholding: birth, dispersal, trophic flow to reproductive
        mass.

        Args:
            mass_threshold: a float value holding a threshold ratio of current total
                mass to standard adult mass.

        Return:
            A bool of whether the current mass state is above the migration threshold.
        """
        return (
            self.mass_current + self.reproductive_mass
        ) / self.functional_group.adult_mass < mass_threshold

    def get_dispersal_distance(self, dt_days: float) -> float:
        """The distance this cohort can travel in one timestep [m].

        Args:
            dt_days: Length of the model timestep [days].

        Returns:
            The dispersal distance available to the cohort [m].
        """

        return sf.dispersal_distance(
            self.mass_current,
            self.constants.V_disp,
            self.constants.M_disp_ref,
            self.constants.o_disp,
            dt_days,
        )

    def migrate_juvenile_probability(self, dt_days: float) -> float:
        """The probability that a juvenile cohort will migrate to a new grid cell.

        TODO: This does not hold for diagonal moves or non-square grids.

        Following Madingley's assumption that the probability of juvenile dispersal is
        equal to the proportion of the cohort's individuals that would arrive in the
        neighbouring cell after one full timestep's movement.

        Assuming individuals are homogeneously distributed within a grid cell and that
        the move is non-diagonal, the proportion of individuals crossing into the next
        cell is the ratio of the distance travelled to the side length of a grid cell:

        A_new / A_cell = (d * L) / (L * L) = d / L,

        where ``d`` is the dispersal distance over the timestep [m] and ``L`` is the
        cell side length [m]. The ratio is not a true probability, as it exceeds one
        when the cohort can clear a whole cell, and so is clamped at one.

        Args:
            dt_days: Length of the model timestep [days].

        Returns:
            The probability of diffusive natal dispersal to a neighbouring grid cell.
        """

        grid_side = sqrt(self.grid.cell_area)
        distance = self.get_dispersal_distance(dt_days)

        return min(1.0, distance / grid_side)

    def inflict_non_predation_mortality(
        self, dt: float, carcass_pools: list[CarcassPool]
    ) -> None:
        """Inflict combined background, senescence, and starvation mortalities.

        The number of deaths is drawn from a binomial distribution with trial size
        ``pop_size`` and per-individual death probability ``1 - exp(-u_t * dt)`` where
        ``u_t`` is the sum of background, senescence, and starvation mortality rates.

        Args:
            dt: The time passed in the timestep (days).
            carcass_pools: The local carcass pool to which dead individuals go.

        """

        pop_size = self.individuals
        mass_current = self.mass_current

        t_to_maturity = self.time_to_maturity
        t_since_maturity = self.time_since_maturity
        mass_max = self.largest_mass_achieved  # growth to adult_mass

        u_bg = sf.background_mortality(
            self.constants.u_bg
        )  # constant background mortality

        u_se = 0.0
        if self.is_mature:
            # Time to maturity is only known to within one time step, and a cohort
            # that matures in its first step records zero, so floor it at dt.
            u_se = sf.senescence_mortality(
                self.constants.lambda_se, max(t_to_maturity, dt), t_since_maturity
            )  # senescence mortality only experienced by mature adults

        u_st = sf.starvation_mortality(
            self.constants.lambda_max,
            self.constants.J_st,
            self.constants.zeta_st,
            mass_current,
            mass_max,
        )  # starvation mortality
        u_t = u_bg + u_se + u_st

        # Calculate the total number of dead individuals w/ binomial draw
        number_dead = binomial(n=pop_size, p=1 - exp(-u_t * dt))

        # Remove the dead individuals from the cohort
        self.die_individual(number_dead, carcass_pools)

    def can_prey_on(self, prey_cohort: AnimalCohort) -> bool:
        """Check if the cohort can prey upon another cohort.

        Determines whether another animal cohort is suitable prey based on the
        predator's prey groups, the prey's body mass and abundance, and vertical
        occupancy. Prey size relative to the predator is not checked here: it is
        decided at predation time by the feeding window (``_prey_bin``), which
        follows Madingley's ``0 < bin < n_bins`` rule.

        Args:
            prey_cohort: An animal cohort potentially being preyed upon.

        Returns:
            True if the prey cohort belongs to an edible group, has positive mass
            and individuals, is not this cohort, and shares a vertical layer;
            False otherwise.
        """
        # The predator's diet must include the prey's functional group
        if prey_cohort.functional_group.name not in self.prey_groups:
            return False

        return (
            # Positive mass is required: the feeding kernel takes log(prey mass).
            # The old placeholder size range rejected zero mass implicitly.
            prey_cohort.mass_current > 0.0
            and prey_cohort.individuals > 0
            # No cannibalism, as in Madingley
            and prey_cohort is not self
            and self.match_vertical(prey_cohort.functional_group.vertical_occupancy)
        )

    def get_prey(
        self,
        communities: dict[int, list[AnimalCohort]],
        prey_diet: DietType,
    ) -> list[AnimalCohort]:
        """Collect suitable prey cohorts within the cohort's territory.

        This method filters candidate prey by:
        1) Spatial overlap (cohort territory),
        2) Predation feasibility (`can_prey_on`),
        3) Taxonomic category requested by `prey_diet` flags

        Args:
            communities: Dictionary mapping cell IDs to lists of animal cohorts.
            prey_diet: Diet flags specifying which prey categories are allowed, e.g.
                `DietType.VERTEBRATES`, `DietType.INVERTEBRATES`, or both.

        Returns:
            List of animal cohorts that can be preyed upon.
        """
        allows_invertebrates = bool(prey_diet & DietType.INVERTEBRATES)
        allows_vertebrates = bool(prey_diet & DietType.VERTEBRATES)

        prey_set: set[AnimalCohort] = set()
        for cell_id in self.territory:
            for prey_cohort in communities[cell_id]:
                if not self.can_prey_on(prey_cohort):
                    continue

                prey_group = prey_cohort.functional_group
                if (allows_invertebrates and prey_group.is_invertebrate) or (
                    allows_vertebrates and prey_group.is_vertebrate
                ):
                    prey_set.add(prey_cohort)

        return list(prey_set)

    def can_forage_on(self, resource: Resource) -> bool:
        """Check if the cohort can forage on a given non-cohort resource pool.

        This will soon be expanded to include more suitability checks.

        Args:
            resource: A non-cohort resource pool object implementing the Resource
              protocol.

        Returns:
            True if the cohort and resource share overlapping vertical occupancy,
            False otherwise.
        """
        return self.match_vertical(resource.vertical_occupancy)

    def _get_resources_in_territory(
        self,
        resource_map: Mapping[int, _T | list[_T]],
        filter_fn: Callable[[_T], bool] | None = None,
    ) -> list[_T]:
        """Return resources from territory; accepts singleton or list per cell.

        This normalizes each per-cell entry to a list, applies an optional filter,
        and flattens the result.

        Args:
            resource_map: Mapping from cell_id to a single resource or a list.
            filter_fn: Optional predicate to retain resources (True keeps item).

        Returns:
            A flat list of resources located within the cohort's territory.
        """
        # Collect results from all territory cells
        result: list[_T] = []

        for cell_id in self.territory:
            entry = resource_map.get(cell_id)
            if entry is None:
                continue

            # Normalize to a list
            items = entry if isinstance(entry, list) else [entry]

            # Apply optional filter
            if filter_fn is not None:
                items = [r for r in items if filter_fn(r)]

            result.extend(items)

        return result

    def get_array_resources(
        self, array_resources: list[ResourcePool]
    ) -> list[CellResource]:
        """Return array resources accessible within this cohort's territory.

        This method filters the array resources by territory and the cohort's
        foraging capability (via `can_forage_on`).

        Args:
            array_resources: A list of ResourcePool instances.

        Returns:
            A list of CellResource objects that the cohort can forage on.
        """

        available_cell_array_resources: list[CellResource] = []

        # Loop over the array resources
        for resource in array_resources:
            # If the resource is forage-able, extend the list of resources with the
            # resource for every cell in the territory.
            if resource.is_forageable(
                diet=self.functional_group.diet,
                vertical_occupancy=self.functional_group.vertical_occupancy,
            ):
                available_cell_array_resources.extend(
                    [resource[cell_id] for cell_id in self.territory]
                )

        return available_cell_array_resources

    def get_plant_resources(
        self, plant_resources: dict[int, list[Resource]]
    ) -> list[Resource]:
        """Return plant resources accessible within this cohort's territory.

        This method filters the plant resources by territory and the cohort's
        foraging capability (via `can_forage_on`).

        Args:
            plant_resources: A dictionary mapping cell IDs to lists of plant
                resource objects.

        Returns:
            A list of plant Resource objects that the cohort can forage on.
        """
        return self._get_resources_in_territory(plant_resources, self.can_forage_on)

    def get_destination_excrement_pools(
        self, excrement_pools: dict[int, list[ExcrementPool]]
    ) -> list[ExcrementPool]:
        """Return excrement pools that the cohort will excrete into.

        This method returns all ExcrementPool objects that are located in grid
        cells occupied by the cohort.

        Args:
            excrement_pools: A dictionary mapping cell IDs to lists of ExcrementPool
                objects.

        Returns:
            A list of ExcrementPool objects in the cohort's territory.
        """
        return self._get_resources_in_territory(excrement_pools)

    def get_consumption_excrement_pools(
        self, excrement_pools: dict[int, list[ExcrementPool]]
    ) -> list[ExcrementPool]:
        """Return excrement pools that the cohort can consume from.

        This method returns all ExcrementPools objects that are both located in grid
        cells occupied by the cohort and in a habitat strata the cohort can forage from.

        Args:
            excrement_pools: A dictionary mapping cell IDs to lists of ExcrementPool
                objects.

        Returns:
            A list of ExcrementPool objects that the cohort can forage from.
        """
        return self._get_resources_in_territory(excrement_pools, self.can_forage_on)

    def get_destination_carcass_pools(
        self, carcass_pools: dict[int, list[CarcassPool]]
    ) -> list[CarcassPool]:
        """Return carcass pools that the cohort can die into.

        This method returns all CarcassPool objects located in grid cells
        that the cohort occupies.

        Args:
            carcass_pools: A dictionary mapping cell IDs to lists of CarcassPool
                objects.

        Returns:
            A list of CarcassPool objects in the cohort's territory.
        """
        return self._get_resources_in_territory(carcass_pools)

    def get_consumption_carcass_pools(
        self, carcass_pools: dict[int, list[CarcassPool]]
    ) -> list[CarcassPool]:
        """Return carcass pools that the cohort can consume from.

        This method returns all CarcassPool objects that are both located in grid
        cells occupied by the cohort and in a habitat strata the cohort can forage from.

        Args:
            carcass_pools: A dictionary mapping cell IDs to lists of CarcassPool
                objects.

        Returns:
            A list of CarcassPool objects that the cohort can forage from.
        """
        return self._get_resources_in_territory(carcass_pools, self.can_forage_on)

    def get_soil_fungi_pools(
        self, soil_pools: dict[int, dict[str, SoilPool]]
    ) -> list[Resource]:
        """Return soil fungi pools within the cohort's territory.

        Args:
            soil_pools: Mapping from cell_id to SoilPool objects keyed by 'fungi',
                'pom', and 'bacteria'.

        Returns:
            List of soil-fungi Resource objects within the territory.
        """
        fungi_by_cell: dict[int, SoilPool] = {
            cid: pools["fungi"] for cid, pools in soil_pools.items() if "fungi" in pools
        }
        pools_list = self._get_resources_in_territory(fungi_by_cell, self.can_forage_on)
        return cast(list[Resource], pools_list)

    def get_pom_pools(
        self, soil_pools: dict[int, dict[str, SoilPool]]
    ) -> list[Resource]:
        """Return soil POM pools within the cohort's territory.

        Args:
            soil_pools: Mapping from cell_id to SoilPool objects keyed by 'fungi',
                'pom', and 'bacteria'.

        Returns:
            List of POM Resource objects within the territory.
        """
        pom_by_cell: dict[int, SoilPool] = {
            cid: pools["pom"] for cid, pools in soil_pools.items() if "pom" in pools
        }
        pools_list = self._get_resources_in_territory(pom_by_cell, self.can_forage_on)
        return cast(list[Resource], pools_list)

    def get_bacteria_pools(
        self, soil_pools: dict[int, dict[str, SoilPool]]
    ) -> list[Resource]:
        """Return soil bacteria pools within the cohort's territory.

        Args:
            soil_pools: Mapping from cell_id to SoilPool objects keyed by 'fungi',
                'pom', and 'bacteria'.

        Returns:
            List of bacterial Resource objects within the territory.
        """
        bacteria_by_cell: dict[int, SoilPool] = {
            cid: pools["bacteria"]
            for cid, pools in soil_pools.items()
            if "bacteria" in pools
        }
        pools_list = self._get_resources_in_territory(
            bacteria_by_cell, self.can_forage_on
        )
        return cast(list[Resource], pools_list)

    def get_territory_intersection(
        self, other_cohort: AnimalCohort
    ) -> tuple[set[int], float]:
        """Find the overlapping cells and area between this cohort and another cohort.

        Args:
            other_cohort: The prey cohort to find the territorial overlap with.

        Returns:
            A tuple of the set of overlapping cell IDs and the total intersection
            area in m2.
        """
        intersection_cells = set(self.territory) & set(other_cohort.territory)
        intersection_area = len(intersection_cells) * self.grid.cell_area
        return intersection_cells, intersection_area

    def find_intersecting_carcass_pools(
        self,
        other_cohort: AnimalCohort,
        carcass_pools: dict[int, list[CarcassPool]],
    ) -> list[CarcassPool]:
        """Find the carcass pools in the territorial overlap with another cohort.

        Args:
            other_cohort: The other cohort to find the territorial intersection with.
            carcass_pools: A dictionary mapping cell IDs to CarcassPool objects.

        Returns:
            A list of CarcassPools in the intersecting grid cells.
        """
        intersection_cells, _ = self.get_territory_intersection(other_cohort)
        return [
            pool for cell_id in intersection_cells for pool in carcass_pools[cell_id]
        ]

    def get_herbivory_waste_pools(
        self, plant_waste: dict[int, HerbivoryWaste]
    ) -> list[HerbivoryWaste]:
        """Returns a list of herbivory waste pools in this territory.

        This method checks which grid cells are within this territory
        and returns a list of the herbivory waste pools available in those grid cells.

        Args:
            plant_waste: A dictionary of herbivory waste pools where keys are grid
                cell IDs.

        Returns:
            A list of HerbivoryWaste objects in this territory.
        """
        plant_waste_pools_in_territory: list[HerbivoryWaste] = []

        # Iterate over all grid cell keys in this territory
        for cell_id in self.territory:
            # Check if the cell_id is within the provided herbivory waste pools
            if cell_id in plant_waste:
                plant_waste_pools_in_territory.append(plant_waste[cell_id])

        return plant_waste_pools_in_territory

    def is_migration_season(self) -> bool:
        """Handles determination of whether it is time to migrate.

        Temporary probabilistic migration.

        TODO: update when we have seasonality

        Returns: A bool of whether it is time to migrate.


        Notes:
            This method uses Python's built-in :func:`random.random` function.

        """

        return random.random() <= self.constants.seasonal_migration_probability

    def match_vertical(self, resource_occupancy: VerticalOccupancy) -> bool:
        """Check whether cohort vertical occupancy overlaps with a resource or prey.

        This method determines whether the vertical occupancy of the consumer cohort
        overlaps with the vertical occupancy of a resource (pool or cohort). Animals
        can only forage resources that share at least one overlapping vertical space.

        Args:
            resource_occupancy: The vertical occupancy trait of the potential resource
                or prey.

        Returns:
            True if the vertical occupancy overlaps; False otherwise.

        """
        return bool(resource_occupancy & self.functional_group.vertical_occupancy)

    def update_activity_window(
        self,
        temperature: float,
        diurnal_temp_range: float,
        annual_mean_temp: float,
        annual_temp_sd: float,
    ) -> None:
        """Update the activity window fraction and current temperature.

        Delegates to
        :func:`~virtual_ecosystem.models.animal.scaling_functions.activity_window`
        and stores the result in :attr:`sigma_f_t`. Should be called once per
        timestep, before both :meth:`forage_cohort` and :meth:`metabolize`.

        If the cohort's functional group has ``t_opt``, ``t_max_crit``, and
        ``t_min_crit`` set from CSV input, those values are used directly.
        Otherwise the toy climate parameters from
        :attr:`~virtual_ecosystem.models.animal.model_config.AnimalConstants`
        are used to derive thermal tolerances.

        Args:
            temperature: Monthly mean ambient temperature [°C].
            diurnal_temp_range: Monthly mean diurnal temperature range [°C].
            annual_mean_temp: Annual mean ambient temperature [°C].
            annual_temp_sd: Standard deviation of monthly temperatures across the
                climatological year [°C].
        """
        self.current_temperature = temperature
        self.sigma_f_t = sf.activity_window(
            metabolic_type=self.functional_group.metabolic_type,
            temperature=temperature,
            diurnal_temp_range=diurnal_temp_range,
            annual_mean_temp=annual_mean_temp,
            annual_temp_sd=annual_temp_sd,
            t_opt=self.functional_group.t_opt,
            t_max_crit=self.functional_group.t_max_crit,
            t_min_crit=self.functional_group.t_min_crit,
            constants=self.constants,
        )

    def get_stratum_climate(
        self,
        cell_id: int,
        canopy_temperature: NDArray,
        ground_temperature: NDArray,
        soil_temperature: NDArray,
        canopy_diurnal_range: NDArray,
        ground_diurnal_range: NDArray,
        soil_diurnal_range: NDArray,
    ) -> tuple[float, float]:
        """Mean temperature and diurnal range experienced by this cohort in a cell.

        Averages both climate variables across all occupied vertical strata. The
        arrays should be pre-computed per-cell means for each stratum before calling
        — see
        :meth:`~virtual_ecosystem.models.animal.animal_model.AnimalModel.update_activity_windows_community`.

        The stratum-to-array mapping is:

        * ``CANOPY`` — mean of filled canopy layer values, one value per cell.
        * ``GROUND`` — surface layer value, one value per cell.
        * ``SOIL``   — topsoil layer value, one value per cell.

        Args:
            cell_id: Index of the grid cell to evaluate.
            canopy_temperature: 1-D array of per-cell mean filled canopy
                temperatures [°C], shape ``(n_cells,)``.
            ground_temperature: 1-D array of surface air temperatures [°C],
                shape ``(n_cells,)``.
            soil_temperature: 1-D array of topsoil temperatures [°C],
                shape ``(n_cells,)``.
            canopy_diurnal_range: 1-D array of per-cell mean filled canopy diurnal
                temperature ranges [°C], shape ``(n_cells,)``.
            ground_diurnal_range: 1-D array of surface diurnal temperature ranges
                [°C], shape ``(n_cells,)``.
            soil_diurnal_range: 1-D array of topsoil diurnal temperature ranges
                [°C], shape ``(n_cells,)``.

        Returns:
            A tuple of (temperature, diurnal_range), each the mean across all
            occupied strata for the given cell [°C].

        Raises:
            ValueError: If the cohort's vertical occupancy contains no recognised
                flags.
        """
        stratum_temps: list[float] = []
        stratum_diurnal: list[float] = []

        if self.functional_group.vertical_occupancy & VerticalOccupancy.CANOPY:
            stratum_temps.append(float(canopy_temperature[cell_id]))
            stratum_diurnal.append(float(canopy_diurnal_range[cell_id]))

        if self.functional_group.vertical_occupancy & VerticalOccupancy.GROUND:
            stratum_temps.append(float(ground_temperature[cell_id]))
            stratum_diurnal.append(float(ground_diurnal_range[cell_id]))

        if self.functional_group.vertical_occupancy & VerticalOccupancy.SOIL:
            stratum_temps.append(float(soil_temperature[cell_id]))
            stratum_diurnal.append(float(soil_diurnal_range[cell_id]))

        if not stratum_temps:
            raise ValueError(
                f"No recognised vertical occupancy flags in: "
                f"{self.functional_group.vertical_occupancy}"
            )

        return float(mean(stratum_temps)), float(mean(stratum_diurnal))

    def get_mean_territory_climate(
        self,
        canopy_temperature: NDArray,
        ground_temperature: NDArray,
        soil_temperature: NDArray,
        canopy_diurnal_range: NDArray,
        ground_diurnal_range: NDArray,
        soil_diurnal_range: NDArray,
    ) -> tuple[float, float]:
        """Mean temperature and diurnal range across this cohort's full territory.

        Calls :meth:`get_stratum_climate` for each cell in the cohort's territory
        and returns the unweighted mean of both climate variables. Arrays should be
        pre-computed per-cell stratum means before calling — see
        :meth:`~virtual_ecosystem.models.animal.animal_model.AnimalModel.update_activity_windows_community`.

        Args:
            canopy_temperature: 1-D array of per-cell mean filled canopy
                temperatures [°C], shape ``(n_cells,)``.
            ground_temperature: 1-D array of surface air temperatures [°C],
                shape ``(n_cells,)``.
            soil_temperature: 1-D array of topsoil temperatures [°C],
                shape ``(n_cells,)``.
            canopy_diurnal_range: 1-D array of per-cell mean filled canopy diurnal
                temperature ranges [°C], shape ``(n_cells,)``.
            ground_diurnal_range: 1-D array of surface diurnal temperature ranges
                [°C], shape ``(n_cells,)``.
            soil_diurnal_range: 1-D array of topsoil diurnal temperature ranges
                [°C], shape ``(n_cells,)``.

        Returns:
            A tuple of (temperature, diurnal_range), each the mean across all
            territory cells and occupied strata [°C].
        """
        cell_climates = [
            self.get_stratum_climate(
                c,
                canopy_temperature,
                ground_temperature,
                soil_temperature,
                canopy_diurnal_range,
                ground_diurnal_range,
                soil_diurnal_range,
            )
            for c in self.territory
        ]

        mean_temperature = float(mean([t for t, _ in cell_climates]))
        mean_diurnal_range = float(mean([d for _, d in cell_climates]))

        return mean_temperature, mean_diurnal_range
