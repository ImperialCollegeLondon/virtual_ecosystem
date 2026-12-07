"""The :mod:`~virtual_ecosystem.models.animal.animal_model` module creates a
:class:`~virtual_ecosystem.models.animal.animal_model.AnimalModel` class as a
child of the :class:`~virtual_ecosystem.core.base_model.BaseModel` class.

At present a lot of the abstract methods of the parent class
(e.g. :func:`~virtual_ecosystem.core.base_model.BaseModel.spinup`) are
overwritten using placeholder functions that don't do anything. This will
change as the Virtual Ecosystem model develops.

The factory method
:func:`~virtual_ecosystem.models.animal.animal_model.AnimalModel.from_config`
exists in a more complete state, and unpacks a small number of parameters
from our currently pretty minimal configuration dictionary. These parameters
are then used to generate a class instance. If errors emerge when converting
the information from the config dictionary to the required types
(e.g. :class:`~numpy.timedelta64`) they are caught and then logged, and at the
end of the unpacking an error is thrown. This error should be caught and
handled by downstream functions so that all model configuration failures can
be reported as one.
"""  # noqa: D205

from __future__ import annotations

import uuid
from itertools import chain
from math import ceil
from random import choice
from typing import Any, cast

from numpy import (
    array,
    asarray,
    float32,
    isnan,
    maximum,
    nanmean,
    random,
    stack,
    timedelta64,
    where,
    zeros,
)
from numpy.random import Generator, default_rng
from numpy.typing import NDArray
from xarray import DataArray

from virtual_ecosystem.core.base_model import BaseModel
from virtual_ecosystem.core.configuration import CompiledConfiguration
from virtual_ecosystem.core.core_components import CoreComponents
from virtual_ecosystem.core.data import Data
from virtual_ecosystem.core.exceptions import InitialisationError
from virtual_ecosystem.core.logger import LOGGER
from virtual_ecosystem.core.model_config import CoreConfiguration
from virtual_ecosystem.models.animal.animal_climate import StratumClimate
from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
from virtual_ecosystem.models.animal.animal_traits import (
    FORAGING_CHANNELS,
    DevelopmentStatus,
    DevelopmentType,
    DietType,
    MigrationType,
    ReproductiveEnvironment,
    ReproductiveType,
)
from virtual_ecosystem.models.animal.array_resources import (
    ARRAY_RESOURCES,
    ArrayResource,
    CellResource,
    ResourcePool,
)
from virtual_ecosystem.models.animal.cnp import CNP, find_microbial_stoichiometries
from virtual_ecosystem.models.animal.decay import (
    CarcassPool,
    ExcrementPool,
    HerbivoryWaste,
    SoilPool,
)
from virtual_ecosystem.models.animal.exporter import (
    AnimalCohortDataExporter,
    ResourcePoolDataExporter,
)
from virtual_ecosystem.models.animal.functional_group import (
    FunctionalGroup,
    get_functional_group_by_name,
    import_functional_groups,
)
from virtual_ecosystem.models.animal.model_config import (
    AnimalConfiguration,
    AnimalConstants,
)
from virtual_ecosystem.models.animal.protocols import Resource
from virtual_ecosystem.models.animal.scaling_functions import (
    biomass_density_to_individuals,
    cells_within_distance,
    heterotroph_normalization_factor,
    prey_group_selection,
    raw_biomass_density_kg_m2,
    stratum_mean_climate,
    thermal_suitability,
)


class AnimalModel(
    BaseModel,
    model_name="animal",
    model_update_bounds=("1 day", "1 month"),
    vars_required_for_init=(
        "subcanopy_vegetation_cnp",
        "subcanopy_seedbank_cnp",
        "canopy_foliage_cnp",
        "canopy_seed_cnp",
        "canopy_fruit_cnp",
        "fallen_seeds_cnp",
        "fallen_fruit_cnp",
        "litter_pool_above_metabolic_cnp",
        "litter_pool_above_structural_cnp",
        "litter_pool_woody_cnp",
        "litter_pool_below_metabolic_cnp",
        "litter_pool_below_structural_cnp",
        "fungal_fruiting_bodies_cnp",
        "subcanopy_vegetation_cnp_consumed",
        "subcanopy_seedbank_cnp_consumed",
        "canopy_foliage_cnp_consumed",
        "canopy_seed_cnp_consumed",
        "canopy_fruit_cnp_consumed",
        "fallen_seeds_cnp_consumed",
        "fallen_fruit_cnp_consumed",
        "subcanopy_vegetation_litter_lignin",
        "subcanopy_seedbank_litter_lignin",
        "senesced_leaf_lignin",
    ),
    vars_populated_by_init=(
        "total_animal_respiration",
        "population_densities",
        "litter_consumed_above_metabolic_cnp",
        "litter_consumed_above_structural_cnp",
        "litter_consumed_woody_cnp",
        "litter_consumed_below_metabolic_cnp",
        "litter_consumed_below_structural_cnp",
        "fungal_fruiting_bodies_consumed_cnp",
    ),
    vars_required_for_update=(
        "canopy_temperature",
        "air_temperature",
        "soil_temperature",
        "diurnal_temperature_range",
        "litter_pool_above_metabolic_cnp",
        "litter_pool_above_structural_cnp",
        "litter_pool_woody_cnp",
        "litter_pool_below_metabolic_cnp",
        "litter_pool_below_structural_cnp",
        "fungal_fruiting_bodies_cnp",
        "soil_cnp_pool_pom",
        "soil_c_pool_bacteria",
        "soil_c_pool_saprotrophic_fungi",
        "soil_c_pool_arbuscular_mycorrhiza",
        "soil_c_pool_ectomycorrhiza",
        "subcanopy_vegetation_cnp",
        "subcanopy_vegetation_litter_lignin",
        "subcanopy_seedbank_cnp",
        "subcanopy_seedbank_litter_lignin",
    ),
    vars_populated_by_first_update=(
        "decomposed_excrement_cnp",
        "decomposed_carcasses_cnp",
        "herbivory_waste_above_cnp",
        "herbivory_waste_above_lignin",
        "herbivory_waste_below_cnp",
        "herbivory_waste_below_lignin",
        "animal_pom_consumption_cnp",
        "animal_bacteria_consumption",
        "animal_saprotrophic_fungi_consumption",
        "animal_ectomycorrhiza_consumption",
        "animal_arbuscular_mycorrhiza_consumption",
    ),
    vars_updated=(
        "decomposed_excrement_cnp",
        "decomposed_carcasses_cnp",
        "herbivory_waste_above_cnp",
        "herbivory_waste_above_lignin",
        "herbivory_waste_below_cnp",
        "herbivory_waste_below_lignin",
        "total_animal_respiration",
        "litter_consumed_above_metabolic_cnp",
        "litter_consumed_above_structural_cnp",
        "litter_consumed_woody_cnp",
        "litter_consumed_below_metabolic_cnp",
        "litter_consumed_below_structural_cnp",
        "fungal_fruiting_bodies_consumed_cnp",
        "animal_pom_consumption_cnp",
        "animal_bacteria_consumption",
        "animal_saprotrophic_fungi_consumption",
        "animal_ectomycorrhiza_consumption",
        "animal_arbuscular_mycorrhiza_consumption",
        "subcanopy_vegetation_cnp_consumed",
        "subcanopy_seedbank_cnp_consumed",
        "canopy_foliage_cnp_consumed",
        "canopy_seed_cnp_consumed",
        "canopy_fruit_cnp_consumed",
        "fallen_seeds_cnp_consumed",
        "fallen_fruit_cnp_consumed",
    ),
):
    """A class describing the animal model.

    Describes the specific functions and attributes that the animal module should
    possess.

    Args:
        data: The data object to be used in the model.
        core_components: The core components used across models.
        animal_cohort_exporter: The export system for animal cohort data.
        resource_pool_exporter: The export system for resource pools.
        density_scaling_method: Which density scaling equation to use in initialization.
        functional_groups: The list of animal functional groups present in the
            simulation.
        microbial_c_n_p_ratios: Biomass stoichiometry of each microbial functional
            group.
        model_constants: An
            :class:`~virtual_ecosystem.models.animal.model_config.AnimalConstants`
            instance, providing constants for the model and setting the density
            scaling method to be used in simulation.
        static: If True, runs in static mode.
    """

    def __init__(
        self,
        data: Data,
        core_components: CoreComponents,
        animal_cohort_exporter: AnimalCohortDataExporter,
        resource_pool_exporter: ResourcePoolDataExporter,
        functional_groups: list[FunctionalGroup],
        microbial_c_n_p_ratios: dict[str, dict[str, float]],
        model_constants: AnimalConstants = AnimalConstants(),
        static: bool = False,
    ):
        """Animal init function.

        The init function is used only to define class attributes. Any logic should be
        handled in :fun:`~virtual_ecosystem.animal.animal_model._setup`.
        """

        super().__init__(data, core_components, static)

        self.model_constants: AnimalConstants
        """Animal constants."""
        self.rng: Generator
        """Random number generator for cohort-level stochastic draws.
        TODO: seed from configuration."""
        self.communities: dict[int, list[AnimalCohort]]
        """Animal communities with grid cell IDs and lists of AnimalCohorts."""
        self.active_cohorts: dict[uuid.UUID, AnimalCohort]
        """A dictionary of all active animal cohorts and their unique ids."""
        self.migrated_cohorts: dict[uuid.UUID, AnimalCohort]
        """A dictionary of all migrated animal cohorts and their unique ids."""
        self.aquatic_cohorts: dict[uuid.UUID, AnimalCohort]
        """A dictionary of all aquatic animal cohorts and their unique ids."""
        self.update_interval_timedelta: timedelta64
        """Convert pint update_interval to timedelta64 once during initialization."""
        self.functional_groups: list[FunctionalGroup]
        """List of functional groups in the model."""
        self.array_resources: list[ArrayResource]
        """A list of array resources providing pools for foraging."""
        self.array_resource_pools: list[ResourcePool]
        """A list of the individual resource pools made available through array
        resources."""
        self.excrement_pools: dict[int, list[ExcrementPool]]
        """The excrement pools in the model with associated grid cell ids."""
        self.carcass_pools: dict[int, list[CarcassPool]]
        """The carcass pools in the model with associated grid cell ids."""
        self.herbivory_waste_pools: dict[int, HerbivoryWaste]
        """Pool for plant biomass removed by herbivory but not actually consumed."""
        self.microbial_c_n_p_ratios: dict[str, dict[str, float]]
        """The CNP ratios of the different microbial functional groups."""
        # TODO: make the following two modifiable
        self.target_cohorts_per_fg: int
        """The target number of cohorts per functional group in each grid cell."""
        self.minimum_cohort_size: int
        """The minimum number of individuals to initialize a cohort at init."""
        self.soil_pools: dict[int, dict[str, SoilPool]]
        """The animal consumable soil pools with associated grid cell ids."""

        # Set the exporter - this is always set _regardless_ of the static mode.
        self.animal_cohort_exporter: AnimalCohortDataExporter = animal_cohort_exporter
        """Exporter for animal cohort data."""
        self.resource_pool_exporter: ResourcePoolDataExporter = resource_pool_exporter
        """Exporter for resource pools."""

        # Run the setup if the model is not in deep static mode
        if self._run_setup:
            self._setup(
                functional_groups=functional_groups,
                microbial_c_n_p_ratios=microbial_c_n_p_ratios,
                model_constants=model_constants,
            )

    def _setup(
        self,
        functional_groups: list[FunctionalGroup],
        microbial_c_n_p_ratios: dict[str, dict[str, float]],
        model_constants: AnimalConstants,
    ) -> None:
        """Method to setup the animal model specific data variables.

        This method initializes the data variables required by the animal model.
        Microbial stoichiometries have to be supplied so that the availability of
        nutrients to soil consuming taxa can be found.

        TODO: There are concerns about the sequence of method calls that fixed the
            active_cohorts bug. Dig in an see what is going on with when setup is called
            in relation to the rest of init.

        See __init__ for argument descriptions.
        """

        self.model_constants = model_constants

        # Which density scaling equations are used, "damuth" or "madingley"
        self.density_scaling_method = self.model_constants.density_scaling_method

        # total heterotroph biomass, for normalizing densities
        self.total_heterotroph_biomass_density_kg_m2 = (
            self.model_constants.total_heterotroph_biomass_density_kg_m2
        )

        # Length of the update interval [days]. This may be fractional: a "1 month"
        # interval is 30.4375 days.
        self.update_interval_in_days = self.model_timing.update_interval_quantity.to(
            "days"
        ).magnitude

        # The same interval as a timedelta64 at second precision. timedelta64 holds an
        # integer count of its unit and raises on any float, even 2629800.0, so the
        # seconds are rounded to an int first. A day-unit timedelta64 would drop the
        # 0.4375 d of a monthly step.
        self.update_interval_timedelta = timedelta64(
            round(self.model_timing.update_interval_seconds), "s"
        )

        # Check the grid has been set up with rook move neighbours.
        if (
            (self.grid.grid_type != "square")
            or (self.grid._neighbours is None)
            or (max([len(n) for n in self.grid._neighbours]) > 5)
        ):
            msg = (
                "Animal model currently requires a square grid with "
                "rook move neighbours"
            )
            LOGGER.error(msg)
            raise InitialisationError(msg)

        self.functional_groups = functional_groups

        # Initialise the array resources for the model and then the resulting resource
        # pools from those arrays (one resource can provide multiple pools)
        self.array_resources = [
            ArrayResource(definition=defn, grid=self.grid, data=self.data)
            for defn in ARRAY_RESOURCES
        ]

        self.array_resource_pools = list(
            chain.from_iterable(
                [res.get_pools(data=self.data) for res in self.array_resources]
            )
        )

        # TODO - In future, need to take in data on average size of excrement and
        # carcasses pools and their stoichiometries for the initial scavengeable pool
        # parameterisations
        self.excrement_pools = {
            cell_id: [
                ExcrementPool(
                    scavengeable_cnp=CNP(1e-3, 1e-4, 1e-6),
                    decomposed_cnp=CNP(0.0, 0.0, 0.0),
                    cell_id=cell_id,
                )
            ]
            for cell_id in self.grid.cell_id
        }

        self.carcass_pools = {
            cell_id: [
                CarcassPool(
                    scavengeable_cnp=CNP(1e-3, 1e-4, 1e-6),
                    decomposed_cnp=CNP(0.0, 0.0, 0.0),
                    cell_id=cell_id,
                )
            ]
            for cell_id in self.grid.cell_id
        }

        self.herbivory_waste_pools = {
            cell_id: HerbivoryWaste() for cell_id in self.grid.cell_id
        }

        self.thermal_suitability: dict[str, NDArray] | None = None
        """Per-functional-group, per-cell thermal suitability for the current timestep.

        Keyed by functional group name, each value a ``(n_cells,)`` array in [0, 1].
        ``None`` whenever thermal habitat selection is disabled or the climate pass has
        not yet run, in which case dispersal falls back to uniform destination choice
        and territories are built breadth-first.
        """

        self.active_cohorts = {}
        self.communities = {cell_id: list() for cell_id in self.grid.cell_id}
        self.migrated_cohorts = {}
        self.aquatic_cohorts = {}

        self.target_cohorts_per_fg = len(self.grid.cell_id)
        """The target number of cohorts per functional group in each grid cell."""
        self.minimum_cohort_size = 5
        """The minimum number of individuals to initialize a cohort at init."""

        # Microbial C:N:P ratios are then found, and the size of the initial soil pools
        # are populated
        self.microbial_c_n_p_ratios = microbial_c_n_p_ratios
        self.soil_pools = self.populate_soil_pools()

        self.rng = default_rng()  # set the rng

        self._initialize_communities(functional_groups)
        """Create the dictionary of animal communities and populate each community with
        animal cohorts."""

        self.animal_cohort_exporter.dump(
            cohorts=self.active_cohorts.values(),
            time=self.model_timing.start_time,
            time_index=0,
        )

        self.resource_pool_exporter.dump(
            carcass_pools=self.carcass_pools,
            excrement_pools=self.excrement_pools,
            soil_pools=self.soil_pools,
            resource_pools=self.array_resource_pools,
            time=self.model_timing.start_time,
            time_index=0,
        )

        # animal respiration data variable
        # the array should have one value for each animal community
        n_grid_cells = len(self.grid.cell_id)

        # Initialize total_animal_respiration as a DataArray with a single dimension:
        # cell_id
        total_animal_respiration = DataArray(
            zeros(
                n_grid_cells
            ),  # Filled with zeros to start with no carbon production.
            dims=["cell_id"],
            coords={"cell_id": self.grid.cell_id},
            name="total_animal_respiration",
        )

        # Add total_animal_respiration to the Data object.
        self.data["total_animal_respiration"] = total_animal_respiration

        # Population density data variable
        functional_group_names = [fg.name for fg in self.functional_groups]

        # Assuming self.communities is a dict with community_id as keys
        community_ids = self.grid.cell_id

        # Create a multi-dimensional array for population densities
        population_densities = DataArray(
            zeros((len(community_ids), len(functional_group_names)), dtype=float),
            dims=["community_id", "functional_group_id"],
            coords={
                "community_id": community_ids,
                "functional_group_id": functional_group_names,
            },
            name="population_densities",
        )

        # Add to Data object
        self.data["population_densities"] = population_densities

        # initialize values
        self.update_population_densities()

    @classmethod
    def from_config(
        cls,
        data: Data,
        configuration: CompiledConfiguration,
        core_components: CoreComponents,
    ) -> AnimalModel:
        """Factory function to initialise the animal model from configuration.

        This function unpacks the relevant information from the configuration file, and
        then uses it to initialise the model. If any information from the config is
        invalid rather than returning an initialised model instance None is returned.

        Args:
            data: A :class:`~virtual_ecosystem.core.data.Data` instance.
            configuration: A validated Virtual Ecosystem model configuration object.
            core_components: The core components used across models.
        """

        # Extract the validated model configuration from the complete compiled
        # configuration.
        model_configuration: AnimalConfiguration = configuration.get_subconfiguration(
            "animal", AnimalConfiguration
        )

        core_configuration: CoreConfiguration = configuration.get_subconfiguration(
            "core", CoreConfiguration
        )

        functional_groups = import_functional_groups(
            fg_csv_file=model_configuration.functional_group_definitions_path,
            constants=model_configuration.constants,
        )

        # Find microbial stoichiometries based on the config
        microbial_c_n_p_ratios = find_microbial_stoichiometries(config=configuration)

        animal_cohort_exporter = AnimalCohortDataExporter.from_config(
            output_directory=core_configuration.data_output_options.out_path,
            config=model_configuration.cohort_data_export,
        )

        resource_pool_exporter = ResourcePoolDataExporter.from_config(
            output_directory=core_configuration.data_output_options.out_path,
            config=model_configuration.resource_pool_export,
        )

        LOGGER.info(
            "Information required to initialise the animal model successfully "
            "extracted."
        )

        return cls(
            data=data,
            core_components=core_components,
            static=model_configuration.static,
            functional_groups=functional_groups,
            model_constants=model_configuration.constants,
            microbial_c_n_p_ratios=microbial_c_n_p_ratios,
            animal_cohort_exporter=animal_cohort_exporter,
            resource_pool_exporter=resource_pool_exporter,
        )

    def spinup(self) -> None:
        """Placeholder function to spin up the animal model."""

    def _update(self, time_index: int, **kwargs: Any) -> None:
        """Function to step the animal model through time.

        This method sets the order of operations for the animal module. In nature, these
        events would be simultaneous. The ordering within the method is less a question
        of the science and more a question of computational logic and stability.

        Metabolism runs immediately after foraging so that reproductive allocation,
        made at the end of :meth:`metabolize_community`, is net of both assimilation
        and metabolic cost. Birth and metamorphosis therefore see post-metabolism
        mass, and cohorts created by them are not charged metabolism in the timestep
        they appear.

        Args:
            time_index: The index representing the current time step in the data object.
            **kwargs: Further arguments to the update method.
        """

        # TODO: merge problems as community looping is not internal to comm methods
        # TODO: These pools are populated but nothing actually gets done with them at
        # the moment, this will have to change when scavenging gets introduced
        # TODO: the exporter runs AFTER migration events. This creates a mismatch.

        # The soil pools have to be populated again to reflect the changes that will
        # have happened in the last time step for those models
        self.soil_pools = self.populate_soil_pools()

        # Populate the array resource pools
        for pool in self.array_resource_pools:
            pool.set_resources()

        self.reset_trophic_records()
        self.update_activity_windows_community()
        self.forage_community(self.update_interval_timedelta)
        self.metabolize_community(self.update_interval_timedelta)
        self.birth_community()
        self.metamorphose_community()
        self.inflict_non_predation_mortality_community(self.update_interval_timedelta)
        self.migrate_community(self.update_interval_timedelta)
        self.migrate_external_community()
        self.update_community_bookkeeping(self.update_interval_timedelta)
        self.update_cohort_bookkeeping(self.update_interval_timedelta)

        # Now that communities have been updated information required to update the
        # soil and litter models can be extracted
        additions_to_soil = self.calculate_soil_additions()
        soil_consumption = self.calculate_total_soil_consumption(self.soil_pools)
        litter_additions = self.calculate_litter_additions_from_herbivory()

        # Update the data object with the changes to soil and litter pools
        self.data.add_from_dict(additions_to_soil | soil_consumption | litter_additions)

        # Export the consumed masses from the array resource pools
        for pool in self.array_resource_pools:
            pool.write_consumption()

        # Update population densities
        self.update_population_densities()

        # Dump the cohort data to CSV
        self.animal_cohort_exporter.dump(
            cohorts=self.active_cohorts.values(),
            time=self.model_timing.update_datestamps[time_index],
            time_index=time_index,
        )

        self.resource_pool_exporter.dump(
            carcass_pools=self.carcass_pools,
            excrement_pools=self.excrement_pools,
            soil_pools=self.soil_pools,
            resource_pools=self.array_resource_pools,
            time=self.model_timing.update_datestamps[time_index],
            time_index=time_index,
        )

    def _initialize_communities(self, functional_groups: list[FunctionalGroup]) -> None:
        """Initializes the animal communities.

        TODO: Review relationship between birth mass initialization and adult mass in
        heterotroph biomass normalization

        Args:
            functional_groups: The list of functional groups that will populate the
            model.

        """

        self.communities = {cell_id: [] for cell_id in self.grid.cell_id}
        total_area_m2 = self.grid.n_cells * self.grid.cell_area
        target = self.total_heterotroph_biomass_density_kg_m2
        method = self.density_scaling_method

        factor = heterotroph_normalization_factor(functional_groups, target, method)
        for fg in functional_groups:
            total_individuals = biomass_density_to_individuals(
                raw_biomass_density_kg_m2(fg, method) * factor,
                fg.adult_mass,
                total_area_m2,
            )
            cohort_sizes = self._distribute_individuals_to_cohorts(total_individuals)
            cohort_locations = self._assign_cohort_locations(len(cohort_sizes))

            for size, cell_id in zip(cohort_sizes, cohort_locations):
                self.create_new_cohort(
                    functional_group=fg,
                    mass=fg.birth_mass,
                    age=0.0,
                    individuals=size,
                    centroid_key=cell_id,
                )

    def _distribute_individuals_to_cohorts(self, total_individuals: int) -> list[int]:
        """Distribute individuals into cohorts respecting minimum size.

        Args:
            total_individuals: The number of individuals to distribute.

        Returns:
            A list of cohort sizes.
        """
        n_target = self.target_cohorts_per_fg  # ideal number of cohorts
        min_size = self.minimum_cohort_size  # minimum size of cohorts

        if total_individuals < n_target * min_size:
            # if I don't have enough individuals to meet my size and number targets
            # reduce the number of cohorts
            n_target = max(1, total_individuals // min_size)

        base_size = total_individuals // n_target  # the number of indiv in each cohorts
        remainder = total_individuals % n_target  # the leftover number of indiv

        # evenly distribute the remained and return the list of cohort sizes
        return [base_size + 1 if i < remainder else base_size for i in range(n_target)]

    def _assign_cohort_locations(self, n_cohorts: int) -> list[int]:
        """Assign each cohort to a grid cell.

        Args:
            n_cohorts: Number of cohorts to distribute.

        Returns:
            A list of grid cell IDs for each cohort.
        """
        cell_ids = list(self.grid.cell_id)  # a list of all the grid cell ids
        n_cells = len(cell_ids)  # the number of grid cells

        if n_cohorts <= n_cells:  # if more cells than cohorts
            # assign one random cell per cohort without replacement
            return random.choice(cell_ids, size=n_cohorts, replace=False).tolist()
        else:  # if more cohorts than cells
            # one cohort per cell, to start
            locations = cell_ids.copy()
            # randomly select grid cell ids equal to number of remaining cohorts
            extra = random.choice(
                cell_ids, size=n_cohorts - n_cells, replace=True
            ).tolist()
            locations.extend(extra)  # assign the extras to the location list
            return locations

    def update_community_bookkeeping(self, dt: timedelta64) -> None:
        """Perform status updates and cleanup at the community level.

        This includes:
        - Updating timers for migrated or aquatic cohorts
        - Reintegration of previously inactive cohorts
        - Removal of dead cohorts

        Args:
            dt: Time step duration [days].
        """

        self.update_migrated_and_aquatic(dt)
        self.reintegrate_community()
        self.remove_dead_cohort_community()

    def update_cohort_bookkeeping(self, dt: timedelta64) -> None:
        """Perform lifecycle-related updates for each cohort.

        This includes:
        - Increasing age
        - Updating largest mass achieved

        Args:
            dt: Time step duration [days].
        """
        self.increase_age_community(dt)
        self.handle_ontogeny()

    def cleanup(self) -> None:
        """Placeholder function for animal model cleanup."""

    def populate_soil_pools(self) -> dict[int, dict[str, SoilPool]]:
        """Populate the soil pools that animals can consume from.

        Returns:
            A dictionary where keys represent the pool types and values are the
            corresponding SoilPool objects. The following pools are included:

            - "pom": Particulate organic matter
            - "bacteria": Bacteria
            - "fungi": Fungi (i.e. all fungal functional groups)
        """

        soil_organic_matter_types = ("pom", "bacteria", "fungi")

        return {
            cell_id: {
                som_type: SoilPool(
                    pool_name=som_type,
                    cell_id=cell_id,
                    data=self.data,
                    cell_area=self.grid.cell_area,  # OK while area is uniform
                    microbial_simulation_depth=self.core_constants.microbial_simulation_depth,
                    c_n_p_ratios=self.microbial_c_n_p_ratios,
                )
                for som_type in soil_organic_matter_types
            }
            for cell_id in self.grid.cell_id
        }

    def calculate_total_litter_consumption(
        self, litter_pools: dict[int, dict[str, Resource]]
    ) -> dict[str, DataArray]:
        """Compute carbon removed from every litter pool, by cell.

        Args:
            litter_pools: Mapping created at
                model setup.

        Returns:
            Dictionary whose keys are
            ``"litter_consumption_<pool_name>"`` and whose values are 1-D
            :class:`xarray.DataArray` objects (dimension ``cell_id``) containing the
            amount of carbon consumed from each litter pool during the current
            update, expressed in kg C m⁻².
        """
        # List of pool names handled by the model
        litter_types = (
            "above_metabolic",
            "above_structural",
            "woody",
            "below_metabolic",
            "below_structural",
        )

        cell_ids = self.grid.cell_id
        area = self.grid.cell_area  # Cell area is uniform at present

        results: dict[str, DataArray] = {}

        for pool in litter_types:
            # Original stock at the start of the step (kg C m⁻²)
            start_stock = self.data[f"litter_pool_{pool}_cnp"].loc[:, "C"].to_numpy()

            # Current stock after detritivore feeding (kg C m⁻²)
            end_stock = array(
                [litter_pools[cid][pool].mass_current / area for cid in cell_ids]
            )

            # Consumption equals start minus end
            consumption = start_stock - end_stock

            results[f"litter_consumption_{pool}"] = DataArray(
                consumption, dims="cell_id"
            )

        return results

    def calculate_total_soil_consumption(
        self, soil_pools: dict[int, dict[str, SoilPool]]
    ) -> dict[str, DataArray]:
        """Compute carbon and nutrients removed from every soil pool, by cell.

        The soil model treats microbial stoichiometry as fixed so only removal of
        particulate organic nitrogen and phosphorus is calculated explicitly. The soil
        model also subdivides fungi, so this function also calculates how much of the
        fungal removal should come from each group.

        Args:
            soil_pools: Set of soil pools available for animal consumption [kg]

        Returns:
            The rate at which biomass is removed from the relevant soil model pools [kg
            m^-3 day^-1]
        """

        cell_ids = self.grid.cell_id
        area = self.grid.cell_area  # Cell area is uniform at present

        pom_initial_stock = self.data["soil_cnp_pool_pom"].loc[:, "C"].to_numpy()

        pom_final_stock = array(
            [
                soil_pools[cid]["pom"].mass_current
                / (area * self.core_constants.microbial_simulation_depth)
                for cid in cell_ids
            ]
        )

        pom_consumption_carbon = pom_initial_stock - pom_final_stock
        # Calculate nutrient consumptions based on carbon consumption and pool
        # stoichiometric ratios
        pom_c_n_ratios = array(
            [soil_pools[cid]["pom"].mass_cnp.get_ratios()["C:N"] for cid in cell_ids]
        )
        pom_c_p_ratios = array(
            [soil_pools[cid]["pom"].mass_cnp.get_ratios()["C:P"] for cid in cell_ids]
        )
        pom_consumption_nitrogen = pom_consumption_carbon / pom_c_n_ratios
        pom_consumption_phosphorus = pom_consumption_carbon / pom_c_p_ratios

        bacteria_initial_stock = self.data["soil_c_pool_bacteria"].to_numpy()

        bacteria_final_stock = array(
            [
                soil_pools[cid]["bacteria"].mass_current
                / (area * self.core_constants.microbial_simulation_depth)
                for cid in cell_ids
            ]
        )

        bacteria_consumption = bacteria_initial_stock - bacteria_final_stock

        # Have to account for the fact that the values in data object for mycorrhizal
        # fungi can be negative, which is treated as zero for animal consumption
        # purposes
        saprotrophic_fungi_initial_stock = self.data[
            "soil_c_pool_saprotrophic_fungi"
        ].to_numpy()
        arbuscular_mycorrhiza_initial_stock = where(
            self.data["soil_c_pool_arbuscular_mycorrhiza"].to_numpy() > 0,
            self.data["soil_c_pool_arbuscular_mycorrhiza"].to_numpy(),
            0,
        )
        ectomycorrhiza_initial_stock = where(
            self.data["soil_c_pool_ectomycorrhiza"].to_numpy() > 0,
            self.data["soil_c_pool_ectomycorrhiza"].to_numpy(),
            0,
        )
        fungi_initial_stock = (
            saprotrophic_fungi_initial_stock
            + arbuscular_mycorrhiza_initial_stock
            + ectomycorrhiza_initial_stock
        )

        fungi_final_stock = array(
            [
                soil_pools[cid]["fungi"].mass_current
                / (area * self.core_constants.microbial_simulation_depth)
                for cid in cell_ids
            ]
        )
        fungi_consumption = fungi_initial_stock - fungi_final_stock

        # Calculate how much of the fungal consumption is applied to each fungal group
        # based on initial pool sizes
        saprotrophic_fungi_consumption = fungi_consumption * (
            saprotrophic_fungi_initial_stock / fungi_initial_stock
        )
        ectomycorrhiza_consumption = fungi_consumption * (
            ectomycorrhiza_initial_stock / fungi_initial_stock
        )
        arbuscular_mycorrhiza_consumption = fungi_consumption * (
            arbuscular_mycorrhiza_initial_stock / fungi_initial_stock
        )

        return {
            "animal_pom_consumption_cnp": DataArray(
                data=stack(
                    (
                        self.to_per_day(pom_consumption_carbon),
                        self.to_per_day(pom_consumption_nitrogen),
                        self.to_per_day(pom_consumption_phosphorus),
                    ),
                    axis=1,
                ),
                coords={"cell_id": self.data["cell_id"], "element": ["C", "N", "P"]},
            ),
            "animal_bacteria_consumption": DataArray(
                self.to_per_day(bacteria_consumption), dims="cell_id"
            ),
            "animal_saprotrophic_fungi_consumption": DataArray(
                self.to_per_day(saprotrophic_fungi_consumption), dims="cell_id"
            ),
            "animal_ectomycorrhiza_consumption": DataArray(
                self.to_per_day(ectomycorrhiza_consumption), dims="cell_id"
            ),
            "animal_arbuscular_mycorrhiza_consumption": DataArray(
                self.to_per_day(arbuscular_mycorrhiza_consumption), dims="cell_id"
            ),
        }

    def calculate_litter_additions_from_herbivory(self) -> dict[str, DataArray]:
        """Calculate additions to litter due to herbivory mechanical inefficiencies.

        Returns:
            A dictionary containing details of additions to the above and below ground
            litter due to herbivory. This comprises of the masses of carbon, nitrogen
            and phosphorus added [kg], and the proportion of input carbon that is lignin
            [unitless].
        """

        nutrients = ["C", "N", "P"]

        above_cnp = stack(
            [
                array(
                    [
                        self.herbivory_waste_pools[cell_id].above_ground_mass_cnp[
                            nutrient
                        ]
                        for cell_id in self.grid.cell_id
                    ]
                )
                for nutrient in nutrients
            ],
            axis=1,
        )

        above_lignin = [
            self.herbivory_waste_pools[cell_id].above_ground_lignin_proportion
            for cell_id in self.grid.cell_id
        ]

        below_cnp = stack(
            [
                array(
                    [
                        self.herbivory_waste_pools[cell_id].below_ground_mass_cnp[
                            nutrient
                        ]
                        for cell_id in self.grid.cell_id
                    ]
                )
                for nutrient in nutrients
            ],
            axis=1,
        )

        below_lignin = [
            self.herbivory_waste_pools[cell_id].below_ground_lignin_proportion
            for cell_id in self.grid.cell_id
        ]

        # Reset all of the herbivory waste pools to zero
        for waste in self.herbivory_waste_pools.values():
            waste.above_ground_lignin_proportion = 0.0
            waste.below_ground_lignin_proportion = 0.0
            for nutrient in nutrients:
                waste.above_ground_mass_cnp[nutrient] = 0.0
                waste.below_ground_mass_cnp[nutrient] = 0.0

        return {
            "herbivory_waste_above_cnp": DataArray(
                data=above_cnp,
                coords={"cell_id": self.data["cell_id"], "element": ["C", "N", "P"]},
            ),
            "herbivory_waste_above_lignin": DataArray(
                array(above_lignin), dims="cell_id"
            ),
            "herbivory_waste_below_cnp": DataArray(
                data=below_cnp,
                coords={"cell_id": self.data["cell_id"], "element": ["C", "N", "P"]},
            ),
            "herbivory_waste_below_lignin": DataArray(
                array(below_lignin), dims="cell_id"
            ),
        }

    def calculate_soil_additions(self) -> dict[str, DataArray]:
        """Calculate how much animal matter should be transferred to the soil."""

        nutrients = ["C", "N", "P"]

        # Find the size of all decomposed excrement and carcass pools, by cell_id
        decomposed_excrement = {
            nutrient: [
                pool.decomposed_nutrient_per_area(
                    nutrient=nutrient, grid_cell_area=self.grid.cell_area
                )
                for _, pools in self.excrement_pools.items()
                for pool in pools
            ]
            for nutrient in nutrients
        }

        decomposed_carcasses = {
            nutrient: [
                pool.decomposed_nutrient_per_area(
                    nutrient=nutrient, grid_cell_area=self.grid.cell_area
                )
                for _, pools in self.carcass_pools.items()
                for pool in pools
            ]
            for nutrient in nutrients
        }

        # Reset all decomposed excrement pools to zero
        for excrement_pools in self.excrement_pools.values():
            for excrement_pool in excrement_pools:
                excrement_pool.reset()

        for carcass_pools in self.carcass_pools.values():
            for carcass_pool in carcass_pools:
                carcass_pool.reset()

        return {
            "decomposed_excrement_cnp": DataArray(
                data=stack(
                    (
                        self.to_per_day(array(decomposed_excrement["C"])),
                        self.to_per_day(array(decomposed_excrement["N"])),
                        self.to_per_day(array(decomposed_excrement["P"])),
                    ),
                    axis=1,
                ),
                coords={"cell_id": self.data["cell_id"], "element": ["C", "N", "P"]},
            ),
            "decomposed_carcasses_cnp": DataArray(
                data=stack(
                    (
                        self.to_per_day(array(decomposed_carcasses["C"])),
                        self.to_per_day(array(decomposed_carcasses["N"])),
                        self.to_per_day(array(decomposed_carcasses["P"])),
                    ),
                    axis=1,
                ),
                coords={"cell_id": self.data["cell_id"], "element": ["C", "N", "P"]},
            ),
        }

    def to_per_day(self, change: NDArray[float32]) -> NDArray[float32]:
        """Method to convert a change caused by the animal model into a per day rate.

        Args:
            change: Change in pool caused by the animal model [kg m^-2] or [kg m^-3].

        Returns:
            Change converted to a per day rate (which are the units the soil model needs
            it in) units [kg m^-2 day^-1] or [kg m^-3 day^-1].
        """

        return change / self.update_interval_in_days

    def update_population_densities(self) -> None:
        """Updates the densities for each functional group in each community."""

        for community_id, community in self.communities.items():
            # Create a dictionary to accumulate densities by functional group
            fg_density_dict = {}

            for cohort in community:
                fg_name = cohort.functional_group.name
                fg_density = self.calculate_density_for_cohort(cohort)

                # Sum the density for the functional group
                if fg_name not in fg_density_dict:
                    fg_density_dict[fg_name] = 0.0
                fg_density_dict[fg_name] += fg_density

            # Update the corresponding entries in the data variable for each
            # functional group
            for fg_name, fg_density in fg_density_dict.items():
                self.data["population_densities"].loc[
                    {"community_id": community_id, "functional_group_id": fg_name}
                ] = fg_density

    def calculate_density_for_cohort(self, cohort: AnimalCohort) -> float:
        """Calculate the population density for a cohort within a specific community.

        TODO: This will need to be modified for multi-grid occupancy.

        Args:
            cohort: The AnimalCohort object for which to calculate the density.
            community_id: The identifier for the community where the cohort resides.

        Returns:
            The population density of the cohort within the community (individuals/m2).
        """
        # Retrieve the area of the community where the cohort resides
        community_area = self.grid.cell_area

        # Calculate the population density
        population_density = cohort.individuals / community_area

        return population_density

    def abandon_communities(self, cohort: AnimalCohort) -> None:
        """Removes the cohort from the occupancy of every community.

        This method is for use in death or re-initializing territories.

        Args:
            cohort: The cohort to be removed from the occupancy lists.
        """
        for cell_id in cohort.territory:
            self.communities[cell_id] = [
                c for c in self.communities[cell_id] if c.id != cohort.id
            ]

    def update_community_occupancy(
        self, cohort: AnimalCohort, centroid_key: int
    ) -> None:
        """This updates the community lists for animal cohort occupancy.

        This is the single seam through which every territory the model uses is
        built: at cohort creation, on return from the aquatic phase, and after
        migration. Territories grow preferentially into thermally suitable cells
        when the suitability cache is populated, and breadth-first otherwise.

        The cache is empty during model setup, because the climate pass that fills
        it has not yet run, so the territories of the initial cohorts are
        breadth-first. They become suitability-aware the first time they are
        rebuilt, which is to say on the cohort's first migration.

        Args:
            cohort: The animal cohort being updates.
            centroid_key: The grid cell key of the anchoring grid cell.
        """

        suitability = (
            None
            if self.thermal_suitability is None
            else self.thermal_suitability[cohort.functional_group.name]
        )

        territory_cells = cohort.get_territory_cells(centroid_key, suitability)
        cohort.update_territory(territory_cells)

        for cell_id in territory_cells:
            self.communities[cell_id].append(cohort)

    def migrate(self, migrant: AnimalCohort, destination_centroid: int) -> None:
        """Function to move an AnimalCohort between grid cells.

        This function takes a cohort and a destination grid cell, changes the
        centroid of the cohort's territory to be the new cell, and then
        reinitializes the territory around the new centroid.

        TODO: travel distance should be a function of body-size or locomotion once
            multi-grid occupancy is integrated.

        Args:
            migrant: The AnimalCohort moving between AnimalCommunities.
            destination_centroid: The grid cell the cohort is moving to.

        """

        # Leave every cell of the current territory
        self.abandon_communities(migrant)

        # Move the centroid and rebuild the territory around it
        migrant.centroid_key = destination_centroid
        self.update_community_occupancy(migrant, destination_centroid)

    def migrate_community(self, dt: timedelta64) -> None:
        """This handles migrating all cohorts with a centroid in the community.

        This migration method initiates migration for three reasons:
        1) The cohort is starving and needs to move for a chance at resource access
        2) An initial migration event immediately after birth.
        3) Thermal escape with a suitability-weighted destination when the toggle is on.

        The destination is drawn uniformly from the cells the cohort can actually
        reach within its mass-scaled dispersal distance, rather than from the
        immediately adjacent cells alone. Cohorts too slow to clear a single cell
        still move one cell when dispersal is triggered, as the dispersal probability
        already scales with distance.

        Args:
            dt: The time passed in the timestep.
        """

        if any(
            c.centroid_key >= self.grid.n_cells for c in self.active_cohorts.values()
        ):
            raise ValueError("cohort centroid outside self.grid — grid mismatch")

        dt_days = float(dt / timedelta64(1, "D"))

        for cohort in self.active_cohorts.values():
            is_starving = cohort.is_below_mass_threshold(
                # check to see if the cohort is hungry enough to migrate
                self.model_constants.dispersal_mass_threshold
            )
            is_juvenile_and_migrate = (
                # check for juvenile migration
                cohort.age == 0.0
                and random.random() <= cohort.migrate_juvenile_probability(dt_days)
                # probability based on proportion of cohort that could make it to the
                # new cell
            )

            is_thermally_stressed = (
                self.thermal_suitability is not None
                and cohort.sigma_f_t < self.model_constants.thermal_dispersal_threshold
                and random.random()
                <= 1.0
                - (cohort.sigma_f_t / self.model_constants.thermal_dispersal_threshold)
            )
            migrate = is_starving or is_juvenile_and_migrate or is_thermally_stressed

            if not migrate:
                continue

            candidate_keys = cells_within_distance(
                # find all the grid cells within migrating distance
                self.grid,
                cohort.centroid_key,
                cohort.get_dispersal_distance(dt_days),
            )

            if not candidate_keys:
                continue

            self.migrate(cohort, self._select_destination(cohort, candidate_keys))

    def remove_dead_cohort(self, cohort: AnimalCohort) -> None:
        """Removes an AnimalCohort from the model's cohorts and relevant communities.

        This method removes the cohort from every community listed in its territory's
        grid cell keys, and then removes it from the model's main cohort dictionary.

        Args:
            cohort: The AnimalCohort to be removed.

        Raises:
            KeyError: If the cohort ID does not exist in the model's cohorts.
        """
        if cohort.id in self.active_cohorts:
            self.abandon_communities(cohort)
            del self.active_cohorts[cohort.id]
        else:
            raise KeyError(f"Cohort with ID {cohort.id} does not exist.")

    def remove_dead_cohort_community(self) -> None:
        """This handles remove_dead_cohort for all cohorts in a community."""
        # Collect cohorts to remove (to avoid modifying the dictionary during iteration)
        cohorts_to_remove = [
            cohort for cohort in self.active_cohorts.values() if cohort.individuals == 0
        ]

        # Remove each cohort
        for cohort in cohorts_to_remove:
            cohort.is_alive = False
            self.remove_dead_cohort(cohort)

    def birth(self, parent_cohort: AnimalCohort) -> None:
        """Produce offspring for a parent cohort using helper methods.

        This orchestrates the reproduction process, including:
        - Calculating total available reproductive mass.
        - Determining number of offspring.
        - Creating offspring and adding them to the population.
        - Updating parent mass after reproduction.
        - Removing semelparous parents if applicable.

        Args:
            parent_cohort: The parent cohort giving birth.
        """
        reproductive_mass = self.calculate_total_reproductive_mass(parent_cohort)
        number_offspring = self.calculate_offspring_count(
            parent_cohort, reproductive_mass
        )

        if number_offspring == 0:
            return  # Insufficient mass for offspring

        self.create_offspring(parent_cohort, number_offspring)
        self.handle_post_birth_parent_updates(parent_cohort, number_offspring)

    def calculate_total_reproductive_mass(
        self, parent: AnimalCohort
    ) -> dict[str, float]:
        """Calculate total reproductive mass available for offspring.

        For semelparous species, part of the parent's non-reproductive mass
        is also transferred to reproduction as they die after reproducing.

        Args:
            parent: The parent cohort.

        Returns:
            Reproductive mass for C, N, P (kg).
        """
        semelparous_loss = self.calculate_semelparous_mass_loss(parent)

        return {
            "C": parent.reproductive_mass_cnp.C + semelparous_loss["C"],
            "N": parent.reproductive_mass_cnp.N + semelparous_loss["N"],
            "P": parent.reproductive_mass_cnp.P + semelparous_loss["P"],
        }

    def calculate_offspring_count(
        self, parent: AnimalCohort, reproductive_mass: dict[str, float]
    ) -> int:
        """Calculate the maximum number of total offspring based on available mass.

        Each offspring has a defined birth mass, which must be split into C, N, and P.
        The limiting nutrient determines how many offspring can be made.

        Args:
            parent: The parent cohort.
            reproductive_mass: Available reproductive mass (C, N, P).

        Returns:
            Number of offspring.
        """
        birth_mass = parent.functional_group.birth_mass
        birth_c, birth_n, birth_p = self.calculate_birth_mass_cnp(birth_mass, parent)

        # Find the limiting element — how many offspring can be made from each element?
        max_per_parent = min(
            reproductive_mass["C"] / birth_c,
            reproductive_mass["N"] / birth_n,
            reproductive_mass["P"] / birth_p,
        )
        # Total offspring is limited offspring per parent times the number of parents
        return int(max_per_parent * parent.individuals)

    def handle_post_birth_parent_updates(
        self,
        parent: AnimalCohort,
        offspring_count: int,
    ) -> None:
        """Draw down parent mass after reproduction and handle semelparous death.

        ``offspring_count`` is cohort-total, whereas ``reproductive_mass_cnp`` and
        ``mass_cnp`` hold per-individual masses, so the mass spent on offspring is
        converted to a per-parent quantity before it is removed. Reproductive mass is
        drawn first. Any shortfall is met from body mass, which can only be non-zero
        for semelparous parents, whose available mass includes the χ fraction of body
        mass added in ``calculate_total_reproductive_mass``.

        Args:
            parent: The parent cohort.
            offspring_count: Cohort-total number of offspring produced.
        """
        if offspring_count == 0 or parent.individuals == 0:
            return

        birth_c, birth_n, birth_p = self.calculate_birth_mass_cnp(
            parent.functional_group.birth_mass, parent
        )

        # Per-parent mass spent on offspring. offspring_count is floored from the
        # limiting element in calculate_offspring_count, so this never exceeds the
        # per-parent mass made available for reproduction.
        offspring_per_parent = offspring_count / parent.individuals
        spent = {
            "C": offspring_per_parent * birth_c,
            "N": offspring_per_parent * birth_n,
            "P": offspring_per_parent * birth_p,
        }
        available_repro = {
            "C": parent.reproductive_mass_cnp.C,
            "N": parent.reproductive_mass_cnp.N,
            "P": parent.reproductive_mass_cnp.P,
        }

        # Reproductive mass first, then body mass (semelparous χ contribution only)
        from_repro = {e: min(spent[e], available_repro[e]) for e in spent}
        from_body = {e: spent[e] - from_repro[e] for e in spent}

        parent.reproductive_mass_cnp.update(**{e: -m for e, m in from_repro.items()})
        parent.mass_cnp.update(**{e: -m for e, m in from_body.items()})

        if parent.functional_group.reproductive_type is ReproductiveType.SEMELPAROUS:
            self.handle_semelparous_parent_death(parent)

    def handle_semelparous_parent_death(self, parent: AnimalCohort) -> None:
        """Kill a semelparous parent after reproduction, routing remains to carcasses.

        Body mass not spent on offspring, together with any reproductive mass left
        over from flooring the offspring count, is deposited in the carcass pools of
        the parent's territory, so that the reproductive event conserves mass.

        Args:
            parent: The parent cohort.
        """
        # Fold leftover reproductive mass into the body so die_individual routes both
        leftover = parent.reproductive_mass_cnp
        parent.mass_cnp.update(C=leftover.C, N=leftover.N, P=leftover.P)
        parent.reproductive_mass_cnp = CNP(0.0, 0.0, 0.0)

        parent.die_individual(
            parent.individuals, parent.get_destination_carcass_pools(self.carcass_pools)
        )
        parent.is_alive = False
        self.remove_dead_cohort(parent)

    def calculate_semelparous_mass_loss(self, parent: AnimalCohort) -> dict[str, float]:
        """Calculate the mass lost by a semelparous parent after reproduction.

        If the species is not semelparous, returns zero loss.

        Args:
            parent: The parent cohort.

        Returns:
            Dictionary of mass loss (C, N, P).
        """
        if (
            parent.functional_group.reproductive_type
            is not ReproductiveType.SEMELPAROUS
        ):
            return {"C": 0.0, "N": 0.0, "P": 0.0}

        loss_fraction = parent.constants.semelparity_mass_loss

        return {
            "C": parent.mass_cnp.C * loss_fraction,
            "N": parent.mass_cnp.N * loss_fraction,
            "P": parent.mass_cnp.P * loss_fraction,
        }

    def calculate_birth_mass_cnp(
        self, birth_mass: float, parent: AnimalCohort
    ) -> tuple[float, float, float]:
        """Convert total birth mass into carbon, nitrogen, and phosphorus components.

        Args:
            birth_mass: Total birth mass per offspring.
            parent: Parent cohort providing stoichiometry.

        Returns:
            Tuple of (birth_carbon, birth_nitrogen, birth_phosphorus).
        """
        proportions = parent.cnp_proportions
        cnp_birth_mass = birth_mass / parent.wet_per_cnp  # convert wet mass to CNP
        return (
            cnp_birth_mass * proportions["C"],
            cnp_birth_mass * proportions["N"],
            cnp_birth_mass * proportions["P"],
        )

    def create_offspring(
        self, parent: AnimalCohort, number_offspring: int
    ) -> AnimalCohort:
        """Create a new offspring cohort using the parent's offspring group definition.

        Args:
            parent: The parent cohort.
            number_offspring: Number of offspring to create.

        Returns:
            The newly created AnimalCohort.
        """
        offspring_functional_group = get_functional_group_by_name(
            self.functional_groups,
            parent.functional_group.offspring_functional_group,
        )

        # Madingley offspring inherit the parent's theta.
        # Madingley offspring are always the parent's group; in VE they can differ
        # (e.g. butterfly -> caterpillar), and then theta is drawn from the
        # offspring group's distribution instead (no Madingley counterpart).
        inherited_theta = (
            parent.theta_opt
            if offspring_functional_group.name == parent.functional_group.name
            else None
        )

        offspring = self.create_new_cohort(
            functional_group=offspring_functional_group,
            mass=offspring_functional_group.birth_mass,
            age=0.0,
            individuals=number_offspring,
            centroid_key=parent.centroid_key,
            is_birth=True,
            theta_opt=inherited_theta,
        )

        return offspring

    def birth_community(self) -> None:
        """This handles birth for all cohorts in a community."""

        # reproduction occurs for cohorts with sufficient reproductive mass
        for cohort in list(self.active_cohorts.values()):
            if (
                not cohort.is_below_mass_threshold(
                    self.model_constants.birth_mass_threshold
                )
                and cohort.functional_group.reproductive_type
                is not ReproductiveType.NONREPRODUCTIVE
            ):
                self.birth(cohort)

    def forage_community(self, dt: timedelta64) -> None:
        """Loop through each active cohort and trigger resource consumption.

        Diet flags on a cohort determine which resource lists are assembled and
        forwarded to ``cohort.forage_cohort``. The gates use the channel masks in
        :data:`~virtual_ecosystem.models.animal.animal_traits.FORAGING_CHANNELS`, the
        same definition ``forage_cohort`` uses to divide its foraging time, so a list
        is only built for a channel the cohort is budgeted for:

        * ``herbivory`` (ALGAE, FLOWERS, FOLIAGE, FRUIT, SEEDS, NECTAR, WOOD),
          ``detritivory`` (DETRITUS) and ``fruiting_fungivory`` (MUSHROOMS) → array
          resources (live plants, plant litter, fungal fruiting bodies)
        * ``predation`` (VERTEBRATES, INVERTEBRATES) → live prey cohorts
        * ``soil_fungivory`` (FUNGI) → soil fungi
        * ``pomivory`` (POM) → soil POM
        * ``bacteriophagy`` (BACTERIA) → soil bacteria
        * ``carcass_scavenging`` (CARCASSES) → carcass pools
        * ``excrement_scavenging`` (WASTE) → excrement pools

        Args:
            dt: Time step duration.
        """

        for cohort in list(self.active_cohorts.values()):
            # Record the start-of-step mass for the metabolic rate before this cohort
            # eats. Cohorts earlier in the loop eating this one remove individuals, not
            # per-individual mass, so this is still the start-of-step value.
            cohort.start_of_step_mass = cohort.mass_current

            # Safety check territory must be defined
            if cohort.territory is None:
                raise ValueError("The cohort's territory hasn't been defined.")

            diet: DietType = cohort.functional_group.diet

            # Build resource collections based on diet flags
            array_resource_list: list[CellResource] = []
            prey_list: list[AnimalCohort] = []
            soil_fungi_list: list[Resource] = []
            pom_list: list[Resource] = []
            bacteria_list: list[Resource] = []
            scavenge_carcass_pools: list[Resource] = []
            scavenge_waste_pools: list[Resource] = []

            # Deposition targets (always passed)
            excrement_pools = cohort.get_destination_excrement_pools(
                self.excrement_pools
            )
            carcass_pool_map = self.carcass_pools

            # Array resources: live plants, plant litter and fungal fruiting bodies
            if diet & (
                FORAGING_CHANNELS["herbivory"]
                | FORAGING_CHANNELS["detritivory"]
                | FORAGING_CHANNELS["fruiting_fungivory"]
            ):
                array_resource_list = cohort.get_array_resources(
                    self.array_resource_pools
                )

            # Live prey (taxonomically filtered)
            prey_flags = diet & FORAGING_CHANNELS["predation"]
            if prey_flags:
                prey_list = cohort.get_prey(
                    communities=self.communities,
                    prey_diet=prey_flags,
                )

            # Soil fungi
            if diet & FORAGING_CHANNELS["soil_fungivory"]:
                soil_fungi_list = cohort.get_soil_fungi_pools(self.soil_pools)

            # Soil POM
            if diet & FORAGING_CHANNELS["pomivory"]:
                pom_list = cohort.get_pom_pools(self.soil_pools)

            # Soil bacteria
            if diet & FORAGING_CHANNELS["bacteriophagy"]:
                bacteria_list = cohort.get_bacteria_pools(self.soil_pools)

            # Carcass scavenging
            if diet & FORAGING_CHANNELS["carcass_scavenging"]:
                scavenge_carcass_pools = cast(
                    list[Resource],
                    cohort.get_consumption_carcass_pools(self.carcass_pools),
                )

            # Coprophagy
            # Coprophagy
            if diet & FORAGING_CHANNELS["excrement_scavenging"]:
                scavenge_waste_pools = cast(
                    list[Resource],
                    cohort.get_consumption_excrement_pools(self.excrement_pools),
                )

            # Delegate to cohort-level foraging
            cohort.forage_cohort(
                array_resource_list=array_resource_list,
                animal_list=prey_list,
                soil_fungi_list=soil_fungi_list,
                pom_list=pom_list,
                bacteria_list=bacteria_list,
                excrement_pools=excrement_pools,  # for defecation
                carcass_pool_map=carcass_pool_map,  # for prey remains
                scavenge_carcass_pools=scavenge_carcass_pools,
                scavenge_excrement_pools=scavenge_waste_pools,
                herbivory_waste_pools=self.herbivory_waste_pools,
                dt=dt,
            )

        # Remove cohorts that died during foraging
        self.remove_dead_cohort_community()

    def metabolize_community(self, dt: timedelta64) -> None:
        """Handle metabolism for every active cohort.

        Each cohort metabolizes exactly once per timestep at the territory-mean
        temperature stored in
        :attr:`~virtual_ecosystem.models.animal.animal_cohorts.AnimalCohort.current_temperature`,
        set by the preceding call to :meth:`update_activity_windows_community`, so that
        the temperature in the metabolic rate equation matches the one used to derive
        ``sigma_f_t``.

        Metabolism runs immediately after foraging. The metabolic rate is calculated
        from each cohort's start-of-step mass, recorded in :meth:`forage_community`,
        as in Madingley. Once the cost is removed, any body mass above the allocation
        ceiling is moved to reproductive mass, so that reproductive allocation is net
        of metabolism. Birth and metamorphosis, which run afterwards, therefore see
        post-metabolism mass.

        A cohort is registered in the community of every cell in its territory, so
        iterating over communities would charge a multi-cell cohort once per cell.
        Iteration is therefore over :attr:`active_cohorts`. The resulting wastes are
        spread evenly across the territory: excreta through
        :meth:`~virtual_ecosystem.models.animal.animal_cohorts.AnimalCohort.excrete`,
        which divides across the pools it is given, and respired carbon as an equal
        share to each territory cell.

        Args:
            dt: Number of days over which the metabolic costs should be calculated.
        """
        respiration = zeros(self.grid.n_cells)

        for cohort in self.active_cohorts.values():
            metabolic_waste_mass = cohort.metabolize(
                cohort.current_temperature, dt, rate_mass=cohort.start_of_step_mass
            )
            respired, excreta = cohort.partition_metabolic_waste(metabolic_waste_mass)

            share = respired / len(cohort.territory)
            for cell_id in cohort.territory:
                respiration[cell_id] += share

            cohort.excrete(
                excreta, cohort.get_destination_excrement_pools(self.excrement_pools)
            )

            # With growth and metabolism both applied, body mass above the ceiling is
            # the net surplus, which is allocated to reproduction.
            cohort.allocate_to_reproduction()

        self.data["total_animal_respiration"].values[:] += respiration

    def increase_age_community(self, dt: timedelta64) -> None:
        """This handles age for all cohorts in a community.

        Args:
            dt: Number of days over which the metabolic costs should be calculated.

        """
        for cohort in self.active_cohorts.values():
            cohort.increase_age(dt)

    def handle_ontogeny(self) -> None:
        """Update largest body mass achieved for immature cohorts.

        This is used to support ontogeny-aware starvation calculations.
        """

        for cohort in self.active_cohorts.values():
            if not cohort.is_mature:
                cohort.update_largest_mass()

    def inflict_non_predation_mortality_community(self, dt: timedelta64) -> None:
        """This handles natural mortality for all cohorts in a community.

        This includes background mortality, starvation, and, for mature cohorts,
        senescence.

        Args:
            dt: Number of days over which the metabolic costs should be calculated.

        """
        number_of_days = float(dt / timedelta64(1, "D"))
        for cohort in list(self.active_cohorts.values()):
            cohort.inflict_non_predation_mortality(
                number_of_days, cohort.get_destination_carcass_pools(self.carcass_pools)
            )
            if cohort.individuals <= 0:
                cohort.is_alive = False
                self.remove_dead_cohort(cohort)

    def metamorphose(self, larval_cohort: AnimalCohort) -> None:
        """This transforms a larval status cohort into an adult status cohort.

        This method takes an indirect developing cohort in its larval form,
        inflicts a mortality rate, and creates an adult cohort of the correct type.

        TODO: Build in a relationship between larval_cohort mass and adult cohort mass.
        TODO: Is adult_mass the correct mass threshold?
        TODO: If the time step drops below a month, this needs an intermediary stage.

        Args:
            larval_cohort: The cohort in its larval stage to be transformed.
        """

        # inflict a mortality
        number_dead = ceil(
            larval_cohort.individuals * larval_cohort.constants.metamorph_mortality
        )
        larval_cohort.die_individual(
            number_dead, larval_cohort.get_destination_carcass_pools(self.carcass_pools)
        )
        # collect the adult functional group
        adult_functional_group = get_functional_group_by_name(
            self.functional_groups,
            larval_cohort.functional_group.offspring_functional_group,
        )

        # create the new adult cohort and update its presence in the simulation
        self.create_new_cohort(
            adult_functional_group,
            adult_functional_group.birth_mass,
            0.0,
            larval_cohort.individuals,
            larval_cohort.centroid_key,
        )

        # remove the larval cohort
        larval_cohort.is_alive = False
        self.remove_dead_cohort(larval_cohort)

    def metamorphose_community(self) -> None:
        """Handle metamorphosis for all applicable cohorts in the community."""

        # Iterate over a static list of cohort values
        for cohort in list(self.active_cohorts.values()):
            if (
                cohort.functional_group.development_type is DevelopmentType.INDIRECT
                and cohort.functional_group.development_status
                is DevelopmentStatus.LARVAL
                and cohort.mass_current >= cohort.functional_group.adult_mass
            ):
                self.metamorphose(cohort)

    def update_migrated_and_aquatic(self, dt: timedelta64) -> None:
        """Handles updating timing on frozen migrated and aquatic cohorts.

        Args:
            dt: The amount of time passed in the update (days).

        """

        dt_float = float(dt / timedelta64(1, "D"))

        for cohort in list(self.migrated_cohorts.values()):
            cohort.remaining_time_away -= dt_float
            if cohort.remaining_time_away <= 0:
                self.reintegrate_cohort(cohort, source="migrated")

        for cohort in list(self.aquatic_cohorts.values()):
            cohort.remaining_time_away -= dt_float
            if cohort.remaining_time_away <= 0:
                self.reintegrate_cohort(cohort, source="aquatic")

    def reintegrate_cohort(self, cohort: AnimalCohort, source: str) -> None:
        """Handles integration of cohorts from migrated/aquatic to active status.

        Args:
            cohort: The animal cohort changing to active status.
            source: Whether the cohort was migrated or aquatic.

        """
        if source == "migrated":
            mortality_rate = cohort.constants.migration_mortality
            self.migrated_cohorts.pop(cohort.id)
        elif source == "aquatic":
            mortality_rate = cohort.constants.aquatic_mortality
            self.aquatic_cohorts.pop(cohort.id)

        deaths = int(cohort.individuals * mortality_rate)
        cohort.individuals -= deaths

        if cohort.individuals > 0:
            cohort.location_status = "active"
            self.active_cohorts[cohort.id] = cohort

            # Reintroduce cohort to its communities
            self.update_community_occupancy(cohort, cohort.centroid_key)

        else:
            cohort.is_alive = False

    def migrate_external(self, cohort: AnimalCohort) -> None:
        """Handles the initiation of external migration events.

        Args:
            cohort: The migrating cohort.
        """
        # Remove cohort from community occupancy
        self.abandon_communities(cohort)

        # Move cohort to migration pool
        cohort.location_status = "migrated"
        cohort.remaining_time_away = cohort.constants.migration_residence_time
        self.migrated_cohorts[cohort.id] = cohort
        self.active_cohorts.pop(cohort.id)

    def migrate_external_community(self) -> None:
        """Cycles through all active cohorts and checks for external migration.

        Only calls `trigger_external_migration` for cohorts that are seasonal migrators.
        """
        for cohort in list(self.active_cohorts.values()):
            if (
                cohort.functional_group.migration_type is MigrationType.SEASONAL
                and cohort.is_migration_season()
            ):
                self.migrate_external(cohort)

    def reintegrate_community(self) -> None:
        """Cycles through all migrated and aquatic cohorts, checking for reintegration.

        Only calls `reintegrate_cohort` when `remaining_time_away` is 0 or less.
        """
        for cohort in list(self.migrated_cohorts.values()):
            if cohort.remaining_time_away <= 0:
                self.reintegrate_cohort(cohort, source="migrated")

        for cohort in list(self.aquatic_cohorts.values()):
            if cohort.remaining_time_away <= 0:
                self.reintegrate_cohort(cohort, source="aquatic")

    def assign_prey_groups(self, cohort: AnimalCohort) -> None:
        """Assign the available prey groups to a given animal cohort.

        This method filters the functional groups present in the model based on the
        diet of the cohort and stores the resulting prey/resource groups on the cohort.
        It should be called whenever a cohort is created or changes functional group.

        Args:
            cohort: The AnimalCohort instance for which to assign prey groups.
        """

        cohort.prey_groups = prey_group_selection(
            cohort.functional_group.diet,
            cohort.functional_group.adult_mass,
            cohort.functional_group.prey_scaling,
            self.functional_groups,
        )

    def create_new_cohort(
        self,
        functional_group: FunctionalGroup,
        mass: float,
        age: float,
        individuals: int,
        centroid_key: int,
        is_birth: bool = False,
        theta_opt: float | None = None,
    ) -> AnimalCohort:
        """Create a new AnimalCohort and register it in the model.

        Args:
            functional_group: Functional group defining cohort traits.
            mass: Body mass (kg) at creation.
            age: Age (days) at creation.
            individuals: Number of individuals in the cohort.
            centroid_key: Grid cell for territorial location.
            is_birth: Whether the cohort is a new offspring (affects aquatic routing).
            theta_opt: Optional optimal pred-prey bodymass ratio.

        Returns:
            A registered AnimalCohort.
        """

        cohort = AnimalCohort(
            functional_group=functional_group,
            mass=mass,
            age=age,
            individuals=individuals,
            centroid_key=centroid_key,
            grid=self.grid,
            constants=self.model_constants,
            core_constants=self.core_constants,
            theta_opt=theta_opt,
            rng=self.rng,
        )

        self.assign_prey_groups(cohort)

        # Register based on birth & aquatic logic
        if (
            is_birth
            and functional_group.reproductive_environment
            is ReproductiveEnvironment.AQUATIC
        ):
            cohort.remaining_time_away = cohort.constants.aquatic_residence_time
            self.aquatic_cohorts[cohort.id] = cohort
        else:
            self.active_cohorts[cohort.id] = cohort
            self.update_community_occupancy(cohort, centroid_key)

        return cohort

    def reset_trophic_records(self) -> None:
        """Reset trophic interaction records for all active cohorts."""
        for cohort in self.active_cohorts.values():
            cohort.reset_trophic_record()

    def update_activity_windows_community(self) -> None:
        """Update the activity window fraction for all cohorts in all communities.

        Per-stratum temperatures and diurnal ranges are pre-computed once per
        timestep as per-cell means by _build_stratum_climate, then
        AnimalCohort.get_mean_territory_climate derives the climate experienced by each
        cohort based on its vertical occupancy. Both variables are averaged across all
        territory cells.

        Note:
            Annual values are per-functional-group reference values resolved once at
            FunctionalGroup construction by averaging placeholder per-stratum terms.
        """

        climate = self._build_stratum_climate()
        self._update_thermal_suitability(climate)

        for cohort in self.active_cohorts.values():
            temperature, diurnal_range = cohort.get_mean_territory_climate(
                climate.canopy_temperature,
                climate.ground_temperature,
                climate.soil_temperature,
                climate.canopy_diurnal_range,
                climate.ground_diurnal_range,
                climate.soil_diurnal_range,
            )

            cohort.update_activity_window(
                temperature=temperature,
                diurnal_temp_range=diurnal_range,
                annual_mean_temp=cohort.functional_group.reference_annual_mean_temp,
                annual_temp_sd=cohort.functional_group.reference_annual_temp_sd,
            )

    def _build_stratum_climate(self) -> StratumClimate:
        """Resolve the abiotic model's layered outputs into per-cell stratum climate.

        Canopy values are the mean across filled canopy layers; ground and soil values
        are taken from the surface and topsoil layers respectively. Where a cell has no
        filled canopy layers, canopy temperature and diurnal range fall back to the
        corresponding ground values to avoid NaN propagation.

        Returns:
            A :class:`~virtual_ecosystem.models.animal.climate.StratumClimate` holding
            six per-cell arrays of shape ``(n_cells,)``.
        """

        lyr = self.layer_structure

        canopy_temp = nanmean(
            self.data["canopy_temperature"][lyr.index_filled_canopy].to_numpy(),
            axis=0,
        )
        ground_temp = self.data["air_temperature"][lyr.index_surface_scalar].to_numpy()
        soil_temp = self.data["soil_temperature"][lyr.index_topsoil_scalar].to_numpy()

        canopy_diurnal = nanmean(
            self.data["diurnal_temperature_range"][lyr.index_filled_canopy].to_numpy(),
            axis=0,
        )
        ground_diurnal = self.data["diurnal_temperature_range"][
            lyr.index_surface_scalar
        ].to_numpy()
        soil_diurnal = self.data["diurnal_temperature_range"][
            lyr.index_topsoil_scalar
        ].to_numpy()

        # If no canopy layers exist at all, nanmean returns a 0-d scalar nan.
        # In either case fall back to ground values for any NaN cells.
        if canopy_temp.ndim == 0 or isnan(canopy_temp).all():
            canopy_temp = ground_temp.copy()
            canopy_diurnal = ground_diurnal.copy()
        else:
            canopy_temp = where(isnan(canopy_temp), ground_temp, canopy_temp)
            canopy_diurnal = where(
                isnan(canopy_diurnal), ground_diurnal, canopy_diurnal
            )

        return StratumClimate(
            canopy_temperature=canopy_temp,
            ground_temperature=ground_temp,
            soil_temperature=soil_temp,
            canopy_diurnal_range=canopy_diurnal,
            ground_diurnal_range=ground_diurnal,
            soil_diurnal_range=soil_diurnal,
        )

    def _update_thermal_suitability(self, climate: StratumClimate) -> None:
        """Rebuild the per-functional-group thermal suitability grid.

        Computes, for each functional group, the per-cell activity window it would
        experience given the current stratum climate. The result is cached on
        :attr:`thermal_suitability` and consumed by both dispersal and territory
        construction.

        Leaves :attr:`thermal_suitability` as ``None`` when thermal habitat selection
        is disabled, so that dispersal falls through to uniform destination choice.

        Args:
            climate: Per-cell, per-stratum climate for the current timestep, as built
                by :meth:`_build_stratum_climate`.
        """

        if not self.model_constants.thermal_habitat_selection:
            self.thermal_suitability = None
            return

        self.thermal_suitability = {
            fg.name: thermal_suitability(
                metabolic_type=fg.metabolic_type,
                temperature=temperature,
                diurnal_temp_range=diurnal,
                annual_mean_temp=fg.reference_annual_mean_temp,
                annual_temp_sd=fg.reference_annual_temp_sd,
                t_opt=fg.t_opt,
                t_max_crit=fg.t_max_crit,
                t_min_crit=fg.t_min_crit,
                constants=self.model_constants,
            )
            for fg in self.functional_groups
            for temperature, diurnal in [
                stratum_mean_climate(fg.vertical_occupancy, climate)
            ]
        }

    def _select_destination(
        self, cohort: AnimalCohort, candidate_keys: list[int]
    ) -> int:
        """Pick a destination cell from the reachable set.

        Uniform when thermal habitat selection is off; otherwise weighted by each
        reachable cell's suitability for the cohort's functional group, raised to
        ``thermal_selection_exponent`` and floored at ``thermal_suitability_floor`` so
        the distribution stays valid even where every reachable cell is lethal.
        """
        if self.thermal_suitability is None:
            return choice(candidate_keys)

        keys = asarray(candidate_keys)
        weights = (
            maximum(
                self.thermal_suitability[cohort.functional_group.name][keys],
                self.model_constants.thermal_suitability_floor,
            )
            ** self.model_constants.thermal_selection_exponent
        )
        return int(random.choice(keys, p=weights / weights.sum()))
