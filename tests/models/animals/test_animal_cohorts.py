"""Test module for animal_cohorts.py."""

import uuid
from math import exp
from typing import ClassVar

import pytest
from numpy import timedelta64


@pytest.fixture
def ectotherm_functional_group_instance(shared_datadir, constants_instance):
    """Fixture for an animal functional group used in tests."""
    from virtual_ecosystem.models.animal.functional_group import (
        import_functional_groups,
    )

    file = shared_datadir / "example_functional_group_import.csv"
    fg_list = import_functional_groups(file, constants_instance)

    return fg_list[5]


@pytest.fixture
def ectotherm_cohort_instance(
    ectotherm_functional_group_instance,
    animal_data_for_cohorts_instance,
    constants_instance,
):
    """Fixture for an animal cohort used in tests."""
    from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

    return AnimalCohort(
        ectotherm_functional_group_instance,
        100.0,
        1,
        10,
        1,  # centroid
        animal_data_for_cohorts_instance.grid,  # grid
        constants_instance,
    )


@pytest.fixture
def canopy_cohort_instance(
    shared_datadir,
    animal_data_for_cohorts_instance,
    constants_instance,
):
    """Fixture for a canopy-only cohort (swallow, index 11)."""
    from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
    from virtual_ecosystem.models.animal.functional_group import (
        import_functional_groups,
    )

    file = shared_datadir / "example_functional_group_import.csv"
    fg_list = import_functional_groups(file, constants_instance)
    return AnimalCohort(
        fg_list[11],
        0.1,
        1,
        10,
        1,
        animal_data_for_cohorts_instance.grid,
        constants_instance,
    )


@pytest.fixture
def prey_cohort_instance(
    herbivore_functional_group_instance,
    animal_data_for_cohorts_instance,
    constants_instance,
):
    """Fixture for an animal cohort used in tests."""
    from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

    return AnimalCohort(
        herbivore_functional_group_instance,
        100.0,
        1,
        10,
        1,  # centroid
        animal_data_for_cohorts_instance.grid,  # grid
        constants_instance,
    )


def make_test_cohort(
    constants, reproductive_type: str, mass: float, individuals: int = 2
):
    """Build a cohort with adult mass 10 kg on a 3x3 grid, for allocation tests.

    Args:
        constants: An AnimalConstants instance.
        reproductive_type: The functional group's reproductive type.
        mass: Per-individual body mass [kg].
        individuals: Number of individuals.

    Returns:
        The AnimalCohort.
    """
    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
    from virtual_ecosystem.models.animal.functional_group import FunctionalGroup

    grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
    grid.set_closest_neighbours()

    group = FunctionalGroup(
        name="test",
        taxa="mammal",
        diet="herbivore",
        metabolic_type="endothermic",
        reproductive_environment="terrestrial",
        reproductive_type=reproductive_type,
        development_type="direct",
        development_status="adult",
        offspring_functional_group="test",
        excretion_type="ureotelic",
        migration_type="none",
        vertical_occupancy="ground",
        birth_mass=1.0,
        adult_mass=10.0,
        constants=constants,
    )

    return AnimalCohort(
        functional_group=group,
        mass=mass,
        age=100.0,
        individuals=individuals,
        centroid_key=0,
        grid=grid,
        constants=constants,
    )


@pytest.mark.usefixtures("mocker")
class TestAnimalCohort:
    """Test AnimalCohort class."""

    def test_initialization(self, herbivore_cohort_instance):
        """Testing initialization of derived parameters for animal cohorts."""
        assert herbivore_cohort_instance.individuals == 10
        assert herbivore_cohort_instance.mass_current == 10000.0

    @pytest.mark.parametrize(
        "functional_group, mass, age, individuals, error_type",
        [
            (lambda fg: fg, -1000.0, 1.0, 10, ValueError),
            (lambda fg: fg, 1000.0, -1.0, 10, ValueError),
        ],
    )
    def test_invalid_animal_cohort_initialization(
        self,
        herbivore_functional_group_instance,
        functional_group,
        mass,
        age,
        individuals,
        error_type,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test for invalid inputs during AnimalCohort initialization."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        with pytest.raises(error_type):
            AnimalCohort(
                functional_group(herbivore_functional_group_instance),
                mass,
                age,
                individuals,
                1,  # centroid
                animal_data_for_cohorts_instance.grid,  # grid
                constants_instance,
            )

    def test_mass_current(self, herbivore_cohort_instance):
        """Test the mass_current property."""

        expected_mass = sum(
            herbivore_cohort_instance.mass_current * proportion
            for proportion in (
                herbivore_cohort_instance.functional_group.cnp_proportions.values()
            )
        )

        assert herbivore_cohort_instance.mass_current == pytest.approx(
            expected_mass, rel=1e-6
        )

    @pytest.mark.parametrize(
        "cohort_type, dt, initial_mass, metabolic_rate_return_value, expected_loss,"
        "expected_final_mass",
        [
            pytest.param(
                "herbivore",
                timedelta64(1, "D"),
                1000.0,
                1.4794752893674,
                1.4794752893674,
                998.5205247106326,
                id="endotherm_one_day",
            ),
            pytest.param(
                "herbivore",
                timedelta64(3, "D"),
                1000.0,
                1.4794752893674,
                4.4384258681022,
                995.5615741318978,
                id="endotherm_three_days",
            ),
            pytest.param(
                "herbivore",
                timedelta64(1, "D"),
                0.0,
                0.0,
                0.0,
                0.0,
                id="endotherm_zero_mass",
            ),
            pytest.param(
                "ectotherm",
                timedelta64(1, "D"),
                100.0,
                0.04103780086352,
                0.04103780086352,
                99.95896219913648,
                id="ectotherm_one_day",
            ),
            pytest.param(
                "ectotherm",
                timedelta64(1, "D"),
                100.0,
                0.00563293985039,
                0.00563293985039,
                99.99436706014961,
                id="ectotherm_low_rate",
            ),
            pytest.param(
                "ectotherm",
                timedelta64(1, "D"),
                0.0,
                0.0,
                0.0,
                0.0,
                id="ectotherm_zero_mass",
            ),
        ],
    )
    def test_metabolize(
        self,
        mocker,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        cohort_type: str,
        dt: timedelta64,
        initial_mass: float,
        metabolic_rate_return_value: float,
        expected_loss: float,
        expected_final_mass: float,
    ) -> None:
        """Test that metabolism removes body mass in body proportions.

        The metabolic rate is mocked, so the per-individual loss is the rate times the
        number of days and the expected values are literals. Each element must end at
        the final body mass times its body proportion, so the body keeps its
        stoichiometry. The returned waste must be the cohort-total loss of each
        element, also in body proportions.

        The rate must be calculated on whole body mass at the temperature passed in.
        That temperature is in °C and goes through to ``sf.metabolic_rate`` unchanged.

        Args:
            mocker: pytest-mock fixture.
            herbivore_cohort_instance: Endothermic cohort fixture.
            ectotherm_cohort_instance: Ectothermic cohort fixture.
            cohort_type: Which cohort fixture to use.
            dt: Timestep length.
            initial_mass: Per-individual body mass before metabolism [kg].
            metabolic_rate_return_value: Mocked per-individual rate [kg/day].
            expected_loss: Expected per-individual body mass lost [kg].
            expected_final_mass: Expected per-individual body mass after [kg].
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        cohort = (
            herbivore_cohort_instance
            if cohort_type == "herbivore"
            else ectotherm_cohort_instance
        )
        proportions = cohort.cnp_proportions
        cohort.mass_cnp = CNP(**{e: initial_mass * p for e, p in proportions.items()})

        mock_rate = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=metabolic_rate_return_value,
        )

        waste = cohort.metabolize(25.0, dt)

        # Rate calculated on whole body mass, temperature passed through in °C
        assert mock_rate.call_args.kwargs["mass"] == pytest.approx(
            initial_mass, rel=1e-12, abs=0.0
        )
        assert mock_rate.call_args.kwargs["temperature"] == 25.0

        assert cohort.mass_current == pytest.approx(
            expected_final_mass, rel=1e-12, abs=0.0
        )

        for element, proportion in proportions.items():
            # Body keeps its stoichiometry
            assert cohort.mass_cnp[element] == pytest.approx(
                expected_final_mass * proportion, rel=1e-12, abs=0.0
            )
            # Waste is the cohort-total loss of each element, in body proportions
            assert waste[element] == pytest.approx(
                expected_loss * proportion * cohort.individuals, rel=1e-12, abs=0.0
            )

    @pytest.mark.parametrize(
        "rate_per_day, expected_final_mass",
        [
            pytest.param(1.0, 14.0, id="rate_from_start_mass"),
            pytest.param(20.0, 0.0, id="cap_is_current_mass"),
        ],
    )
    def test_metabolize_rate_mass(
        self,
        mocker,
        herbivore_cohort_instance,
        rate_per_day: float,
        expected_final_mass: float,
    ) -> None:
        """Test that rate_mass sets the rate mass but not the cap.

        The body holds 15 kg after growth and the start-of-step mass is 10 kg. The
        rate must be calculated from 10 kg. The cap must be the 15 kg actually
        present: a 20 kg potential loss removes the whole body, not just 10 kg.

        Args:
            mocker: pytest-mock fixture.
            herbivore_cohort_instance: Cohort fixture.
            rate_per_day: Mocked per-individual metabolic rate [kg/day].
            expected_final_mass: Expected per-individual body mass after [kg].
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        cohort = herbivore_cohort_instance
        cohort.mass_cnp = CNP(
            **{e: 15.0 * p for e, p in cohort.cnp_proportions.items()}
        )
        mock_rate = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=rate_per_day,
        )

        cohort.metabolize(25.0, timedelta64(1, "D"), rate_mass=10.0)

        assert mock_rate.call_args.kwargs["mass"] == 10.0
        assert cohort.mass_current == pytest.approx(
            expected_final_mass, abs=1e-12 * 15.0
        )

    def test_metabolize_negative_rate_mass(
        self, mocker, herbivore_cohort_instance
    ) -> None:
        """Test that a negative rate_mass is rejected."""
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=1.0,
        )
        with pytest.raises(ValueError, match="rate_mass cannot be negative"):
            herbivore_cohort_instance.metabolize(
                25.0, timedelta64(1, "D"), rate_mass=-1.0
            )

    @pytest.mark.parametrize(
        "dt, body_cnp",
        [
            pytest.param(
                timedelta64(-1, "D"), {"C": 1.0, "N": 0.5, "P": 0.2}, id="negative_dt"
            ),
            pytest.param(
                timedelta64(1, "D"),
                {"C": -1.0, "N": 0.5, "P": 0.2},
                id="negative_carbon",
            ),
            pytest.param(
                timedelta64(1, "D"),
                {"C": 1.0, "N": -0.5, "P": 0.2},
                id="negative_nitrogen",
            ),
            pytest.param(
                timedelta64(1, "D"),
                {"C": 1.0, "N": 0.5, "P": -0.2},
                id="negative_phosphorus",
            ),
        ],
    )
    def test_metabolize_invalid_inputs(
        self,
        mocker,
        herbivore_cohort_instance,
        dt: timedelta64,
        body_cnp: dict[str, float],
    ) -> None:
        """Test that metabolize rejects a negative timestep or negative body mass.

        The old guard checked carbon only, so the nitrogen and phosphorus cases would
        not have raised.

        Args:
            mocker: pytest-mock fixture.
            herbivore_cohort_instance: Cohort fixture.
            dt: Timestep length.
            body_cnp: Per-individual body mass by element [kg].
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        herbivore_cohort_instance.mass_cnp = CNP(**body_cnp)
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=1.0,
        )

        with pytest.raises(ValueError):
            herbivore_cohort_instance.metabolize(25.0, dt)

    @pytest.mark.parametrize(
        "potential_multiple",
        [
            pytest.param(1.0, id="exactly_body_mass"),
            pytest.param(1.0 + 1e-9, id="just_exceeds_body_mass"),
            pytest.param(1.0e6, id="far_exceeds_body_mass"),
        ],
    )
    def test_metabolize_caps_at_total_body_mass(
        self, mocker, herbivore_cohort_instance, potential_multiple: float
    ) -> None:
        """Test that the metabolic loss is capped at total body mass, not body carbon.

        The old code capped the loss at body carbon, which silently cut the cost. Now
        a potential loss at or above body mass must remove the whole body in body
        proportions.

        Removing ``loss * p`` from each element can leave floating-point residue of
        either sign. The per-element guard must stop it going negative, otherwise
        ``CNP.update`` raises. Any positive residue must be negligible relative to the
        starting mass.

        Args:
            mocker: pytest-mock fixture.
            herbivore_cohort_instance: Cohort fixture.
            potential_multiple: Potential one-day loss as a multiple of body mass.
        """
        cohort = herbivore_cohort_instance
        initial_mass = cohort.mass_current
        initial_cnp = {e: cohort.mass_cnp[e] for e in ("C", "N", "P")}

        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=initial_mass * potential_multiple,
        )

        waste = cohort.metabolize(25.0, timedelta64(1, "D"))

        for element in ("C", "N", "P"):
            assert cohort.mass_cnp[element] >= 0.0
            assert cohort.mass_cnp[element] == pytest.approx(
                0.0, abs=1e-12 * initial_mass
            )
            # The whole of each element leaves the body
            assert waste[element] == pytest.approx(
                initial_cnp[element] * cohort.individuals, rel=1e-12, abs=0.0
            )

        assert sum(waste.values()) == pytest.approx(
            initial_mass * cohort.individuals, rel=1e-12, abs=0.0
        )

    @pytest.mark.parametrize("cohort_type", ["herbivore", "ectotherm"])
    @pytest.mark.parametrize(
        "respiration_proportion",
        [0.0, 0.9, 1.0],
        ids=["none_respired", "partial_respiration", "all_respired"],
    )
    def test_metabolize_conserves_mass(
        self,
        mocker,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        cohort_type: str,
        respiration_proportion: float,
    ) -> None:
        """Test that body mass lost to metabolism equals respiration plus excreta.

        The mocked rate is 1% of body mass per day, so 30 days removes 30% of the
        body. Every unit of each element lost from the body must reach exactly one
        sink. Carbon is split between respiration and excreta. Nitrogen and
        phosphorus all go to excreta, so excreta must now carry non-zero N and P,
        which they never did under carbon-only metabolism.

        Args:
            mocker: pytest-mock fixture.
            herbivore_cohort_instance: Endothermic cohort fixture.
            ectotherm_cohort_instance: Ectothermic cohort fixture.
            cohort_type: Which cohort fixture to use.
            respiration_proportion: Fraction of metabolised carbon respired.
        """
        cohort = (
            herbivore_cohort_instance
            if cohort_type == "herbivore"
            else ectotherm_cohort_instance
        )
        cohort.constants = cohort.constants.model_copy(
            update={"carbon_respiration_proportion": respiration_proportion}
        )

        # Guard against a vacuous N/P check: the fixture must hold N and P
        assert cohort.cnp_proportions["N"] > 0.0
        assert cohort.cnp_proportions["P"] > 0.0

        individuals = cohort.individuals
        initial_mass = cohort.mass_current
        before = {e: cohort.mass_cnp[e] * individuals for e in ("C", "N", "P")}

        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=0.01 * initial_mass,
        )

        waste = cohort.metabolize(25.0, timedelta64(30, "D"))
        respired, excreta = cohort.partition_metabolic_waste(waste)

        lost = {
            e: before[e] - cohort.mass_cnp[e] * individuals for e in ("C", "N", "P")
        }

        # 30 days at 1% per day removes 30% of cohort-total body mass
        assert sum(lost.values()) == pytest.approx(
            0.3 * initial_mass * individuals, rel=1e-12, abs=0.0
        )

        # Each element reaches exactly one sink
        assert respired + excreta["C"] == pytest.approx(lost["C"], rel=1e-12, abs=0.0)
        assert excreta["N"] == pytest.approx(lost["N"], rel=1e-12, abs=0.0)
        assert excreta["P"] == pytest.approx(lost["P"], rel=1e-12, abs=0.0)

        # Excreta now carry nitrogen and phosphorus
        assert excreta["N"] > 0.0
        assert excreta["P"] > 0.0

    @pytest.mark.parametrize(
        "cohort_type, excreta_mass, num_pools",
        [
            ("herbivore", {"C": 100.0, "N": 10.0, "P": 1.0}, 1),
            ("herbivore", {"C": 0.0, "N": 0.0, "P": 0.0}, 1),
            ("ectotherm", {"C": 50.0, "N": 5.0, "P": 0.5}, 1),
            ("ectotherm", {"C": 0.0, "N": 0.0, "P": 0.0}, 1),
            ("herbivore", {"C": 100.0, "N": 10.0, "P": 1.0}, 3),
            ("herbivore", {"C": 0.0, "N": 0.0, "P": 0.0}, 3),
            ("ectotherm", {"C": 50.0, "N": 5.0, "P": 0.5}, 3),
            ("ectotherm", {"C": 0.0, "N": 0.0, "P": 0.0}, 3),
        ],
    )
    def test_excrete(
        self,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        cohort_type,
        excreta_mass,
        num_pools,
        excrement_pools_by_cell_instance,
    ):
        """Testing excrete method for various scenarios using the fixture."""
        # Select the appropriate cohort instance
        cohort_instance = (
            herbivore_cohort_instance
            if cohort_type == "herbivore"
            else ectotherm_cohort_instance
        )

        # Retrieve the excrement pools from the fixture
        excrement_pools = excrement_pools_by_cell_instance[1][:num_pools]

        # Store initial values before excretion
        initial_scavengeable_cnp = {
            nutrient: sum(
                getattr(pool.scavengeable_cnp, nutrient) for pool in excrement_pools
            )
            for nutrient in excreta_mass
        }
        initial_decomposed_cnp = {
            nutrient: sum(
                getattr(pool.decomposed_cnp, nutrient) for pool in excrement_pools
            )
            for nutrient in excreta_mass
        }

        # Call the excrete method
        cohort_instance.excrete(excreta_mass, excrement_pools)

        # Expected results calculation
        excreta_mass_per_community = {
            nutrient: excreta_mass[nutrient] / num_pools for nutrient in excreta_mass
        }
        decay_fraction = cohort_instance.decay_fraction_excrement

        expected_decomposed_cnp = {
            nutrient: initial_decomposed_cnp[nutrient]
            + decay_fraction * excreta_mass_per_community[nutrient] * num_pools
            for nutrient in excreta_mass
        }
        expected_scavengeable_cnp = {
            nutrient: initial_scavengeable_cnp[nutrient]
            + (1 - decay_fraction) * excreta_mass_per_community[nutrient] * num_pools
            for nutrient in excreta_mass
        }

        for excrement_pool in excrement_pools:
            for nutrient in excreta_mass:
                assert getattr(
                    excrement_pool.decomposed_cnp, nutrient
                ) == pytest.approx(expected_decomposed_cnp[nutrient], rel=1e-3)
                assert getattr(
                    excrement_pool.scavengeable_cnp, nutrient
                ) == pytest.approx(expected_scavengeable_cnp[nutrient], rel=1e-3)

    @pytest.mark.parametrize(
        "cohort_type, excreta_mass",
        [
            ("herbivore", {"C": 100.0, "N": 0.0, "P": 0.0}),
            (
                "herbivore",
                {"C": 0.0, "N": 0.0, "P": 0.0},
            ),  # Zero excreta
            ("ectotherm", {"C": 50.0, "N": 0.0, "P": 0.0}),
            (
                "ectotherm",
                {"C": 0.0, "N": 0.0, "P": 0.0},
            ),  # Zero excreta
            ("herbivore", {"C": 100.0, "N": 30.0, "P": 20.0}),  # N, P not respired
        ],
    )
    def test_respire(
        self,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        cohort_type,
        excreta_mass,
    ):
        """Testing respire method for various scenarios."""

        # Select the appropriate cohort instance
        cohort_instance = (
            herbivore_cohort_instance
            if cohort_type == "herbivore"
            else ectotherm_cohort_instance
        )

        # Calculate the expected carbon waste based on the cohort's constants
        expected_carbon_waste = (
            excreta_mass["C"] * cohort_instance.constants.carbon_respiration_proportion
        )

        # Call the respire method
        carbon_waste = cohort_instance.respire(excreta_mass)

        # Check the expected results
        assert carbon_waste == expected_carbon_waste

    @pytest.mark.parametrize(
        "cohort_type, mass_consumed, num_pools",
        [
            ("herbivore", {"C": 100.0, "N": 10.0, "P": 1.0}, 1),
            ("herbivore", {"C": 0.0, "N": 0.0, "P": 0.0}, 1),
            ("ectotherm", {"C": 50.0, "N": 5.0, "P": 0.5}, 1),
            ("ectotherm", {"C": 0.0, "N": 0.0, "P": 0.0}, 1),
            ("herbivore", {"C": 100.0, "N": 10.0, "P": 1.0}, 3),
            ("herbivore", {"C": 0.0, "N": 0.0, "P": 0.0}, 3),
            ("ectotherm", {"C": 50.0, "N": 5.0, "P": 0.5}, 3),
            ("ectotherm", {"C": 0.0, "N": 0.0, "P": 0.0}, 3),
        ],
    )
    def test_defecate(
        self,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        cohort_type,
        mass_consumed,
        num_pools,
        excrement_pools_by_cell_instance,
    ):
        """Testing defecate method for various scenarios using the fixture."""

        # Select the appropriate cohort instance
        cohort_instance = (
            herbivore_cohort_instance
            if cohort_type == "herbivore"
            else ectotherm_cohort_instance
        )

        # Retrieve the excrement pools from the fixture
        excrement_pools = excrement_pools_by_cell_instance[1][:num_pools]

        # Store initial values before defecation
        initial_scavengeable_cnp = {
            nutrient: sum(pool.scavengeable_cnp[nutrient] for pool in excrement_pools)
            for nutrient in mass_consumed
        }
        initial_decomposed_cnp = {
            nutrient: sum(pool.decomposed_cnp[nutrient] for pool in excrement_pools)
            for nutrient in mass_consumed
        }

        # Call the defecate method
        cohort_instance.defecate(excrement_pools, mass_consumed)

        # Expected results calculation: defecate deposits the cohort-total waste as
        # given, applying neither conversion_efficiency nor individuals.
        total_waste_mass = dict(mass_consumed)

        waste_mass_per_community = {
            nutrient: total_waste_mass[nutrient] / num_pools
            for nutrient in total_waste_mass
        }
        decay_fraction = cohort_instance.decay_fraction_excrement

        # Calculate expected decomposed and scavengeable fractions
        expected_decomposed_cnp = {
            nutrient: initial_decomposed_cnp[nutrient]
            + decay_fraction * waste_mass_per_community[nutrient] * num_pools
            for nutrient in mass_consumed
        }
        expected_scavengeable_cnp = {
            nutrient: initial_scavengeable_cnp[nutrient]
            + (1 - decay_fraction) * waste_mass_per_community[nutrient] * num_pools
            for nutrient in mass_consumed
        }

        for excrement_pool in excrement_pools:
            for nutrient in mass_consumed:
                assert excrement_pool.decomposed_cnp[nutrient] == pytest.approx(
                    expected_decomposed_cnp[nutrient], rel=1e-3
                )
                assert excrement_pool.scavengeable_cnp[nutrient] == pytest.approx(
                    expected_scavengeable_cnp[nutrient], rel=1e-3
                )

    @pytest.mark.parametrize(
        "dt, initial_age, final_age",
        [
            (timedelta64(0, "D"), 0.0, 0.0),
            (timedelta64(1, "D"), 0.0, 1.0),
            (timedelta64(0, "D"), 3.0, 3.0),
            (timedelta64(90, "D"), 10.0, 100.0),
        ],
    )
    def test_increase_age(self, herbivore_cohort_instance, dt, initial_age, final_age):
        """Testing aging at varying ages."""
        herbivore_cohort_instance.age = initial_age
        herbivore_cohort_instance.increase_age(dt)
        assert herbivore_cohort_instance.age == final_age

    @pytest.mark.parametrize(
        "initial_individuals, number_of_deaths, expected_final_individuals",
        [
            (0, 0, 0),  # zero_death_empty_pop
            (1000, 0, 1000),  # zero_death_non_empty_pop
            (1, 1, 0),  # single_death_single_pool
            (200, 100, 100),  # multiple_deaths_single_pool
            (1, 1, 0),  # single_death_multiple_pools
            (200, 100, 100),  # multiple_deaths_multiple_pools
        ],
        ids=[
            "zero_death_empty_pop",
            "zero_death_non_empty_pop",
            "single_death_single_pool",
            "multiple_deaths_single_pool",
            "single_death_multiple_pools",
            "multiple_deaths_multiple_pools",
        ],
    )
    def test_die_individual(
        self,
        herbivore_cohort_instance,
        initial_individuals,
        number_of_deaths,
        expected_final_individuals,
        mocker,
    ):
        """Test `die_individual` for zero and positive deaths.

        Ensures that:
        * Zero deaths leave the cohort unchanged and do not touch carcass pools.
        * Positive deaths reduce individuals and transfer the correct mass to carcasses.
        """

        # Set the initial number of individuals
        herbivore_cohort_instance.individuals = initial_individuals

        # Mock update_carcass_pool to prevent it from running real logic
        mock_update_carcass_pool = mocker.patch.object(
            herbivore_cohort_instance, "update_carcass_pool"
        )

        # Call the method under test
        herbivore_cohort_instance.die_individual(number_of_deaths, [])

        # Check the number of individuals after death
        assert herbivore_cohort_instance.individuals == expected_final_individuals

        if number_of_deaths == 0:
            # No deaths -> no carcass mass transfer
            mock_update_carcass_pool.assert_not_called()
        else:
            # Positive deaths -> carcass pool should receive total mass lost
            expected_mass_lost = {
                "C": herbivore_cohort_instance.mass_cnp.C * number_of_deaths,
                "N": herbivore_cohort_instance.mass_cnp.N * number_of_deaths,
                "P": herbivore_cohort_instance.mass_cnp.P * number_of_deaths,
            }

            mock_update_carcass_pool.assert_called_once_with(
                expected_mass_lost["C"],
                expected_mass_lost["N"],
                expected_mass_lost["P"],
                [],
            )

    @pytest.mark.parametrize(
        "carcass_mass, num_pools, decay_fraction, should_raise",
        [
            (
                {"C": 0.0, "N": 0.0, "P": 0.0},
                1,
                0.5,
                False,
            ),  # zero_mass
            (
                {"C": 1000.0, "N": 500.0, "P": 250.0},
                1,
                0.5,
                False,
            ),  # single_pool_distribution
            (
                {"C": 1000.0, "N": 500.0, "P": 250.0},
                2,
                0.5,
                False,
            ),  # multiple_pools_distribution
            (
                {"C": 1000.0, "N": 500.0, "P": 250.0},
                1,
                1.0,
                False,
            ),  # high_decay_fraction
            (
                {"C": 1000.0, "N": 500.0, "P": 250.0},
                1,
                0.0,
                False,
            ),  # low_decay_fraction
            (
                {"C": 1000.0, "N": 500.0, "P": 250.0},
                0,
                0.5,
                True,
            ),  # no_pools_provided
            (
                {"C": -100.0, "N": 500.0, "P": 250.0},
                1,
                0.5,
                True,
            ),  # negative_mass_values
        ],
        ids=[
            "zero_mass",
            "single_pool_distribution",
            "multiple_pools_distribution",
            "high_decay_fraction",
            "low_decay_fraction",
            "no_pools_provided",
            "negative_mass_values",
        ],
    )
    def test_update_carcass_pool(
        self,
        herbivore_cohort_instance,
        carcass_mass,
        num_pools,
        decay_fraction,
        should_raise,
    ):
        """Test carcass mass distribution in update_carcass_pool()."""
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import CarcassPool

        carcass_pools = [
            CarcassPool(
                scavengeable_cnp=CNP(C=500.0, N=100.0, P=50.0),
                decomposed_cnp=CNP(C=0.0, N=0.0, P=0.0),
            )
            for _ in range(num_pools)
        ]

        # Store initial values from the pools
        initial_scavengeable_cnp = {
            nutrient: sum(pool.scavengeable_cnp[nutrient] for pool in carcass_pools)
            for nutrient in carcass_mass
        }
        initial_decomposed_cnp = {
            nutrient: sum(pool.decomposed_cnp[nutrient] for pool in carcass_pools)
            for nutrient in carcass_mass
        }

        # Set the decay fraction
        herbivore_cohort_instance.decay_fraction_carcasses = decay_fraction

        # If expected to raise an error, assert exception is raised
        if should_raise:
            with pytest.raises(ValueError):
                herbivore_cohort_instance.update_carcass_pool(
                    carcass_mass["C"],
                    carcass_mass["N"],
                    carcass_mass["P"],
                    carcass_pools,
                )
            return

        herbivore_cohort_instance.update_carcass_pool(
            carcass_mass["C"],
            carcass_mass["N"],
            carcass_mass["P"],
            carcass_pools,
        )

        # Adjust expected values to correctly distribute across pools
        expected_scavengeable_cnp = {
            nutrient: (initial_scavengeable_cnp[nutrient] / num_pools)
            + ((1 - decay_fraction) * (carcass_mass[nutrient] / num_pools))
            for nutrient in carcass_mass
        }
        expected_decomposed_cnp = {
            nutrient: (initial_decomposed_cnp[nutrient] / num_pools)
            + (decay_fraction * (carcass_mass[nutrient] / num_pools))
            for nutrient in carcass_mass
        }

        # Check updated values
        for carcass_pool in carcass_pools:
            for nutrient in carcass_mass:
                assert carcass_pool.scavengeable_cnp[nutrient] == pytest.approx(
                    expected_scavengeable_cnp[nutrient], rel=1e-3
                )
                assert carcass_pool.decomposed_cnp[nutrient] == pytest.approx(
                    expected_decomposed_cnp[nutrient], rel=1e-3
                )

    @pytest.mark.parametrize(
        "initial_individuals, individual_mass, potential_consumed_mass,"
        "expected_remaining_individuals",
        [
            (10, 10.0, 10.0, 9),  # One individual consumed
            (10, 10.0, 50.0, 5),  # Five individuals consumed
            (10, 10.0, 100.0, 0),  # All individuals consumed
            (
                10,
                10.0,
                200.0,
                0,
            ),  # Predator requests more than available, should consume all
        ],
    )
    def test_get_eaten(
        self,
        mocker,  # Inject pytest's mocker
        herbivore_cohort_instance,
        predator_cohort_instance,
        carcass_pools_by_cell_instance,
        initial_individuals,
        individual_mass,
        potential_consumed_mass,
        expected_remaining_individuals,
    ):
        """Test that get_eaten updates individuals and properly distributes mass."""

        from virtual_ecosystem.models.animal.cnp import CNP

        # Given a herbivore cohort with the specified number of individuals
        herbivore_cohort_instance.individuals = initial_individuals

        # Ensure mass_current correctly reflects individual mass
        herbivore_cohort_instance.mass_cnp = CNP(
            C=individual_mass * herbivore_cohort_instance.cnp_proportions["C"],
            N=individual_mass * herbivore_cohort_instance.cnp_proportions["N"],
            P=individual_mass * herbivore_cohort_instance.cnp_proportions["P"],
        )

        # Track initial total carcass pool mass for each nutrient
        initial_carcass_mass_c = sum(
            pool.scavengeable_cnp["C"]
            for pools in carcass_pools_by_cell_instance.values()
            for pool in pools
        )
        initial_carcass_mass_n = sum(
            pool.scavengeable_cnp["N"]
            for pools in carcass_pools_by_cell_instance.values()
            for pool in pools
        )
        initial_carcass_mass_p = sum(
            pool.scavengeable_cnp["P"]
            for pools in carcass_pools_by_cell_instance.values()
            for pool in pools
        )

        # Get predators mechanical efficiency
        mechanical_efficiency = (
            predator_cohort_instance.functional_group.mechanical_efficiency
        )

        # Get decay fraction for carcasses
        decay_fraction_carcasses = herbivore_cohort_instance.decay_fraction_carcasses

        # **Get C, N, P proportions for the prey species (mammal)**
        c_proportion = herbivore_cohort_instance.cnp_proportions["C"]
        n_proportion = herbivore_cohort_instance.cnp_proportions["N"]
        p_proportion = herbivore_cohort_instance.cnp_proportions["P"]

        # **Mock `find_intersecting_carcass_pools` return only relevant carcass pools**
        predator_cells = predator_cohort_instance.territory
        intersecting_cells = [
            cell for cell in predator_cells if cell in carcass_pools_by_cell_instance
        ]

        mock_carcass_pools = [
            pool
            for cell in intersecting_cells
            for pool in carcass_pools_by_cell_instance[cell]
        ]

        mocker.patch.object(
            herbivore_cohort_instance,
            "find_intersecting_carcass_pools",
            return_value=mock_carcass_pools,
        )

        # Get the number of actual intersecting carcass pools
        number_carcass_pools = len(mock_carcass_pools)

        # When get_eaten is called
        actual_mass_consumed = herbivore_cohort_instance.get_eaten(
            potential_consumed_mass,
            predator_cohort_instance,
            carcass_pools_by_cell_instance,
        )

        # Compute expected consumed and carcass mass
        total_mass_killed = (
            initial_individuals - expected_remaining_individuals
        ) * individual_mass
        # The predator ingests the mechanically usable fraction of all mass killed,
        # whatever it requested (requests here are whole individuals, so the kill is
        # deterministic)
        expected_mass_consumed = total_mass_killed * mechanical_efficiency

        # **Fix: Adjust for correct stoichiometry (C, N, P)**
        expected_carcass_mass_c = (
            (total_mass_killed - expected_mass_consumed)
            * (1 - decay_fraction_carcasses)
            * c_proportion
        )
        expected_carcass_mass_n = (
            (total_mass_killed - expected_mass_consumed)
            * (1 - decay_fraction_carcasses)
            * n_proportion
        )
        expected_carcass_mass_p = (
            (total_mass_killed - expected_mass_consumed)
            * (1 - decay_fraction_carcasses)
            * p_proportion
        )

        # **Divide across the number of intersecting pools**
        expected_carcass_mass_c_per_pool = (
            expected_carcass_mass_c / number_carcass_pools
        )
        expected_carcass_mass_n_per_pool = (
            expected_carcass_mass_n / number_carcass_pools
        )
        expected_carcass_mass_p_per_pool = (
            expected_carcass_mass_p / number_carcass_pools
        )

        # Compute total expected carcass mass for each nutrient
        expected_total_carcass_mass_c = (
            expected_carcass_mass_c_per_pool * number_carcass_pools
        )
        expected_total_carcass_mass_n = (
            expected_carcass_mass_n_per_pool * number_carcass_pools
        )
        expected_total_carcass_mass_p = (
            expected_carcass_mass_p_per_pool * number_carcass_pools
        )

        # Track final total carcass pool mass for each nutrient
        final_carcass_mass_c = sum(
            pool.scavengeable_cnp["C"]
            for pools in carcass_pools_by_cell_instance.values()
            for pool in pools
        )
        final_carcass_mass_n = sum(
            pool.scavengeable_cnp["N"]
            for pools in carcass_pools_by_cell_instance.values()
            for pool in pools
        )
        final_carcass_mass_p = sum(
            pool.scavengeable_cnp["P"]
            for pools in carcass_pools_by_cell_instance.values()
            for pool in pools
        )

        # Ensure the predator consumes the correct amount of mass
        assert sum(actual_mass_consumed.values()) == pytest.approx(
            expected_mass_consumed, rel=1e-6
        ), (
            f"Expected {expected_mass_consumed} mass consumed, but got"
            f"{sum(actual_mass_consumed.values())}"
        )

        # Ensure carcass pools receive the correct mass for each nutrient
        assert final_carcass_mass_c - initial_carcass_mass_c == pytest.approx(
            expected_total_carcass_mass_c, rel=1e-6
        )
        assert final_carcass_mass_n - initial_carcass_mass_n == pytest.approx(
            expected_total_carcass_mass_n, rel=1e-6
        )
        assert final_carcass_mass_p - initial_carcass_mass_p == pytest.approx(
            expected_total_carcass_mass_p, rel=1e-6
        )

    @pytest.mark.parametrize(
        "mass_consumed, unassimilated_mass, stoichiometric_waste, expected_waste",
        [
            # Normal cases
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                {"C": 20.0, "N": 2.0, "P": 0.2},
                {"C": 60.0, "N": 6.0, "P": 0.6},
            ),
            (
                {"C": 50.0, "N": 5.0, "P": 0.5},
                {"C": 20.0, "N": 2.0, "P": 0.2},
                {"C": 10.0, "N": 1.0, "P": 0.1},
                {"C": 30.0, "N": 3.0, "P": 0.3},
            ),
            # Only unassimilated waste, growth consumes all assimilated mass
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
            ),
            # Only stoichiometric waste, perfect assimilation
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 20.0, "N": 2.0, "P": 0.2},
                {"C": 20.0, "N": 2.0, "P": 0.2},
            ),
            # Edge cases
            (
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
            ),  # Zero consumption
            (
                {"C": 1e9, "N": 1e9, "P": 1e9},
                {"C": 4e8, "N": 4e8, "P": 4e8},
                {"C": 2e8, "N": 2e8, "P": 2e8},
                {"C": 6e8, "N": 6e8, "P": 6e8},
            ),  # Extremely high consumption
            (
                {"C": 1e-6, "N": 1e-6, "P": 1e-6},
                {"C": 4e-7, "N": 4e-7, "P": 4e-7},
                {"C": 2e-7, "N": 2e-7, "P": 2e-7},
                {"C": 6e-7, "N": 6e-7, "P": 6e-7},
            ),  # Minimum nonzero consumption
        ],
    )
    def test_eat(
        self,
        mocker,
        herbivore_cohort_instance,
        mass_consumed,
        unassimilated_mass,
        stoichiometric_waste,
        expected_waste,
        excrement_pools_by_cell_instance,
    ):
        """Test that `eat` combines both waste streams before defecating.

        `grow` and `defecate` are mocked to isolate the routing logic: the waste
        passed to `defecate` must be the sum of the unassimilated fraction supplied
        by the caller and the stoichiometric excess returned by `grow`.
        """

        # Mock grow to return a controlled stoichiometric excess
        mock_grow = mocker.patch.object(
            herbivore_cohort_instance, "grow", return_value=stoichiometric_waste
        )

        # Mock the defecate method
        mock_defecate = mocker.patch.object(herbivore_cohort_instance, "defecate")

        # Call eat method
        herbivore_cohort_instance.eat(
            mass_consumed, unassimilated_mass, excrement_pools_by_cell_instance
        )

        # Growth is applied to the assimilated mass only
        mock_grow.assert_called_once_with(mass_consumed)

        # Defecate receives the combined waste, not either stream alone
        mock_defecate.assert_called_once()
        call_pools, call_waste = mock_defecate.call_args.args
        assert call_pools is excrement_pools_by_cell_instance
        assert call_waste == pytest.approx(expected_waste)

    @pytest.mark.parametrize(
        "mass_consumed, unassimilated_mass, excrement_pools, expected_error_message",
        [
            # Missing required keys in mass_consumed
            (
                {"C": 100.0, "N": 10.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "mass_consumed must contain all required keys",
            ),
            (
                {"C": 100.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "mass_consumed must contain all required keys",
            ),
            (
                {"N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "mass_consumed must contain all required keys",
            ),
            # Missing required keys in unassimilated_mass
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0},
                ["mock_pool"],
                "unassimilated_mass must contain all required keys",
            ),
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"N": 4.0, "P": 0.4},
                ["mock_pool"],
                "unassimilated_mass must contain all required keys",
            ),
            # Negative values in mass_consumed
            (
                {"C": -100.0, "N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "Values in mass_consumed must be non-negative",
            ),
            (
                {"C": 100.0, "N": -10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "Values in mass_consumed must be non-negative",
            ),
            (
                {"C": 100.0, "N": 10.0, "P": -1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "Values in mass_consumed must be non-negative",
            ),
            # Negative values in unassimilated_mass
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": -40.0, "N": 4.0, "P": 0.4},
                ["mock_pool"],
                "Values in unassimilated_mass must be non-negative",
            ),
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": -0.4},
                ["mock_pool"],
                "Values in unassimilated_mass must be non-negative",
            ),
            # No excrement pools
            (
                {"C": 100.0, "N": 10.0, "P": 1.0},
                {"C": 40.0, "N": 4.0, "P": 0.4},
                [],
                "At least one excrement pool must be provided.",
            ),
        ],
    )
    def test_eat_errors(
        self,
        herbivore_cohort_instance,
        mass_consumed,
        unassimilated_mass,
        excrement_pools,
        expected_error_message,
    ):
        """Test that `eat` raises appropriate ValueErrors for invalid inputs."""
        with pytest.raises(ValueError, match=expected_error_message):
            herbivore_cohort_instance.eat(
                mass_consumed, unassimilated_mass, excrement_pools
            )

    @pytest.mark.parametrize(
        "reproductive_type, initial_mass, growth_per_individual, expected_body",
        [
            pytest.param("iteroparous", 4.0, 3.0, 7.0, id="below_ceiling"),
            pytest.param("iteroparous", 8.0, 3.0, 11.0, id="crosses_ceiling"),
            pytest.param("iteroparous", 12.0, 3.0, 15.0, id="above_ceiling"),
            pytest.param("nonreproductive", 8.0, 3.0, 11.0, id="nonreproductive"),
            pytest.param("iteroparous", 8.0, 0.0, 8.0, id="no_growth"),
        ],
    )
    def test_grow_adds_all_growth_to_body(
        self,
        constants_instance,
        reproductive_type: str,
        initial_mass: float,
        growth_per_individual: float,
        expected_body: float,
    ) -> None:
        """Test that grow adds all growth to the body, whatever the ceiling."""

        cohort = make_test_cohort(constants_instance, reproductive_type, initial_mass)
        intake = {
            e: growth_per_individual * cohort.individuals * p
            for e, p in cohort.cnp_proportions.items()
        }

        waste = cohort.grow(intake)

        assert cohort.mass_current == pytest.approx(expected_body, rel=1e-12, abs=0.0)
        assert cohort.reproductive_mass == 0.0
        assert cohort.is_mature is False

        for element, proportion in cohort.cnp_proportions.items():
            assert cohort.mass_cnp[element] == pytest.approx(
                expected_body * proportion, rel=1e-12, abs=0.0
            )
            assert waste[element] == pytest.approx(0.0, abs=1e-12 * initial_mass)

    @pytest.mark.parametrize(
        "reproductive_type, threshold, initial_body, initial_repro, expected_body,"
        "expected_repro, expect_mature",
        [
            pytest.param(
                "iteroparous", 1.0, 7.0, 0.0, 7.0, 0.0, False, id="below_ceiling"
            ),
            pytest.param(
                "iteroparous", 1.0, 10.0, 0.0, 10.0, 0.0, False, id="at_ceiling"
            ),
            pytest.param(
                "iteroparous", 1.0, 13.0, 0.0, 10.0, 3.0, True, id="above_ceiling"
            ),
            pytest.param(
                "iteroparous",
                1.0,
                13.0,
                2.0,
                10.0,
                5.0,
                True,
                id="adds_to_existing_reproductive_mass",
            ),
            pytest.param(
                "iteroparous", 1.2, 13.0, 0.0, 12.0, 1.0, True, id="raised_threshold"
            ),
            pytest.param(
                "semelparous", 1.0, 13.0, 0.0, 10.0, 3.0, True, id="semelparous"
            ),
            pytest.param(
                "nonreproductive",
                1.0,
                13.0,
                0.0,
                13.0,
                0.0,
                False,
                id="nonreproductive_keeps_all",
            ),
        ],
    )
    def test_allocate_to_reproduction(
        self,
        constants_instance,
        reproductive_type: str,
        threshold: float,
        initial_body: float,
        initial_repro: float,
        expected_body: float,
        expected_repro: float,
        expect_mature: bool,
    ) -> None:
        """Test that body mass above the ceiling moves to reproductive mass."""
        from virtual_ecosystem.models.animal.cnp import CNP

        constants = constants_instance.model_copy(
            update={"flow_to_reproductive_mass_threshold": threshold}
        )
        cohort = make_test_cohort(constants, reproductive_type, initial_body)
        proportions = cohort.cnp_proportions
        cohort.reproductive_mass_cnp = CNP(
            **{e: initial_repro * p for e, p in proportions.items()}
        )

        cohort.allocate_to_reproduction()

        assert cohort.mass_current == pytest.approx(expected_body, rel=1e-12, abs=0.0)
        assert cohort.reproductive_mass == pytest.approx(
            expected_repro, rel=1e-12, abs=0.0
        )
        assert cohort.is_mature is expect_mature

        for element, proportion in proportions.items():
            # Both pools keep body stoichiometry
            assert cohort.reproductive_mass_cnp[element] == pytest.approx(
                expected_repro * proportion, rel=1e-12, abs=0.0
            )
            # Conservation: mass is moved between pools, never created or lost
            assert cohort.mass_cnp[element] + cohort.reproductive_mass_cnp[
                element
            ] == pytest.approx(
                (initial_body + initial_repro) * proportion, rel=1e-12, abs=0.0
            )

    @pytest.mark.parametrize(
        "reproductive_type, initial_wet, expected_body_wet, expected_repro_wet,"
        "expect_mature",
        [
            pytest.param("iteroparous", 56.0, 56.0, 0.0, False, id="below_ceiling"),
            pytest.param("iteroparous", 80.0, 80.0, 0.0, False, id="at_ceiling"),
            pytest.param("iteroparous", 88.0, 80.0, 8.0, True, id="above_ceiling"),
            pytest.param("iteroparous", 104.0, 80.0, 24.0, True, id="far_above"),
            pytest.param(
                "nonreproductive", 88.0, 88.0, 0.0, False, id="nonreproductive"
            ),
        ],
    )
    def test_allocate_to_reproduction_in_wet_mass(
        self,
        wet_cohort_factory,
        reproductive_type: str,
        initial_wet: float,
        expected_body_wet: float,
        expected_repro_wet: float,
        expect_mature: bool,
    ) -> None:
        """Test that wet mass above the ceiling moves to reproduction as CNP.

        The ceiling is 80 kg wet and wet_per_cnp is 8. A body at 88 kg wet has 8 kg
        wet above the ceiling, which is 1 kg of CNP: the body falls to 80 kg wet and
        reproductive mass rises to 8 kg wet-equivalent. Moving the wet excess as if
        it were CNP would remove 8 kg of CNP and leave the body at 24 kg wet. Body
        plus reproductive CNP must be unchanged, and reproductive mass must be stored
        at body stoichiometry.
        """
        cohort = wet_cohort_factory(
            mass=initial_wet, reproductive_type=reproductive_type
        )
        assert (
            cohort.constants.flow_to_reproductive_mass_threshold
            * cohort.functional_group.adult_mass
        ) == pytest.approx(80.0)

        total_cnp_before = cohort.mass_cnp.total

        cohort.allocate_to_reproduction()

        assert cohort.mass_current == pytest.approx(expected_body_wet, rel=1e-12)
        assert cohort.reproductive_mass == pytest.approx(
            expected_repro_wet, rel=1e-12, abs=1e-12
        )
        assert cohort.is_mature is expect_mature

        # CNP is moved, not created or lost
        assert cohort.mass_cnp.total + cohort.reproductive_mass_cnp.total == (
            pytest.approx(total_cnp_before, rel=1e-12)
        )

        # Reproductive mass is stored at body stoichiometry
        repro_cnp = expected_repro_wet / cohort.wet_per_cnp
        for element, proportion in cohort.cnp_proportions.items():
            assert cohort.reproductive_mass_cnp[element] == pytest.approx(
                repro_cnp * proportion, rel=1e-12, abs=1e-12
            )

    def test_flag_maturity_records_first_maturity_only(self, herbivore_cohort_instance):
        """Test that maturity is recorded once, at the age it is first reached."""
        cohort = herbivore_cohort_instance
        cohort.age = 50.0
        cohort.is_mature = False
        cohort.largest_mass_achieved = 1.0

        cohort._flag_maturity()

        assert cohort.is_mature is True
        assert cohort.time_to_maturity == 50.0
        assert cohort.largest_mass_achieved == cohort.functional_group.adult_mass

        # A later call must not overwrite the age at maturity
        cohort.age = 80.0
        cohort._flag_maturity()

        assert cohort.time_to_maturity == 50.0

    @pytest.mark.parametrize(
        "mass_current, reproductive_mass, adult_mass, threshold, expected_result",
        [
            (50.0, 5.0, 100.0, 0.6, True),  # Below threshold (55 / 100 < 0.6)
            (60.0, 10.0, 100.0, 0.7, False),  # Below threshold (70 / 100 < 0.7)
            (70.0, 10.0, 100.0, 0.8, False),  # Equal to threshold (80 / 100 == 0.8)
            (80.0, 10.0, 100.0, 0.7, False),  # Above threshold (90 / 100 > 0.7)
            (
                0.0,
                0.0,
                100.0,
                0.1,
                True,
            ),  # Zero mass, should return True for any threshold
            (120.0, 20.0, 100.0, 1.0, False),  # Above adult mass, always False
        ],
    )
    def test_is_below_mass_threshold(
        self,
        herbivore_cohort_instance,
        mass_current,
        reproductive_mass,
        adult_mass,
        threshold,
        expected_result,
    ):
        """Test `is_below_mass_threshold` for different mass and threshold values."""

        from virtual_ecosystem.models.animal.cnp import CNP

        # Mock `mass_current` and `reproductive_mass` properties
        herbivore_cohort_instance.mass_cnp = CNP(C=mass_current, N=0.0, P=0.0)
        herbivore_cohort_instance.reproductive_mass_cnp = CNP(
            C=reproductive_mass, N=0.0, P=0.0
        )

        # Mock `adult_mass`
        herbivore_cohort_instance.functional_group.adult_mass = adult_mass

        # Call method and check result
        assert (
            herbivore_cohort_instance.is_below_mass_threshold(threshold)
            == expected_result
        )

    @pytest.mark.parametrize(
        "alpha_0_herb, mass_current, expected_alpha",
        [
            pytest.param(1.0e-11, 50, 5e-10, id="base rate and mass"),
            pytest.param(2.0e-11, 100, 2e-9, id="increased rate and mass"),
            pytest.param(5.0e-12, 25, 1.25e-10, id="decreased rate and mass"),
            pytest.param(2.0e-11, 25, 5e-10, id="high rate, low mass"),
            pytest.param(5.0e-12, 100, 5e-10, id="low rate, high mass"),
        ],
    )
    def test_calculate_alpha(
        self,
        mocker,
        alpha_0_herb,
        mass_current,
        expected_alpha,
        herbivore_functional_group_instance,
        animal_data_for_cohorts_instance,
    ):
        """Testing for calculate alpha."""
        # Assuming necessary imports and setup based on previous examples
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.model_config import AnimalConstants

        # Mock the scaling function to control its return value
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.alpha_i_k",
            return_value=expected_alpha,
        )

        # Setup constants and functional group mock
        constants = AnimalConstants()
        functional_group_mock = herbivore_functional_group_instance

        # Initialize the AnimalCohort instance with test parameters
        cohort_instance = AnimalCohort(
            functional_group=functional_group_mock,
            mass=mass_current,
            age=1.0,  # Example age
            individuals=1,  # Example number of individuals
            centroid_key=1,  # centroid
            grid=animal_data_for_cohorts_instance.grid,  # grid
            constants=constants,
        )

        # Execute the method under test
        result = cohort_instance.calculate_alpha()

        # Assert that the result matches the expected outcome for the given scenario
        assert result == expected_alpha, (
            f"Failed scenario: alpha_0_herb={alpha_0_herb}, mass_current={mass_current}"
        )

    def test_calculate_total_handling_time_for_herbivory(
        self, mocker, herbivore_cohort_instance
    ):
        """Test aggregation of handling times across the resources of one cell."""
        import numpy as np

        from virtual_ecosystem.models.animal.array_resources import CellResource

        plant_list = []
        for i in range(3):
            plant_list.append(
                CellResource(
                    resource=object(),
                    available_elemental_masses=np.array([1.0, 0.0, 0.0], dtype=float),
                    consumed_total_mass=np.zeros(1, dtype=float),
                    vertical_occupancy=herbivore_cohort_instance.functional_group.vertical_occupancy,
                    lignin_proportion=0.0,
                    cell_id=0,
                )
            )

        alpha = 0.1

        with (
            mocker.patch(
                "virtual_ecosystem.models.animal.scaling_functions.k_i_k",
                return_value=20.0,
            ),
            mocker.patch(
                "virtual_ecosystem.models.animal.scaling_functions.H_i_k",
                return_value=0.2,
            ),
        ):
            total_handling_time = (
                herbivore_cohort_instance.calculate_total_handling_time_for_herbivory(
                    plant_list, alpha
                )
            )

        expected_handling_time = 0.2 * (3 * 20.0)
        assert total_handling_time == pytest.approx(expected_handling_time, rel=1e-6)

    @pytest.mark.parametrize(
        "potential_biomass_consumed, total_handling_t, plant_biomass, scenario_id",
        [
            pytest.param(20.0, 40.4, 100.0, "low_alpha_high_mass"),
            pytest.param(30.0, 20.2, 200.0, "high_alpha_high_mass"),
        ],
    )
    def test_F_i_k(
        self,
        mocker,
        potential_biomass_consumed,
        total_handling_t,
        plant_biomass,
        scenario_id,
        herbivore_cohort_instance,
    ):
        """Test instantaneous consumption rate calculation.

        The rate is for the cohort's individuals in the resource's cell.
        """
        from virtual_ecosystem.models.animal.protocols import Resource

        resource = mocker.MagicMock(spec=Resource, mass_current=plant_biomass)

        rate = herbivore_cohort_instance.F_i_k(
            resource, potential_biomass_consumed, total_handling_t
        )

        N = herbivore_cohort_instance.individuals_per_cell
        expected = (
            N
            * (potential_biomass_consumed / (1.0 + total_handling_t))
            / (plant_biomass * 1000.0)  # kg -> g, matches F_i_k
        )

        assert rate == pytest.approx(expected, rel=1e-6), (
            f"Rate mismatch for scenario {scenario_id}"
        )

    def test_calculate_predation_search_rate(self, mocker, herbivore_cohort_instance):
        """Test predation search rate calculation."""

        success_probability = 0.5  # Example success probability

        mock_alpha_i_j = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.alpha_i_j",
            return_value=0.8,
        )

        result = herbivore_cohort_instance.calculate_predation_search_rate(
            success_probability
        )

        # Verify that alpha_i_j was called with the correct parameters
        mock_alpha_i_j.assert_called_once_with(
            herbivore_cohort_instance.constants.alpha_0_pred,
            herbivore_cohort_instance.mass_current,
            success_probability,
        )

        # Asserting the result matches the mocked return value
        assert result == 0.8, "Expected predation search rate not returned."

    def test_calculate_potential_prey_consumed(self, mocker, herbivore_cohort_instance):
        """Test calculation of potential number of prey consumed.

        The prey cohort's abundance ``n_prey`` (Madingley ``N_j,t``) is the value
        forwarded to ``k_i_j``; it is deliberately set different from the predator
        cohort's own ``individuals`` so a regression to the predator-count swap would
        fail this test.
        """
        alpha = 0.8
        n_prey = 1234.0
        theta_i_j = 0.7
        cell_area = 5000.0
        mock_k_i_j = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.k_i_j",
            return_value=15.0,
        )

        result = herbivore_cohort_instance.calculate_potential_prey_consumed(
            alpha, n_prey, theta_i_j, cell_area
        )

        mock_k_i_j.assert_called_once_with(
            alpha,
            n_prey,
            cell_area,
            theta_i_j,
        )
        assert result == 15.0, "Expected potential prey consumed not returned."

    @pytest.mark.parametrize(
        "cohort_specs, bin_densities, expected",
        [
            pytest.param(
                [],
                {},
                0.0,
                id="empty_list_returns_zero",
            ),
            pytest.param(
                [(50.0, 4.0), (100.0, 2.5)],
                {("prey_group", 5): 0.001, ("prey_group", 6): 0.002},
                12.0,  # two prey, each H_i_j(2.0) * k_i_j(3.0) = 6.0
                id="two_prey_sums_handling_time",
            ),
        ],
    )
    def test_calculate_total_handling_time_for_predation(
        self,
        predator_cohort_instance,
        mocker,
        cohort_specs,
        bin_densities,
        expected,
    ):
        """Test total handling time sums H_i_j * k_i_j correctly across a cell's prey.

        Scaling functions are mocked to isolate accumulation logic. Prey bins are
        passed in (computed once per encounter in delta_mass_predation). Each prey's
        k_i_j uses its individuals in the cell and the cell area.
        """
        animal_list = []
        prey_bins = {}
        for i, (mass, n_per_cell) in enumerate(cohort_specs):
            prey = mocker.Mock()
            prey.mass_current = mass
            prey.individuals_per_cell = n_per_cell
            prey.functional_group.name = "prey_group"
            animal_list.append(prey)
            prey_bins[id(prey)] = i + 5

        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.alpha_i_j",
            return_value=0.8,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.H_i_j",
            return_value=2.0,
        )
        mock_k = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.k_i_j",
            return_value=3.0,
        )

        result = predator_cohort_instance.calculate_total_handling_time_for_predation(
            animal_list, prey_bins, bin_densities
        )

        assert result == pytest.approx(expected)
        # Each prey's k_i_j uses its per-cell count, the cell area and its own
        # (group, bin) density
        cell_area = predator_cohort_instance.grid.cell_area
        assert [call.args for call in mock_k.call_args_list] == [
            (
                0.8,
                prey.individuals_per_cell,
                cell_area,
                bin_densities[("prey_group", prey_bins[id(prey)])],
            )
            for prey in animal_list
        ]

    def test_calculate_total_handling_time_for_predation_uses_precomputed_values(
        self,
        predator_cohort_instance,
        mocker,
    ):
        """Test that territory intersections and prey bins are never recomputed.

        Verifies the redundant recomputation has been eliminated in favour of the
        pre-computed prey_bins and bin_densities dicts.
        """
        prey = mocker.Mock()
        prey.mass_current = 50.0
        prey.individuals_per_cell = 10

        mock_territory = mocker.patch.object(
            predator_cohort_instance, "get_territory_intersection"
        )
        mock_mass_bin = mocker.patch.object(predator_cohort_instance, "_mass_bin")
        mock_prey_bin = mocker.patch.object(predator_cohort_instance, "_prey_bin")
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.alpha_i_j",
            return_value=0.8,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.H_i_j",
            return_value=2.0,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.k_i_j",
            return_value=3.0,
        )

        predator_cohort_instance.calculate_total_handling_time_for_predation(
            [prey], {id(prey): 5}, {("prey_group", 5): 0.001}
        )

        mock_territory.assert_not_called()
        mock_mass_bin.assert_not_called()
        mock_prey_bin.assert_not_called()

    def test_calculate_total_handling_time_for_predation_missing_bin_defaults_to_zero(
        self,
        predator_cohort_instance,
        mocker,
    ):
        """Test that a prey bin absent from bin_densities passes 0.0 to k_i_j.

        The prey is in the window (bin 5) but bin_densities has no entry for it.
        """
        prey = mocker.Mock()
        prey.mass_current = 50.0
        prey.individuals_per_cell = 10
        prey.functional_group.name = "prey_group"

        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.alpha_i_j",
            return_value=0.8,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.H_i_j",
            return_value=2.0,
        )
        mock_k = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.k_i_j",
            return_value=0.0,
        )

        predator_cohort_instance.calculate_total_handling_time_for_predation(
            [prey], {id(prey): 5}, {}
        )

        assert mock_k.call_args[0][3] == pytest.approx(0.0)

    @pytest.mark.parametrize(
        "n_target, expected",
        [
            pytest.param(0, 0.0, id="zero_individuals_returns_zero"),
            pytest.param(10, None, id="normal_case_uses_functional_response"),
        ],
    )
    def test_F_i_j_individual(
        self,
        predator_cohort_instance,
        mocker,
        n_target,
        expected,
    ):
        """Test instantaneous predation rate on a target cohort in one cell.

        Zero-individual prey returns 0.0 immediately. For the normal case the
        return value is derived from mocked sub-methods and verified via the
        Holling type III formula: n_i,c * (k / (1 + H)) * (1 / n_j,c), with
        per-cell predator and prey counts. target_bin and total_handling_time are
        passed in as pre-computed values, so the target's bin is never recomputed.
        """
        predator = predator_cohort_instance
        # Two predator cells, so the per-cell predator count differs from the total
        predator.territory = [0, 1]
        target = mocker.Mock()
        target.mass_current = 50.0
        target.individuals_per_cell = n_target
        target.functional_group.name = "prey_group"
        bin_densities = {("prey_group", 5): 0.001}

        mock_mass_bin = mocker.patch.object(predator, "_mass_bin")
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch.object(
            predator,
            "calculate_predation_search_rate",
            return_value=0.8,
        )
        mock_consumed = mocker.patch.object(
            predator,
            "calculate_potential_prey_consumed",
            return_value=4.0,
        )

        result = predator.F_i_j_individual(target, 5, bin_densities, 1.0)

        mock_mass_bin.assert_not_called()
        if expected is not None:
            assert result == pytest.approx(expected)
        else:
            # n_i,c = 10 / 2 = 5, k=4.0, H=1.0, n_j,c=10 -> 5 * (4/(1+1)) * (1/10) = 1
            assert result == pytest.approx(1.0)
            # The density used is the target's own group in its own bin
            mock_consumed.assert_called_once_with(
                0.8, n_target, 0.001, predator.grid.cell_area
            )

    def test_F_i_j_individual_does_not_draw_theta(
        self,
        predator_cohort_instance,
        mocker,
    ):
        """Test that F_i_j_individual never draws theta.

        theta is drawn once, when the cohort is created, and stored as
        ``theta_opt``; predation only reads it.
        """
        target = mocker.Mock()
        target.mass_current = 50.0
        target.individuals_per_cell = 10

        mock_draw = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.theta_opt_i"
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch.object(
            predator_cohort_instance,
            "calculate_predation_search_rate",
            return_value=0.8,
        )
        mocker.patch.object(
            predator_cohort_instance,
            "calculate_potential_prey_consumed",
            return_value=4.0,
        )

        predator_cohort_instance.F_i_j_individual(
            target, 5, {("prey_group", 5): 0.001}, 1.0
        )

        mock_draw.assert_not_called()

    @pytest.mark.parametrize(
        "F_value, mass_current, individuals, expected_behavior",
        [
            pytest.param(0.05, 10.0, 5, "formula", id="normal_case"),
            pytest.param(0.0, 10.0, 5, 0.0, id="zero_F_consumes_nothing"),
            pytest.param(1e6, 10.0, 5, "max", id="high_F_consumes_all"),
            pytest.param(0.05, 10.0, 0, 0.0, id="zero_individuals"),
            pytest.param(0.05, 0.0, 5, 0.0, id="zero_mass"),
        ],
    )
    def test_calculate_consumed_mass_predation_cases(
        self,
        predator_cohort_instance,
        mocker,
        F_value,
        mass_current,
        individuals,
        expected_behavior,
    ):
        """Test consumed mass formula across rates, mass, and individual counts.

        The rate is the prey's time-averaged hazard, applied to the whole prey
        cohort, so ``individuals`` is the cohort total.
        """
        from math import exp, isclose

        prey = mocker.Mock()
        prey.mass_current = mass_current
        prey.individuals = individuals

        dt_days = 8.0

        result = predator_cohort_instance.calculate_consumed_mass_predation(
            prey, dt_days, F_value
        )

        if expected_behavior == "formula":
            expected = mass_current * individuals * (1.0 - exp(-F_value * dt_days))
            assert isclose(result, expected, rel_tol=1e-9)
        elif expected_behavior == "max":
            assert isclose(result, mass_current * individuals, rel_tol=1e-3)
        else:
            assert result == pytest.approx(expected_behavior)

    def test_calculate_consumed_mass_predation_uses_given_rate(
        self,
        predator_cohort_instance,
        mocker,
    ):
        """Test the request uses the rate passed in and never recomputes F."""

        prey = mocker.Mock()
        prey.mass_current = 10.0
        prey.individuals = 5

        mock_F = mocker.patch.object(predator_cohort_instance, "F_i_j_individual")

        result = predator_cohort_instance.calculate_consumed_mass_predation(
            prey, 8.0, 0.05
        )

        mock_F.assert_not_called()
        assert result == pytest.approx(
            10.0 * 5 * (1.0 - exp(-0.05 * 8.0)), rel=1e-12, abs=0.0
        )

    @pytest.mark.parametrize(
        "animal_list_spec, carcass_pools_spec, should_raise, error_match, "
        "mock_consumed_mass, mock_actual_cnp, expected_gain, expected_unassimilated",
        [
            pytest.param(
                [],
                {1: [True]},
                False,
                None,
                None,
                None,
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                id="empty_list_returns_zero",
            ),
            pytest.param(
                [True],
                {1: [True]},
                False,
                None,
                10.0,
                {"C": 8.0, "N": 1.5, "P": 0.8},
                {"C": 4.0, "N": 0.75, "P": 0.4},
                {"C": 4.0, "N": 0.75, "P": 0.4},
                id="single_prey_accumulates_cnp",
            ),
            pytest.param(
                [True, True],
                {1: [True]},
                False,
                None,
                5.0,
                {"C": 4.0, "N": 0.8, "P": 0.4},
                {"C": 4.0, "N": 0.8, "P": 0.4},
                {"C": 4.0, "N": 0.8, "P": 0.4},
                id="two_prey_cnp_summed",
            ),
            pytest.param(
                None,
                {1: [True]},
                True,
                "animal_list cannot be None",
                None,
                None,
                None,
                None,
                id="none_animal_list_raises",
            ),
            pytest.param(
                [True],
                None,
                True,
                "carcass_pools cannot be None",
                None,
                None,
                None,
                None,
                id="none_carcass_pools_raises",
            ),
            pytest.param(
                [True],
                {1: [True]},
                True,
                "calculate_consumed_mass_predation.*returned None",
                None,
                {"C": 8.0, "N": 1.5, "P": 0.8},
                None,
                None,
                id="none_consumed_mass_raises",
            ),
            pytest.param(
                [True],
                {1: [True]},
                True,
                "get_eaten.*returned None",
                10.0,
                None,
                None,
                None,
                id="none_get_eaten_raises",
            ),
        ],
    )
    def test_delta_mass_predation(
        self,
        mocker,
        predator_cohort_instance,
        animal_list_spec,
        carcass_pools_spec,
        should_raise,
        error_match,
        mock_consumed_mass,
        mock_actual_cnp,
        expected_gain,
        expected_unassimilated,
    ):
        """Test delta_mass_predation accumulation, empty list, and error cases.

        F_i_j_individual returns a rate, calculate_consumed_mass_predation a float
        (kg) and get_eaten the CNP dict. All are mocked here to isolate
        orchestration logic, and every prey is placed inside the feeding window
        (bin 6) and in the predator's one territory cell. Conversion efficiency is
        pinned to 0.5 so that the expected assimilated and unassimilated fractions
        are fixed values rather than being derived from the implementation's own
        arithmetic.
        """
        from numpy import timedelta64

        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import CarcassPool

        animal_list = (
            [mocker.MagicMock(spec=AnimalCohort) for _ in animal_list_spec]
            if animal_list_spec is not None
            else None
        )
        predator_cohort_instance.territory = [1]
        if animal_list:
            for prey in animal_list:
                prey.id = uuid.uuid4()
                prey.territory = [1]
                mocker.patch.object(prey, "get_eaten", return_value=mock_actual_cnp)

        carcass_pools = (
            {
                k: [mocker.MagicMock(spec=CarcassPool) for _ in v]
                for k, v in carcass_pools_spec.items()
            }
            if carcass_pools_spec is not None
            else None
        )

        mocker.patch.object(
            predator_cohort_instance.functional_group,
            "conversion_efficiency",
            0.5,
        )
        mocker.patch.object(predator_cohort_instance, "_prey_bin", return_value=6)
        mocker.patch.object(
            predator_cohort_instance,
            "_build_prey_bin_densities",
            return_value={("prey_group", 5): 0.001},
        )
        mocker.patch.object(
            predator_cohort_instance,
            "calculate_total_handling_time_for_predation",
            return_value=1.0,
        )
        mocker.patch.object(
            predator_cohort_instance, "F_i_j_individual", return_value=0.1
        )
        mocker.patch.object(
            predator_cohort_instance,
            "calculate_consumed_mass_predation",
            return_value=mock_consumed_mass,
        )

        if should_raise:
            with pytest.raises(ValueError, match=error_match):
                predator_cohort_instance.delta_mass_predation(
                    animal_list, carcass_pools, timedelta64(10, "D")
                )
        else:
            gain, unassimilated = predator_cohort_instance.delta_mass_predation(
                animal_list, carcass_pools, timedelta64(10, "D")
            )

            assert gain == pytest.approx(expected_gain)
            assert unassimilated == pytest.approx(expected_unassimilated)

            # The two fractions must together account for all ingested mass.
            n_prey = len(animal_list)
            ingested = (
                {
                    element: mock_actual_cnp[element] * n_prey
                    for element in ("C", "N", "P")
                }
                if mock_actual_cnp is not None
                else {"C": 0.0, "N": 0.0, "P": 0.0}
            )
            for element in ("C", "N", "P"):
                assert gain[element] + unassimilated[element] == pytest.approx(
                    ingested[element]
                )

    def test_delta_mass_predation_precomputes_once_per_cell(
        self,
        mocker,
        predator_cohort_instance,
    ):
        """Test the set-up is per cell and the hazard is averaged per prey.

        The predator holds cells 0 and 1. Prey A holds cells 0 to 3, prey B only
        cell 1. Each prey's bin is computed once. Theta and the handling sum are
        built once per occupied cell from that cell's prey. Each prey's per-cell
        hazards are summed and divided by its own territory size, then it gets one
        request and is eaten once. Theta is read from the cohort, not passed.
        """
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import CarcassPool

        predator_cohort_instance.territory = [0, 1]
        prey_a = mocker.MagicMock(spec=AnimalCohort)
        prey_b = mocker.MagicMock(spec=AnimalCohort)
        prey_a.territory = [0, 1, 2, 3]
        prey_b.territory = [1]
        for prey in (prey_a, prey_b):
            prey.id = uuid.uuid4()
            mocker.patch.object(
                prey, "get_eaten", return_value={"C": 1.0, "N": 0.1, "P": 0.01}
            )

        carcass_pools = {1: [mocker.MagicMock(spec=CarcassPool)]}
        densities = {("prey_group", 5): 0.001}

        predator_cohort_instance.theta_opt = 0.1
        mock_draw = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.theta_opt_i"
        )
        mock_prey_bin = mocker.patch.object(
            predator_cohort_instance, "_prey_bin", return_value=6
        )
        mock_bin_densities = mocker.patch.object(
            predator_cohort_instance,
            "_build_prey_bin_densities",
            return_value=densities,
        )
        mock_handling = mocker.patch.object(
            predator_cohort_instance,
            "calculate_total_handling_time_for_predation",
            return_value=1.0,
        )
        mock_F = mocker.patch.object(
            predator_cohort_instance, "F_i_j_individual", return_value=0.2
        )
        mock_consumed = mocker.patch.object(
            predator_cohort_instance,
            "calculate_consumed_mass_predation",
            return_value=5.0,
        )

        predator_cohort_instance.delta_mass_predation(
            [prey_a, prey_b], carcass_pools, 10.0
        )

        expected_bins = {id(prey_a): 6, id(prey_b): 6}
        mock_draw.assert_not_called()
        assert mock_prey_bin.call_count == 2
        assert mock_bin_densities.call_args_list == [
            mocker.call([prey_a], expected_bins),
            mocker.call([prey_a, prey_b], expected_bins),
        ]
        assert mock_handling.call_args_list == [
            mocker.call([prey_a], expected_bins, densities),
            mocker.call([prey_a, prey_b], expected_bins, densities),
        ]
        # One hazard per prey per shared cell, each with the prey's own bin
        assert mock_F.call_args_list == [
            mocker.call(prey_a, 6, densities, 1.0),
            mocker.call(prey_a, 6, densities, 1.0),
            mocker.call(prey_b, 6, densities, 1.0),
        ]
        # One request per prey with its time-averaged hazard: prey A has 0.2 in 2
        # of its 4 cells, prey B 0.2 in its only cell
        assert mock_consumed.call_args_list == [
            mocker.call(prey_a, 10.0, pytest.approx(0.1, rel=1e-12, abs=0.0)),
            mocker.call(prey_b, 10.0, pytest.approx(0.2, rel=1e-12, abs=0.0)),
        ]
        # One kill per prey
        prey_a.get_eaten.assert_called_once_with(
            5.0, predator_cohort_instance, carcass_pools
        )
        prey_b.get_eaten.assert_called_once_with(
            5.0, predator_cohort_instance, carcass_pools
        )

    @pytest.mark.parametrize(
        "gain, litter, lignin, expected_gain, expected_unassimilated, "
        "expect_waste_call, expect_error, test_id",
        [
            (
                {"C": 10.0, "N": 5.0, "P": 2.0},
                {"C": 3.0, "N": 1.0, "P": 0.5},
                0.1,
                {"C": 10.0, "N": 5.0, "P": 2.0},
                {"C": 10.0, "N": 5.0, "P": 2.0},
                2,
                None,
                "standard",
            ),
            (
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                0.0,
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                2,
                None,
                "no_gain",
            ),
            (
                {"C": 4.0, "N": 2.0, "P": 1.0},
                {"C": 1.0, "N": 0.5, "P": 0.25},
                0.2,
                None,
                None,
                0,
                KeyError,
                "no_waste_pool",
            ),
            (
                {"C": 5.0, "N": 2.5, "P": 1.0},
                {},
                0.0,
                {"C": 5.0, "N": 2.5, "P": 1.0},
                {"C": 5.0, "N": 2.5, "P": 1.0},
                0,
                None,
                "no_litter",
            ),
        ],
        ids=lambda param: param if isinstance(param, str) else None,
    )
    def test_forage_resource_list_gain_and_waste(
        self,
        herbivore_cohort_instance,
        mocker,
        gain,
        litter,
        lignin,
        expected_gain,
        expected_unassimilated,
        expect_waste_call,
        expect_error,
        test_id,
    ):
        """Test `forage_resource_list` with different gain/litter scenarios.

        Conversion efficiency is pinned to 0.5, so with two identical resources the
        assimilated and unassimilated fractions each equal the single-resource gain.
        Expected values are given as literals rather than derived from the
        implementation's own arithmetic.
        """
        herbivore = herbivore_cohort_instance
        herbivore.functional_group.conversion_efficiency = 0.5

        # Mock cohort-level precomputations so the test focuses on gain/waste logic
        mocker.patch.object(herbivore, "calculate_alpha", return_value=0.5)
        mocker.patch.object(
            herbivore, "calculate_total_handling_time_for_herbivory", return_value=0.1
        )
        mocker.patch.object(herbivore, "F_i_k", return_value=0.1)

        # Create two mock resources
        resource1 = mocker.Mock()
        resource1.mass_current = 10.0
        resource1.cell_id = 1
        resource1.get_eaten.return_value = (gain, litter, lignin)
        resource2 = mocker.Mock()
        resource2.mass_current = 5.0
        resource2.cell_id = 2
        resource2.get_eaten.return_value = (gain, litter, lignin)

        # Waste pool, with conditional presence based on test
        if test_id == "no_waste_pool":
            waste_pools = {1: mocker.Mock()}  # Only one key, missing key 2
        else:
            waste = mocker.Mock()
            waste_pools = {1: waste, 2: waste}

        if expect_error:
            with pytest.raises(expect_error):
                herbivore.forage_resource_list(
                    resources=[resource1, resource2],
                    adjusted_dt=10.0,
                    herbivory_waste_pools=waste_pools,
                    resource_kind="plant_resource",
                )
        else:
            result_gain, result_unassimilated = herbivore.forage_resource_list(
                resources=[resource1, resource2],
                adjusted_dt=10.0,
                herbivory_waste_pools=waste_pools,
                resource_kind="plant_resource",
            )

            assert result_gain == pytest.approx(expected_gain)
            assert result_unassimilated == pytest.approx(expected_unassimilated)

            # The two fractions must together account for all ingested mass across
            # both resources.
            for element in ("C", "N", "P"):
                assert result_gain[element] + result_unassimilated[
                    element
                ] == pytest.approx(gain[element] * 2)

            if expect_waste_call:
                for waste in waste_pools.values():
                    assert waste.add_waste.call_count == expect_waste_call

    def test_delta_mass_herbivory_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test herbivory wrapper delegates to forage_resource_list correctly."""
        cohort = herbivore_cohort_instance
        plant_list = [mocker.Mock()]
        waste_pools = {4: mocker.Mock()}
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 1, "N": 2, "P": 3},
        )
        result = cohort.delta_mass_herbivory(
            plant_list=plant_list,
            adjusted_dt=7.5,
            herbivory_waste_pools=waste_pools,
        )
        mock_forage.assert_called_once_with(
            resources=plant_list,
            adjusted_dt=7.5,
            herbivory_waste_pools=waste_pools,
            resource_kind="plant_resource",
        )
        assert result == {"C": 1, "N": 2, "P": 3}

    def test_delta_mass_detritivory_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test detritivory wrapper delegates to forage_resource_list correctly."""
        cohort = herbivore_cohort_instance
        pools = [mocker.Mock()]
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 1, "N": 2, "P": 3},
        )
        result = cohort.delta_mass_detritivory(pools, adjusted_dt=7.5)
        mock_forage.assert_called_once_with(
            resources=pools,
            adjusted_dt=7.5,
            resource_kind="litter_pool",
        )
        assert result == {"C": 1, "N": 2, "P": 3}

    def test_delta_mass_carcass_scavenging_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test carcass scavenging wrapper delegates to forage_resource_list."""
        cohort = herbivore_cohort_instance
        carcass_pools = [mocker.Mock()]
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 1.0, "N": 2.0, "P": 3.0},
        )
        result = cohort.delta_mass_carcass_scavenging(
            carcass_pools=carcass_pools,
            adjusted_dt=7.5,
        )
        mock_forage.assert_called_once_with(
            resources=carcass_pools,
            adjusted_dt=7.5,
            resource_kind="carcass_pool",
        )
        assert result == {"C": 1.0, "N": 2.0, "P": 3.0}

    def test_delta_mass_excrement_scavenging_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test excrement scavenging wrapper delegates to forage_resource_list."""
        cohort = herbivore_cohort_instance
        excrement_pools = [mocker.Mock()]
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 4.0, "N": 1.0, "P": 0.5},
        )
        result = cohort.delta_mass_excrement_scavenging(
            excrement_pools=excrement_pools,
            adjusted_dt=7.5,
        )
        mock_forage.assert_called_once_with(
            resources=excrement_pools,
            adjusted_dt=7.5,
            resource_kind="excrement_pool",
        )
        assert result == {"C": 4.0, "N": 1.0, "P": 0.5}

    def test_delta_mass_fruiting_fungivory_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test fruiting fungivory wrapper delegates to forage_resource_list."""
        cohort = herbivore_cohort_instance
        fruits = [mocker.Mock()]
        waste_pools = {0: mocker.Mock()}
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 1, "N": 2, "P": 3},
        )
        result = cohort.delta_mass_fruiting_fungivory(
            fungal_fruit_list=fruits,
            adjusted_dt=5.0,
            herbivory_waste_pools=waste_pools,
        )
        mock_forage.assert_called_once_with(
            resources=fruits,
            adjusted_dt=5.0,
            herbivory_waste_pools=waste_pools,
            resource_kind="fungal_fruit_pool",
        )
        assert result == {"C": 1, "N": 2, "P": 3}

    def test_delta_mass_soil_fungivory_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test soil fungivory wrapper delegates to forage_resource_list."""
        cohort = herbivore_cohort_instance
        fungi = [mocker.Mock()]
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 4, "N": 5, "P": 6},
        )
        result = cohort.delta_mass_soil_fungivory(
            soil_fungi_list=fungi,
            adjusted_dt=3.25,
        )
        mock_forage.assert_called_once_with(
            resources=fungi,
            adjusted_dt=3.25,
            resource_kind="soil_fungi_pool",
        )
        assert result == {"C": 4, "N": 5, "P": 6}

    def test_delta_mass_pomivory_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test pomivory wrapper delegates to forage_resource_list."""
        cohort = herbivore_cohort_instance
        poms = [mocker.Mock()]
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 7, "N": 8, "P": 9},
        )
        result = cohort.delta_mass_pomivory(
            pom_list=poms,
            adjusted_dt=2.0,
        )
        mock_forage.assert_called_once_with(
            resources=poms,
            adjusted_dt=2.0,
            resource_kind="pom_pool",
        )
        assert result == {"C": 7, "N": 8, "P": 9}

    def test_delta_mass_bacteriophagy_calls_forage_resource_list(
        self, herbivore_cohort_instance, mocker
    ):
        """Test bacteriophagy wrapper delegates to forage_resource_list."""
        cohort = herbivore_cohort_instance
        bacteria = [mocker.Mock()]
        mock_forage = mocker.patch.object(
            cohort,
            "forage_resource_list",
            return_value={"C": 10, "N": 11, "P": 12},
        )
        result = cohort.delta_mass_bacteriophagy(
            bacteria_list=bacteria,
            adjusted_dt=1.5,
        )
        mock_forage.assert_called_once_with(
            resources=bacteria,
            adjusted_dt=1.5,
            resource_kind="bacteria_pool",
        )
        assert result == {"C": 10, "N": 11, "P": 12}

    @pytest.mark.parametrize(
        "cohort_instance, diet_string, plant_list, animal_list, soil_fungi_list,"
        "pom_list, bacteria_list, expected_nutrient_gain, expected_unassimilated,"
        "delta_mass_mock",
        [
            (
                "herbivore_cohort_instance",
                "foliage_fruit",
                "array_plant_list_instance",
                [],
                [],
                [],
                [],
                {"C": 60.0, "N": 30.0, "P": 10.0},
                {"C": 20.0, "N": 10.0, "P": 5.0},
                "delta_mass_herbivory",
            ),
            (
                "predator_cohort_instance",
                "vertebrates_invertebrates_carcasses",
                [],
                "animal_list_instance",
                [],
                [],
                [],
                {"C": 120.0, "N": 60.0, "P": 20.0},
                {"C": 40.0, "N": 20.0, "P": 10.0},
                "delta_mass_predation",
            ),
        ],
        ids=["herbivore", "carnivore"],
    )
    def test_forage_cohort(
        self,
        mocker,
        request,
        cohort_instance,
        diet_string,
        plant_list,
        animal_list,
        soil_fungi_list,
        pom_list,
        bacteria_list,
        expected_nutrient_gain,
        expected_unassimilated,
        delta_mass_mock,
        array_plant_list_instance,
        animal_list_instance,
        excrement_pool_instance,
        carcass_pools_by_cell_instance,
        herbivory_waste_pool_instance,
    ):
        """Test forage_cohort routes resources and calls correct delta_mass_* helper."""
        from numpy import timedelta64

        from virtual_ecosystem.models.animal.animal_traits import DietType

        cohort = request.getfixturevalue(cohort_instance)
        cohort.functional_group.diet = DietType.parse(diet_string)

        # Resolve lists from fixture names if provided as strings.
        if isinstance(plant_list, str):
            plant_list = request.getfixturevalue(plant_list)
        if isinstance(animal_list, str):
            animal_list = request.getfixturevalue(animal_list)

        # Herbivory waste pools: keyed by cell_id for plant-like resources.
        herbivory_waste_pools = {
            plant.cell_id: herbivory_waste_pool_instance
            for plant in array_plant_list_instance
        }

        mock_delta_mass = mocker.patch.object(
            cohort,
            delta_mass_mock,
            return_value=(expected_nutrient_gain, expected_unassimilated),
        )

        # Mock eat to capture the accumulated totals without triggering growth.
        mock_eat = mocker.patch.object(cohort, "eat")

        empty_list = []
        dt = timedelta64(30, "D")

        cohort.forage_cohort(
            array_resource_list=plant_list,
            animal_list=animal_list,
            soil_fungi_list=soil_fungi_list,
            pom_list=pom_list,
            bacteria_list=bacteria_list,
            excrement_pools=[excrement_pool_instance],
            carcass_pool_map=carcass_pools_by_cell_instance,
            scavenge_carcass_pools=empty_list,
            scavenge_excrement_pools=empty_list,
            herbivory_waste_pools=herbivory_waste_pools
            if diet_string == "foliage_fruit"
            else {},
            dt=dt,
        )

        mock_delta_mass.assert_called_once()
        kwargs = mock_delta_mass.call_args.kwargs

        # Both accumulated streams must reach eat, in order.
        mock_eat.assert_called_once()
        eat_gain, eat_unassimilated, eat_pools = mock_eat.call_args.args
        assert eat_gain == pytest.approx(expected_nutrient_gain)
        assert eat_unassimilated == pytest.approx(expected_unassimilated)
        assert eat_pools == [excrement_pool_instance]

        if diet_string == "foliage_fruit":
            assert kwargs["plant_list"] == array_plant_list_instance
            assert kwargs["herbivory_waste_pools"] == herbivory_waste_pools
            assert kwargs["adjusted_dt"] > 0

        elif diet_string == "vertebrates_invertebrates_carcasses":
            assert kwargs["animal_list"] == animal_list_instance
            assert kwargs["carcass_pools"] == carcass_pools_by_cell_instance
            assert kwargs["adjusted_dt"] > 0

        else:
            assert False, f"Unhandled diet_string: {diet_string}"

    def test_forage_cohort_earthworm_multisoil(
        self,
        mocker,
        array_litter_list_instance,
        earthworm_cohort_instance,
        soil_fungi_list_instance,
        pom_list_instance,
        bacteria_list_instance,
        excrement_pool_instance,
        carcass_pools_by_cell_instance,
    ):
        """Ensure composite diet routes to all four paths."""
        # Imports inside test per project rules.
        from virtual_ecosystem.models.animal.animal_traits import DietType

        cohort = earthworm_cohort_instance
        cohort.functional_group.diet = DietType.parse("detritus_fungi_pom_bacteria")

        # Patch delta-mass methods to observe calls and avoid side effects.
        expected_gain = {"C": 1.0, "N": 0.5, "P": 0.1}
        expected_unassimilated = {"C": 0.4, "N": 0.2, "P": 0.04}
        expected = (expected_gain, expected_unassimilated)
        m_det = mocker.patch.object(
            cohort, "delta_mass_detritivory", return_value=expected
        )
        m_fungi = mocker.patch.object(
            cohort, "delta_mass_soil_fungivory", return_value=expected
        )
        m_pom = mocker.patch.object(
            cohort, "delta_mass_pomivory", return_value=expected
        )
        m_bact = mocker.patch.object(
            cohort, "delta_mass_bacteriophagy", return_value=expected
        )
        mock_eat = mocker.patch.object(cohort, "eat")

        cohort.forage_cohort(
            array_resource_list=array_litter_list_instance,
            animal_list=[],
            soil_fungi_list=soil_fungi_list_instance,
            pom_list=pom_list_instance,
            bacteria_list=bacteria_list_instance,
            excrement_pools=[excrement_pool_instance],
            carcass_pool_map=carcass_pools_by_cell_instance,
            scavenge_carcass_pools=[],
            scavenge_excrement_pools=[],
            herbivory_waste_pools={},
            dt=timedelta64(30, "D"),
        )

        # Each relevant path should be called exactly once with correct args.
        m_det.assert_called_once()
        m_fungi.assert_called_once()
        m_pom.assert_called_once()
        m_bact.assert_called_once()

        assert m_det.call_args.kwargs["litter_pools"] == array_litter_list_instance
        assert m_fungi.call_args.kwargs["soil_fungi_list"] == soil_fungi_list_instance
        assert m_pom.call_args.kwargs["pom_list"] == pom_list_instance
        assert m_bact.call_args.kwargs["bacteria_list"] == bacteria_list_instance

        # Both streams accumulate across all four foraging paths.
        mock_eat.assert_called_once()
        eat_gain, eat_unassimilated, _ = mock_eat.call_args.args
        for element in ("C", "N", "P"):
            assert eat_gain[element] == pytest.approx(expected_gain[element] * 4)
            assert eat_unassimilated[element] == pytest.approx(
                expected_unassimilated[element] * 4
            )

        # Basic sanity: adjusted_dt is numeric for each call.
        for m in (m_det, m_fungi, m_pom, m_bact):
            assert isinstance(m.call_args.kwargs["adjusted_dt"], float)

    def test_forage_cohort_skips_when_no_individuals(
        self, mocker, herbivore_cohort_instance
    ):
        """Ensure cohort with 0 individuals does not forage."""
        cohort = herbivore_cohort_instance
        cohort.individuals = 0
        mocker.patch.object(
            type(cohort),
            "mass_current",
            new_callable=mocker.PropertyMock,
            return_value=0.0,
        )
        mocker.patch.object(cohort, "delta_mass_herbivory")
        mock_eat = mocker.patch.object(cohort, "eat")

        cohort.forage_cohort(
            array_resource_list=[],
            animal_list=[],
            soil_fungi_list=[],
            pom_list=[],
            bacteria_list=[],
            excrement_pools=[],
            carcass_pool_map={},
            scavenge_carcass_pools=[],
            scavenge_excrement_pools=[],
            herbivory_waste_pools={},
            dt=30,
        )

        mock_eat.assert_not_called()

    def test_forage_cohort_skips_when_no_mass(self, mocker, herbivore_cohort_instance):
        """Ensure cohort with 0 mass does not forage."""
        cohort = herbivore_cohort_instance
        cohort.individuals = 5

        # Patch the mass_current property to return 0.0
        mocker.patch.object(
            type(cohort),
            "mass_current",
            new_callable=mocker.PropertyMock,
            return_value=0.0,
        )

        mock_delta = mocker.patch.object(cohort, "delta_mass_herbivory")
        mock_eat = mocker.patch.object(cohort, "eat")

        cohort.forage_cohort(
            array_resource_list=[],
            animal_list=[],
            soil_fungi_list=[],
            pom_list=[],
            bacteria_list=[],
            excrement_pools=[],
            carcass_pool_map={},
            scavenge_carcass_pools=[],
            scavenge_excrement_pools=[],
            herbivory_waste_pools={},
            dt=30,
        )

        mock_delta.assert_not_called()
        mock_eat.assert_not_called()

    @pytest.mark.parametrize(
        "dt, sigma_f_t, foraging_channel_count, expected_days",
        [
            pytest.param(
                timedelta64(30, "D"), 0.37, 3, 1.85, id="30d_ectotherm_3_channels"
            ),
            pytest.param(
                timedelta64(30, "D"), 0.8, 5, 2.4, id="30d_omnivore_5_channels"
            ),
            pytest.param(timedelta64(1, "D"), 1.0, 1, 0.5, id="1d_full_activity"),
            pytest.param(
                timedelta64(1, "D"), 0.37, 3, 0.185 / 3.0, id="1d_partial_activity"
            ),
            pytest.param(
                timedelta64(2629800, "s"),
                0.37,
                3,
                1.8769791666666666,
                id="monthly_30.4375d_in_seconds",
            ),
        ],
    )
    def test_forage_cohort_time_available_is_not_truncated(
        self,
        mocker,
        herbivore_cohort_instance,
        array_plant_list_instance,
        dt: timedelta64,
        sigma_f_t: float,
        foraging_channel_count: int,
        expected_days: float,
    ) -> None:
        """Test foraging time per foraging channel keeps its fractional days.

        ``timedelta64`` stores an integer count of its unit, so multiplying or
        dividing it by a float truncates toward zero at every operation. With
        ``tau_f = 0.5`` the old arithmetic gave 1 day for the first case and 0 days
        for the last three. The expected values are literals worked out as
        ``dt_days * 0.5 * sigma_f_t / foraging_channel_count``, not derived from the
        implementation.
        """
        cohort = herbivore_cohort_instance
        cohort.constants = cohort.constants.model_copy(update={"tau_f": 0.5})
        cohort.sigma_f_t = sigma_f_t
        cohort.foraging_channel_count = foraging_channel_count

        empty_gain = {"C": 0.0, "N": 0.0, "P": 0.0}
        mock_delta_mass = mocker.patch.object(
            cohort,
            "delta_mass_herbivory",
            return_value=(empty_gain, empty_gain),
        )
        mocker.patch.object(cohort, "eat")

        cohort.forage_cohort(
            array_resource_list=array_plant_list_instance,
            animal_list=[],
            soil_fungi_list=[],
            pom_list=[],
            bacteria_list=[],
            excrement_pools=[],
            carcass_pool_map={},
            scavenge_carcass_pools=[],
            scavenge_excrement_pools=[],
            herbivory_waste_pools={},
            dt=dt,
        )

        mock_delta_mass.assert_called_once()
        adjusted_dt = mock_delta_mass.call_args.kwargs["adjusted_dt"]

        # A timedelta64 here means the value has been through integer arithmetic.
        assert isinstance(adjusted_dt, float)
        assert adjusted_dt == pytest.approx(expected_days, rel=1e-12)

    def test_forage_resource_list_short_step_still_consumes(
        self, herbivore_cohort_instance, mocker
    ) -> None:
        """Test a sub-day foraging window removes biomass from the resource.

        Under the old truncation a 1-day step gave ``adjusted_dt`` = 0, so
        ``exp(-F * 0) = 1`` and the requested mass was exactly zero. With
        ``F = 0.1`` per day, a stock of 10 kg and half a day of foraging, the
        requested mass is ``10 * (1 - exp(-0.05)) = 0.48770575...`` kg.
        """
        cohort = herbivore_cohort_instance
        cohort.functional_group.conversion_efficiency = 0.5

        mocker.patch.object(cohort, "calculate_alpha", return_value=0.5)
        mocker.patch.object(
            cohort, "calculate_total_handling_time_for_herbivory", return_value=0.1
        )
        mocker.patch.object(cohort, "F_i_k", return_value=0.1)

        resource = mocker.Mock()
        resource.mass_current = 10.0
        resource.cell_id = 1
        resource.get_eaten.return_value = (
            {"C": 1.0, "N": 0.5, "P": 0.1},
            {},
            0.0,
        )

        cohort.forage_resource_list(
            resources=[resource],
            adjusted_dt=0.5,
            resource_kind="plant_resource",
        )

        resource.get_eaten.assert_called_once()
        requested = resource.get_eaten.call_args.args[0]
        assert requested > 0.0
        assert requested == pytest.approx(0.48770575499285984, rel=1e-9)

    @pytest.mark.parametrize(
        "diet_string, expected_channels, expected_days_per_channel",
        [
            pytest.param(
                "foliage_fruit_seeds",
                {"delta_mass_herbivory"},
                12.0,
                id="three_tags_one_channel",
            ),
            pytest.param(
                "vertebrates_invertebrates_carcasses",
                {"delta_mass_predation", "delta_mass_carcass_scavenging"},
                6.0,
                id="three_tags_two_channels",
            ),
            pytest.param(
                "detritus_fungi_pom_bacteria",
                {
                    "delta_mass_detritivory",
                    "delta_mass_soil_fungivory",
                    "delta_mass_pomivory",
                    "delta_mass_bacteriophagy",
                },
                3.0,
                id="four_tags_four_channels",
            ),
            pytest.param(
                "foliage_detritus_mushrooms",
                {
                    "delta_mass_herbivory",
                    "delta_mass_detritivory",
                    "delta_mass_fruiting_fungivory",
                },
                4.0,
                id="array_resources_split_three_ways",
            ),
            pytest.param(
                "omnivore",
                {
                    "delta_mass_herbivory",
                    "delta_mass_detritivory",
                    "delta_mass_predation",
                    "delta_mass_carcass_scavenging",
                    "delta_mass_excrement_scavenging",
                },
                2.4,
                id="omnivore_five_channels",
            ),
        ],
    )
    def test_forage_cohort_divides_time_by_foraging_channels(
        self,
        mocker,
        constants_instance,
        diet_string: str,
        expected_channels: set[str],
        expected_days_per_channel: float,
    ) -> None:
        """Test the foraging time budget is shared equally between foraging channels.

        With dt = 30 days, tau_f = 0.5 and sigma_f_t = 0.8 the total budget is 12 days,
        and each foraging call made must receive 12 / n_channels days. The previous
        divisor counted diet tags, giving 4 days per call for both the herbivore and
        the carnivore-scavenger cases instead of 12 and 6. The expected channels and
        per-channel times are worked by hand from the calls in forage_cohort, not from
        FORAGING_CHANNELS.

        The functional group is built directly, rather than taken from a fixture, so
        that foraging_channel_count is derived from the diet at cohort initialisation.
        Each engaged channel gets one non-empty resource list, mirroring the diet
        gating in AnimalModel.forage_community, and every foraging helper is mocked to
        record the time it is given.
        """
        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.animal_traits import DietType
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup

        constants = constants_instance.model_copy(update={"tau_f": 0.5})

        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        group = FunctionalGroup(
            name="test",
            taxa="mammal",
            diet=diet_string,
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="test",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=10.0,
            constants=constants,
        )

        cohort = AnimalCohort(
            functional_group=group,
            mass=5.0,
            age=100.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants,
        )
        cohort.sigma_f_t = 0.8

        def array_resource(diet_type: DietType):
            """A stand-in array resource, routed by forage_cohort on its diet type."""
            resource = mocker.Mock()
            resource.resource.diet_type = diet_type
            return resource

        # The resource list each foraging helper is driven by, and one item for it.
        channel_inputs = {
            "delta_mass_herbivory": (
                "array_resource_list",
                array_resource(DietType.FOLIAGE),
            ),
            "delta_mass_detritivory": (
                "array_resource_list",
                array_resource(DietType.DETRITUS),
            ),
            "delta_mass_fruiting_fungivory": (
                "array_resource_list",
                array_resource(DietType.MUSHROOMS),
            ),
            "delta_mass_predation": ("animal_list", mocker.Mock()),
            "delta_mass_soil_fungivory": ("soil_fungi_list", mocker.Mock()),
            "delta_mass_pomivory": ("pom_list", mocker.Mock()),
            "delta_mass_bacteriophagy": ("bacteria_list", mocker.Mock()),
            "delta_mass_carcass_scavenging": ("scavenge_carcass_pools", mocker.Mock()),
            "delta_mass_excrement_scavenging": (
                "scavenge_excrement_pools",
                mocker.Mock(),
            ),
        }

        resource_lists: dict[str, list] = {
            name: [] for name, _ in channel_inputs.values()
        }
        for method in expected_channels:
            list_name, item = channel_inputs[method]
            resource_lists[list_name].append(item)

        empty = {"C": 0.0, "N": 0.0, "P": 0.0}
        helper_mocks = {
            method: mocker.patch.object(cohort, method, return_value=(empty, empty))
            for method in channel_inputs
        }
        mocker.patch.object(cohort, "eat")

        cohort.forage_cohort(
            **resource_lists,
            excrement_pools=[mocker.Mock()],
            carcass_pool_map={},
            herbivory_waste_pools={},
            dt=timedelta64(30, "D"),
        )

        called = {method for method, mock in helper_mocks.items() if mock.called}
        assert called == expected_channels

        times = []
        for method in expected_channels:
            helper_mocks[method].assert_called_once()
            adjusted_dt = helper_mocks[method].call_args.kwargs["adjusted_dt"]
            assert adjusted_dt == pytest.approx(expected_days_per_channel, rel=1e-12)
            times.append(adjusted_dt)

        # Conservation: the channels together use exactly dt * tau_f * sigma_f_t.
        assert sum(times) == pytest.approx(12.0, rel=1e-12)

    def test_forage_cohort_skips_when_no_foraging_channels(
        self, mocker, herbivore_cohort_instance
    ) -> None:
        """Test a cohort whose diet engages no foraging channel forages nothing.

        Without the guard the foraging time budget would be divided by zero. Every
        resource list is non-empty so that any call reaching a foraging helper, or
        eat, would be recorded.
        """
        from virtual_ecosystem.models.animal.animal_traits import DietType

        cohort = herbivore_cohort_instance
        cohort.foraging_channel_count = 0

        plant = mocker.Mock()
        plant.resource.diet_type = DietType.FOLIAGE

        helper_mocks = [
            mocker.patch.object(cohort, method)
            for method in (
                "delta_mass_herbivory",
                "delta_mass_detritivory",
                "delta_mass_fruiting_fungivory",
                "delta_mass_predation",
                "delta_mass_soil_fungivory",
                "delta_mass_pomivory",
                "delta_mass_bacteriophagy",
                "delta_mass_carcass_scavenging",
                "delta_mass_excrement_scavenging",
            )
        ]
        mock_eat = mocker.patch.object(cohort, "eat")

        cohort.forage_cohort(
            array_resource_list=[plant],
            animal_list=[mocker.Mock()],
            soil_fungi_list=[mocker.Mock()],
            pom_list=[mocker.Mock()],
            bacteria_list=[mocker.Mock()],
            excrement_pools=[mocker.Mock()],
            carcass_pool_map={},
            scavenge_carcass_pools=[mocker.Mock()],
            scavenge_excrement_pools=[mocker.Mock()],
            herbivory_waste_pools={},
            dt=timedelta64(30, "D"),
        )

        for mock in helper_mocks:
            mock.assert_not_called()
        mock_eat.assert_not_called()

    def test_calculate_consumed_mass_predation_fractional_day(
        self, predator_cohort_instance, mocker
    ) -> None:
        """Test predation mass for half a day of foraging is non-zero.

        With 5 prey of 2 kg each, a hazard of ``0.3`` per day and
        ``adjusted_dt = 0.5``, the mass consumed is
        ``2 * 5 * (1 - exp(-0.15)) = 1.39292023...`` kg.
        """
        prey = mocker.Mock()
        prey.mass_current = 2.0
        prey.individuals = 5

        result = predator_cohort_instance.calculate_consumed_mass_predation(
            prey, 0.5, 0.3
        )

        assert result == pytest.approx(1.392920235749422, rel=1e-9)

    @pytest.mark.parametrize(
        "distance_in_cell_sides, expected_probability",
        [
            pytest.param(0.5, 0.5, id="half_a_cell"),
            pytest.param(1.0, 1.0, id="exactly_one_cell"),
            pytest.param(2.5, 1.0, id="cap_at_1"),
            pytest.param(0.0, 0.0, id="zero_distance"),
        ],
    )
    def test_migrate_juvenile_probability(
        self,
        mocker,
        distance_in_cell_sides,
        expected_probability,
        herbivore_cohort_instance,
    ):
        """Test the calculation of juvenile migration probability.

        The probability is the proportion of a cell side the cohort can clear in one
        timestep, clamped at one.
        """
        from math import sqrt

        cohort = herbivore_cohort_instance
        grid_side = sqrt(cohort.grid.cell_area)

        mocker.patch.object(
            cohort,
            "get_dispersal_distance",
            return_value=distance_in_cell_sides * grid_side,
        )

        probability_of_dispersal = cohort.migrate_juvenile_probability(dt_days=30.0)

        assert probability_of_dispersal == pytest.approx(expected_probability)
        cohort.get_dispersal_distance.assert_called_once_with(30.0)

    @pytest.mark.parametrize(
        "is_mature, mock_dead, pop_size, expected_survivors",
        [
            pytest.param(True, 12, 100, 88, id="mature_all_mortalities"),
            pytest.param(False, 3, 100, 97, id="immature_no_senescence"),
            pytest.param(False, 0, 1, 1, id="single_large_animal_no_death"),
            pytest.param(False, 1, 1, 0, id="single_large_animal_one_death"),
        ],
    )
    def test_inflict_non_predation_mortality(
        self,
        mocker,
        is_mature,
        mock_dead,
        pop_size,
        expected_survivors,
        predator_cohort_instance,
        carcass_pool_instance,
    ):
        """Test that non-predation mortality removes the correct number of individuals.

        ``binomial`` is mocked to return a fixed number of deaths, decoupling the
        test from the stochastic draw and from the specific mortality rate values.
        The ``single_large_animal`` cases are the primary regression: the old
        ``ceil`` implementation would guarantee at least one death per timestep
        regardless of how low the mortality rate was.
        """
        cohort = predator_cohort_instance
        cohort.individuals = pop_size
        cohort.is_mature = is_mature

        mocker.patch.object(
            type(cohort),
            "mass_current",
            new_callable=mocker.PropertyMock,
            return_value=600,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.background_mortality",
            return_value=0.001,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.senescence_mortality",
            return_value=0.003,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.starvation_mortality",
            return_value=0.001,
        )
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.binomial",
            return_value=mock_dead,
        )

        cohort.inflict_non_predation_mortality(30, [carcass_pool_instance])

        assert cohort.individuals == expected_survivors, (
            f"Expected {expected_survivors} survivors, got {cohort.individuals}."
        )

    @pytest.mark.parametrize(
        "is_mature, time_to_maturity, expected_t_to_maturity",
        [
            pytest.param(True, 0.0, 30.0, id="mature_zero_floored_to_dt"),
            pytest.param(True, 10.0, 30.0, id="mature_below_dt_floored_to_dt"),
            pytest.param(True, 90.0, 90.0, id="mature_above_dt_unchanged"),
            pytest.param(False, 0.0, None, id="immature_no_senescence"),
        ],
    )
    def test_inflict_non_predation_mortality_floors_time_to_maturity(
        self,
        mocker,
        is_mature,
        time_to_maturity,
        expected_t_to_maturity,
        predator_cohort_instance,
        carcass_pool_instance,
    ):
        """Test that senescence uses a time to maturity of at least one time step.

        A cohort that matures in its first time step records a time to maturity of
        zero, because age is incremented after mortality. The senescence rate must
        then use ``dt`` in place of the recorded value, rather than dividing by zero.
        """
        from virtual_ecosystem.models.animal import scaling_functions as sf

        dt = 30.0
        t_since_maturity = 45.0

        cohort = predator_cohort_instance
        cohort.is_mature = is_mature
        cohort.time_to_maturity = time_to_maturity
        cohort.time_since_maturity = t_since_maturity
        lambda_se = cohort.constants.lambda_se

        senescence_spy = mocker.spy(sf, "senescence_mortality")
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.binomial",
            return_value=0,
        )

        cohort.inflict_non_predation_mortality(dt, [carcass_pool_instance])

        if expected_t_to_maturity is None:
            senescence_spy.assert_not_called()
            return

        senescence_spy.assert_called_once()
        called_lambda_se, called_t_to_maturity, called_t_since_maturity = (
            senescence_spy.call_args.args
        )
        assert called_lambda_se == lambda_se
        assert called_t_to_maturity == pytest.approx(
            expected_t_to_maturity, rel=1e-12, abs=0.0
        )
        assert called_t_since_maturity == pytest.approx(
            t_since_maturity, rel=1e-12, abs=0.0
        )
        assert senescence_spy.spy_return == pytest.approx(
            lambda_se * exp(t_since_maturity / expected_t_to_maturity),
            rel=1e-12,
            abs=0.0,
        )

    @pytest.mark.parametrize(
        "mock_random, expected_result",
        [
            (0.0, True),  # Always migrate (random value < probability)
            (0.05, True),  # Should migrate (0.05 < 0.083)
            (0.083, True),  # Edge case (should migrate)
            (0.084, False),  # Just above threshold
            (0.5, False),  # Should not migrate
            (0.99, False),  # Almost certain not to migrate
        ],
    )
    def test_is_migration_season(
        self, mocker, herbivore_cohort_instance, mock_random, expected_result
    ):
        """Test whether is_migration_season correctly triggers based on probability."""

        # Mock the correct module where random() is called
        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.random.random",
            return_value=mock_random,
        )

        # Run function
        result = herbivore_cohort_instance.is_migration_season()

        # Ensure print happens even if the test fails
        assert result == expected_result, (
            f"\n[ASSERT FAILED] Expected {expected_result} but got {result}\n"
        )

    @pytest.mark.parametrize(
        "prey_mass, prey_individuals, vertical_match, is_same_object, expected",
        [
            (10.0, 5, True, False, True),  # Valid prey
            # Size is no longer checked here: the feeding window decides at
            # predation time, so very small and very large prey are accepted
            (0.00001, 5, True, False, True),  # Very small
            (2000.0, 5, True, False, True),  # Very large
            (10.0, 0, True, False, False),  # No individuals
            (10.0, 5, False, False, False),  # No vertical match
            (10.0, 5, True, True, False),  # Same object
            (0.0, 5, True, False, False),  # Zero mass: explicit mass check
        ],
    )
    def test_can_prey_on(
        self,
        prey_mass,
        prey_individuals,
        vertical_match,
        is_same_object,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Parametrized test for can_prey_on across valid and invalid scenarios."""
        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.animal_traits import DietType
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )
        from virtual_ecosystem.models.animal.scaling_functions import (
            prey_group_selection,
        )

        # Setup grid and functional groups
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        predator_group = get_functional_group_by_name(
            functional_group_list_instance, "carnivorous_mammal"
        )
        prey_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Setup predator
        predator = AnimalCohort(
            functional_group=predator_group,
            mass=40.0,
            age=100.0,
            individuals=10,
            centroid_key=4,
            grid=grid,
            constants=constants_instance,
        )

        predator.prey_groups = prey_group_selection(
            predator.functional_group.diet, functional_group_list_instance
        )

        print(DietType.parse("vertebrates_invertebrates_carcasses"))

        assert "herbivorous_mammal" in predator.prey_groups, (
            f"herbivorous_mammal not in"
            f"self.predator.prey_groups: {predator.prey_groups.keys()}"
        )

        # If testing same-object condition, reuse predator as prey
        if is_same_object:
            prey = predator
        else:
            prey = AnimalCohort(
                functional_group=prey_group,
                mass=prey_mass,
                age=50.0,
                individuals=prey_individuals,
                centroid_key=4,
                grid=grid,
                constants=constants_instance,
            )

        # Patch vertical matching result
        setattr(predator, "match_vertical", lambda _: vertical_match)

        assert predator.can_prey_on(prey) is expected

    @pytest.mark.parametrize(
        "territory, cell_prey_map, prey_diet, expected",
        [
            # Single valid prey in one cell (vertebrate prey allowed)
            ([1], {1: ["valid_vert"]}, "vertebrates", 1),
            # Valid and invalid prey in different cells (only vertebrates allowed)
            ([1, 2], {1: ["valid_vert"], 2: ["invalid_vert"]}, "vertebrates", 1),
            # All prey invalid (only vertebrates allowed)
            ([1, 2], {1: ["invalid_vert"], 2: ["invalid_vert"]}, "vertebrates", 0),
            # Multiple valid prey (only vertebrates allowed)
            ([1, 2], {1: ["valid_vert"], 2: ["valid_vert"]}, "vertebrates", 2),
            # Mixed prey in one cell (only vertebrates allowed)
            ([1], {1: ["valid_vert", "invalid_vert"]}, "vertebrates", 1),
            # Invertebrates excluded when only vertebrates allowed
            ([1], {1: ["valid_invert"]}, "vertebrates", 0),
            # Vertebrates excluded when only invertebrates allowed
            ([1], {1: ["valid_vert"]}, "invertebrates", 0),
            # Both prey categories allowed
            ([1], {1: ["valid_vert", "valid_invert"]}, "vertebrates_invertebrates", 2),
        ],
    )
    def test_get_prey(
        self,
        territory,
        cell_prey_map,
        prey_diet,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Parametrized test for get_prey."""
        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.animal_traits import DietType
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional groups
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        predator_group = get_functional_group_by_name(
            functional_group_list_instance, "carnivorous_mammal"
        )
        vertebrate_prey_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )
        invertebrate_prey_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_insect_iteroparous"
        )

        # Create predator and assign mock territory
        predator = AnimalCohort(
            functional_group=predator_group,
            mass=40.0,
            age=100.0,
            individuals=10,
            centroid_key=4,
            grid=grid,
            constants=constants_instance,
        )
        predator.territory = territory

        # Create mock prey cohorts
        communities: dict[int, list[AnimalCohort]] = {}
        for cell_id, prey_types in cell_prey_map.items():
            cell_prey: list[AnimalCohort] = []
            for prey_type in prey_types:
                if "invert" in prey_type:
                    functional_group = invertebrate_prey_group
                else:
                    functional_group = vertebrate_prey_group

                is_valid = prey_type.startswith("valid")
                cohort = AnimalCohort(
                    functional_group=functional_group,
                    mass=10.0 if is_valid else 2000.0,
                    age=50.0,
                    individuals=5,
                    centroid_key=cell_id,
                    grid=grid,
                    constants=constants_instance,
                )
                cell_prey.append(cohort)
            communities[cell_id] = cell_prey

        # Patch can_prey_on to return True for mass < 1000 only
        predator.can_prey_on = lambda prey: prey.mass_current < 1000.0

        # Run and assert
        prey_flags = DietType.parse(prey_diet)
        result = predator.get_prey(communities=communities, prey_diet=prey_flags)
        assert len(result) == expected

    @pytest.mark.parametrize(
        "resource_vertical, expected",
        [
            ("GROUND", True),
            ("CANOPY", False),
        ],
    )
    def test_can_forage_on(
        self,
        resource_vertical,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test can_forage_on using a CellResource from array_resources."""
        import numpy as np

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.animal_traits import VerticalOccupancy
        from virtual_ecosystem.models.animal.array_resources import CellResource
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )

        cell_resource = CellResource(
            resource=object(),
            available_elemental_masses=np.array([1.0, 0.0, 0.0], dtype=float),
            consumed_total_mass=np.zeros(1, dtype=float),
            vertical_occupancy=getattr(VerticalOccupancy, resource_vertical),
            lignin_proportion=None,
            cell_id=0,
        )

        assert cohort.can_forage_on(cell_resource) is expected

    @pytest.mark.parametrize(
        "territory, cell_pool_map, expected",
        [
            # Single pool in one cell
            ([1], {1: [1]}, 1),
            # Pools in multiple cells
            ([1, 2], {1: [1], 2: [2]}, 2),
            # Territory includes a cell with no pools
            ([1, 2], {1: [1]}, 1),
            # Territory with no matching cells
            ([3], {1: [1], 2: [2]}, 0),
            # Multiple pools in a single cell
            ([1], {1: [1, 2, 3]}, 3),
        ],
    )
    def test_get_destination_excrement_pools(
        self,
        territory,
        cell_pool_map,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_destination_excrement_pools returns all pools in the territory."""

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import ExcrementPool
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Create cohort with a known territory
        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Create dummy excrement pools from simple integers
        excrement_pools = {
            cell_id: [ExcrementPool() for _ in pool_ids]
            for cell_id, pool_ids in cell_pool_map.items()
        }

        result = cohort.get_destination_excrement_pools(excrement_pools)

        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, cell_pool_map, expected, group_name",
        [  # Single pool in one cell
            ([1], {1: [1]}, 1, "herbivorous_mammal"),
            # Pools in multiple cells
            ([1, 2], {1: [1], 2: [2]}, 2, "herbivorous_mammal"),
            # Territory includes a cell with no pools
            ([1, 2], {1: [1]}, 1, "herbivorous_mammal"),
            # Territory with no matching cells
            ([3], {1: [1], 2: [2]}, 0, "herbivorous_mammal"),
            # Multiple pools in a single cell
            ([1], {1: [1, 2, 3]}, 3, "herbivorous_mammal"),
            # Repeat for a canopy dwelling group (which should have all zeros)
            ([1], {1: [1]}, 0, "caterpillar"),
            ([1, 2], {1: [1], 2: [2]}, 0, "caterpillar"),
            ([1, 2], {1: [1]}, 0, "caterpillar"),
            ([3], {1: [1], 2: [2]}, 0, "caterpillar"),
            ([1], {1: [1, 2, 3]}, 0, "caterpillar"),
            # Now try for a soil dwelling group (which should have identical results to
            # the original ground dwelling taxa)
            ([1], {1: [1]}, 1, "omnivorous_terrestrial_larvae"),
            ([1, 2], {1: [1], 2: [2]}, 2, "omnivorous_terrestrial_larvae"),
            ([1, 2], {1: [1]}, 1, "omnivorous_terrestrial_larvae"),
            ([3], {1: [1], 2: [2]}, 0, "omnivorous_terrestrial_larvae"),
            ([1], {1: [1, 2, 3]}, 3, "omnivorous_terrestrial_larvae"),
        ],
    )
    def test_get_consumption_excrement_pools(
        self,
        territory,
        cell_pool_map,
        expected,
        functional_group_list_instance,
        group_name,
        constants_instance,
    ):
        """Test get_consumption_excrement_pools returns only the accessible pools."""

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import ExcrementPool
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        functional_group = get_functional_group_by_name(
            functional_group_list_instance, group_name
        )

        # Create cohort with a known territory
        cohort = AnimalCohort(
            functional_group=functional_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Create dummy excrement pools from simple integers
        excrement_pools = {
            cell_id: [ExcrementPool() for _ in pool_ids]
            for cell_id, pool_ids in cell_pool_map.items()
        }

        result = cohort.get_consumption_excrement_pools(excrement_pools)

        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, pool_map, expected",
        [
            # Single pool in one cell
            ([1], {1: 1}, 1),
            # Pools in multiple cells
            ([1, 2], {1: 1, 2: 1}, 2),
            # Territory includes a cell with no pool
            ([1, 2], {1: 1}, 1),
            # Territory with no matching cells
            ([3], {1: 1, 2: 1}, 0),
        ],
    )
    def test_get_herbivory_waste_pools(
        self,
        territory,
        pool_map,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_herbivory_waste_pools returns all pools in the territory."""

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import HerbivoryWaste
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Create cohort with a known territory
        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Create dummy herbivory waste pool map
        herbivory_waste = {cell_id: HerbivoryWaste() for cell_id in pool_map.keys()}

        result = cohort.get_herbivory_waste_pools(herbivory_waste)

        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, cell_pool_map, expected",
        [
            # Single pool in one cell
            ([1], {1: [1]}, 1),
            # Pools in multiple cells
            ([1, 2], {1: [1], 2: [2]}, 2),
            # Territory includes a cell with no pool
            ([1, 2], {1: [1]}, 1),
            # Territory with no matching cells
            ([3], {1: [1], 2: [2]}, 0),
            # Multiple pools in a single cell
            ([1], {1: [1, 2, 3]}, 3),
        ],
    )
    def test_get_destination_carcass_pools(
        self,
        territory,
        cell_pool_map,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_destination_carcass_pools returns all pools in the territory."""

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import CarcassPool
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Create cohort with a known territory
        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Create dummy carcass pools from simple identifiers
        carcass_pools = {
            cell_id: [CarcassPool() for _ in pool_ids]
            for cell_id, pool_ids in cell_pool_map.items()
        }

        result = cohort.get_destination_carcass_pools(carcass_pools)

        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, cell_pool_map, expected, group_name",
        [
            # Single pool in one cell
            ([1], {1: [1]}, 1, "herbivorous_mammal"),
            # Pools in multiple cells
            ([1, 2], {1: [1], 2: [2]}, 2, "herbivorous_mammal"),
            # Territory includes a cell with no pool
            ([1, 2], {1: [1]}, 1, "herbivorous_mammal"),
            # Territory with no matching cells
            ([3], {1: [1], 2: [2]}, 0, "herbivorous_mammal"),
            # Multiple pools in a single cell
            ([1], {1: [1, 2, 3]}, 3, "herbivorous_mammal"),
            # Repeat for a canopy dwelling group (which should have all zeros)
            ([1], {1: [1]}, 0, "caterpillar"),
            ([1, 2], {1: [1], 2: [2]}, 0, "caterpillar"),
            ([1, 2], {1: [1]}, 0, "caterpillar"),
            ([3], {1: [1], 2: [2]}, 0, "caterpillar"),
            ([1], {1: [1, 2, 3]}, 0, "caterpillar"),
            # Now try for a soil dwelling group (which should have identical results to
            # the original ground dwelling taxa)
            ([1], {1: [1]}, 1, "omnivorous_terrestrial_larvae"),
            ([1, 2], {1: [1], 2: [2]}, 2, "omnivorous_terrestrial_larvae"),
            ([1, 2], {1: [1]}, 1, "omnivorous_terrestrial_larvae"),
            ([3], {1: [1], 2: [2]}, 0, "omnivorous_terrestrial_larvae"),
            ([1], {1: [1, 2, 3]}, 3, "omnivorous_terrestrial_larvae"),
        ],
    )
    def test_get_consumption_carcass_pools(
        self,
        territory,
        cell_pool_map,
        expected,
        group_name,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_consumption_carcass_pools returns only the accessible pools."""

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.decay import CarcassPool
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        functional_group = get_functional_group_by_name(
            functional_group_list_instance, group_name
        )

        # Create cohort with a known territory
        cohort = AnimalCohort(
            functional_group=functional_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Create dummy carcass pools from simple identifiers
        carcass_pools = {
            cell_id: [CarcassPool() for _ in pool_ids]
            for cell_id, pool_ids in cell_pool_map.items()
        }

        result = cohort.get_consumption_carcass_pools(carcass_pools)

        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, cell_soil_map, expected",
        [
            # Single valid fungi pool
            ([1], {1: "valid"}, 1),
            # Valid and invalid in separate cells
            ([1, 2], {1: "valid", 2: "invalid"}, 1),
            # All invalid
            ([1, 2], {1: "invalid", 2: "invalid"}, 0),
            # Multiple valid across cells
            ([1, 2], {1: "valid", 2: "valid"}, 2),
            # Territory includes a cell with no fungi pool entry
            ([1, 2], {1: "valid"}, 1),
        ],
    )
    def test_get_soil_fungi_pools(
        self,
        territory,
        cell_soil_map,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_soil_fungi_pools with per-cell dict[str, SoilPool] mapping.

        Builds a singleton 'fungi' entry per cell using simple objects and filters
        with `can_forage_on` to count only those marked as valid.
        """

        from types import SimpleNamespace

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Create dummy cohort with defined territory
        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Build soil_pools: dict[int, dict[str, SoilPool-like]]
        soil_pools = {}  # dict[int, dict[str, object]]
        all_fungi = []  # list[tuple[object, bool]]

        for cell_id, label in cell_soil_map.items():
            pool = SimpleNamespace(cell_id=cell_id)
            soil_pools[cell_id] = {"fungi": pool}
            all_fungi.append((pool, label == "valid"))

        # Filter: keep only objects flagged "valid" above
        cohort.can_forage_on = lambda resource: any(
            resource is res and is_valid for res, is_valid in all_fungi
        )

        result = cohort.get_soil_fungi_pools(soil_pools)
        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, cell_soil_map, expected",
        [
            # Single valid POM pool
            ([1], {1: "valid"}, 1),
            # Valid and invalid in separate cells
            ([1, 2], {1: "valid", 2: "invalid"}, 1),
            # All invalid
            ([1, 2], {1: "invalid", 2: "invalid"}, 0),
            # Multiple valid across cells
            ([1, 2], {1: "valid", 2: "valid"}, 2),
            # Territory includes a cell with no POM entry
            ([1, 2], {1: "valid"}, 1),
        ],
    )
    def test_get_pom_pools(
        self,
        territory,
        cell_soil_map,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_pom_pools with per-cell dict[str, SoilPool] mapping.

        Builds a singleton 'pom' entry per cell using simple objects and filters with
        `can_forage_on` to count only those marked as valid.
        """
        from types import SimpleNamespace

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Create dummy cohort with defined territory
        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Build soil_pools: dict[int, dict[str, SoilPool-like]]
        soil_pools = {}  # dict[int, dict[str, object]]
        all_pom = []  # list[tuple[object, bool]]

        for cell_id, label in cell_soil_map.items():
            pool = SimpleNamespace(cell_id=cell_id)
            soil_pools[cell_id] = {"pom": pool}
            all_pom.append((pool, label == "valid"))

        # Filter: keep only objects flagged "valid" above
        cohort.can_forage_on = lambda resource: any(
            resource is res and is_valid for res, is_valid in all_pom
        )

        result = cohort.get_pom_pools(soil_pools)
        assert len(result) == expected

    @pytest.mark.parametrize(
        "territory, cell_soil_map, expected",
        [
            # Single valid bacteria pool
            ([1], {1: "valid"}, 1),
            # Valid and invalid in separate cells
            ([1, 2], {1: "valid", 2: "invalid"}, 1),
            # All invalid
            ([1, 2], {1: "invalid", 2: "invalid"}, 0),
            # Multiple valid across cells
            ([1, 2], {1: "valid", 2: "valid"}, 2),
            # Territory includes a cell with no bacteria entry
            ([1, 2], {1: "valid"}, 1),
        ],
    )
    def test_get_bacteria_pools(
        self,
        territory,
        cell_soil_map,
        expected,
        functional_group_list_instance,
        constants_instance,
    ):
        """Test get_bacteria_pools with per-cell dict[str, SoilPool] mapping.

        Builds a singleton 'bacteria' entry per cell using simple objects and filters
        with `can_forage_on` to count only those marked as valid.
        """
        from types import SimpleNamespace

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        # Setup grid and functional group
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        herbivore_group = get_functional_group_by_name(
            functional_group_list_instance, "herbivorous_mammal"
        )

        # Create dummy cohort with defined territory
        cohort = AnimalCohort(
            functional_group=herbivore_group,
            mass=10.0,
            age=20.0,
            individuals=10,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )
        cohort.territory = territory

        # Build soil_pools: dict[int, dict[str, SoilPool-like]]
        soil_pools = {}  # dict[int, dict[str, object]]
        all_bacteria = []  # list[tuple[object, bool]]

        for cell_id, label in cell_soil_map.items():
            pool = SimpleNamespace(cell_id=cell_id)
            soil_pools[cell_id] = {"bacteria": pool}
            all_bacteria.append((pool, label == "valid"))

        # Filter: keep only objects flagged "valid" above
        cohort.can_forage_on = lambda resource: any(
            resource is res and is_valid for res, is_valid in all_bacteria
        )

        result = cohort.get_bacteria_pools(soil_pools)
        assert len(result) == expected

    @pytest.mark.parametrize(
        "cohort_occupancy, resource_occupancy, expected",
        [
            ("soil", "soil", True),
            ("soil", "soil_ground", True),
            ("soil", "ground", False),
            ("soil", "canopy", False),
            ("soil", "ground_canopy", False),
            ("soil", "soil_ground_canopy", True),
            ("ground", "ground", True),
            ("ground", "soil_ground", True),
            ("ground", "ground_canopy", True),
            ("ground", "soil", False),
            ("ground", "canopy", False),
            ("ground", "soil_ground_canopy", True),
            ("canopy", "canopy", True),
            ("canopy", "ground_canopy", True),
            ("canopy", "ground", False),
            ("canopy", "soil", False),
            ("canopy", "soil_ground", False),
            ("canopy", "soil_ground_canopy", True),
            ("soil_ground", "soil", True),
            ("soil_ground", "ground", True),
            ("soil_ground", "soil_ground", True),
            ("soil_ground", "ground_canopy", True),
            ("soil_ground", "canopy", False),
            ("soil_ground", "soil_ground_canopy", True),
            ("ground_canopy", "ground", True),
            ("ground_canopy", "canopy", True),
            ("ground_canopy", "soil_ground", True),
            ("ground_canopy", "ground_canopy", True),
            ("ground_canopy", "soil", False),
            ("ground_canopy", "soil_ground_canopy", True),
            ("soil_ground_canopy", "soil", True),
            ("soil_ground_canopy", "ground", True),
            ("soil_ground_canopy", "canopy", True),
            ("soil_ground_canopy", "soil_ground", True),
            ("soil_ground_canopy", "ground_canopy", True),
            ("soil_ground_canopy", "soil_ground_canopy", True),
        ],
    )
    def test_match_vertical(
        self,
        cohort_occupancy,
        resource_occupancy,
        expected,
        constants_instance,
    ):
        """Test match_vertical correctly identifies overlapping vertical occupancy."""

        from virtual_ecosystem.core.grid import Grid
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.animal_traits import VerticalOccupancy
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup

        # Setup grid
        grid = Grid(grid_type="square", cell_nx=3, cell_ny=3)
        grid.set_closest_neighbours()

        # Create functional group with given vertical occupancy
        group = FunctionalGroup(
            name="test",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="test",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy=cohort_occupancy,
            birth_mass=1.0,
            adult_mass=10.0,
            constants=constants_instance,
        )

        # Create test cohort
        cohort = AnimalCohort(
            functional_group=group,
            mass=10.0,
            age=100.0,
            individuals=5,
            centroid_key=0,
            grid=grid,
            constants=constants_instance,
        )

        # Test match_vertical result

        result = cohort.match_vertical(VerticalOccupancy.parse(resource_occupancy))
        assert result is expected

    @pytest.mark.parametrize(
        "C, N, P, initial_largest_mass, expected_largest_mass",
        [
            # Grows, still under adult mass
            (6.0, 1.0, 0.5, 5.0, 7.5),
            # Grows past adult mass, should cap
            (50.0, 10.0, 5.0, 20.0, "cap_to_adult"),
            # No growth, mass lower than previous largest
            (4.0, 0.5, 0.2, 10.0, 10.0),
        ],
    )
    def test_update_largest_mass(
        self,
        herbivore_cohort_instance,
        C,
        N,
        P,
        initial_largest_mass,
        expected_largest_mass,
    ):
        """Test update_largest_mass."""

        # Set up current mass via mass_cnp
        herbivore_cohort_instance.mass_cnp.C = C
        herbivore_cohort_instance.mass_cnp.N = N
        herbivore_cohort_instance.mass_cnp.P = P

        # Set initial largest_mass_achieved
        herbivore_cohort_instance.largest_mass_achieved = initial_largest_mass

        # Call update
        herbivore_cohort_instance.update_largest_mass()

        # Determine expected value
        if expected_largest_mass == "cap_to_adult":
            expected = herbivore_cohort_instance.functional_group.adult_mass
        else:
            expected = expected_largest_mass

        # Assertion
        assert herbivore_cohort_instance.largest_mass_achieved == expected

    def test_get_array_resources(self, mocker):
        """Test get_array_resources."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.animal_traits import (
            DietType,
            VerticalOccupancy,
        )

        cohort = mocker.Mock()
        cohort.territory = [0, 1, 2]
        cohort.functional_group.diet = DietType.FOLIAGE | DietType.SEEDS
        cohort.functional_group.vertical_occupancy = VerticalOccupancy.GROUND

        # Pool A: forageable
        pool_a = mocker.MagicMock()
        pool_a.is_forageable.return_value = True
        pool_a.__getitem__.side_effect = lambda cell_id: f"a_{cell_id}"

        # Pool B: not forageable
        pool_b = mocker.MagicMock()
        pool_b.is_forageable.return_value = False
        pool_b.__getitem__.side_effect = lambda cell_id: f"b_{cell_id}"

        result = AnimalCohort.get_array_resources(cohort, [pool_a, pool_b])

        pool_a.is_forageable.assert_called_once_with(
            diet=cohort.functional_group.diet,
            vertical_occupancy=cohort.functional_group.vertical_occupancy,
        )
        pool_b.is_forageable.assert_called_once_with(
            diet=cohort.functional_group.diet,
            vertical_occupancy=cohort.functional_group.vertical_occupancy,
        )

        assert result == ["a_0", "a_1", "a_2"]
        pool_a.__getitem__.assert_any_call(0)
        pool_a.__getitem__.assert_any_call(1)
        pool_a.__getitem__.assert_any_call(2)
        pool_b.__getitem__.assert_not_called()

    @pytest.mark.parametrize(
        "self_territory, other_territory, expected_cells, expected_cell_count",
        [
            pytest.param([0, 1, 2], [1, 2, 3], {1, 2}, 2, id="partial_overlap"),
            pytest.param([0, 1], [2, 3], set(), 0, id="no_overlap"),
        ],
    )
    def test_get_territory_intersection(
        self,
        herbivore_cohort_instance,
        predator_cohort_instance,
        self_territory,
        other_territory,
        expected_cells,
        expected_cell_count,
    ):
        """Test get_territory_intersection."""
        herbivore_cohort_instance.territory = self_territory
        predator_cohort_instance.territory = other_territory

        intersection_cells, intersection_area = (
            herbivore_cohort_instance.get_territory_intersection(
                predator_cohort_instance
            )
        )

        assert intersection_cells == expected_cells
        assert intersection_area == pytest.approx(
            expected_cell_count * herbivore_cohort_instance.grid.cell_area
        )

    @pytest.mark.parametrize(
        "self_territory, other_territory, expected_cell_ids",
        [
            pytest.param([0, 1, 2], [1, 2, 3], {1, 2}, id="partial_overlap"),
            pytest.param([0, 1], [2, 3], set(), id="no_overlap"),
        ],
    )
    def test_find_intersecting_carcass_pools(
        self,
        herbivore_cohort_instance,
        predator_cohort_instance,
        carcass_pools_by_cell_instance,
        self_territory,
        other_territory,
        expected_cell_ids,
    ):
        """Test find_intersecting_carcass_pools."""
        herbivore_cohort_instance.territory = self_territory
        predator_cohort_instance.territory = other_territory

        result = herbivore_cohort_instance.find_intersecting_carcass_pools(
            predator_cohort_instance, carcass_pools_by_cell_instance
        )

        expected = [
            pool
            for cell_id in expected_cell_ids
            for pool in carcass_pools_by_cell_instance[cell_id]
        ]
        assert result == expected

    @pytest.mark.parametrize(
        "log_offset, expected_bin",
        [
            *[
                pytest.param(0.175 + 0.35 * k, 6 + k, id=f"bin_centre_k{k:+d}")
                for k in range(-5, 6)
            ],
            pytest.param(0.01, 6, id="just_above_optimum"),
            pytest.param(-0.01, 5, id="just_below_optimum"),
            pytest.param(-6.7 * 0.35, 0, id="u_minus_0.7_truncates_toward_zero"),
            pytest.param(-7.5 * 0.35, -1, id="u_minus_1.5_negative_bin"),
            pytest.param(6.5 * 0.35, 12, id="u_12.5_above_top_bin"),
        ],
    )
    def test_mass_bin_expected_values(
        self,
        predator_cohort_instance,
        log_offset,
        expected_bin,
    ):
        """Test _mass_bin against Madingley's GetBinNumber.

        bin = int((log(prey / pred) - log(theta)) / (0.5 * sigma) + n_bins // 2),
        with sigma = 0.7 and n_bins = 12. Prey are placed at
        pred * theta * exp(log_offset), so log_offset is the distance from the
        optimum in log mass and each half-sigma step (0.35) moves one bin. Bin-centre
        offsets (0.175 + 0.35k) keep values off bin edges, where floating point error
        could flip the truncation.

        The optimum is the lower edge of bin 6. For the negative cases, u is the value
        inside int(): u = -0.7 gives 0 because int() truncates toward zero, where
        floor() and round() would both give -1. Bins outside 0 < bin < 12 are still
        returned here; the window is applied separately.
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        predator_mass = 100.0
        theta = 0.1
        proportions = predator_cohort_instance.cnp_proportions
        predator_cohort_instance.mass_cnp = CNP(
            C=predator_mass * proportions["C"],
            N=predator_mass * proportions["N"],
            P=predator_mass * proportions["P"],
        )
        predator_cohort_instance.theta_opt = theta

        prey_mass = predator_mass * theta * exp(log_offset)
        result = predator_cohort_instance._mass_bin(prey_mass)

        assert result == expected_bin

    def test_mass_bin_raises_on_zero_predator_mass(self, predator_cohort_instance):
        """Test that zero predator mass_current raises ValueError."""
        from virtual_ecosystem.models.animal.cnp import CNP

        predator_cohort_instance.mass_cnp = CNP(C=0.0, N=0.0, P=0.0)

        with pytest.raises(ValueError, match="Predator mass_current must be positive"):
            predator_cohort_instance._mass_bin(100.0)

    def test_mass_bin_raises_on_zero_prey_mass(self, predator_cohort_instance):
        """Test that zero prey_mass raises ValueError."""
        with pytest.raises(ValueError, match="prey_mass must be positive"):
            predator_cohort_instance._mass_bin(0.0)

    def test_mass_bin_raises_on_negative_prey_mass(self, predator_cohort_instance):
        """Test that negative prey_mass raises ValueError."""
        with pytest.raises(ValueError, match="prey_mass must be positive"):
            predator_cohort_instance._mass_bin(-50.0)

    def test_mass_bin_depends_on_ratio_not_absolute_mass(
        self, predator_cohort_instance
    ):
        """Test that bin index depends on prey/predator ratio, not absolute masses.

        With theta = 0.1, a predator of 10 kg with prey of 10 * 0.1 * exp(0.175) kg
        and a predator of 100 kg with prey of 100 * 0.1 * exp(0.175) kg have the
        same log ratio, so must share a bin (bin 6, mid-bin rather than on an edge).
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        proportions = predator_cohort_instance.cnp_proportions

        predator_cohort_instance.mass_cnp = CNP(
            C=10.0 * proportions["C"],
            N=10.0 * proportions["N"],
            P=10.0 * proportions["P"],
        )
        predator_cohort_instance.theta_opt = 0.1
        bin_small = predator_cohort_instance._mass_bin(10.0 * 0.1 * exp(0.175))

        predator_cohort_instance.mass_cnp = CNP(
            C=100.0 * proportions["C"],
            N=100.0 * proportions["N"],
            P=100.0 * proportions["P"],
        )
        bin_large = predator_cohort_instance._mass_bin(100.0 * 0.1 * exp(0.175))

        assert bin_small == bin_large == 6

    def test_build_prey_bin_densities_empty_list(self, predator_cohort_instance):
        """Test that an empty animal_list returns an empty dict."""
        result = predator_cohort_instance._build_prey_bin_densities([], {})

        assert result == {}

    def test_build_prey_bin_densities_single_cohort(
        self, predator_cohort_instance, mocker
    ):
        """Test that a single cohort produces one (group, bin) entry.

        Density is the prey's individuals in the cell / cell_area_ha (native
        individuals/ha). With cell_area=10000 m^2 (1 ha) and 10 individuals in the
        cell, expected density is 10.0.
        """
        prey = mocker.Mock()
        prey.mass_current = 50.0
        prey.functional_group.name = "prey_group"
        prey.individuals_per_cell = 10

        result = predator_cohort_instance._build_prey_bin_densities(
            [prey], {id(prey): 5}
        )

        cell_area_ha = predator_cohort_instance.grid.cell_area / 10000.0
        assert result == {("prey_group", 5): pytest.approx(10 / cell_area_ha)}

    def test_build_prey_bin_densities_two_cohorts_different_bins(
        self, predator_cohort_instance, mocker
    ):
        """Test that cohorts in different bins produce separate entries."""
        prey_a = mocker.Mock()
        prey_a.mass_current = 50.0
        prey_a.functional_group.name = "prey_group"
        prey_a.individuals_per_cell = 10

        prey_b = mocker.Mock()
        prey_b.mass_current = 500.0
        prey_b.functional_group.name = "prey_group"
        prey_b.individuals_per_cell = 20

        result = predator_cohort_instance._build_prey_bin_densities(
            [prey_a, prey_b], {id(prey_a): 5, id(prey_b): 7}
        )

        cell_area_ha = predator_cohort_instance.grid.cell_area / 10000.0
        assert result == {
            ("prey_group", 5): pytest.approx(10 / cell_area_ha),
            ("prey_group", 7): pytest.approx(20 / cell_area_ha),
        }

    def test_build_prey_bin_densities_two_cohorts_same_bin(
        self, predator_cohort_instance, mocker
    ):
        """Test that cohorts of the same group in the same bin are summed."""
        prey_a = mocker.Mock()
        prey_a.mass_current = 50.0
        prey_a.functional_group.name = "prey_group"
        prey_a.individuals_per_cell = 10

        prey_b = mocker.Mock()
        prey_b.mass_current = 55.0
        prey_b.functional_group.name = "prey_group"
        prey_b.individuals_per_cell = 30

        result = predator_cohort_instance._build_prey_bin_densities(
            [prey_a, prey_b], {id(prey_a): 5, id(prey_b): 5}
        )

        cell_area_ha = predator_cohort_instance.grid.cell_area / 10000.0
        assert result == {("prey_group", 5): pytest.approx(40 / cell_area_ha)}

    def test_build_prey_bin_densities_uses_precomputed_bins(
        self, predator_cohort_instance, mocker
    ):
        """Test that the precomputed prey bins are used and never recomputed."""
        prey_a = mocker.Mock()
        prey_a.mass_current = 50.0
        prey_a.functional_group.name = "prey_group"
        prey_a.individuals_per_cell = 10

        prey_b = mocker.Mock()
        prey_b.mass_current = 200.0
        prey_b.functional_group.name = "prey_group"
        prey_b.individuals_per_cell = 5

        mock_mass_bin = mocker.patch.object(predator_cohort_instance, "_mass_bin")
        mock_prey_bin = mocker.patch.object(predator_cohort_instance, "_prey_bin")

        result = predator_cohort_instance._build_prey_bin_densities(
            [prey_a, prey_b], {id(prey_a): 5, id(prey_b): 6}
        )

        mock_mass_bin.assert_not_called()
        mock_prey_bin.assert_not_called()
        assert set(result) == {("prey_group", 5), ("prey_group", 6)}

    @pytest.mark.parametrize(
        "cohort_type, temperature, diurnal_temp_range, annual_mean_temp,"
        " annual_temp_sd, expected_sigma, check_type",
        [
            pytest.param(
                "herbivore",
                31.0,
                4.0,
                20.0,
                5.0,
                1.0,
                "equal",
                id="endotherm_always_1",
            ),
            pytest.param(
                "ectotherm",
                31.0,
                4.0,
                20.0,
                5.0,
                1.0,
                "equal",
                id="ectotherm_fully_within_window",
            ),
            pytest.param(
                "ectotherm",
                10.0,
                4.0,
                20.0,
                5.0,
                0.0,
                "equal",
                id="ectotherm_always_too_cold",
            ),
            pytest.param(
                "ectotherm",
                30.0,
                10.0,
                20.0,
                5.0,
                None,
                "between",
                id="ectotherm_partial_overlap",
            ),
            # CSV override path — same climate inputs as ectotherm_fully_within_window
            # but thermophilic_lizard has t_min_crit=30 so temp=31 is only partially
            # within window, giving a different result than the toy parameter path
            pytest.param(
                "thermophilic_lizard",
                31.0,
                4.0,
                20.0,
                5.0,
                0.6666666666666667,
                "equal",
                id="csv_override_partial_window",
            ),
        ],
    )
    def test_update_activity_window(
        self,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        thermophilic_lizard_cohort_instance,
        cohort_type,
        temperature,
        diurnal_temp_range,
        annual_mean_temp,
        annual_temp_sd,
        expected_sigma,
        check_type,
    ):
        """Test that update_activity_window sets sigma_f_t correctly."""
        cohort = {
            "herbivore": herbivore_cohort_instance,
            "ectotherm": ectotherm_cohort_instance,
            "thermophilic_lizard": thermophilic_lizard_cohort_instance,
        }[cohort_type]

        cohort.update_activity_window(
            temperature=temperature,
            diurnal_temp_range=diurnal_temp_range,
            annual_mean_temp=annual_mean_temp,
            annual_temp_sd=annual_temp_sd,
        )

        if check_type == "equal":
            assert cohort.sigma_f_t == pytest.approx(expected_sigma)
        else:
            assert 0.0 < cohort.sigma_f_t < 1.0

    @pytest.mark.parametrize(
        "temperature, diurnal_temp_range, annual_mean_temp, annual_temp_sd, t_opt,"
        "t_max_crit, t_min_crit",
        [
            pytest.param(
                25.0,
                10.0,
                25.0,
                5.0,
                None,
                None,
                None,
                id="typical_derived_tolerance",
            ),
            pytest.param(
                100.0,
                1.0,
                100.0,
                5.0,
                None,
                None,
                None,
                id="extreme_heat_ectotherm_would_be_zero",
            ),
            pytest.param(
                -50.0,
                1.0,
                -50.0,
                5.0,
                None,
                None,
                None,
                id="extreme_cold_ectotherm_would_be_zero",
            ),
            pytest.param(
                25.0,
                10.0,
                25.0,
                5.0,
                30.0,
                40.0,
                20.0,
                id="explicit_thermal_tolerances",
            ),
            pytest.param(
                25.0,
                0.0,
                25.0,
                5.0,
                None,
                None,
                None,
                id="zero_diurnal_range_ectotherm_would_divide_by_zero",
            ),
        ],
    )
    def test_activity_window_endotherm_always_one(
        self,
        temperature,
        diurnal_temp_range,
        annual_mean_temp,
        annual_temp_sd,
        t_opt,
        t_max_crit,
        t_min_crit,
    ):
        """Endotherms return sigma_f_t = 1.0 regardless of all other arguments."""
        from virtual_ecosystem.models.animal.animal_traits import MetabolicType
        from virtual_ecosystem.models.animal.scaling_functions import activity_window

        assert (
            activity_window(
                MetabolicType.ENDOTHERMIC,
                temperature=temperature,
                diurnal_temp_range=diurnal_temp_range,
                annual_mean_temp=annual_mean_temp,
                annual_temp_sd=annual_temp_sd,
                t_opt=t_opt,
                t_max_crit=t_max_crit,
                t_min_crit=t_min_crit,
            )
            == 1.0
        )

    @pytest.mark.parametrize(
        "cohort_type, canopy_t, ground_t, soil_t, canopy_d, ground_d, soil_d, "
        "cell_id, expected_temp, expected_diurnal",
        [
            # GROUND only — herbivorous_mammal (index 3)
            pytest.param(
                "herbivore",
                25.0,
                20.0,
                15.0,
                8.0,
                5.0,
                2.0,
                0,
                20.0,
                5.0,
                id="ground_only_cell_0",
            ),
            # GROUND only, different cell — confirms cell_id indexing
            pytest.param(
                "herbivore",
                25.0,
                30.0,
                15.0,
                8.0,
                5.0,
                2.0,
                1,
                30.0,
                5.0,
                id="ground_only_cell_1",
            ),
            # CANOPY only — swallow (index 11)
            pytest.param(
                "canopy",
                25.0,
                20.0,
                15.0,
                8.0,
                5.0,
                2.0,
                0,
                25.0,
                8.0,
                id="canopy_only",
            ),
            # SOIL | GROUND | CANOPY — herbivorous_insect (index 5)
            pytest.param(
                "ectotherm",
                30.0,
                20.0,
                10.0,
                8.0,
                4.0,
                2.0,
                0,
                20.0,
                4.666666666666667,
                id="all_strata_mean",
            ),
        ],
    )
    def test_get_stratum_climate(
        self,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        canopy_cohort_instance,
        cohort_type,
        canopy_t,
        ground_t,
        soil_t,
        canopy_d,
        ground_d,
        soil_d,
        cell_id,
        expected_temp,
        expected_diurnal,
    ):
        """Test per-cell temperature and diurnal range based on vertical occupancy."""
        import numpy as np

        cohort = {
            "herbivore": herbivore_cohort_instance,
            "ectotherm": ectotherm_cohort_instance,
            "canopy": canopy_cohort_instance,
        }[cohort_type]

        n_cells = 9
        result_temp, result_diurnal = cohort.get_stratum_climate(
            cell_id=cell_id,
            canopy_temperature=np.full(n_cells, canopy_t),
            ground_temperature=np.full(n_cells, ground_t),
            soil_temperature=np.full(n_cells, soil_t),
            canopy_diurnal_range=np.full(n_cells, canopy_d),
            ground_diurnal_range=np.full(n_cells, ground_d),
            soil_diurnal_range=np.full(n_cells, soil_d),
        )

        assert result_temp == pytest.approx(expected_temp)
        assert result_diurnal == pytest.approx(expected_diurnal)

    def test_get_stratum_climate_soil_only_matches_soil_ground_when_strata_equal(
        self, animal_model_instance, monkeypatch
    ):
        """SOIL-only and SOIL|GROUND produce identical climate when soil==ground."""
        import numpy as np

        from virtual_ecosystem.models.animal.animal_traits import VerticalOccupancy

        n = animal_model_instance.data.grid.n_cells
        soil_temp = np.full(n, 18.0)
        ground_temp = np.full(n, 18.0)  # identical to soil
        canopy_temp = np.full(
            n, 35.0
        )  # distinct: accidental inclusion would change mean

        soil_diurnal = np.full(n, 4.0)
        ground_diurnal = np.full(n, 4.0)  # identical to soil
        canopy_diurnal = np.full(
            n, 12.0
        )  # distinct: accidental inclusion would change mean

        cohort = next(iter(animal_model_instance.active_cohorts.values()))
        cell_id = cohort.territory[0]

        monkeypatch.setattr(
            cohort.functional_group, "vertical_occupancy", VerticalOccupancy.SOIL
        )
        temp_soil, diurnal_soil = cohort.get_stratum_climate(
            cell_id,
            canopy_temp,
            ground_temp,
            soil_temp,
            canopy_diurnal,
            ground_diurnal,
            soil_diurnal,
        )

        monkeypatch.setattr(
            cohort.functional_group,
            "vertical_occupancy",
            VerticalOccupancy.SOIL | VerticalOccupancy.GROUND,
        )
        temp_soil_ground, diurnal_soil_ground = cohort.get_stratum_climate(
            cell_id,
            canopy_temp,
            ground_temp,
            soil_temp,
            canopy_diurnal,
            ground_diurnal,
            soil_diurnal,
        )

        assert temp_soil == pytest.approx(temp_soil_ground)
        assert diurnal_soil == pytest.approx(diurnal_soil_ground)

    def test_get_mean_territory_climate(
        self,
        herbivore_cohort_instance,
    ):
        """Test that territory temperature and diurnal range are means across cells."""
        import numpy as np

        cohort = herbivore_cohort_instance
        n_cells = 9

        ground_temperature = np.arange(n_cells, dtype=float)
        ground_diurnal_range = np.arange(n_cells, dtype=float)
        canopy_temperature = np.zeros(n_cells)
        canopy_diurnal_range = np.zeros(n_cells)
        soil_temperature = np.zeros(n_cells)
        soil_diurnal_range = np.zeros(n_cells)

        result_temp, result_diurnal = cohort.get_mean_territory_climate(
            canopy_temperature=canopy_temperature,
            ground_temperature=ground_temperature,
            soil_temperature=soil_temperature,
            canopy_diurnal_range=canopy_diurnal_range,
            ground_diurnal_range=ground_diurnal_range,
            soil_diurnal_range=soil_diurnal_range,
        )

        assert result_temp == pytest.approx(4.0)
        assert result_diurnal == pytest.approx(4.0)

    def test_get_mean_territory_climate_multi_strata(
        self,
        ectotherm_cohort_instance,
    ):
        """Test territory climate averaging for a cohort occupying all three strata.

        Uses spatially varying arrays where each stratum scales cell index by a
        different factor, confirming both strata averaging and territory averaging
        interact correctly.
        """
        import numpy as np

        cohort = ectotherm_cohort_instance
        n_cells = 9

        result_temp, result_diurnal = cohort.get_mean_territory_climate(
            canopy_temperature=np.arange(n_cells, dtype=float) * 2,
            ground_temperature=np.arange(n_cells, dtype=float),
            soil_temperature=np.arange(n_cells, dtype=float) * 0.5,
            canopy_diurnal_range=np.arange(n_cells, dtype=float) * 2,
            ground_diurnal_range=np.arange(n_cells, dtype=float),
            soil_diurnal_range=np.arange(n_cells, dtype=float) * 0.5,
        )

        assert result_temp == pytest.approx(1.1666666666666667)
        assert result_diurnal == pytest.approx(1.1666666666666667)

    @pytest.mark.parametrize(
        "input_cnp, expected_cnp, test_id",
        [
            pytest.param(
                {"C": 1.0, "N": 0.5, "P": 0.25},
                {"C": 1.0, "N": 0.5, "P": 0.25},
                "all_positive",
            ),
            pytest.param(
                {"C": 3.0e-12, "N": -4.7e-15, "P": 4.8e-15},
                {"C": 3.0e-12, "N": 0.0, "P": 4.8e-15},
                "noise_level_negative",
            ),
            pytest.param(
                {"C": 0.0, "N": 0.0, "P": 0.0},
                {"C": 0.0, "N": 0.0, "P": 0.0},
                "all_zero",
            ),
            pytest.param(
                {"C": 1.0, "N": -1e-10 + 1e-15, "P": 0.0},
                {"C": 1.0, "N": 0.0, "P": 0.0},
                "just_within_tolerance",
            ),
            pytest.param(
                {"C": 1.0, "N": -1e-10, "P": 0.0},
                {"C": 1.0, "N": -1e-10, "P": 0.0},
                "at_tolerance_boundary_not_clamped",
            ),
            pytest.param(
                {"C": 1.0, "N": -0.5, "P": 0.0},
                {"C": 1.0, "N": -0.5, "P": 0.0},
                "genuinely_negative_not_clamped",
            ),
        ],
        ids=lambda p: p if isinstance(p, str) else None,
    )
    def test_clamp_cnp_noise(
        self, herbivore_cohort_instance, input_cnp, expected_cnp, test_id
    ):
        """Test _clamp_cnp_noise."""
        result = herbivore_cohort_instance._clamp_cnp_noise(input_cnp)
        assert result == pytest.approx(expected_cnp), f"Failed for scenario: {test_id}"

    def test_get_territory_cells_passes_suitability_through(
        self, mocker, herbivore_cohort_instance
    ) -> None:
        """The suitability array is forwarded to thermal_territory unchanged.

        The cohort holds no reference to the model, so the array supplied by the
        caller must reach the scaling function as given.
        """
        import numpy as np

        mock_thermal = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.thermal_territory",
            return_value=[0, 1],
        )

        cohort = herbivore_cohort_instance
        suitability = np.full(cohort.grid.n_cells, 0.5)

        cohort.get_territory_cells(0, suitability)

        args = mock_thermal.call_args.args
        assert args[0] == 0
        assert args[1] == cohort.territory_cells
        assert args[2] is cohort.grid
        assert np.array_equal(args[3], suitability)

    def test_get_territory_cells_defaults_to_breadth_first(
        self, herbivore_cohort_instance
    ) -> None:
        """Omitting suitability reproduces the pre-thermal territory exactly.

        This is the guarantee that cohort construction, which supplies no
        suitability, is unchanged from breadth-first behaviour.
        """
        from virtual_ecosystem.models.animal import scaling_functions as sf

        cohort = herbivore_cohort_instance

        expected = sf.bfs_territory(0, cohort.territory_cells, cohort.grid)

        assert cohort.get_territory_cells(0) == expected

    @pytest.mark.parametrize(
        "cohort_type, respiration_proportion, metabolic_waste, expected_respired,"
        "expected_excreta",
        [
            pytest.param(
                "herbivore",
                0.9,
                {"C": 100.0, "N": 0.0, "P": 0.0},
                90.0,
                {"C": 10.0, "N": 0.0, "P": 0.0},
                id="herbivore_partial_respiration",
            ),
            pytest.param(
                "ectotherm",
                0.9,
                {"C": 50.0, "N": 0.0, "P": 0.0},
                45.0,
                {"C": 5.0, "N": 0.0, "P": 0.0},
                id="ectotherm_partial_respiration",
            ),
            pytest.param(
                "herbivore",
                1.0,
                {"C": 100.0, "N": 0.0, "P": 0.0},
                100.0,
                {"C": 0.0, "N": 0.0, "P": 0.0},
                id="all_carbon_respired",
            ),
            pytest.param(
                "herbivore",
                0.0,
                {"C": 100.0, "N": 0.0, "P": 0.0},
                0.0,
                {"C": 100.0, "N": 0.0, "P": 0.0},
                id="no_carbon_respired",
            ),
            pytest.param(
                "herbivore",
                0.9,
                {"C": 100.0, "N": 4.0, "P": 0.5},
                90.0,
                {"C": 10.0, "N": 4.0, "P": 0.5},
                id="nitrogen_phosphorus_pass_through",
            ),
            pytest.param(
                "herbivore",
                0.9,
                {"C": 0.0, "N": 0.0, "P": 0.0},
                0.0,
                {"C": 0.0, "N": 0.0, "P": 0.0},
                id="zero_waste",
            ),
        ],
    )
    def test_partition_metabolic_waste(
        self,
        herbivore_cohort_instance,
        ectotherm_cohort_instance,
        cohort_type,
        respiration_proportion,
        metabolic_waste,
        expected_respired,
        expected_excreta,
    ) -> None:
        """Test that metabolic waste is split between respiration and excretion.

        Expected values are worked by hand from the respiration proportion: the
        respired carbon is p x C, the excreted carbon is the remainder, and nitrogen
        and phosphorus are excreted unchanged. Each unit of metabolised carbon must
        reach exactly one sink, so the two carbon outputs must sum to the input.

        The input dictionary must not be returned or modified. The double-counting
        bug came from passing one shared waste object to both sinks.

        Args:
            herbivore_cohort_instance: Herbivore cohort fixture.
            ectotherm_cohort_instance: Ectotherm cohort fixture.
            cohort_type: Which cohort fixture to use.
            respiration_proportion: Fraction of metabolised carbon respired.
            metabolic_waste: Cohort-total metabolic waste passed in [kg].
            expected_respired: Expected cohort-total respired carbon [kg].
            expected_excreta: Expected cohort-total excreted C, N and P [kg].
        """
        cohort = (
            herbivore_cohort_instance
            if cohort_type == "herbivore"
            else ectotherm_cohort_instance
        )
        cohort.constants = cohort.constants.model_copy(
            update={"carbon_respiration_proportion": respiration_proportion}
        )

        waste_before = dict(metabolic_waste)

        respired, excreta = cohort.partition_metabolic_waste(metabolic_waste)

        assert respired == pytest.approx(expected_respired)
        for element in ("C", "N", "P"):
            assert excreta[element] == pytest.approx(expected_excreta[element])

        # Conservation: carbon goes to exactly one sink, nothing created or lost.
        assert respired + excreta["C"] == pytest.approx(metabolic_waste["C"])

        # The excreta are a new object, and the input is left untouched.
        assert excreta is not metabolic_waste
        assert metabolic_waste == waste_before

    def test_partition_metabolic_waste_negative_carbon(
        self, herbivore_cohort_instance
    ) -> None:
        """Test that negative metabolised carbon is rejected before partitioning."""
        with pytest.raises(ValueError, match="cannot be negative"):
            herbivore_cohort_instance.partition_metabolic_waste(
                {"C": -1.0, "N": 0.0, "P": 0.0}
            )

    @pytest.mark.parametrize(
        "growth_per_individual, cost_per_individual, expected_body, expected_repro",
        [
            pytest.param(5.0, 2.0, 10.0, 3.0, id="surplus_beyond_ceiling"),
            pytest.param(2.0, 2.0, 10.0, 0.0, id="growth_exactly_covers_cost"),
            pytest.param(1.0, 2.0, 9.0, 0.0, id="growth_below_cost"),
            pytest.param(0.0, 2.0, 8.0, 0.0, id="no_growth"),
        ],
    )
    def test_reproductive_allocation_is_net_of_metabolism(
        self,
        mocker,
        constants_instance,
        growth_per_individual: float,
        cost_per_individual: float,
        expected_body: float,
        expected_repro: float,
    ) -> None:
        """Test Madingley's ΔR = max(0, M + ΔAss - ΔMetab - M_ceiling).

        A cohort at the 10 kg ceiling grows, metabolises a cost calculated from its
        start-of-step mass, and then allocates. In the surplus case the old order
        gave body 8 kg and reproductive mass 5 kg; the correct result is body at the
        ceiling and reproductive mass equal to intake minus metabolism.

        All intake must be accounted for by body change, reproductive mass and
        metabolic waste (intake is in body proportions, so there is no
        stoichiometric waste).

        Args:
            mocker: pytest-mock fixture.
            constants_instance: AnimalConstants fixture.
            growth_per_individual: Per-individual growth supplied [kg].
            cost_per_individual: Per-individual metabolic cost over the step [kg].
            expected_body: Expected per-individual body mass after [kg].
            expected_repro: Expected per-individual reproductive mass after [kg].
        """
        constants = constants_instance.model_copy(
            update={"flow_to_reproductive_mass_threshold": 1.0}
        )
        cohort = make_test_cohort(constants, "iteroparous", 10.0)
        individuals = cohort.individuals
        proportions = cohort.cnp_proportions
        start_mass = cohort.mass_current

        intake = {
            e: growth_per_individual * individuals * p for e, p in proportions.items()
        }
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=cost_per_individual,
        )

        cohort.grow(intake)
        waste = cohort.metabolize(25.0, timedelta64(1, "D"), rate_mass=start_mass)
        cohort.allocate_to_reproduction()

        assert cohort.mass_current == pytest.approx(expected_body, rel=1e-12, abs=0.0)
        assert cohort.reproductive_mass == pytest.approx(
            expected_repro, abs=1e-12 * start_mass
        )
        assert cohort.is_mature is (expected_repro > 0.0)

        # Conservation per element: intake = Δbody + Δrepro + metabolic waste
        for element, proportion in proportions.items():
            gained = (
                cohort.mass_cnp[element]
                - start_mass * proportion
                + cohort.reproductive_mass_cnp[element]
            ) * individuals
            assert gained + waste[element] == pytest.approx(
                intake[element], abs=1e-12 * start_mass * individuals
            )

    def test_reproductive_allocation_is_net_of_metabolism_in_wet_mass(
        self, mocker, wet_cohort_factory
    ) -> None:
        """Test the foraging, metabolism, allocation sequence in wet mass.

        Start at 72 kg wet (9 kg CNP), two individuals. Growth of 3 kg CNP each takes
        the body to 96 kg wet. Metabolism is charged at the start-of-step mass of
        72 kg: the mocked rate is 8 kg wet for one day, which is 1 kg of CNP, so the
        body falls to 88 kg wet. Allocation then moves the 8 kg wet above the 80 kg
        ceiling (1 kg CNP) to reproduction. Allocating before metabolism would have
        moved 16 kg wet.
        """
        individuals = 2
        cohort = wet_cohort_factory(mass=72.0, individuals=individuals)
        cohort.start_of_step_mass = cohort.mass_current

        intake = {e: 3.0 * individuals * p for e, p in cohort.cnp_proportions.items()}
        cohort.grow(intake)
        assert cohort.mass_current == pytest.approx(96.0, rel=1e-12)

        mock_rate = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=8.0,
        )
        waste = cohort.metabolize(
            25.0, timedelta64(1, "D"), rate_mass=cohort.start_of_step_mass
        )

        # Rate set by start-of-step wet mass, not the post-foraging mass
        assert mock_rate.call_args.kwargs["mass"] == pytest.approx(72.0, rel=1e-12)
        assert cohort.mass_current == pytest.approx(88.0, rel=1e-12)
        assert sum(waste.values()) == pytest.approx(1.0 * individuals, rel=1e-12)

        cohort.allocate_to_reproduction()

        assert cohort.mass_current == pytest.approx(80.0, rel=1e-12)
        assert cohort.reproductive_mass == pytest.approx(8.0, rel=1e-12)
        assert cohort.reproductive_mass_cnp.total == pytest.approx(1.0, rel=1e-12)
        assert cohort.is_mature is True


class TestWetBodyMass:
    """Tests for wet body mass under a non-trivial body composition."""

    def test_initialisation_from_wet_mass(self, wet_cohort_factory) -> None:
        """Test that a wet mass argument is split into CNP, other dry mass and water.

        16 kg wet / 8 = 2 kg CNP; dry = 2 / 0.5 = 4 kg; other dry = 2 kg;
        water = 16 - 4 = 12 kg.
        """
        cohort = wet_cohort_factory(mass=16.0)

        assert cohort.wet_per_cnp == pytest.approx(8.0)
        assert cohort.mass_cnp.total == pytest.approx(2.0)
        for element, proportion in cohort.cnp_proportions.items():
            assert cohort.mass_cnp[element] == pytest.approx(2.0 * proportion)

        assert cohort.mass_current == pytest.approx(16.0)
        assert cohort.dry_mass == pytest.approx(4.0)
        assert cohort.other_dry_mass == pytest.approx(2.0)
        assert cohort.water_mass == pytest.approx(12.0)
        assert cohort.largest_mass_achieved == pytest.approx(16.0)

        # The components add back up to wet mass and recover the input fractions
        assert (
            cohort.mass_cnp.total + cohort.other_dry_mass + cohort.water_mass
        ) == pytest.approx(cohort.mass_current)
        assert cohort.water_mass / cohort.mass_current == pytest.approx(0.75)
        assert cohort.mass_cnp.total / cohort.dry_mass == pytest.approx(0.5)

    def test_reproductive_mass_is_wet_equivalent(self, wet_cohort_factory) -> None:
        """Test that 1.5 kg of reproductive CNP reports as 12 kg wet-equivalent."""
        from virtual_ecosystem.models.animal.cnp import CNP

        cohort = wet_cohort_factory(mass=16.0)
        cohort.reproductive_mass_cnp = CNP(
            **{e: 1.5 * p for e, p in cohort.cnp_proportions.items()}
        )

        assert cohort.reproductive_mass == pytest.approx(12.0)

    @pytest.mark.parametrize(
        "reproductive_type, initial_wet, growth_cnp, expected_body_wet",
        [
            pytest.param("iteroparous", 32.0, 3.0, 56.0, id="below_ceiling"),
            pytest.param("iteroparous", 64.0, 3.0, 88.0, id="crosses_ceiling"),
            pytest.param("iteroparous", 80.0, 3.0, 104.0, id="from_ceiling"),
            pytest.param("nonreproductive", 64.0, 3.0, 88.0, id="nonreproductive"),
            pytest.param("iteroparous", 64.0, 0.0, 64.0, id="no_growth"),
        ],
    )
    def test_grow_in_wet_mass(
        self,
        wet_cohort_factory,
        reproductive_type: str,
        initial_wet: float,
        growth_cnp: float,
        expected_body_wet: float,
    ) -> None:
        """Test that CNP growth raises wet body mass by growth x 8, all to the body.

        3 kg CNP per individual is 24 kg wet. ``grow`` no longer applies the
        allocation ceiling, so the body passes 80 kg wet in the crossing cases and no
        mass goes to reproduction, whatever the reproductive type. Allocation is
        tested separately in ``test_allocate_to_reproduction_in_wet_mass``. Intake is
        supplied in body proportions, so there is no stoichiometric waste, and CNP
        must be conserved exactly.
        """
        individuals = 2
        cohort = wet_cohort_factory(
            mass=initial_wet,
            individuals=individuals,
            reproductive_type=reproductive_type,
        )
        initial_cnp = {e: cohort.mass_cnp[e] for e in ("C", "N", "P")}

        intake = {
            e: growth_cnp * individuals * p for e, p in cohort.cnp_proportions.items()
        }

        waste = cohort.grow(intake)

        assert cohort.mass_current == pytest.approx(expected_body_wet, rel=1e-12)
        assert cohort.reproductive_mass_cnp.total == 0.0
        assert cohort.is_mature is False

        # CNP is conserved: body gain + waste = intake
        for element in ("C", "N", "P"):
            gained = (cohort.mass_cnp[element] - initial_cnp[element]) * individuals
            assert gained + waste[element] == pytest.approx(intake[element], rel=1e-12)

    def test_metabolize_removes_cnp_share_of_wet_loss(
        self, mocker, wet_cohort_factory
    ) -> None:
        """Test that a wet metabolic loss removes only its CNP share from the body.

        Body 80 kg wet (10 kg CNP), rate 8 kg wet per day for 1 day: 8 kg wet is
        lost, of which 1 kg is CNP. Final body is 72 kg wet (9 kg CNP). The returned
        waste is the cohort-total CNP lost, 1 kg x p x 2 individuals. Without the
        conversion, 8 kg of CNP would be removed and the body would fall to 16 kg wet.
        """
        cohort = wet_cohort_factory(mass=80.0, individuals=2)

        mock_rate = mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=8.0,
        )

        waste = cohort.metabolize(25.0, timedelta64(1, "D"))

        # The rate is calculated on wet body mass
        assert mock_rate.call_args.kwargs["mass"] == pytest.approx(80.0)

        assert cohort.mass_current == pytest.approx(72.0)
        assert cohort.mass_cnp.total == pytest.approx(9.0)
        for element, proportion in cohort.cnp_proportions.items():
            assert waste[element] == pytest.approx(1.0 * proportion * 2)

    def test_metabolize_cap_returns_cnp_not_wet(
        self, mocker, wet_cohort_factory
    ) -> None:
        """Test that a loss capped at the whole body returns its CNP only.

        Body 80 kg wet (10 kg CNP) x 2 individuals: the cohort-total waste must be
        20 kg of CNP, not 160 kg of wet mass.
        """
        cohort = wet_cohort_factory(mass=80.0, individuals=2)

        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=1.0e6,
        )

        waste = cohort.metabolize(25.0, timedelta64(1, "D"))

        assert sum(waste.values()) == pytest.approx(20.0, rel=1e-12)
        for element in ("C", "N", "P"):
            assert cohort.mass_cnp[element] >= 0.0
            assert cohort.mass_cnp[element] == pytest.approx(0.0, abs=1e-12)

    @pytest.mark.parametrize(
        "threshold, expected",
        [
            pytest.param(0.8, True, id="below"),
            pytest.param(0.75, False, id="equal"),
            pytest.param(0.7, False, id="above"),
        ],
    )
    def test_is_below_mass_threshold_compares_wet(
        self, wet_cohort_factory, threshold: float, expected: bool
    ) -> None:
        """Test that the mass threshold compares wet body + reproductive mass.

        5 kg body CNP (40 kg wet) and 2.5 kg reproductive CNP (20 kg wet) against an
        80 kg wet adult gives a ratio of 0.75. A CNP-on-wet comparison would give
        7.5 / 80 = 0.094 and report "below" for every case.
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        cohort = wet_cohort_factory(mass=40.0)
        cohort.reproductive_mass_cnp = CNP(
            **{e: 2.5 * p for e, p in cohort.cnp_proportions.items()}
        )

        assert cohort.is_below_mass_threshold(threshold) is expected

    def test_die_individual_sends_cnp_only_to_carcasses(
        self, wet_cohort_factory
    ) -> None:
        """Test that carcass pools receive the CNP of the dead, not their wet mass.

        Three deaths at 16 kg wet (2 kg CNP) each must deposit 6 kg of CNP, while
        48 kg of wet mass leaves the cohort.
        """
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import CarcassPool

        cohort = wet_cohort_factory(mass=16.0, individuals=10)
        pool = CarcassPool(
            scavengeable_cnp=CNP(0.0, 0.0, 0.0), decomposed_cnp=CNP(0.0, 0.0, 0.0)
        )

        cohort.die_individual(3, [pool])

        assert cohort.individuals == 7
        deposited = pool.scavengeable_cnp.total + pool.decomposed_cnp.total
        assert deposited == pytest.approx(6.0)

    def test_get_eaten_conserves_cnp_under_wet_mass(
        self, mocker, wet_cohort_factory
    ) -> None:
        """Test that predation on wet mass passes on and deposits CNP only.

        Prey are 16 kg wet (2 kg CNP). A request of 32 kg wet kills two. With
        mechanical efficiency 0.5 the predator consumes 16 kg wet, which is 2 kg of
        CNP, and the 16 kg wet remainder deposits 2 kg of CNP as carcass. Consumed
        plus carcass CNP must equal the 4 kg of CNP killed.
        """
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import CarcassPool

        prey = wet_cohort_factory(mass=16.0, individuals=10)
        predator = mocker.Mock()
        predator.functional_group.mechanical_efficiency = 0.5

        pool = CarcassPool(
            scavengeable_cnp=CNP(0.0, 0.0, 0.0), decomposed_cnp=CNP(0.0, 0.0, 0.0)
        )
        mocker.patch.object(
            prey, "find_intersecting_carcass_pools", return_value=[pool]
        )

        consumed = prey.get_eaten(32.0, predator, {})

        assert prey.individuals == 8
        for element, proportion in prey.cnp_proportions.items():
            assert consumed[element] == pytest.approx(2.0 * proportion)

        carcass = pool.scavengeable_cnp.total + pool.decomposed_cnp.total
        assert carcass == pytest.approx(2.0)
        assert sum(consumed.values()) + carcass == pytest.approx(4.0)

    @pytest.mark.parametrize(
        "respiration_proportion",
        [
            pytest.param(0.0, id="none_respired"),
            pytest.param(0.9, id="partial_respiration"),
            pytest.param(1.0, id="all_respired"),
        ],
    )
    def test_metabolic_loss_reaches_sinks_as_cnp(
        self, mocker, wet_cohort_factory, respiration_proportion: float
    ) -> None:
        """Test that wet metabolic loss reaches respiration and excreta as CNP only.

        Body 80 kg wet (10 kg CNP) per individual, two individuals. The mocked rate is
        1% of body mass per day, 0.8 kg wet per day, so 30 days removes 24 kg wet per
        individual. Of that, 3 kg is CNP (24 / 8), so the cohort loses 6 kg of CNP in
        total and its body falls to 56 kg wet. Respiration plus excreta must carry
        exactly that 6 kg of CNP, split by element in body proportions, and the
        excrement pools must receive exactly the excreta. Without the conversion,
        48 kg would reach the sinks.
        """
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import ExcrementPool

        cohort = wet_cohort_factory(mass=80.0, individuals=2)
        cohort.constants = cohort.constants.model_copy(
            update={"carbon_respiration_proportion": respiration_proportion}
        )
        proportions = cohort.cnp_proportions

        pools = [
            ExcrementPool(
                scavengeable_cnp=CNP(0.0, 0.0, 0.0),
                decomposed_cnp=CNP(0.0, 0.0, 0.0),
            )
            for _ in range(2)
        ]

        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=0.8,
        )

        waste = cohort.metabolize(25.0, timedelta64(30, "D"))
        respired, excreta = cohort.partition_metabolic_waste(waste)
        cohort.excrete(excreta, pools)

        # Body loses 24 kg wet per individual
        assert cohort.mass_current == pytest.approx(56.0, rel=1e-12)

        # Cohort-total CNP lost is 6 kg, in body proportions
        expected_lost = {e: 6.0 * p for e, p in proportions.items()}

        # Each element reaches exactly one sink
        assert respired == pytest.approx(
            expected_lost["C"] * respiration_proportion, rel=1e-12, abs=1e-12
        )
        assert respired + excreta["C"] == pytest.approx(expected_lost["C"], rel=1e-12)
        assert excreta["N"] == pytest.approx(expected_lost["N"], rel=1e-12)
        assert excreta["P"] == pytest.approx(expected_lost["P"], rel=1e-12)

        # The excrement pools receive exactly the excreta
        for element in ("C", "N", "P"):
            deposited = sum(
                pool.scavengeable_cnp[element] + pool.decomposed_cnp[element]
                for pool in pools
            )
            assert deposited == pytest.approx(excreta[element], rel=1e-12, abs=1e-12)

        # Everything that left the body is CNP: 6 kg in total, not 48 kg wet
        assert respired + sum(excreta.values()) == pytest.approx(6.0, rel=1e-12)

    @pytest.mark.parametrize(
        "taxa", ["mammal", "bird", "reptile", "amphibian", "invertebrate"]
    )
    def test_real_default_compositions_hold_invariants(
        self, mocker, wet_cohort_factory, taxa: str
    ) -> None:
        """Test the wet/CNP invariants for every taxon under the real default values.

        The per-taxon values are expected to be revised, so no per-taxon numbers are
        pinned here. Instead, for each taxon:

        * the composition is non-trivial (wet_per_cnp > 1);
        * a 16 kg wet cohort recovers the input water and CNP fractions, and its
          components add back up to wet mass;
        * growth of 1 kg CNP per individual raises wet mass by exactly
          wet_per_cnp kg and conserves CNP;
        * a 1.6 kg wet metabolic loss removes exactly 1.6 / wet_per_cnp kg of CNP
          per individual;
        * wet mass equals mass_cnp.total * wet_per_cnp after each step.
        """
        from virtual_ecosystem.models.animal.animal_traits import TaxaType
        from virtual_ecosystem.models.animal.model_config import AnimalConstants

        constants = AnimalConstants()
        terms = constants.body_composition_terms[TaxaType(taxa)]
        w = terms["water_fraction"]

        individuals = 2
        cohort = wet_cohort_factory(
            mass=16.0,
            individuals=individuals,
            taxa=taxa,
            composition=None,
            constants=constants,
        )
        wpc = cohort.wet_per_cnp
        f = cohort.functional_group.body_composition.cnp_fraction_of_dry

        # The real values are non-trivial
        assert wpc > 1.0

        # Initialisation: wet mass in, input fractions recovered
        assert cohort.mass_current == pytest.approx(16.0, rel=1e-12)
        assert cohort.water_mass / cohort.mass_current == pytest.approx(w, rel=1e-12)
        assert cohort.mass_cnp.total / cohort.dry_mass == pytest.approx(f, rel=1e-12)
        assert (
            cohort.mass_cnp.total + cohort.other_dry_mass + cohort.water_mass
        ) == pytest.approx(cohort.mass_current, rel=1e-12)

        # Growth: 1 kg CNP per individual, in body proportions, well below the ceiling
        cnp_before = cohort.mass_cnp.total
        intake = {e: 1.0 * individuals * p for e, p in cohort.cnp_proportions.items()}

        waste = cohort.grow(intake)

        assert cohort.mass_current == pytest.approx(16.0 + wpc, rel=1e-12)
        assert cohort.mass_cnp.total - cnp_before == pytest.approx(1.0, rel=1e-12)
        assert sum(waste.values()) == pytest.approx(0.0, abs=1e-12)
        assert cohort.mass_current == pytest.approx(
            cohort.mass_cnp.total * wpc, rel=1e-12
        )

        # Metabolism: 1.6 kg wet per individual over one day
        wet_before = cohort.mass_current
        cnp_before = cohort.mass_cnp.total
        mocker.patch(
            "virtual_ecosystem.models.animal.scaling_functions.metabolic_rate",
            return_value=1.6,
        )

        metabolic_waste = cohort.metabolize(25.0, timedelta64(1, "D"))

        assert wet_before - cohort.mass_current == pytest.approx(1.6, rel=1e-12)
        assert cnp_before - cohort.mass_cnp.total == pytest.approx(1.6 / wpc, rel=1e-12)
        assert sum(metabolic_waste.values()) == pytest.approx(
            1.6 / wpc * individuals, rel=1e-12
        )
        assert cohort.mass_current == pytest.approx(
            cohort.mass_cnp.total * wpc, rel=1e-12
        )

    def test_predation_converts_with_each_cohorts_own_composition(
        self, mocker, wet_cohort_factory
    ) -> None:
        """Test predation uses the prey's factor for loss and the predator's for gain.

        Prey: 16 kg wet each at wet_per_cnp = 8 (2 kg CNP), 10 individuals.
        Predator: 16 kg wet each at wet_per_cnp = 4 (4 kg CNP), 2 individuals.

        The predator requests 32 kg wet, which kills two prey (32 kg wet, 4 kg CNP).
        With mechanical efficiency 0.5 it ingests 16 kg wet, which is 2 kg CNP at the
        prey's factor, and the other 2 kg CNP go to the carcass pool. With conversion
        efficiency 0.5, 1 kg CNP is assimilated and 1 kg is unassimilated.

        Growing on 1 kg CNP across 2 predators adds 0.5 kg CNP each, which is 2 kg wet
        at the predator's factor, so each predator ends at 18 kg wet. Using the prey's
        factor would give 20 kg; using no conversion would give 16.5 kg.
        """
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import CarcassPool

        prey = wet_cohort_factory(
            mass=16.0, individuals=10, composition=(0.5, 0.75), name="prey"
        )
        predator = wet_cohort_factory(
            mass=16.0, individuals=2, composition=(0.5, 0.5), name="predator"
        )

        assert prey.wet_per_cnp == pytest.approx(8.0)
        assert predator.wet_per_cnp == pytest.approx(4.0)

        predator.functional_group.mechanical_efficiency = 0.5
        predator.functional_group.conversion_efficiency = 0.5

        pool = CarcassPool(
            scavengeable_cnp=CNP(0.0, 0.0, 0.0), decomposed_cnp=CNP(0.0, 0.0, 0.0)
        )
        mocker.patch.object(
            prey, "find_intersecting_carcass_pools", return_value=[pool]
        )

        # Mock the encounter set-up so the predator requests exactly 32 kg wet from
        # the one shared cell. Prey and predator are the same size, which puts the
        # prey outside the feeding window (bin 12), so place it in the window
        # explicitly.
        predator.territory = [0]
        prey.territory = [0]
        mocker.patch.object(predator, "_prey_bin", return_value=6)
        mocker.patch.object(
            predator,
            "_build_prey_bin_densities",
            return_value={("prey_group", 5): 0.001},
        )
        mocker.patch.object(
            predator,
            "calculate_total_handling_time_for_predation",
            return_value=1.0,
        )
        mocker.patch.object(
            predator, "calculate_consumed_mass_predation", return_value=32.0
        )

        gain, unassimilated = predator.delta_mass_predation([prey], {}, 1.0)

        # Prey lose two individuals: 32 kg wet, 4 kg CNP
        assert prey.individuals == 8

        # Ingested CNP is converted with the prey's factor and split by efficiency
        assert sum(gain.values()) == pytest.approx(1.0, rel=1e-12)
        assert sum(unassimilated.values()) == pytest.approx(1.0, rel=1e-12)
        carcass = pool.scavengeable_cnp.total + pool.decomposed_cnp.total
        assert carcass == pytest.approx(2.0, rel=1e-12)

        # CNP is conserved: killed = assimilated + unassimilated + carcass
        assert sum(gain.values()) + sum(unassimilated.values()) + carcass == (
            pytest.approx(4.0, rel=1e-12)
        )

        # Growth uses the predator's own factor
        waste = predator.grow(gain)

        assert predator.mass_current == pytest.approx(18.0, rel=1e-12)
        assert predator.mass_cnp.total == pytest.approx(4.5, rel=1e-12)
        assert sum(waste.values()) == pytest.approx(0.0, abs=1e-12)

    def test_birth_conserves_cnp_under_wet_mass(
        self, animal_model_instance, wet_cohort_factory
    ) -> None:
        """Test that the CNP leaving the parent equals the CNP in the new offspring.

        Composition f = 0.5, w = 0.75 (wet_per_cnp = 8). Each offspring is 8 kg wet at
        birth, so it costs 1 kg of CNP. Two parents each hold 3.25 kg of reproductive
        CNP (26 kg wet-equivalent), so 3.25 offspring per parent are possible and
        int(3.25 * 2) = 6 are produced. Each parent spends 3 kg of CNP and keeps
        0.25 kg left over because the count is floored. Body mass is unchanged
        (iteroparous).

        Without the wet-to-CNP conversion each offspring would cost 8 kg of CNP and
        no offspring would be produced.
        """
        from virtual_ecosystem.models.animal.cnp import CNP

        model = animal_model_instance
        parent = wet_cohort_factory(
            mass=80.0,
            individuals=2,
            name="wet_birth_test",
            grid=model.data.grid,
        )
        model.functional_groups.append(parent.functional_group)

        proportions = parent.cnp_proportions
        parent.reproductive_mass_cnp = CNP(
            **{e: 3.25 * p for e, p in proportions.items()}
        )

        body_before = parent.mass_current
        repro_cnp_before = parent.reproductive_mass_cnp.total * parent.individuals
        existing_ids = set(model.active_cohorts)

        model.birth(parent)

        new_ids = set(model.active_cohorts) - existing_ids
        assert len(new_ids) == 1
        offspring = model.active_cohorts[new_ids.pop()]

        # Six offspring at 8 kg wet, each holding 1 kg of CNP
        assert offspring.individuals == 6
        assert offspring.mass_current == pytest.approx(8.0, rel=1e-12)
        assert offspring.mass_cnp.total == pytest.approx(1.0, rel=1e-12)
        for element, proportion in proportions.items():
            assert offspring.mass_cnp[element] == pytest.approx(proportion, rel=1e-12)

        # Each parent keeps 0.25 kg of reproductive CNP; body is untouched
        assert parent.reproductive_mass_cnp.total == pytest.approx(0.25, rel=1e-12)
        assert parent.mass_current == pytest.approx(body_before, rel=1e-12)

        # Conservation: CNP leaving the parents equals CNP in the offspring cohort
        repro_cnp_after = parent.reproductive_mass_cnp.total * parent.individuals
        offspring_cnp = offspring.mass_cnp.total * offspring.individuals
        assert repro_cnp_before - repro_cnp_after == pytest.approx(
            offspring_cnp, rel=1e-12
        )
        assert offspring_cnp == pytest.approx(6.0, rel=1e-12)


def test_grow_on_plant_food_under_real_stoichiometry() -> None:
    """Test a mammal grows far more on plant-like food than under the toy values.

    Food C:N:P is 1 : 0.03 : 0.002 kg. Under the toy proportions (P = 0.2) P limits
    growth to 0.002 / 0.2 = 0.01 kg CNP. Under the derived mammal proportions
    (P = 3.0 / 57.8 = 0.0519) P still limits, but growth is 0.002 / 0.0519 =
    0.0385 kg CNP, 0.2 / 0.0519 = 3.85 times more. Only the bounds are asserted.
    """
    from virtual_ecosystem.models.animal.animal_traits import TaxaType
    from virtual_ecosystem.models.animal.model_config import AnimalConstants

    real = AnimalConstants()
    toy = real.model_copy(
        update={
            "body_composition_terms": real.body_composition_terms
            | {
                TaxaType.MAMMAL: {
                    "C_dry": 0.5,
                    "N_dry": 0.3,
                    "P_dry": 0.2,
                    "water_fraction": 0.65,
                }
            }
        }
    )
    food = {"C": 1.0, "N": 0.03, "P": 0.002}

    growth = {}
    for label, constants in (("toy", toy), ("real", real)):
        cohort = make_test_cohort(constants, "iteroparous", 1.0, individuals=1)
        cnp_before = cohort.mass_cnp.total
        waste = cohort.grow(dict(food))
        growth[label] = cohort.mass_cnp.total - cnp_before

        # P is the limiting element: it is used up and C and N are left over
        assert waste["P"] == pytest.approx(0.0, abs=1e-12 * food["P"])
        assert waste["C"] > 0.0 and waste["N"] > 0.0

        # Conservation: growth plus waste equals intake
        assert growth[label] + sum(waste.values()) == pytest.approx(
            sum(food.values()), rel=1e-12, abs=0.0
        )

    assert 0.03 < growth["real"] < 0.05
    assert 3.0 < growth["real"] / growth["toy"] < 5.0


class TestThetaOpt:
    """Tests for the per-cohort optimal prey-predator mass ratio (theta).

    Madingley draws theta once, when a cohort is created, and keeps it for the
    cohort's life. These tests check the draw, its parameters and its persistence.
    """

    DRAW = "virtual_ecosystem.models.animal.animal_cohorts.sf.theta_opt_i"

    def test_drawn_once_at_construction(
        self,
        mocker,
        herbivore_functional_group_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test theta is drawn once from the group's parameters and stored."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        mock_draw = mocker.patch(self.DRAW, return_value=0.123)
        fg = herbivore_functional_group_instance

        cohort = AnimalCohort(
            fg, 1.0, 1, 10, 1, animal_data_for_cohorts_instance.grid, constants_instance
        )

        assert cohort.theta_opt == 0.123
        mock_draw.assert_called_once_with(
            fg.theta_opt_min, fg.theta_opt_mean, fg.theta_opt_sd, cohort.rng
        )

    def test_draw_uses_group_csv_values(
        self,
        mocker,
        functional_group_list_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test the draw uses a functional group's own CSV theta parameters."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        mock_draw = mocker.patch(self.DRAW, return_value=5e-4)
        fg = get_functional_group_by_name(
            functional_group_list_instance, "insectivorous_lizard"
        )

        cohort = AnimalCohort(
            fg,
            0.02,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            constants_instance,
        )

        args = mock_draw.call_args.args
        assert args[:3] == pytest.approx((1e-5, 5e-4, 1e-4), rel=1e-12, abs=0.0)
        assert args[3] is cohort.rng

    def test_explicit_theta_is_not_drawn(
        self,
        mocker,
        herbivore_functional_group_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test that passing theta_opt stores it without drawing."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        mock_draw = mocker.patch(self.DRAW)

        cohort = AnimalCohort(
            herbivore_functional_group_instance,
            1.0,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            constants_instance,
            theta_opt=0.05,
        )

        assert cohort.theta_opt == 0.05
        mock_draw.assert_not_called()

    @pytest.mark.parametrize(
        "theta_opt",
        [pytest.param(0.0, id="zero"), pytest.param(-0.1, id="negative")],
    )
    def test_invalid_theta_raises(
        self,
        theta_opt,
        herbivore_functional_group_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test that a non-positive theta_opt raises (theta is logged in the kernel)."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        with pytest.raises(ValueError, match="theta_opt must be positive"):
            AnimalCohort(
                herbivore_functional_group_instance,
                1.0,
                1,
                10,
                1,
                animal_data_for_cohorts_instance.grid,
                constants_instance,
                theta_opt=theta_opt,
            )

    def test_default_rng_is_generator(
        self,
        herbivore_functional_group_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test a cohort built without an rng still gets a numpy Generator."""
        from numpy.random import Generator

        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        cohort = AnimalCohort(
            herbivore_functional_group_instance,
            1.0,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            constants_instance,
        )

        assert isinstance(cohort.rng, Generator)

    def test_given_rng_is_used(
        self,
        herbivore_functional_group_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test a cohort stores the generator it is given and draws theta from it."""
        from numpy.random import default_rng

        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        def build(seed):
            rng = default_rng(seed)
            cohort = AnimalCohort(
                herbivore_functional_group_instance,
                1.0,
                1,
                10,
                1,
                animal_data_for_cohorts_instance.grid,
                constants_instance,
                rng=rng,
            )
            return cohort, rng

        cohort_a, rng_a = build(7)
        cohort_b, _ = build(7)

        assert cohort_a.rng is rng_a
        assert cohort_a.theta_opt == cohort_b.theta_opt

    def test_theta_persists_across_predation_calls(
        self,
        mocker,
        predator_functional_group_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test theta is not redrawn and is passed unchanged on every predation call."""
        from numpy.random import default_rng

        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        predator = AnimalCohort(
            predator_functional_group_instance,
            10000.0,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            constants_instance,
            rng=default_rng(1),
        )
        theta_at_creation = predator.theta_opt

        mock_draw = mocker.patch(self.DRAW, side_effect=AssertionError("redrawn"))
        prey = mocker.MagicMock(spec=AnimalCohort)
        prey.id = uuid.uuid4()
        prey.mass_current = 50.0
        prey.individuals = 10
        prey.individuals_per_cell = 10
        # territory is an instance attribute, so the spec does not provide it
        prey.territory = []

        # Record the theta the kernel sees each time it bins a prey
        original_mass_bin = predator._mass_bin
        theta_seen = []

        def spy_mass_bin(prey_mass):
            theta_seen.append(predator.theta_opt)
            return original_mass_bin(prey_mass)

        mocker.patch.object(predator, "_mass_bin", side_effect=spy_mass_bin)
        mocker.patch.object(
            predator,
            "calculate_total_handling_time_for_predation",
            return_value=0.0,
        )

        for _ in range(2):
            predator.delta_mass_predation([prey], {}, 1.0)

        mock_draw.assert_not_called()
        assert theta_seen == [theta_at_creation, theta_at_creation]
        assert predator.theta_opt == theta_at_creation


class TestPredationKernel:
    """Tests for the predator-specific prey mass bins and feeding kernel.

    Madingley bins prey by log body-mass ratio relative to each predator's optimum
    (TRevisedPredation.cs GetBinNumber). In VE both theta and the kernel width sigma
    come from the predator: theta from the cohort, sigma from its functional group.
    """

    @staticmethod
    def _set_mass(cohort, mass):
        """Set a cohort's body mass through its CNP pools (identity composition)."""
        from virtual_ecosystem.models.animal.cnp import CNP

        proportions = cohort.cnp_proportions
        cohort.mass_cnp = CNP(
            C=mass * proportions["C"],
            N=mass * proportions["N"],
            P=mass * proportions["P"],
        )

    @pytest.mark.parametrize(
        "sigma, expected_bin",
        [
            pytest.param(0.7, 9, id="default_sigma"),
            pytest.param(1.4, 7, id="wider_group_sigma"),
        ],
    )
    def test_bin_width_uses_group_sigma(
        self, predator_cohort_instance, sigma, expected_bin
    ):
        """Test the bin width is half the predator group's sigma.

        Prey sit at pred * theta * exp(1.225). For sigma = 0.7 the half-width is 0.35,
        so u = 1.225 / 0.35 + 6 = 9.5 -> bin 9. For sigma = 1.4 the half-width is
        0.7, so u = 1.225 / 0.7 + 6 = 7.75 -> bin 7. Both are clear of bin edges.
        """
        predator = predator_cohort_instance
        self._set_mass(predator, 100.0)
        predator.theta_opt = 0.1
        predator.functional_group.sigma_opt_pred_prey = sigma

        result = predator._mass_bin(100.0 * 0.1 * exp(1.225))

        assert result == expected_bin

    def test_bin_uses_cohort_theta(self, predator_cohort_instance):
        """Test the bin follows the cohort's own theta_opt.

        The same prey is mid-bin 6 for theta = 0.1. Raising theta by a factor
        exp(0.35), one half-width, moves the optimum up one bin, so the prey falls
        to bin 5.
        """
        predator = predator_cohort_instance
        self._set_mass(predator, 100.0)
        prey_mass = 100.0 * 0.1 * exp(0.175)

        predator.theta_opt = 0.1
        bin_low_theta = predator._mass_bin(prey_mass)
        predator.theta_opt = 0.1 * exp(0.35)
        bin_high_theta = predator._mass_bin(prey_mass)

        assert (bin_low_theta, bin_high_theta) == (6, 5)

    def test_mass_bin_takes_no_theta_argument(self, predator_cohort_instance):
        """Test _mass_bin no longer accepts a per-call theta."""
        with pytest.raises(TypeError):
            predator_cohort_instance._mass_bin(10.0, 0.1)

    @pytest.mark.parametrize(
        "n_sigma, expected",
        [
            pytest.param(3.0, 12, id="madingley_default"),
            pytest.param(2.0, 8, id="follows_constant"),
        ],
    )
    def test_n_prey_mass_bins(
        self,
        n_sigma,
        expected,
        predator_functional_group_instance,
        animal_data_for_cohorts_instance,
    ):
        """Test the number of bins is 4 * N_sigma_opt_pred_prey (Madingley: 12)."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.model_config import AnimalConstants

        cohort = AnimalCohort(
            predator_functional_group_instance,
            10.0,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            AnimalConstants(N_sigma_opt_pred_prey=n_sigma),
            theta_opt=0.1,
        )

        assert cohort.n_prey_mass_bins == expected

    def test_F_i_j_passes_cohort_theta_and_group_sigma_to_w_bar(
        self, mocker, predator_cohort_instance
    ):
        """Test F_i_j_individual calls w_bar with the cohort's theta and group sigma."""
        predator = predator_cohort_instance
        predator.theta_opt = 0.0731
        predator.functional_group.sigma_opt_pred_prey = 1.3

        target = mocker.Mock()
        target.mass_current = 50.0
        target.individuals_per_cell = 10
        mock_w_bar = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        predator.F_i_j_individual(target, 5, {("prey_group", 5): 0.001}, 1.0)

        mock_w_bar.assert_called_once_with(predator.mass_current, 50.0, 0.0731, 1.3)

    def test_handling_time_passes_cohort_theta_and_group_sigma_to_w_bar(
        self, mocker, predator_cohort_instance
    ):
        """Test the handling-time sum calls w_bar with the cohort's theta and sigma."""
        predator = predator_cohort_instance
        predator.theta_opt = 0.0731
        predator.functional_group.sigma_opt_pred_prey = 1.3

        prey = mocker.Mock()
        prey.mass_current = 50.0
        prey.individuals_per_cell = 10
        mock_w_bar = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        predator.calculate_total_handling_time_for_predation(
            [prey], {id(prey): 5}, {("prey_group", 5): 0.001}
        )

        mock_w_bar.assert_called_once_with(predator.mass_current, 50.0, 0.0731, 1.3)

    def test_insectivory_with_per_group_theta(
        self,
        functional_group_list_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test a small insectivore puts insect-sized prey at its optimum.

        A 20 g insectivorous_lizard with theta = 5e-4 has its optimum at 10 mg.
        11 mg prey sit mid-bin 6 (u = ln(1.1) / 0.35 + 6 = 6.27), with capture
        success w_bar = exp(-(ln(1.1) / 0.7)^2) = 0.98. The brief's 10 mg prey would
        sit exactly on the bin 6 lower edge, so 11 mg is used. With Madingley's
        default theta of 0.1 the same prey are about 15 bins below the optimum.
        """
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )
        from virtual_ecosystem.models.animal.scaling_functions import w_bar_i_j

        fg = get_functional_group_by_name(
            functional_group_list_instance, "insectivorous_lizard"
        )
        predator = AnimalCohort(
            fg,
            0.02,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            constants_instance,
            theta_opt=5e-4,
        )
        self._set_mass(predator, 0.02)
        prey_mass = 1.1e-5

        assert predator._mass_bin(prey_mass) == 6
        assert w_bar_i_j(
            predator.mass_current,
            prey_mass,
            predator.theta_opt,
            fg.sigma_opt_pred_prey,
        ) == pytest.approx(0.98, rel=0.02, abs=0.0)

        predator.theta_opt = 0.1
        assert predator._mass_bin(prey_mass) < 0


class TestPreyWindow:
    """Tests for Madingley's prey feeding window, 0 < bin < n_bins.

    Madingley counts a prey cohort in Theta and the handling-time sum, and eats it,
    only if its mass is positive and its bin is strictly between 0 and n_bins
    (TRevisedPredation.cs). With truncation toward zero this is the asymmetric
    window [-2.5 sigma, +3 sigma) in log mass about the predator's optimum.

    The predator is set to 100 kg with theta = 0.1 and sigma = 0.7, so prey at
    ``100 * 0.1 * exp(z)`` kg sit at log distance z from the optimum.
    """

    SIGMA = 0.7

    @staticmethod
    def _setup_predator(predator):
        """Set the predator to 100 kg and theta 0.1 in cell 1, and return it."""
        from virtual_ecosystem.models.animal.cnp import CNP

        proportions = predator.cnp_proportions
        predator.mass_cnp = CNP(
            C=100.0 * proportions["C"],
            N=100.0 * proportions["N"],
            P=100.0 * proportions["P"],
        )
        predator.theta_opt = 0.1
        predator.territory = [1]
        return predator

    @staticmethod
    def _prey(mocker, z, individuals=10):
        """Return a mock prey cohort at log distance z from the optimum."""
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        prey = mocker.MagicMock(spec=AnimalCohort)
        prey.id = uuid.uuid4()
        # functional_group is an instance attribute, so the spec does not provide it
        prey.functional_group = mocker.Mock()
        prey.functional_group.name = "prey_group"
        prey.mass_current = 100.0 * 0.1 * exp(z)
        prey.individuals = individuals
        prey.individuals_per_cell = individuals
        prey.territory = [1]
        prey.get_eaten.return_value = {"C": 1.0, "N": 0.1, "P": 0.01}
        return prey

    @pytest.mark.parametrize(
        "z_in_sigma, expected",
        [
            pytest.param(-2.5 + 0.01 / 0.7, 1, id="just_inside_bottom_edge_bin_1"),
            pytest.param(-2.5 - 0.01 / 0.7, None, id="just_below_bottom_edge_bin_0"),
            pytest.param(-2.9, None, id="bin_0_is_double_width"),
            pytest.param(0.25, 6, id="optimum_bin_6"),
            pytest.param(3.0 - 0.01 / 0.7, 11, id="just_inside_top_edge_bin_11"),
            pytest.param(3.0 + 0.01 / 0.7, None, id="just_above_top_edge_bin_12"),
        ],
    )
    def test_prey_bin_window_edges(
        self, mocker, predator_cohort_instance, z_in_sigma, expected
    ):
        """Test the window edges at -2.5 sigma and +3 sigma.

        z is given in units of sigma. The edge cases sit 0.01 in log mass either
        side of each edge. Bin 0 spans u in (-1, 1) because of truncation toward
        zero, so -2.9 sigma (u = 0.2) is still bin 0 and still excluded.
        """
        predator = self._setup_predator(predator_cohort_instance)
        prey = self._prey(mocker, z_in_sigma * self.SIGMA)

        assert predator._prey_bin(prey) == expected

    @pytest.mark.parametrize(
        "mass",
        [pytest.param(0.0, id="zero"), pytest.param(-1.0, id="negative")],
    )
    def test_prey_bin_rejects_non_positive_mass(
        self, mocker, predator_cohort_instance, mass
    ):
        """Test zero or negative prey mass is outside the window, without a log."""
        predator = self._setup_predator(predator_cohort_instance)
        prey = self._prey(mocker, 0.0)
        prey.mass_current = mass
        mock_mass_bin = mocker.patch.object(predator, "_mass_bin")

        assert predator._prey_bin(prey) is None
        mock_mass_bin.assert_not_called()

    def test_prey_bin_follows_n_bins(self, mocker, predator_cohort_instance):
        """Test the top edge moves with n_prey_mass_bins.

        A prey in bin 9 is in the window with 12 bins, but outside it with 8.
        """
        predator = self._setup_predator(predator_cohort_instance)
        prey = self._prey(mocker, 1.225)  # u = 1.225 / 0.35 + n_bins // 2

        assert predator._prey_bin(prey) == 9

        mocker.patch.object(
            type(predator),
            "n_prey_mass_bins",
            new_callable=mocker.PropertyMock,
            return_value=8,
        )
        # With 8 bins the offset is 4, so u = 7.5 -> bin 7, still inside (< 8)
        assert predator._prey_bin(prey) == 7

        prey.mass_current = 100.0 * 0.1 * exp(1.4 + 0.175)  # u = 8.5 -> bin 8
        assert predator._prey_bin(prey) is None

    def test_delta_mass_predation_only_uses_in_window_prey(
        self, mocker, predator_cohort_instance
    ):
        """Test out-of-window prey are dropped before every predation step.

        Prey in bin 0 and bin 12 add nothing to Theta or the handling time, are not
        grouped into cells, and are not eaten. The in-window prey is used everywhere.
        """
        from numpy import timedelta64

        predator = self._setup_predator(predator_cohort_instance)
        below = self._prey(mocker, -2.6 * self.SIGMA)  # bin 0
        inside = self._prey(mocker, 0.25 * self.SIGMA)  # bin 6
        above = self._prey(mocker, 3.1 * self.SIGMA)  # bin 12

        spy_densities = mocker.spy(predator, "_build_prey_bin_densities")
        spy_handling = mocker.spy(
            predator, "calculate_total_handling_time_for_predation"
        )
        mocker.patch.object(
            predator, "calculate_consumed_mass_predation", return_value=1.0
        )

        predator.delta_mass_predation(
            [below, inside, above], {1: []}, timedelta64(1, "D")
        )

        assert spy_densities.call_args.args[0] == [inside]
        assert spy_densities.spy_return.keys() == {("prey_group", 6)}
        assert spy_handling.call_args.args[0] == [inside]
        inside.get_eaten.assert_called_once()
        below.get_eaten.assert_not_called()
        above.get_eaten.assert_not_called()

    def test_delta_mass_predation_no_prey_in_window_returns_zero(
        self, mocker, predator_cohort_instance
    ):
        """Test that with no prey in the window nothing else is computed."""
        from numpy import timedelta64

        predator = self._setup_predator(predator_cohort_instance)
        prey_list = [
            self._prey(mocker, -2.6 * self.SIGMA),
            self._prey(mocker, 3.1 * self.SIGMA),
        ]
        mock_densities = mocker.patch.object(predator, "_build_prey_bin_densities")
        mock_handling = mocker.patch.object(
            predator, "calculate_total_handling_time_for_predation"
        )

        gain, unassimilated = predator.delta_mass_predation(
            prey_list, {1: []}, timedelta64(1, "D")
        )

        zero = {"C": 0.0, "N": 0.0, "P": 0.0}
        assert gain == zero
        assert unassimilated == zero
        mock_densities.assert_not_called()
        mock_handling.assert_not_called()
        for prey in prey_list:
            prey.get_eaten.assert_not_called()

    def test_insectivore_window(
        self,
        mocker,
        functional_group_list_instance,
        animal_data_for_cohorts_instance,
        constants_instance,
    ):
        """Test insect prey are in a small insectivore's window with per-group theta.

        A 20 g insectivorous_lizard with theta = 5e-4 puts 11 mg prey in bin 6. With
        Madingley's default theta of 0.1 the same prey are far below bin 0, so out
        of the window.
        """
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.functional_group import (
            get_functional_group_by_name,
        )

        fg = get_functional_group_by_name(
            functional_group_list_instance, "insectivorous_lizard"
        )
        predator = AnimalCohort(
            fg,
            0.02,
            1,
            10,
            1,
            animal_data_for_cohorts_instance.grid,
            constants_instance,
            theta_opt=5e-4,
        )
        proportions = predator.cnp_proportions
        predator.mass_cnp = CNP(
            C=0.02 * proportions["C"],
            N=0.02 * proportions["N"],
            P=0.02 * proportions["P"],
        )
        prey = self._prey(mocker, 0.0)
        prey.mass_current = 1.1e-5

        assert predator._prey_bin(prey) == 6

        predator.theta_opt = 0.1
        assert predator._prey_bin(prey) is None


class TestPerGroupTheta:
    """Tests for prey density (Theta) kept per prey functional group.

    Madingley stores BinnedPreyDensities[functionalGroup, bin], and each prey
    cohort's encounter term uses only its own group's density in its own bin
    (TRevisedPredation.cs). Prey of two groups in the same bin therefore do not
    raise each other's attack rate.
    """

    @staticmethod
    def _prey(mocker, group, individuals, mass=50.0):
        """Return a mock prey cohort of the named group."""
        prey = mocker.Mock()
        prey.functional_group.name = group
        prey.individuals = individuals
        prey.individuals_per_cell = individuals
        prey.mass_current = mass
        return prey

    def test_same_bin_different_groups_kept_separate(
        self, mocker, predator_cohort_instance
    ):
        """Test two groups in one bin get separate densities that sum to the total.

        Group A has 10 + 20 individuals and group B has 30, all in bin 5. Each
        group's density is its own individuals per hectare; together they equal
        the single pooled density VE used before.
        """
        a1 = self._prey(mocker, "group_a", 10)
        a2 = self._prey(mocker, "group_a", 20)
        b1 = self._prey(mocker, "group_b", 30)
        prey_bins = {id(a1): 5, id(a2): 5, id(b1): 5}

        result = predator_cohort_instance._build_prey_bin_densities(
            [a1, a2, b1], prey_bins
        )

        cell_area_ha = predator_cohort_instance.grid.cell_area / 10000.0
        assert result == {
            ("group_a", 5): pytest.approx(30 / cell_area_ha, rel=1e-12, abs=0.0),
            ("group_b", 5): pytest.approx(30 / cell_area_ha, rel=1e-12, abs=0.0),
        }
        assert sum(result.values()) == pytest.approx(
            60 / cell_area_ha, rel=1e-12, abs=0.0
        )

    @pytest.mark.parametrize(
        "target_group, expected_theta",
        [
            pytest.param("group_a", 0.001, id="group_a_uses_own_density"),
            pytest.param("group_b", 0.004, id="group_b_uses_own_density"),
        ],
    )
    def test_F_uses_own_group_density(
        self, mocker, predator_cohort_instance, target_group, expected_theta
    ):
        """Test F_i_j_individual uses the target's own group density in its bin."""
        predator = predator_cohort_instance
        target = self._prey(mocker, target_group, 10)
        bin_densities = {("group_a", 5): 0.001, ("group_b", 5): 0.004}

        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch.object(
            predator, "calculate_predation_search_rate", return_value=0.8
        )
        mock_consumed = mocker.patch.object(
            predator, "calculate_potential_prey_consumed", return_value=4.0
        )

        predator.F_i_j_individual(target, 5, bin_densities, 1.0)

        mock_consumed.assert_called_once_with(
            0.8, 10, expected_theta, predator.grid.cell_area
        )

    def test_handling_time_uses_own_group_density(
        self, mocker, predator_cohort_instance
    ):
        """Test each prey's handling-time term uses its own group's density."""
        predator = predator_cohort_instance
        prey_a = self._prey(mocker, "group_a", 10)
        prey_b = self._prey(mocker, "group_b", 10)
        bin_densities = {("group_a", 5): 0.001, ("group_b", 5): 0.004}

        for name, value in (("w_bar_i_j", 0.5), ("alpha_i_j", 0.8), ("H_i_j", 2.0)):
            mocker.patch(
                f"virtual_ecosystem.models.animal.animal_cohorts.sf.{name}",
                return_value=value,
            )
        mock_k = mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.k_i_j",
            return_value=3.0,
        )

        predator.calculate_total_handling_time_for_predation(
            [prey_a, prey_b],
            {id(prey_a): 5, id(prey_b): 5},
            bin_densities,
        )

        assert [call.args[3] for call in mock_k.call_args_list] == [0.001, 0.004]

    def test_group_missing_from_densities_gets_zero(
        self, mocker, predator_cohort_instance
    ):
        """Test a prey whose group has no entry in its bin gets Theta = 0.

        Another group's density in the same bin must not be used.
        """
        predator = predator_cohort_instance
        target = self._prey(mocker, "group_b", 10)

        mocker.patch(
            "virtual_ecosystem.models.animal.animal_cohorts.sf.w_bar_i_j",
            return_value=0.5,
        )
        mocker.patch.object(
            predator, "calculate_predation_search_rate", return_value=0.8
        )
        mock_consumed = mocker.patch.object(
            predator, "calculate_potential_prey_consumed", return_value=0.0
        )

        predator.F_i_j_individual(target, 5, {("group_a", 5): 0.001}, 1.0)

        assert mock_consumed.call_args.args[2] == 0.0

    def test_delta_mass_predation_per_group_theta_end_to_end(
        self, mocker, predator_cohort_instance
    ):
        """Test each prey's encounter term gets its own group's Theta.

        Uses the real window, bins, densities, handling time and F. Two groups share
        bin 6: group A with 10 + 20 individuals and group B with 50. Every group A
        prey must see Theta = 30 / ha and every group B prey Theta = 50 / ha, never
        the pooled 80 / ha.
        """
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort
        from virtual_ecosystem.models.animal.cnp import CNP

        predator = predator_cohort_instance
        proportions = predator.cnp_proportions
        predator.mass_cnp = CNP(
            C=100.0 * proportions["C"],
            N=100.0 * proportions["N"],
            P=100.0 * proportions["P"],
        )
        predator.theta_opt = 0.1

        def prey(group, individuals):
            cohort = mocker.MagicMock(spec=AnimalCohort)
            cohort.id = uuid.uuid4()
            # functional_group is an instance attribute, so the spec lacks it
            cohort.functional_group = mocker.Mock()
            cohort.functional_group.name = group
            cohort.individuals = individuals
            cohort.individuals_per_cell = individuals
            # territory is an instance attribute, so the spec lacks it
            cohort.territory = [1]
            cohort.mass_current = 100.0 * 0.1 * exp(0.175)  # mid-bin 6
            cohort.get_eaten.return_value = {"C": 0.0, "N": 0.0, "P": 0.0}
            return cohort

        a1, a2, b1 = prey("group_a", 10), prey("group_a", 20), prey("group_b", 50)
        predator.territory = [1]
        spy_consumed = mocker.spy(predator, "calculate_potential_prey_consumed")

        # adjusted_dt is a float number of days (real consumption runs here)
        predator.delta_mass_predation([a1, a2, b1], {1: []}, 1.0)

        cell_area_ha = predator.grid.cell_area / 10000.0
        theta_by_n_prey = {
            call.args[1]: call.args[2] for call in spy_consumed.call_args_list
        }
        assert theta_by_n_prey == {
            10: pytest.approx(30 / cell_area_ha, rel=1e-12, abs=0.0),
            20: pytest.approx(30 / cell_area_ha, rel=1e-12, abs=0.0),
            50: pytest.approx(50 / cell_area_ha, rel=1e-12, abs=0.0),
        }


class TestStochasticKills:
    """Tests for stochastic rounding of kills in get_eaten.

    Madingley subtracts the expected (fractional) abundance eaten. VE kills whole
    individuals: floor(x), plus one more with probability x - floor(x), so the mean
    kill equals Madingley's. The predator ingests mechanical_efficiency times the
    mass killed and the rest becomes carcass (a VE addition).

    Prey are 16 kg wet each (2 kg CNP at wet_per_cnp = 8), 10 individuals. The
    predator's mechanical efficiency is 0.5, so each individual killed gives 1 kg
    CNP to the predator and 1 kg CNP to the carcass pool.
    """

    PREY_MASS = 16.0
    CNP_PER_PREY = 2.0
    MECH_EFF = 0.5

    @pytest.fixture
    def setup(self, mocker, wet_cohort_factory):
        """Return a prey cohort, a mock predator and the prey's carcass pool."""
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import CarcassPool

        prey = wet_cohort_factory(mass=self.PREY_MASS, individuals=10)
        predator = mocker.Mock()
        predator.functional_group.mechanical_efficiency = self.MECH_EFF
        pool = CarcassPool(
            scavengeable_cnp=CNP(0.0, 0.0, 0.0), decomposed_cnp=CNP(0.0, 0.0, 0.0)
        )
        mocker.patch.object(
            prey, "find_intersecting_carcass_pools", return_value=[pool]
        )
        return prey, predator, pool

    @staticmethod
    def _carcass_total(pool) -> float:
        """Return the total CNP mass held in a carcass pool."""
        return pool.scavengeable_cnp.total + pool.decomposed_cnp.total

    @pytest.mark.parametrize(
        "draw, expected_kills",
        [
            pytest.param(0.1, 1, id="draw_below_fraction_kills_one"),
            pytest.param(0.2999, 1, id="draw_just_below_fraction_kills_one"),
            pytest.param(0.3, 0, id="draw_equal_to_fraction_kills_none"),
            pytest.param(0.9, 0, id="draw_above_fraction_kills_none"),
        ],
    )
    def test_fractional_request_rounds_by_draw(
        self, mocker, setup, draw, expected_kills
    ):
        """Test a request for 0.3 individuals kills 1 or 0, set by the draw.

        It is never forced up to one, as ceil used to do. The predator ingests the
        usable fraction of the mass actually killed: 1 kg CNP for one kill, not
        0.3 of it.
        """
        prey, predator, _ = setup
        prey.rng = mocker.Mock()
        prey.rng.random.return_value = draw

        consumed = prey.get_eaten(0.3 * self.PREY_MASS, predator, {})

        prey.rng.random.assert_called_once()
        assert prey.individuals == 10 - expected_kills
        expected_ingested = expected_kills * self.CNP_PER_PREY * self.MECH_EFF
        assert sum(consumed.values()) == pytest.approx(
            expected_ingested, rel=1e-12, abs=1e-15
        )

    @pytest.mark.parametrize(
        "request_individuals, expected_kills",
        [
            pytest.param(0.0, 0, id="zero_request"),
            pytest.param(2.0, 2, id="whole_number"),
            pytest.param(10.0, 10, id="whole_cohort"),
            pytest.param(10.5, 10, id="fractional_above_cohort_is_capped"),
            pytest.param(15.0, 10, id="above_cohort_is_capped"),
        ],
    )
    def test_whole_or_capped_request_makes_no_draw(
        self, mocker, setup, request_individuals, expected_kills
    ):
        """Test whole-number and over-cohort requests are exact, with no draw.

        A request above the cohort is capped at the individuals available, so
        10.5 is treated as 10 and needs no random draw.
        """
        prey, predator, _ = setup
        prey.rng = mocker.Mock()

        prey.get_eaten(request_individuals * self.PREY_MASS, predator, {})

        prey.rng.random.assert_not_called()
        assert prey.individuals == 10 - expected_kills

    def test_whole_cohort_eaten_marks_dead(self, setup):
        """Test that killing every individual marks the cohort as dead."""
        prey, predator, _ = setup

        prey.get_eaten(15.0 * self.PREY_MASS, predator, {})

        assert prey.individuals == 0
        assert prey.is_alive is False

    @pytest.mark.parametrize(
        "draw",
        [pytest.param(0.1, id="one_killed"), pytest.param(0.9, id="none_killed")],
    )
    def test_mass_removed_equals_ingested_plus_carcass(self, mocker, setup, draw):
        """Test that CNP removed from the prey equals ingested plus carcass CNP."""
        prey, predator, pool = setup
        prey.rng = mocker.Mock()
        prey.rng.random.return_value = draw
        individuals_before = prey.individuals

        consumed = prey.get_eaten(0.3 * self.PREY_MASS, predator, {})

        removed_cnp = (individuals_before - prey.individuals) * self.CNP_PER_PREY
        assert sum(consumed.values()) + self._carcass_total(pool) == pytest.approx(
            removed_cnp, rel=1e-12, abs=1e-15
        )

    def test_mean_kill_and_ingestion_match_request(self, setup):
        """Test the mean kill and mean ingestion equal the fractional request.

        Over 50,000 seeded requests for 0.3 individuals, the mean kill is 0.3 and
        the predator's mean ingestion is 0.3 * 2 kg CNP * 0.5 = 0.3 kg CNP. The
        standard error of the mean kill is about 0.002 (rel 0.007), so rel=0.03 is
        over four standard errors. Capping ingestion at the request, as the old code
        did, would give a mean ingestion of 0.09 and fail.
        """
        from numpy.random import default_rng

        prey, predator, _ = setup
        prey.rng = default_rng(2026)
        n_trials = 50_000
        total_kills = 0
        total_ingested = 0.0

        for _ in range(n_trials):
            prey.individuals = 10
            prey.is_alive = True
            consumed = prey.get_eaten(0.3 * self.PREY_MASS, predator, {})
            total_kills += 10 - prey.individuals
            total_ingested += sum(consumed.values())

        assert total_kills / n_trials == pytest.approx(0.3, rel=0.03, abs=0.0)
        assert total_ingested / n_trials == pytest.approx(
            0.3 * self.CNP_PER_PREY * self.MECH_EFF, rel=0.03, abs=0.0
        )

    def test_negative_request_raises(self, setup):
        """Test a negative requested mass raises instead of adding individuals."""
        prey, predator, _ = setup

        with pytest.raises(ValueError, match="must not be negative"):
            prey.get_eaten(-1.0, predator, {})


class TestMultiCellForaging:
    """Tests for per-cell foraging and predation by cohorts spanning several cells.

    A cohort's individuals are spread evenly over the cells of its territory, so each
    cell holds ``individuals / len(territory)`` of them. Madingley's single-cell
    functional responses run in each cell, with the handling sum, prey density
    (Theta) and encounter rate all built from that cell alone, and the results are
    added across cells. With a one-cell territory this is exactly Madingley.

    Expected values are computed here directly from the scaling functions, not from
    the cohort's own methods.
    """

    DT = 0.1
    """Foraging time [days]. Short enough that F * dt stays well below saturation."""

    TOL: ClassVar[dict[str, float]] = {"rel": 1e-12, "abs": 0.0}

    # ----- helpers -----

    @staticmethod
    def _cell_resource(cell_id, mass, vertical_occupancy):
        """Return a real CellResource holding ``mass`` kg in ``cell_id``."""
        import numpy as np

        from virtual_ecosystem.models.animal.array_resources import CellResource

        return CellResource(
            resource=object(),
            available_elemental_masses=np.array(
                [0.5 * mass, 0.3 * mass, 0.2 * mass], dtype=float
            ),
            consumed_total_mass=np.zeros(9, dtype=float),
            vertical_occupancy=vertical_occupancy,
            lignin_proportion=0.0,
            cell_id=cell_id,
        )

    @staticmethod
    def _soil_pool(cell_id, carbon):
        """Return a real SoilPool in ``cell_id`` without reading model data."""
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import SoilPool

        pool = SoilPool.__new__(SoilPool)
        pool.pool_name = "pom"
        pool.cell_id = cell_id
        pool.cell_area = 10000.0
        pool.mass_cnp = CNP(C=carbon, N=0.1 * carbon, P=0.01 * carbon)
        return pool

    @staticmethod
    def _expected_requests(cohort, resources, n_per_cell, dt):
        """Hand-computed Madingley herbivory requests, one per resource.

        The handling sum for each resource uses only the resources in its own cell,
        and ``n_per_cell`` herbivores forage in every cell.
        """
        from virtual_ecosystem.models.animal import scaling_functions as sf

        alpha = sf.alpha_i_k(cohort.constants.alpha_0_herb, cohort.mass_current)
        h = sf.H_i_k(
            cohort.constants.h_herb_0,
            cohort.constants.M_herb_ref,
            cohort.mass_current,
            cohort.constants.b_herb,
        )
        area = cohort.grid.cell_area
        requests = []
        for resource in resources:
            k = sf.k_i_k(alpha, resource.mass_current, area)
            k_sum = sum(
                sf.k_i_k(alpha, other.mass_current, area)
                for other in resources
                if other.cell_id == resource.cell_id
            )
            f = n_per_cell * (k / (1.0 + h * k_sum)) / (resource.mass_current * 1000.0)
            requests.append(resource.mass_current * (1.0 - exp(-f * dt)))
        return requests

    @staticmethod
    def _set_mass(cohort, mass):
        """Set a cohort's per-individual body mass through its CNP pools."""
        from virtual_ecosystem.models.animal.cnp import CNP

        p = cohort.cnp_proportions
        cohort.mass_cnp = CNP(C=mass * p["C"], N=mass * p["N"], P=mass * p["P"])

    @classmethod
    def _setup_predator(cls, predator, territory):
        """Set the predator to 100 kg, theta 0.1, sigma 0.7 on ``territory``."""
        cls._set_mass(predator, 100.0)
        predator.theta_opt = 0.1
        predator.functional_group.sigma_opt_pred_prey = 0.7
        predator.territory = list(territory)
        return predator

    @staticmethod
    def _mock_prey(mocker, group, individuals, territory, z=0.175):
        """Return a mock prey cohort in bin 6 of a 100 kg, theta 0.1 predator.

        ``z`` is the log distance from the predator's optimum; 0 <= z < 0.35 keeps
        the prey in bin 6 for sigma 0.7.
        """
        from virtual_ecosystem.models.animal.animal_cohorts import AnimalCohort

        prey = mocker.MagicMock(spec=AnimalCohort)
        prey.id = uuid.uuid4()
        # functional_group and territory are instance attributes, absent from spec
        prey.functional_group = mocker.Mock()
        prey.functional_group.name = group
        prey.individuals = individuals
        prey.territory = list(territory)
        prey.individuals_per_cell = individuals / len(territory)
        prey.mass_current = 100.0 * 0.1 * exp(z)
        prey.get_eaten.return_value = {"C": 0.0, "N": 0.0, "P": 0.0}
        return prey

    @staticmethod
    def _expected_predation_rates(predator, n_pred, prey_in_cell):
        """Hand-computed single-cell Madingley predation hazards.

        Args:
            predator: The predator cohort (mass, theta, sigma and constants).
            n_pred: Predator individuals in the cell.
            prey_in_cell: ``(mass, n_prey_in_cell, group)`` for each in-window prey
                in the cell; all are taken to be in the same mass bin.

        Returns:
            The per-day hazard F faced in the cell by each prey individual.
        """
        from virtual_ecosystem.models.animal import scaling_functions as sf

        c = predator.constants
        m_i = predator.mass_current
        sigma = predator.functional_group.sigma_opt_pred_prey
        area = predator.grid.cell_area
        area_ha = area / 10000.0

        theta = {}
        for _, n_j, group in prey_in_cell:
            theta[group] = theta.get(group, 0.0) + n_j / area_ha

        k = []
        handling = 0.0
        for m_j, n_j, group in prey_in_cell:
            w = sf.w_bar_i_j(m_i, m_j, predator.theta_opt, sigma)
            alpha = sf.alpha_i_j(c.alpha_0_pred, m_i, w)
            k_j = sf.k_i_j(alpha, n_j, area, theta[group])
            k.append(k_j)
            handling += sf.H_i_j(c.h_pred_0, c.M_pred_ref, m_i, c.b_pred, m_j) * k_j

        return [
            n_pred * (k_j / (1 + handling)) * (1 / n_j)
            for (_, n_j, _), k_j in zip(prey_in_cell, k)
        ]

    @classmethod
    def _expected_predation_requests(cls, predator, n_pred, prey_in_cell, dt):
        """Hand-computed single-cell Madingley predation requests.

        Each prey's whole cell count is depleted at its single-cell hazard, which
        is the request for a prey that lives only in this cell.

        Args:
            predator: The predator cohort (mass, theta, sigma and constants).
            n_pred: Predator individuals in the cell.
            prey_in_cell: ``(mass, n_prey_in_cell, group)`` for each in-window prey
                in the cell; all are taken to be in the same mass bin.
            dt: Foraging time [days].

        Returns:
            The mass requested from each prey in the cell.
        """
        rates = cls._expected_predation_rates(predator, n_pred, prey_in_cell)
        return [
            m_j * n_j * (1 - exp(-(f * dt)))
            for (m_j, n_j, _), f in zip(prey_in_cell, rates)
        ]

    # ----- single-cell regression: per-cell code must equal Madingley exactly -----

    @pytest.mark.parametrize(
        "masses",
        [
            pytest.param((0.1, 0.05), id="linear"),
            pytest.param((1000.0, 400.0), id="saturating"),
        ],
    )
    def test_single_cell_regression_herbivory(
        self, mocker, herbivore_cohort_instance, masses
    ):
        """Test two plant resources in one cell share one handling sum."""
        cohort = herbivore_cohort_instance
        cohort.territory = [4]
        occupancy = cohort.functional_group.vertical_occupancy
        resources = [self._cell_resource(4, m, occupancy) for m in masses]
        spies = [mocker.spy(r, "get_eaten") for r in resources]
        expected = self._expected_requests(
            cohort, resources, cohort.individuals, self.DT
        )

        cohort.forage_resource_list(resources, self.DT, "plant_resource")

        requested = [spy.call_args.args[0] for spy in spies]
        assert requested == [pytest.approx(e, **self.TOL) for e in expected]
        assert all(0.0 < r < m for r, m in zip(requested, masses))

    def test_single_cell_regression_soil(self, mocker, herbivore_cohort_instance):
        """Test a real soil pool in a one-cell territory."""
        cohort = herbivore_cohort_instance
        cohort.territory = [2]
        pool = self._soil_pool(2, 5.0)
        spy = mocker.spy(pool, "get_eaten")
        expected = self._expected_requests(cohort, [pool], cohort.individuals, self.DT)

        cohort.forage_resource_list([pool], self.DT, "pom_pool")

        assert spy.call_args.args[0] == pytest.approx(expected[0], **self.TOL)

    def test_single_cell_regression_scavenging(self, mocker, herbivore_cohort_instance):
        """Test a real carcass pool in a one-cell territory."""
        from virtual_ecosystem.models.animal.cnp import CNP
        from virtual_ecosystem.models.animal.decay import CarcassPool

        cohort = herbivore_cohort_instance
        cohort.territory = [7]
        pool = CarcassPool(scavengeable_cnp=CNP(C=3.0, N=0.5, P=0.1), cell_id=7)
        spy = mocker.spy(pool, "get_eaten")
        expected = self._expected_requests(cohort, [pool], cohort.individuals, self.DT)

        cohort.forage_resource_list([pool], self.DT, "carcass_pool")

        assert spy.call_args.args[0] == pytest.approx(expected[0], **self.TOL)

    def test_single_cell_regression_predation(self, mocker, predator_cohort_instance):
        """Test a real predator and two prey of one group sharing one cell."""
        predator = self._setup_predator(predator_cohort_instance, [3])
        prey_a = self._mock_prey(mocker, "g", 40, [3], z=0.05)
        prey_b = self._mock_prey(mocker, "g", 25, [3], z=0.3)
        expected = self._expected_predation_requests(
            predator,
            predator.individuals,
            [(prey_a.mass_current, 40, "g"), (prey_b.mass_current, 25, "g")],
            self.DT,
        )

        predator.delta_mass_predation([prey_a, prey_b], {3: []}, self.DT)

        requested = [p.get_eaten.call_args.args[0] for p in (prey_a, prey_b)]
        assert requested == [pytest.approx(e, **self.TOL) for e in expected]
        assert all(r > 0.0 for r in requested)

    # ----- non-predation foraging across cells -----

    @pytest.mark.parametrize("n_cells", [3, 4])
    @pytest.mark.parametrize(
        "mass", [pytest.param(0.1, id="linear"), pytest.param(1000.0, id="saturating")]
    )
    def test_forage_per_capita_invariance(
        self, mocker, herbivore_cohort_instance, n_cells, mass
    ):
        """Test n cells with n times the individuals take n times one cell's intake.

        Cohort A holds cell 0 with N individuals and one resource of mass B. Cohort B
        holds n cells with n * N individuals and a resource of mass B in each cell,
        so every cell holds N of its individuals. Each cell must give exactly A's
        request, in both the linear and the saturating regime.
        """
        cohort = herbivore_cohort_instance
        occupancy = cohort.functional_group.vertical_occupancy
        n = cohort.individuals

        cohort.territory = [0]
        single = self._cell_resource(0, mass, occupancy)
        # get_eaten depletes the CellResource, so expected values come first
        expected_single = self._expected_requests(cohort, [single], n, self.DT)[0]
        spy_single = mocker.spy(single, "get_eaten")
        cohort.forage_resource_list([single], self.DT, "plant_resource")
        request_single = spy_single.call_args.args[0]

        cohort.territory = list(range(n_cells))
        cohort.individuals = n_cells * n
        resources = [self._cell_resource(c, mass, occupancy) for c in range(n_cells)]
        spies = [mocker.spy(r, "get_eaten") for r in resources]
        cohort.forage_resource_list(resources, self.DT, "plant_resource")
        requests = [spy.call_args.args[0] for spy in spies]

        assert requests == [pytest.approx(request_single, **self.TOL)] * n_cells
        assert sum(requests) == pytest.approx(n_cells * request_single, **self.TOL)
        assert request_single == pytest.approx(expected_single, **self.TOL)

    def test_handling_is_per_cell(self, mocker, herbivore_cohort_instance):
        """Test food in one cell does not saturate foraging in another.

        The cohort holds cells 0 and 1. Adding a large second resource in cell 1
        must leave the request from cell 0 unchanged, and the requests in cell 1
        must use a handling sum over cell 1's two resources only.
        """
        cohort = herbivore_cohort_instance
        cohort.territory = [0, 1]
        occupancy = cohort.functional_group.vertical_occupancy

        def requests(resources):
            spies = [mocker.spy(r, "get_eaten") for r in resources]
            cohort.forage_resource_list(resources, self.DT, "plant_resource")
            return [spy.call_args.args[0] for spy in spies]

        base = [
            self._cell_resource(0, 500.0, occupancy),
            self._cell_resource(1, 500.0, occupancy),
        ]
        extra = [
            self._cell_resource(0, 500.0, occupancy),
            self._cell_resource(1, 500.0, occupancy),
            self._cell_resource(1, 2000.0, occupancy),
        ]
        # get_eaten depletes the CellResources, so expected values come first
        expected = self._expected_requests(
            cohort, extra, cohort.individuals_per_cell, self.DT
        )
        base_requests = requests(base)
        extra_requests = requests(extra)

        assert extra_requests[0] == pytest.approx(base_requests[0], **self.TOL)
        # Cell 1's resource now shares a larger handling sum, so it gets less
        assert extra_requests[1] < base_requests[1]
        assert extra_requests == [pytest.approx(e, **self.TOL) for e in expected]

    def test_individuals_per_cell_and_occupancy_use_actual_territory(
        self, herbivore_cohort_instance
    ):
        """Test the per-cell properties divide by the cells actually held.

        The target size (territory_cells) is 5 but the territory holds 2 cells, as
        can happen on a small grid.
        """
        cohort = herbivore_cohort_instance
        cohort.territory_cells = 5
        cohort.territory = [3, 4]
        cohort.individuals = 7

        assert cohort.individuals_per_cell == pytest.approx(3.5, **self.TOL)
        assert cohort.occupancy_proportion == pytest.approx(0.5, **self.TOL)

    # ----- predation across cells -----

    def test_predation_partial_overlap(self, mocker, predator_cohort_instance):
        """Test predation where predator and prey territories overlap in one cell.

        The predator holds cells 0 and 1 with N_i individuals, the prey cells 1 to 4
        with N_j. They meet only in cell 1, which holds N_i / 2 predators and
        N_j / 4 prey, so Theta = (N_j / 4) / A_ha and the hazard there is the
        single-cell Madingley F_c for those counts. Prey move, so each spends a
        quarter of its time in cell 1: the whole cohort is depleted at F_c / 4, in
        one request.
        """
        predator = self._setup_predator(predator_cohort_instance, [0, 1])
        n_i = predator.individuals
        n_j = 60
        prey = self._mock_prey(mocker, "g", n_j, [1, 2, 3, 4])
        (f_cell,) = self._expected_predation_rates(
            predator, n_i / 2, [(prey.mass_current, n_j / 4, "g")]
        )
        expected = [prey.mass_current * n_j * (1 - exp(-((f_cell / 4) * self.DT)))]
        spy_densities = mocker.spy(predator, "_build_prey_bin_densities")

        predator.delta_mass_predation([prey], {1: []}, self.DT)

        prey.get_eaten.assert_called_once()
        assert prey.get_eaten.call_args.args[0] == pytest.approx(
            expected[0], **self.TOL
        )
        area_ha = predator.grid.cell_area / 10000.0
        assert spy_densities.spy_return == {
            ("g", 6): pytest.approx((n_j / 4) / area_ha, **self.TOL)
        }

    def test_predation_mixing_saturates_whole_prey_cohort(
        self, mocker, predator_cohort_instance
    ):
        """Test mobile prey can all be eaten when only one of their cells is shared.

        The predator holds cell 0 and the prey cells 0 to 3. Prey move, so every
        prey individual passes through cell 0 and the whole cohort is at risk. With
        a long foraging time the request approaches the whole prey mass M * N_j,
        not the quarter M * N_j / 4 that sits in cell 0 at any moment.
        """
        predator = self._setup_predator(predator_cohort_instance, [0])
        n_j = 8
        prey = self._mock_prey(mocker, "g", n_j, [0, 1, 2, 3])
        dt = 1000.0
        (f_cell,) = self._expected_predation_rates(
            predator, predator.individuals, [(prey.mass_current, n_j / 4, "g")]
        )
        whole = prey.mass_current * n_j

        predator.delta_mass_predation([prey], {0: []}, dt)

        requested = prey.get_eaten.call_args.args[0]
        assert (f_cell / 4) * dt > 30.0  # deep in the saturating regime
        assert requested == pytest.approx(
            whole * (1 - exp(-((f_cell / 4) * dt))), **self.TOL
        )
        assert requested == pytest.approx(whole, rel=1e-9, abs=0.0)
        assert requested > 3.9 * whole / 4

    def test_predation_invariance(self, mocker, predator_cohort_instance):
        """Test full overlap on n cells gives n times the per-cell request.

        Predator and two prey share cells 0 to n - 1, so each cell holds N_i / n
        predators and N_j / n of each prey. Each prey's total request is n times the
        single-cell Madingley request for those counts.
        """
        n_cells = 3
        cells = list(range(n_cells))
        predator = self._setup_predator(predator_cohort_instance, cells)
        n_i = predator.individuals
        prey_a = self._mock_prey(mocker, "g", 90, cells, z=0.05)
        prey_b = self._mock_prey(mocker, "g", 30, cells, z=0.3)
        per_cell = self._expected_predation_requests(
            predator,
            n_i / n_cells,
            [
                (prey_a.mass_current, 90 / n_cells, "g"),
                (prey_b.mass_current, 30 / n_cells, "g"),
            ],
            self.DT,
        )

        predator.delta_mass_predation([prey_a, prey_b], {0: []}, self.DT)

        for prey, request in zip((prey_a, prey_b), per_cell):
            prey.get_eaten.assert_called_once()
            assert prey.get_eaten.call_args.args[0] == pytest.approx(
                n_cells * request, **self.TOL
            )

    def test_theta_per_cell(self, mocker, predator_cohort_instance):
        """Test Theta counts each prey's individuals in one cell only.

        A prey on 4 cells adds N_j / 4 per hectare. A second prey of the same group
        and bin on one cell adds all its individuals, and the two add up.
        """
        predator = self._setup_predator(predator_cohort_instance, [0])
        area_ha = predator.grid.cell_area / 10000.0
        wide = self._mock_prey(mocker, "g", 80, [0, 1, 2, 3])
        narrow = self._mock_prey(mocker, "g", 15, [0])
        bins = {id(wide): 6, id(narrow): 6}

        assert predator._build_prey_bin_densities([wide], bins) == {
            ("g", 6): pytest.approx(20 / area_ha, **self.TOL)
        }
        assert predator._build_prey_bin_densities([wide, narrow], bins) == {
            ("g", 6): pytest.approx(35 / area_ha, **self.TOL)
        }

    def test_prey_without_shared_cell_not_eaten(self, mocker, predator_cohort_instance):
        """Test a prey whose territory misses every predator cell is not eaten.

        It adds nothing to any cell's Theta or handling sum, so the prey that does
        share a cell gets exactly its single-cell request.
        """
        predator = self._setup_predator(predator_cohort_instance, [0, 1])
        away = self._mock_prey(mocker, "g", 50, [5, 6])
        near = self._mock_prey(mocker, "g", 20, [1])
        expected = self._expected_predation_requests(
            predator,
            predator.individuals / 2,
            [(near.mass_current, 20, "g")],
            self.DT,
        )
        spy_consumed = mocker.spy(predator, "calculate_consumed_mass_predation")

        predator.delta_mass_predation([away, near], {1: []}, self.DT)

        away.get_eaten.assert_not_called()
        assert [call.args[0] for call in spy_consumed.call_args_list] == [near]
        assert near.get_eaten.call_args.args[0] == pytest.approx(
            expected[0], **self.TOL
        )
