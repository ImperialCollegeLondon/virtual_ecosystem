"""Test module for scaling_functions.py."""

import pytest

from virtual_ecosystem.models.animal.scaling_functions import DietType


@pytest.mark.parametrize(
    "mass, terms",
    [
        (100000.0, (-0.75, 4.23)),
        (0.07, (-0.75, 4.23)),
        (1.0, (-0.75, 4.23)),
        (15.5, (-0.75, 4.23)),
        (0.001, (-0.75, 4.23)),
    ],
    ids=[
        "very_large_mass",
        "very_small_mass",
        "unit_mass",
        "medium_mass",
        "tiny_mass",
    ],
)
def test_damuths_law_computes_expected_value(mass, terms):
    """Test damuth's law returns the expected value with correct unit conversion."""
    from virtual_ecosystem.models.animal.scaling_functions import damuths_law

    # Convert mass to g for Damuth scaling
    mass_g = mass * 1000
    expected_km2 = terms[1] * mass_g ** terms[0]
    expected_m2 = expected_km2 / 1e6

    actual = damuths_law(mass, terms)

    assert actual == pytest.approx(expected_m2), (
        f"Expected {expected_m2} for mass {mass} and terms {terms}, got {actual}"
    )


@pytest.mark.parametrize(
    "mass, temperature, terms, metabolic_type, sigma_f_t, met_rate",
    [
        # Symmetric terms (basal == field) — sigma does not affect output
        pytest.param(
            0.0,
            25,
            {"basal": (0.75, 0.047), "field": (0.75, 0.047)},
            "endothermic",
            1.0,
            0.0,
            id="endothermic_zero_mass",
        ),
        pytest.param(
            1.0,
            25,
            {"basal": (0.75, 0.047), "field": (0.75, 0.047)},
            "endothermic",
            1.0,
            2.3264417757316824e-16,
            id="endothermic_small_mass",
        ),
        pytest.param(
            1000.0,
            25,
            {"basal": (0.75, 0.047), "field": (0.75, 0.047)},
            "endothermic",
            1.0,
            3.218786623537764e-16,
            id="endothermic_large_mass",
        ),
        pytest.param(
            0.0,
            25,
            {"basal": (0.75, 0.047), "field": (0.75, 0.047)},
            "ectothermic",
            1.0,
            0.0,
            id="ectothermic_zero_mass",
        ),
        pytest.param(
            1.0,
            25,
            {"basal": (0.75, 0.047), "field": (0.75, 0.047)},
            "ectothermic",
            1.0,
            8.333909375257098e-17,
            id="ectothermic_small_mass",
        ),
        pytest.param(
            1000.0,
            25,
            {"basal": (0.75, 0.047), "field": (0.75, 0.047)},
            "ectothermic",
            1.0,
            1.153051681700344e-16,
            id="ectothermic_large_mass",
        ),
        # Asymmetric terms (basal != field) — exercises the sigma FMR/BMR split
        pytest.param(
            1.0,
            25,
            {"basal": (0.5, 0.02), "field": (0.9, 0.08)},
            "endothermic",
            1.0,
            3.5064966949326065e-16,
            id="endothermic_fully_active",
        ),
        pytest.param(
            1.0,
            25,
            {"basal": (0.5, 0.02), "field": (0.9, 0.08)},
            "endothermic",
            0.0,
            1.287066328779035e-16,
            id="endothermic_fully_inactive",
        ),
        pytest.param(
            1.0,
            25,
            {"basal": (0.5, 0.02), "field": (0.9, 0.08)},
            "ectothermic",
            1.0,
            1.256116786804866e-16,
            id="ectothermic_fully_active",
        ),
        pytest.param(
            1.0,
            25,
            {"basal": (0.5, 0.02), "field": (0.9, 0.08)},
            "ectothermic",
            0.0,
            4.610600727635162e-17,
            id="ectothermic_fully_inactive",
        ),
    ],
)
def test_metabolic_rate(mass, temperature, terms, metabolic_type, sigma_f_t, met_rate):
    """Testing metabolic rate for various body-masses and activity window fractions."""
    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import metabolic_rate

    testing_rate = metabolic_rate(
        mass, temperature, terms, MetabolicType(metabolic_type), sigma_f_t
    )
    assert testing_rate == pytest.approx(met_rate, rel=1e-6, abs=0.0)


@pytest.mark.parametrize("metabolic_type", ["endothermic", "ectothermic"])
def test_metabolic_rate_blends_linearly_in_activity_window(
    metabolic_type: str,
) -> None:
    """Rate at intermediate sigma_f_t is the weighted mean of basal and field rates.

    The equation is linear in sigma_f_t, so half-active metabolism must equal the
    mean of the fully inactive (basal) and fully active (field) rates.
    """
    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import metabolic_rate

    terms = {"basal": (0.5, 0.02), "field": (0.9, 0.08)}
    m_type = MetabolicType(metabolic_type)

    def rate_at(sigma_f_t: float) -> float:
        return metabolic_rate(1.0, 25, terms, m_type, sigma_f_t)

    assert rate_at(0.5) == pytest.approx(
        0.5 * (rate_at(0.0) + rate_at(1.0)), rel=1e-9, abs=0.0
    )


def test_boltzmann_constant_is_in_ev_per_kelvin() -> None:
    """The k_B used for metabolism must be in eV/K, matching the activation energy.

    The Madingley activation energy is in eV, so k_B must be in eV/K. The SI value
    (1.38e-23 J/K) makes the Arrhenius factor underflow to exactly zero.
    """
    from virtual_ecosystem.models.animal.model_config import AnimalConstants

    assert AnimalConstants().BOLTZMANN_CONSTANT == pytest.approx(8.617333e-5, rel=1e-3)


@pytest.mark.parametrize(
    "metabolic_type, mass, sigma_f_t",
    [
        pytest.param("endothermic", 0.001, 1.0, id="endotherm_1g_active"),
        pytest.param("endothermic", 1.0, 0.0, id="endotherm_1kg_inactive"),
        pytest.param("endothermic", 70.0, 1.0, id="endotherm_70kg_active"),
        pytest.param("ectothermic", 0.001, 1.0, id="ectotherm_1g_active"),
        pytest.param("ectothermic", 1.0, 0.5, id="ectotherm_1kg_half_active"),
        pytest.param("ectothermic", 70.0, 0.0, id="ectotherm_70kg_inactive"),
    ],
)
def test_metabolic_rate_default_constants_are_nonzero_and_finite(
    metabolic_type: str, mass: float, sigma_f_t: float
) -> None:
    """Metabolic rate from the real default constants must be positive and finite.

    The toy-term tests give rates of order 1e-16, so a rate that has silently
    collapsed to zero would still pass them. This uses the real Madingley terms.
    """
    from math import isfinite

    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.model_config import AnimalConstants
    from virtual_ecosystem.models.animal.scaling_functions import metabolic_rate

    m_type = MetabolicType(metabolic_type)
    rate = metabolic_rate(
        mass=mass,
        temperature=25.0,
        terms=AnimalConstants().metabolic_rate_terms[m_type],
        metabolic_type=m_type,
        sigma_f_t=sigma_f_t,
    )

    assert isfinite(rate)
    assert rate > 0.0


@pytest.mark.parametrize(
    "mass",
    [0.001, 0.1, 1.0, 70.0],
    ids=["1g", "100g", "1kg", "70kg"],
)
def test_endotherm_field_metabolic_rate_is_physiologically_plausible(
    mass: float,
) -> None:
    """Fully active endotherm metabolism should be a small multiple of Kleiber's BMR.

    The anchor is independent of the model's constants: Kleiber's law gives a basal
    rate of about 3.4 * M^0.75 W for an endotherm of mass M kg, and free-living
    field metabolic rate is typically 2-3x basal (Nagy et al. 1999). One watt is
    86.4 kJ/day, and the Madingley conversion is 0.037 g body mass per kJ. The band
    of 1-6x is deliberately loose; it catches unit errors (orders of magnitude), not
    calibration.
    """
    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.model_config import AnimalConstants
    from virtual_ecosystem.models.animal.scaling_functions import metabolic_rate

    kleiber_kg_per_day = 3.4 * mass**0.75 * 86.4 * 0.037 / 1000.0

    rate = metabolic_rate(
        mass=mass,
        temperature=25.0,
        terms=AnimalConstants().metabolic_rate_terms[MetabolicType.ENDOTHERMIC],
        metabolic_type=MetabolicType.ENDOTHERMIC,
        sigma_f_t=1.0,
    )

    assert 1.0 <= rate / kleiber_kg_per_day <= 6.0


@pytest.mark.parametrize("sigma_f_t", [0.0, 1.0], ids=["basal", "field"])
def test_ectotherm_metabolic_rate_temperature_sensitivity_is_physical(
    sigma_f_t: float,
) -> None:
    """A 10 degree rise should raise ectotherm metabolism by a Q10 of about 2-3.

    The Madingley activation energy of 0.69 eV implies a Q10 of about 2.5 near
    20-30 C. A wrong activation energy or k_B unit shows up as a ratio of 1, nan
    (0/0), or a huge number, so a loose 1.5-4 band is enough.
    """
    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.model_config import AnimalConstants
    from virtual_ecosystem.models.animal.scaling_functions import metabolic_rate

    terms = AnimalConstants().metabolic_rate_terms[MetabolicType.ECTOTHERMIC]

    def rate_at(temperature: float) -> float:
        return metabolic_rate(
            mass=1.0,
            temperature=temperature,
            terms=terms,
            metabolic_type=MetabolicType.ECTOTHERMIC,
            sigma_f_t=sigma_f_t,
        )

    assert 1.5 <= rate_at(30.0) / rate_at(20.0) <= 4.0


def test_herbivore_prey_group_selection(functional_group_list_instance):
    """Test for herbivore diet type selection."""
    from virtual_ecosystem.models.animal.scaling_functions import (
        DietType,
        prey_group_selection,
    )

    result = prey_group_selection(
        DietType.HERBIVORE, 10.0, (0.1, 1000.0), functional_group_list_instance
    )
    expected = {
        "plants": (0.0, 0.0),
        "litter": (0.0, 0.0),
    }
    assert result == expected


def test_carnivore_prey_group_selection(functional_group_list_instance):
    """Test for carnivore diet type selection."""
    from virtual_ecosystem.models.animal.scaling_functions import (
        DietType,
        prey_group_selection,
    )

    result = prey_group_selection(
        DietType.CARNIVORE, 10.0, (0.1, 1000.0), functional_group_list_instance
    )
    expected_output = {
        "herbivorous_mammal": (0.0001, 1000.0),
        "carnivorous_mammal": (0.0001, 1000.0),
        "herbivorous_bird": (0.0001, 1000.0),
        "carnivorous_bird": (0.0001, 1000.0),
        "herbivorous_insect_iteroparous": (0.0001, 1000.0),
        "carnivorous_insect_iteroparous": (0.0001, 1000.0),
        "herbivorous_insect_semelparous": (0.0001, 1000.0),
        "carnivorous_insect_semelparous": (0.0001, 1000.0),
        "caterpillar": (0.0001, 1000.0),
        "swallow": (0.0001, 1000.0),
        "frog": (0.0001, 1000.0),
        "earthworm": (0.0001, 1000.0),
        "butterfly": (0.0001, 1000.0),
        "detritivorous_insect": (0.0001, 1000.0),
        "dung_beetle": (0.0001, 1000.0),
        "scavenging_mammal": (0.0001, 1000.0),
        "fungivorous_mammal": (0.0001, 1000.0),
        "herbivorous_lizard": (0.0001, 1000.0),
        "carnivorous_snake": (0.0001, 1000.0),
        "thermophilic_lizard": (0.0001, 1000.0),
        "omnivorous_terrestrial_larvae": (0.0001, 1000.0),
        "insectivorous_lizard": (0.0001, 1000.0),
        "carcasses": (0.0, 0.0),
        "excrement": (0.0, 0.0),
    }
    assert result == expected_output


def test_fungivore_prey_group_selection(functional_group_list_instance):
    """Test for fungivore diet type selection."""
    from virtual_ecosystem.models.animal.scaling_functions import (
        DietType,
        prey_group_selection,
    )

    result = prey_group_selection(
        DietType.FUNGI, 10.0, (0.1, 1000.0), functional_group_list_instance
    )
    expected = {
        "fungi": (0.0, 0.0),
    }
    assert result == expected


@pytest.mark.parametrize(
    "diet_flag, expected",
    [
        # Pure scavengers
        (DietType.WASTE, {"excrement": (0.0, 0.0)}),
        (DietType.CARCASSES, {"carcasses": (0.0, 0.0)}),
        # Combined decay sources
        (
            DietType.WASTE | DietType.CARCASSES,
            {"excrement": (0.0, 0.0), "carcasses": (0.0, 0.0)},
        ),
        # Herbivory + scavenging
        (
            DietType.HERBIVORE | DietType.CARCASSES,
            {
                "plants": (0.0, 0.0),
                "litter": (0.0, 0.0),
                "carcasses": (0.0, 0.0),
            },
        ),
        # Herbivory + waste
        (
            DietType.HERBIVORE | DietType.WASTE,
            {
                "plants": (0.0, 0.0),
                "litter": (0.0, 0.0),
                "excrement": (0.0, 0.0),
            },
        ),
        # Detritivory only
        (
            DietType.DETRITUS,
            {"litter": (0.0, 0.0)},
        ),
    ],
)
def test_combined_diet_flags(diet_flag, expected, functional_group_list_instance):
    """Test combinations of dietary flags and expected prey/resource groups."""
    from virtual_ecosystem.models.animal.scaling_functions import prey_group_selection

    result = prey_group_selection(
        diet_flag,
        mass=10.0,
        terms=(0.1, 1000.0),
        functional_groups=functional_group_list_instance,
    )
    assert result == expected


def test_prey_group_selection_invalid_diet_type(functional_group_list_instance):
    """Test for an invalid diet type input (wrong type)."""
    from virtual_ecosystem.models.animal.scaling_functions import prey_group_selection

    with pytest.raises(TypeError):
        prey_group_selection(
            "omnivore", 10.0, (0.1, 1000.0), functional_group_list_instance
        )


def test_prey_group_selection_mass_and_terms_impact(functional_group_list_instance):
    """Test to ensure `mass` and `terms` don't affect output."""
    from virtual_ecosystem.models.animal.scaling_functions import (
        DietType,
        prey_group_selection,
    )

    result_default = prey_group_selection(
        DietType.CARNIVORE, 10.0, (0.1, 1000.0), functional_group_list_instance
    )
    result_diff_mass = prey_group_selection(
        DietType.CARNIVORE, 50.0, (0.1, 1000.0), functional_group_list_instance
    )
    result_diff_terms = prey_group_selection(
        DietType.CARNIVORE, 10.0, (0.5, 500.0), functional_group_list_instance
    )

    assert result_default == result_diff_mass == result_diff_terms


@pytest.mark.parametrize(
    "input_value, expected_output",
    [
        pytest.param(1.0, 1.0, id="unit_value"),
        pytest.param(0.0, 0.0, id="zero_value"),
        pytest.param(-0.01, -0.01, id="negative_value"),
    ],
)
def test_background_mortality(input_value, expected_output):
    """Test the background_mortality function returns the correct mortality rate."""
    from virtual_ecosystem.models.animal.scaling_functions import background_mortality

    assert background_mortality(input_value) == expected_output, (
        "The mortality rate returned did not match the expected value."
    )


@pytest.mark.parametrize(
    "lambda_se, t_to_maturity, t_since_maturity, expected_mortality",
    [
        pytest.param(0.01, 100, 50, 0.01648721, id="typical_case"),
        pytest.param(0.01, 50, 100, 0.07389056, id="more_since_than_to"),
        pytest.param(0.0, 100, 50, 0.0, id="zero_senescence_rate"),
        pytest.param(
            0.01,
            0,
            100,
            None,
            id="zero_time_to_maturity",
            marks=pytest.mark.xfail(reason="Division by zero"),
        ),
        pytest.param(0.01, 100, 0, 0.01, id="zero_time_since_maturity"),
    ],
)
def test_senescence_mortality(
    lambda_se, t_to_maturity, t_since_maturity, expected_mortality
):
    """Test the calculation of senescence mortality rate."""

    from virtual_ecosystem.models.animal.scaling_functions import senescence_mortality

    if t_to_maturity == 0:
        with pytest.raises(ZeroDivisionError):
            senescence_mortality(lambda_se, t_to_maturity, t_since_maturity)
    else:
        result = senescence_mortality(lambda_se, t_to_maturity, t_since_maturity)
        assert result == pytest.approx(expected_mortality), (
            "The calculated mortality did not match the expected value."
        )


@pytest.mark.parametrize(
    "lambda_max, J_st, zeta_st, mass_current, mass_max, expected_mortality, param_id",
    [
        pytest.param(
            1.0,
            0.6,
            0.05,
            50,
            100,
            0.880797077,
            "half_mass_case",
            id="half_mass_case",
        ),
        pytest.param(
            1.0,
            0.6,
            0.05,
            0,
            100,
            0.999993855,
            "zero_mass",
            id="zero_mass",
        ),
        pytest.param(
            1.0,
            0.6,
            0.05,
            100,
            100,
            0.00033535,
            "mass_equals_max",
            id="mass_equals_max",
        ),
        pytest.param(
            1.0,
            0.6,
            0.05,
            200,
            100,
            0.0,
            "mass_exceeds_max",
            id="mass_exceeds_max",
        ),
    ],
)
def test_starvation_mortality(
    lambda_max, J_st, zeta_st, mass_current, mass_max, expected_mortality, param_id
):
    """Test the calculation of starvation mortality based on body mass."""
    from virtual_ecosystem.models.animal.scaling_functions import starvation_mortality

    # Diagnostics
    print(
        f"Testing with: lambda_max={lambda_max}, J_st={J_st}, zeta_st={zeta_st}, "
        f"mass_current={mass_current}, mass_max={mass_max}, param_id={param_id}"
    )

    # Call the function with provided parameters
    mortality_rate = starvation_mortality(
        lambda_max, J_st, zeta_st, mass_current, mass_max
    )

    # Assert that the returned mortality rate matches the expected mortality rate
    assert mortality_rate == pytest.approx(expected_mortality), (
        f"Test {param_id}: The calculated starvation mortality {mortality_rate} does"
        f" not match the expected value {expected_mortality}."
    )

    # Diagnostics
    print(
        f"Test {param_id} passed: Calculated mortality rate: {mortality_rate}, "
        f"Expected mortality rate: {expected_mortality}"
    )


@pytest.mark.parametrize(
    "alpha_0_herb, mass, expected_search_rate",
    [
        pytest.param(0.1, 1.0, 100.0, id="base_rate"),
        pytest.param(0.2, 5.0, 1000.0, id="increased_rate"),
        pytest.param(0.05, 10.0, 500.0, id="decreased_rate"),
        pytest.param(0.0, 10.0, 0.0, id="zero_rate"),
        pytest.param(0.1, 0.0, 0.0, id="zero_mass"),
    ],
)
def test_alpha_i_k(alpha_0_herb, mass, expected_search_rate):
    """Test herbivore search rate; mass [kg] is converted to native grams (x1000)."""
    from virtual_ecosystem.models.animal.scaling_functions import alpha_i_k

    calculated_search_rate = alpha_i_k(alpha_0_herb, mass)
    assert calculated_search_rate == pytest.approx(expected_search_rate, rel=1e-6)


@pytest.mark.parametrize(
    "alpha_i_k, B_k_t, A_cell, expected_biomass",
    [
        pytest.param(0.1, 1000, 1, 1e19, id="standard_scenario"),
        pytest.param(0.2, 1000, 1, 2e19, id="increased_search_rate"),
        pytest.param(0.1, 2000, 1, 4e19, id="increased_plant_biomass"),
        pytest.param(0.1, 1000, 2, 2.5e18, id="increased_cell_area"),
        pytest.param(0, 1000, 1, 0.0, id="zero_search_rate"),
        pytest.param(0.1, 0, 1, 0.0, id="zero_plant_biomass"),
    ],
)
def test_k_i_k(alpha_i_k, B_k_t, A_cell, expected_biomass):
    """Test potential biomass eaten; B_k_t [kg] -> g and A_cell [m^2] -> ha inside."""
    from virtual_ecosystem.models.animal.scaling_functions import k_i_k

    calculated_biomass = k_i_k(alpha_i_k, B_k_t, A_cell)
    assert calculated_biomass == pytest.approx(expected_biomass, rel=1e-6)


@pytest.mark.parametrize(
    "h_herb_0, M_ref, M_i_t, b_herb, expected_handling_time, expect_exception",
    [
        pytest.param(1.0, 10.0, 0.01, 0.75, 1.0, False, id="M_ref_equals_M_i_t"),
        pytest.param(
            1.0, 10.0, 0.005, 0.75, 1.681792830507429, False, id="M_i_t_half_of_M_ref"
        ),
        pytest.param(
            1.0, 10.0, 0.02, 0.75, 0.5946035575013605, False, id="M_i_t_double_of_M_ref"
        ),
        pytest.param(2.0, 10.0, 0.01, 0.75, 2.0, False, id="increased_h_herb_0"),
        pytest.param(1.0, 10.0, 0.01, 1.0, 1.0, False, id="increased_b_herb"),
        pytest.param(1.0, 10.0, 0.01, 0.0, 1.0, False, id="b_herb_zero"),
        pytest.param(
            1.0, 10.0, 0.0, 0.75, None, True, id="M_i_t_zero_expect_exception"
        ),
    ],
)
def test_H_i_k(
    h_herb_0, M_ref, M_i_t, b_herb, expected_handling_time, expect_exception
):
    """Test herbivory handling time across reference/current mass ratios.

    ``M_ref`` is a native reference mass in grams and ``M_i_t`` is the current
    herbivore mass in kg, which ``H_i_k`` converts to grams internally. Inputs are
    chosen so ``M_i_t`` in grams equals, halves, or doubles ``M_ref``, isolating the
    power-law ratio. Zero current mass raises ``ZeroDivisionError``.
    """
    from virtual_ecosystem.models.animal.scaling_functions import H_i_k

    if expect_exception:
        with pytest.raises(ZeroDivisionError):
            H_i_k(h_herb_0, M_ref, M_i_t, b_herb)
    else:
        calculated_handling_time = H_i_k(h_herb_0, M_ref, M_i_t, b_herb)
        assert calculated_handling_time == pytest.approx(
            expected_handling_time, rel=1e-6
        )


@pytest.mark.parametrize(
    "theta_opt_min_f, theta_opt_f, sigma_opt_f, random_value, expected",
    [
        pytest.param(
            0.1, 0.2, 0.05, 0.15, 0.15, id="random_value_between_min_f_and_opt_f"
        ),
        pytest.param(0.1, 0.2, 0.05, 0.05, 0.1, id="random_value_less_than_min_f"),
        pytest.param(0.1, 0.2, 0.05, 0.25, 0.25, id="random_value_greater_than_opt_f"),
    ],
)
def test_theta_opt_i(
    mocker, theta_opt_min_f, theta_opt_f, sigma_opt_f, random_value, expected
):
    """Test the theta draw is clipped at the minimum and uses the given generator."""
    from virtual_ecosystem.models.animal.scaling_functions import theta_opt_i

    rng = mocker.Mock()
    rng.normal.return_value = random_value

    result = theta_opt_i(theta_opt_min_f, theta_opt_f, sigma_opt_f, rng)

    assert result == expected
    assert type(result) is float
    rng.normal.assert_called_once_with(theta_opt_f, sigma_opt_f)


@pytest.mark.parametrize(
    (
        "mass_predator, mass_prey, theta_opt_i, "
        "sigma_opt_pred_prey, expected_output, expect_exception"
    ),
    [
        pytest.param(10.0, 5.0, 2.0, 0.1, None, False, id="predator_twice_prey"),
        pytest.param(5.0, 10.0, 0.5, 0.1, None, False, id="prey_twice_predator"),
        pytest.param(10.0, 10.0, 1.0, 0.1, None, False, id="equal_mass_optimal_ratio"),
        pytest.param(
            10.0, 10.0, 1.0, 0.5, None, False, id="increased_standard_deviation"
        ),
        pytest.param(0.0, 10.0, 1.0, 0.1, None, True, id="zero_mass_predator"),
        pytest.param(10.0, 0.0, 1.0, 0.1, None, True, id="zero_mass_prey"),
    ],
)
def test_w_bar_i_j(
    mass_predator,
    mass_prey,
    theta_opt_i,
    sigma_opt_pred_prey,
    expected_output,
    expect_exception,
):
    """Testing the success probability for various predator-prey mass ratios."""
    from virtual_ecosystem.models.animal.scaling_functions import w_bar_i_j

    if expect_exception:
        with pytest.raises((ZeroDivisionError, ValueError)):
            w_bar_i_j(mass_predator, mass_prey, theta_opt_i, sigma_opt_pred_prey)
    else:
        result = w_bar_i_j(mass_predator, mass_prey, theta_opt_i, sigma_opt_pred_prey)
        assert 0.0 <= result <= 1.0, (
            "Result is outside the expected probability range [0.0, 1.0]"
        )


@pytest.mark.parametrize(
    "alpha_0_pred, mass, w_bar_i_j, expected_search_rate",
    [
        pytest.param(0.1, 10.0, 0.5, 500.0, id="basic_scenario"),
        pytest.param(0.2, 5.0, 0.75, 750.0, id="different_values"),
        pytest.param(0.0, 10.0, 0.5, 0.0, id="zero_alpha_0_pred"),
        pytest.param(0.1, 0.0, 0.5, 0.0, id="zero_mass"),
        pytest.param(0.1, 10.0, 0.0, 0.0, id="zero_w_bar_i_j"),
        pytest.param(0.1, 10.0, 1.0, 1000.0, id="w_bar_i_j_is_1"),
    ],
)
def test_alpha_i_j(alpha_0_pred, mass, w_bar_i_j, expected_search_rate):
    """Test predator search rate; mass [kg] is converted to native grams (x1000)."""
    from virtual_ecosystem.models.animal.scaling_functions import alpha_i_j

    calculated_search_rate = alpha_i_j(alpha_0_pred, mass, w_bar_i_j)
    assert calculated_search_rate == pytest.approx(expected_search_rate, rel=1e-6)


@pytest.mark.parametrize(
    "alpha_i_j, N_j_t, intersection_area, theta_i_j, expected_output",
    [
        pytest.param(0.1, 100, 1.0, 0.5, 50000.0, id="basic_scenario"),
        pytest.param(0.2, 50, 2.0, 0.75, 37500.0, id="varied_parameters"),
        pytest.param(0.0, 100, 1.0, 0.5, 0.0, id="zero_search_rate"),
        pytest.param(0.1, 0, 1.0, 0.5, 0.0, id="zero_prey_population"),
        pytest.param(
            0.1, 100, 0.0, 0.5, float("inf"), id="zero_area_expect_inf_or_error"
        ),
        pytest.param(0.1, 100, 1.0, 0.0, 0.0, id="zero_theta_i_j"),
    ],
)
def test_k_i_j(alpha_i_j, N_j_t, intersection_area, theta_i_j, expected_output):
    """Test potential prey eaten; intersection_area [m^2] -> ha inside k_i_j."""
    from virtual_ecosystem.models.animal.scaling_functions import k_i_j

    if intersection_area == 0:
        with pytest.raises(ZeroDivisionError):
            k_i_j(alpha_i_j, N_j_t, intersection_area, theta_i_j)
    else:
        calculated_output = k_i_j(alpha_i_j, N_j_t, intersection_area, theta_i_j)
        assert calculated_output == pytest.approx(expected_output, rel=1e-6)


@pytest.mark.parametrize(
    "h_pred_0, M_ref, M_i_t, b_pred, prey_mass, expected_handling_time",
    [
        pytest.param(1.0, 10.0, 0.01, 0.75, 0.001, 1.0, id="basic_scenario"),
        pytest.param(
            1.0, 10.0, 0.005, 0.75, 0.001, 1.681792830507429, id="M_i_t_half_of_M_ref"
        ),
        pytest.param(
            1.0, 10.0, 0.02, 0.75, 0.001, 0.5946035575013605, id="M_i_t_double_of_M_ref"
        ),
        pytest.param(2.0, 10.0, 0.01, 0.75, 0.001, 2.0, id="increased_h_pred_0"),
        pytest.param(1.0, 10.0, 0.01, 1.0, 0.001, 1.0, id="increased_b_pred"),
        pytest.param(
            1.0, 10.0, 0.01, 0.75, 0.005, 5.0, id="larger_prey_mass_scales_linearly"
        ),
        pytest.param(1.0, 10.0, 0.01, 0.75, 0.0, 0.0, id="zero_prey_mass_returns_zero"),
        pytest.param(1.0, 0.0, 0.01, 0.75, 0.001, 0.0, id="zero_M_ref_leads_to_zero"),
        pytest.param(
            1.0, 10.0, 0.0, 0.75, 0.001, float("inf"), id="zero_M_i_t_expect_inf"
        ),
    ],
)
def test_H_i_j(h_pred_0, M_ref, M_i_t, b_pred, prey_mass, expected_handling_time):
    """Test predation handling time across predator mass ratios and prey masses.

    ``M_ref`` is a native reference mass in grams; ``M_i_t`` (predator) and
    ``prey_mass`` are in kg, both converted to grams inside ``H_i_j``. Predator
    inputs isolate the power-law ratio (M_i_t in grams equal/half/double M_ref) and
    ``prey_mass`` enters linearly, so 0.001 kg -> 1 g gives a unit prey factor and
    0.005 kg -> 5 g scales it fivefold. Zero predator mass raises ``ZeroDivisionError``.
    """
    from virtual_ecosystem.models.animal.scaling_functions import H_i_j

    if M_i_t == 0:
        with pytest.raises(ZeroDivisionError):
            H_i_j(h_pred_0, M_ref, M_i_t, b_pred, prey_mass)
    else:
        result = H_i_j(h_pred_0, M_ref, M_i_t, b_pred, prey_mass)
        assert result == pytest.approx(expected_handling_time, rel=1e-6)


@pytest.mark.parametrize(
    "current_mass, V_disp, M_disp_ref, o_disp, dt_days, expected_distance",
    [
        pytest.param(0.001, 10.0, 1.0, 1.0, 30.0, 10_000.0, id="reference_mass"),
        pytest.param(0.002, 10.0, 1.0, 1.0, 30.0, 20_000.0, id="double_reference_mass"),
        pytest.param(0.0005, 10.0, 1.0, 1.0, 30.0, 5_000.0, id="half_reference_mass"),
        pytest.param(0.001, 20.0, 1.0, 1.0, 30.0, 20_000.0, id="double_speed"),
        pytest.param(0.004, 10.0, 1.0, 0.5, 30.0, 20_000.0, id="sqrt_scaling"),
        pytest.param(0.001, 10.0, 1.0, 1.0, 15.0, 5_000.0, id="half_timestep"),
        pytest.param(0.001, 10.0, 1.0, 1.0, 0.0, 0.0, id="zero_timestep"),
        pytest.param(0.0, 10.0, 1.0, 1.0, 30.0, 0.0, id="zero_mass"),
        pytest.param(0.001, 0.0, 1.0, 1.0, 30.0, 0.0, id="zero_speed"),
        pytest.param(1.0, 1.0, 1.0, 1.0, 30.0, 1_000_000.0, id="kg_to_g_conversion"),
    ],
)
def test_dispersal_distance(
    current_mass, V_disp, M_disp_ref, o_disp, dt_days, expected_distance
):
    """Testing the dispersal distance calculation for various scenarios.

    The ``kg_to_g_conversion`` case is the guard against the historic unit bug: a 1 kg
    animal against a 1 g reference mass has a mass ratio of 1000, not 1, and so travels
    1000 km/month rather than 1 km/month.
    """
    from virtual_ecosystem.models.animal.scaling_functions import dispersal_distance

    calculated_distance = dispersal_distance(
        current_mass, V_disp, M_disp_ref, o_disp, dt_days
    )

    assert calculated_distance == pytest.approx(expected_distance, rel=1e-6)


@pytest.mark.parametrize(
    "centroid_key, distance_m, expected_keys",
    [
        pytest.param(
            12,
            1.0,
            [7, 11, 13, 17],
            id="below_one_cell_clamps_to_orthogonal_neighbours",
        ),
        pytest.param(
            12, 10.0, [7, 11, 13, 17], id="exactly_one_cell_excludes_diagonals"
        ),
        pytest.param(
            12,
            14.2,
            [6, 7, 8, 11, 13, 16, 17, 18],
            id="beyond_root_two_includes_diagonals",
        ),
        pytest.param(
            12,
            20.0,
            [2, 6, 7, 8, 10, 11, 13, 14, 16, 17, 18, 22],
            id="two_cells_excludes_knight_offsets",
        ),
        pytest.param(0, 10.0, [1, 5], id="corner_centroid_is_clipped_not_wrapped"),
        pytest.param(10, 10.0, [5, 11, 15], id="edge_centroid_is_clipped_not_wrapped"),
    ],
)
def test_cells_within_distance(centroid_key, distance_m, expected_keys):
    """Test the Euclidean reachability set on a 5x5 grid of 10 m cells.

    A diagonal neighbour lies sqrt(2) ~ 14.14 m away, so it enters the set only once
    the travel distance clears that, distinguishing this Euclidean disc from the
    Manhattan diamond and the Chebyshev square. The ``two_cells`` case additionally
    checks that offsets such as (1, 2), at sqrt(5) ~ 22.4 m, are excluded at a 20 m
    radius even though they are only two orthogonal steps away.

    The ``below_one_cell`` case exercises the clamp: a sub-cell travel distance is
    raised to one cell side so the four orthogonal neighbours (whose centres sit at
    exactly 10 m) remain reachable under the ``<=`` boundary.
    """
    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.models.animal.scaling_functions import cells_within_distance

    grid = Grid(grid_type="square", cell_area=100.0, cell_nx=5, cell_ny=5)
    grid.populate_distances()

    reachable = cells_within_distance(grid, centroid_key, distance_m)

    assert sorted(reachable) == expected_keys
    assert centroid_key not in reachable
    assert len(reachable) == len(set(reachable))


def test_cells_within_distance_requires_populated_matrix():
    """cells_within_distance raises if the grid distance matrix is not populated.

    The function reads ``grid._distances`` directly for speed and so depends on
    ``populate_distances`` having been called at model setup; absent that, it should
    fail with a clear message rather than a NoneType subscripting error.
    """

    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.models.animal.scaling_functions import cells_within_distance

    grid = Grid(grid_type="square", cell_area=100.0, cell_nx=5, cell_ny=5)

    with pytest.raises(ValueError, match="not populated"):
        cells_within_distance(grid, centroid_key=12, distance_m=10.0)


@pytest.mark.parametrize(
    "mass_kg, terms, expected_m2",
    [
        pytest.param(0.01, (-6.09, 1.13), 305.6, id="small"),
        pytest.param(1.0, (-6.09, 1.13), 55_610.0, id="medium"),
        pytest.param(50.0, (-6.09, 1.13), 4_625_000.0, id="large"),
        pytest.param(0.01, (3.60, 0.48), 1_105_249.0, id="small_open"),
        pytest.param(1.0, (3.60, 0.48), 10_079_991.0, id="medium_open"),
        pytest.param(50.0, (3.60, 0.48), 65_912_189.0, id="large_open"),
    ],
)
def test_territory_size(mass_kg, terms, expected_m2):
    """Test territory_size returns expected m² and scales correctly with body mass."""
    from virtual_ecosystem.models.animal.scaling_functions import territory_size

    assert territory_size(mass_kg, terms) == pytest.approx(expected_m2, rel=1e-3)
    assert territory_size(2 * mass_kg, terms) / territory_size(mass_kg, terms) == (
        pytest.approx(2 ** terms[1], rel=1e-6)
    )
    assert territory_size(mass_kg, terms) < territory_size(mass_kg * 10, terms)


@pytest.mark.parametrize(
    "annual_mean_temp, annual_temp_sd, m_tsm, c_tsm, expected",
    [
        pytest.param(20.0, 5.0, 1.53, 1.51, 29.16, id="standard"),
        pytest.param(0.0, 0.0, 1.53, 1.51, 1.51, id="zero_mean_and_sd"),
    ],
)
def test_t_opt_ectotherm(annual_mean_temp, annual_temp_sd, m_tsm, c_tsm, expected):
    """Test optimal activity temperature calculation for terrestrial ectotherms."""
    from virtual_ecosystem.models.animal.scaling_functions import t_opt_ectotherm

    assert t_opt_ectotherm(
        annual_mean_temp, annual_temp_sd, m_tsm, c_tsm
    ) == pytest.approx(expected)


@pytest.mark.parametrize(
    "annual_mean_temp, annual_temp_sd, m_tol, c_tol, expected",
    [
        pytest.param(20.0, 5.0, 1.6, 6.61, 34.61, id="standard"),
        pytest.param(0.0, 0.0, 1.6, 6.61, 6.61, id="zero_mean_and_sd"),
    ],
)
def test_t_max_crit_ectotherm(annual_mean_temp, annual_temp_sd, m_tol, c_tol, expected):
    """Test upper critical temperature calculation for terrestrial ectotherms."""
    from virtual_ecosystem.models.animal.scaling_functions import t_max_crit_ectotherm

    assert t_max_crit_ectotherm(
        annual_mean_temp, annual_temp_sd, m_tol, c_tol
    ) == pytest.approx(expected)


@pytest.mark.parametrize(
    "t_max_crit, t_opt, expected",
    [
        pytest.param(34.61, 29.16, 27.343333333333334, id="standard"),
        pytest.param(10.0, 10.0, 10.0, id="equal_max_and_opt"),
    ],
)
def test_t_min_crit_ectotherm(t_max_crit, t_opt, expected):
    """Test lower critical temperature calculation for terrestrial ectotherms."""
    from virtual_ecosystem.models.animal.scaling_functions import t_min_crit_ectotherm

    assert t_min_crit_ectotherm(t_max_crit, t_opt) == pytest.approx(expected)


@pytest.mark.parametrize(
    "temperature, diurnal_temp_range, t_max_crit, expected",
    [
        pytest.param(25.0, 10.0, 35.0, 0.0, id="threshold_above_daily_max"),
        pytest.param(25.0, 10.0, 30.0, 0.0, id="threshold_at_daily_max_edge"),
        pytest.param(25.0, 10.0, 25.0, 0.5, id="threshold_at_mean"),
        pytest.param(25.0, 10.0, 20.0, 1.0, id="threshold_at_daily_min_edge"),
        pytest.param(25.0, 10.0, 15.0, 1.0, id="threshold_below_daily_min"),
    ],
)
def test_p_above_t_max(temperature, diurnal_temp_range, t_max_crit, expected):
    """Test p_above_t_max at the asymptotic boundaries of the sine-wave model."""
    from virtual_ecosystem.models.animal.scaling_functions import p_above_t_max

    assert p_above_t_max(temperature, diurnal_temp_range, t_max_crit) == pytest.approx(
        expected
    )


@pytest.mark.parametrize(
    "temperature, diurnal_temp_range, t_min_crit, expected",
    [
        pytest.param(25.0, 10.0, 35.0, 1.0, id="threshold_above_daily_max"),
        pytest.param(25.0, 10.0, 30.0, 1.0, id="threshold_at_daily_max_edge"),
        pytest.param(25.0, 10.0, 25.0, 0.5, id="threshold_at_mean"),
        pytest.param(25.0, 10.0, 20.0, 0.0, id="threshold_at_daily_min_edge"),
        pytest.param(25.0, 10.0, 15.0, 0.0, id="threshold_below_daily_min"),
    ],
)
def test_p_below_t_min(temperature, diurnal_temp_range, t_min_crit, expected):
    """Test p_below_t_min at the asymptotic boundaries of the sine-wave model."""
    from virtual_ecosystem.models.animal.scaling_functions import p_below_t_min

    assert p_below_t_min(temperature, diurnal_temp_range, t_min_crit) == pytest.approx(
        expected
    )


@pytest.mark.parametrize(
    "metabolic_type, temperature, diurnal_temp_range, t_opt, t_max_crit, t_min_crit,"
    "expected",
    [
        # Toy parameter path (t_opt/t_max_crit/t_min_crit all None)
        pytest.param(
            "endothermic",
            0.0,
            4.0,
            None,
            None,
            None,
            1.0,
            id="endotherm_always_active",
        ),
        pytest.param(
            "ectothermic",
            31.0,
            4.0,
            None,
            None,
            None,
            1.0,
            id="ectotherm_fully_within_window",
        ),
        pytest.param(
            "ectothermic",
            10.0,
            4.0,
            None,
            None,
            None,
            0.0,
            id="ectotherm_always_too_cold",
        ),
        pytest.param(
            "ectothermic",
            40.0,
            4.0,
            None,
            None,
            None,
            0.0,
            id="ectotherm_always_too_hot",
        ),
        pytest.param(
            "ectothermic",
            30.0,
            10.0,
            None,
            None,
            None,
            0.5517546068733064,
            id="ectotherm_partial_overlap",
        ),
        # CSV override path (t_opt=35, t_max_crit=42, t_min_crit=30)
        pytest.param(
            "ectothermic",
            36.0,
            4.0,
            35.0,
            42.0,
            30.0,
            1.0,
            id="csv_override_within_window",
        ),
        pytest.param(
            "ectothermic",
            10.0,
            4.0,
            35.0,
            42.0,
            30.0,
            0.0,
            id="csv_override_too_cold",
        ),
        pytest.param(
            "ectothermic",
            30.0,
            10.0,
            35.0,
            42.0,
            30.0,
            0.5,
            id="csv_override_partial_overlap",
        ),
    ],
)
def test_activity_window(
    metabolic_type,
    temperature,
    diurnal_temp_range,
    t_opt,
    t_max_crit,
    t_min_crit,
    expected,
):
    """Test activity window fraction across endotherm and ectotherm scenarios."""
    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import activity_window

    result = activity_window(
        metabolic_type=MetabolicType(metabolic_type),
        temperature=temperature,
        diurnal_temp_range=diurnal_temp_range,
        annual_mean_temp=20.0,
        annual_temp_sd=5.0,
        t_opt=t_opt,
        t_max_crit=t_max_crit,
        t_min_crit=t_min_crit,
    )
    assert result == pytest.approx(expected)


@pytest.mark.parametrize(
    "occupancy, expected_temp, expected_diurnal",
    [
        pytest.param("CANOPY", 30.0, 10.0, id="canopy_only"),
        pytest.param("GROUND", 20.0, 6.0, id="ground_only"),
        pytest.param("SOIL", 15.0, 1.0, id="soil_only"),
        pytest.param("GROUND|SOIL", 17.5, 3.5, id="ground_soil_mean"),
        pytest.param("CANOPY|SOIL", 22.5, 5.5, id="canopy_soil_mean"),
        pytest.param("CANOPY|GROUND", 25.0, 8.0, id="canopy_ground_mean"),
        pytest.param("CANOPY|GROUND|SOIL", 65.0 / 3.0, 17.0 / 3.0, id="all_three_mean"),
    ],
)
def test_stratum_mean_climate(occupancy, expected_temp, expected_diurnal):
    """Test that each occupancy pattern averages the correct strata, cell by cell.

    Each stratum is given a distinct constant so a mis-selected stratum or a wrong
    mean surfaces as a wrong value. Combined occupancies must return the arithmetic
    mean of their constituent strata:

    * ground+soil temperature: mean(20, 15) = 17.5
    * canopy+soil temperature: mean(30, 15) = 22.5
    * canopy+ground temperature: mean(30, 20) = 25.0
    * all three temperature: mean(30, 20, 15) = 65/3
    """
    from functools import reduce
    from operator import or_

    import numpy as np

    from virtual_ecosystem.models.animal.animal_climate import StratumClimate
    from virtual_ecosystem.models.animal.animal_traits import VerticalOccupancy
    from virtual_ecosystem.models.animal.scaling_functions import stratum_mean_climate

    n_cells = 4
    climate = StratumClimate(
        canopy_temperature=np.full(n_cells, 30.0),
        ground_temperature=np.full(n_cells, 20.0),
        soil_temperature=np.full(n_cells, 15.0),
        canopy_diurnal_range=np.full(n_cells, 10.0),
        ground_diurnal_range=np.full(n_cells, 6.0),
        soil_diurnal_range=np.full(n_cells, 1.0),
    )

    flags = reduce(or_, (VerticalOccupancy[name] for name in occupancy.split("|")))

    temperature, diurnal = stratum_mean_climate(flags, climate)

    assert temperature.shape == (n_cells,)
    assert diurnal.shape == (n_cells,)
    assert np.allclose(temperature, expected_temp)
    assert np.allclose(diurnal, expected_diurnal)


def test_stratum_mean_climate_preserves_per_cell_variation():
    """Test that averaging is per cell, not collapsed to a scalar.

    Cells are given distinct values within a stratum so that a cell-wise mean is
    distinguishable from a whole-array mean.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.animal_climate import StratumClimate
    from virtual_ecosystem.models.animal.animal_traits import VerticalOccupancy
    from virtual_ecosystem.models.animal.scaling_functions import stratum_mean_climate

    ground = np.array([10.0, 20.0, 30.0, 40.0])
    soil = np.array([20.0, 20.0, 20.0, 20.0])

    climate = StratumClimate(
        canopy_temperature=np.zeros(4),
        ground_temperature=ground,
        soil_temperature=soil,
        canopy_diurnal_range=np.zeros(4),
        ground_diurnal_range=np.full(4, 4.0),
        soil_diurnal_range=np.full(4, 2.0),
    )

    temperature, diurnal = stratum_mean_climate(
        VerticalOccupancy.GROUND | VerticalOccupancy.SOIL, climate
    )

    assert np.allclose(temperature, [15.0, 20.0, 25.0, 30.0])
    assert np.allclose(diurnal, 3.0)


def test_stratum_mean_climate_raises_on_empty_occupancy():
    """Test that an occupancy with no recognised strata raises ValueError.

    An empty flag reaches none of the stratum branches, leaving nothing to average,
    which the function guards against rather than returning an empty mean.
    """

    import numpy as np

    from virtual_ecosystem.models.animal.animal_climate import StratumClimate
    from virtual_ecosystem.models.animal.animal_traits import VerticalOccupancy
    from virtual_ecosystem.models.animal.scaling_functions import stratum_mean_climate

    climate = StratumClimate(
        canopy_temperature=np.zeros(2),
        ground_temperature=np.zeros(2),
        soil_temperature=np.zeros(2),
        canopy_diurnal_range=np.zeros(2),
        ground_diurnal_range=np.zeros(2),
        soil_diurnal_range=np.zeros(2),
    )

    empty = VerticalOccupancy(0)

    with pytest.raises(ValueError, match="No recognised vertical occupancy"):
        stratum_mean_climate(empty, climate)


def test_thermal_suitability_endotherm_all_ones():
    """Endotherms are active in every cell regardless of temperature.

    The endotherm branch short-circuits before any per-cell evaluation, so even
    lethal temperatures must return 1.0 everywhere — thermal habitat selection is
    inert for endotherms by construction.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import thermal_suitability

    temperature = np.array([-40.0, 25.0, 80.0])
    diurnal = np.array([5.0, 5.0, 5.0])

    result = thermal_suitability(
        metabolic_type=MetabolicType.ENDOTHERMIC,
        temperature=temperature,
        diurnal_temp_range=diurnal,
        annual_mean_temp=21.5,
        annual_temp_sd=1.0,
        t_opt=25.0,
        t_max_crit=40.0,
        t_min_crit=5.0,
    )

    assert result.shape == temperature.shape
    assert np.array_equal(result, np.ones(3))


def test_thermal_suitability_ectotherm_lethal_and_optimal():
    """Ectotherm suitability is ~0 in lethal cells and ~1 at the optimum.

    A cell well above t_max_crit spends effectively the whole diurnal cycle beyond
    tolerance (suitability -> 0); a cell sitting at t_opt with a small diurnal range
    stays within tolerance the whole cycle (suitability -> 1).
    """
    import numpy as np

    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import thermal_suitability

    # cell 0: far above t_max_crit; cell 1: at t_opt with a narrow range
    temperature = np.array([100.0, 25.0])
    diurnal = np.array([2.0, 2.0])

    result = thermal_suitability(
        metabolic_type=MetabolicType.ECTOTHERMIC,
        temperature=temperature,
        diurnal_temp_range=diurnal,
        annual_mean_temp=21.5,
        annual_temp_sd=1.0,
        t_opt=25.0,
        t_max_crit=40.0,
        t_min_crit=5.0,
    )

    assert result.shape == temperature.shape
    assert result[0] == pytest.approx(0.0, abs=1e-9)
    assert result[1] == pytest.approx(1.0, abs=1e-9)


def test_thermal_suitability_is_per_cell():
    """Suitability varies cell by cell along a temperature gradient.

    A monotonic climb from optimal into lethal temperatures must produce a
    (weakly) monotonic decline in suitability, confirming the result is a genuine
    per-cell mapping rather than a single value broadcast across the array.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import thermal_suitability

    temperature = np.array([25.0, 35.0, 45.0, 60.0])
    diurnal = np.full(4, 6.0)

    result = thermal_suitability(
        metabolic_type=MetabolicType.ECTOTHERMIC,
        temperature=temperature,
        diurnal_temp_range=diurnal,
        annual_mean_temp=21.5,
        annual_temp_sd=1.0,
        t_opt=25.0,
        t_max_crit=40.0,
        t_min_crit=5.0,
    )

    assert result.shape == temperature.shape
    # not all equal — genuinely per-cell
    assert len(np.unique(result)) > 1
    # warmer cells are no more suitable than cooler ones as we climb past t_opt
    assert np.all(np.diff(result) <= 1e-9)
    assert np.all((result >= 0.0) & (result <= 1.0))


def test_thermal_suitability_matches_activity_window_per_cell():
    """Each element equals activity_window evaluated on that cell's climate.

    thermal_suitability is a per-cell wrapper over activity_window; this pins that
    contract so the two cannot silently diverge (e.g. via a future re-vectorisation).
    """
    import numpy as np

    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import (
        activity_window,
        thermal_suitability,
    )

    temperature = np.array([18.0, 26.0, 33.0])
    diurnal = np.array([4.0, 6.0, 8.0])

    kwargs = dict(
        annual_mean_temp=21.5,
        annual_temp_sd=1.0,
        t_opt=25.0,
        t_max_crit=40.0,
        t_min_crit=5.0,
    )

    result = thermal_suitability(
        metabolic_type=MetabolicType.ECTOTHERMIC,
        temperature=temperature,
        diurnal_temp_range=diurnal,
        **kwargs,
    )

    expected = np.array(
        [
            activity_window(
                metabolic_type=MetabolicType.ECTOTHERMIC,
                temperature=float(t),
                diurnal_temp_range=float(d),
                **kwargs,
            )
            for t, d in zip(temperature, diurnal)
        ]
    )

    assert np.allclose(result, expected)


def test_thermal_suitability_preserves_shape_single_cell():
    """A single-cell array returns a single-element array, not a scalar.

    Guards the shape contract at the edge case that most easily degrades to a
    0-d result, since downstream indexing (suitability[fg][candidate_keys]) relies
    on a 1-D array.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.animal_traits import MetabolicType
    from virtual_ecosystem.models.animal.scaling_functions import thermal_suitability

    result = thermal_suitability(
        metabolic_type=MetabolicType.ECTOTHERMIC,
        temperature=np.array([25.0]),
        diurnal_temp_range=np.array([5.0]),
        annual_mean_temp=21.5,
        annual_temp_sd=1.0,
        t_opt=25.0,
        t_max_crit=40.0,
        t_min_crit=5.0,
    )

    assert result.shape == (1,)
    assert 0.0 <= result[0] <= 1.0


class TestRawBiomassDensityKgM2:
    """Tests for raw_biomass_density_kg_m2."""

    def test_madingley_path_correct_value(self, herbivore_functional_group_instance):
        """Madingley path returns scalar * mass_g^exponent / 1e9 [kg m⁻²]."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            raw_biomass_density_kg_m2,
        )

        fg = herbivore_functional_group_instance
        exponent, scalar = fg.population_density_terms
        mass_g = fg.adult_mass * 1000.0
        expected = scalar * mass_g**exponent / 1e9
        assert raw_biomass_density_kg_m2(fg, "madingley") == pytest.approx(expected)

    def test_empirical_path_correct_value(self, constants_instance):
        """Empirical path returns density_individuals_m2 * adult_mass [kg m⁻²]."""
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
        from virtual_ecosystem.models.animal.scaling_functions import (
            raw_biomass_density_kg_m2,
        )

        density_m2 = 0.005
        adult_mass_kg = 10.0
        fg = FunctionalGroup(
            name="empirical_fg",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="empirical_fg",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=adult_mass_kg,
            density_individuals_m2=density_m2,
            constants=constants_instance,
        )
        assert raw_biomass_density_kg_m2(fg, "madingley") == pytest.approx(
            density_m2 * adult_mass_kg
        )

    def test_empirical_path_takes_precedence_over_allometric(self, constants_instance):
        """Empirical override is used when allometric terms are present on the FG."""
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
        from virtual_ecosystem.models.animal.scaling_functions import (
            raw_biomass_density_kg_m2,
        )

        density_m2 = 0.005
        adult_mass_kg = 10.0
        fg = FunctionalGroup(
            name="empirical_fg",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="empirical_fg",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=adult_mass_kg,
            density_individuals_m2=density_m2,
            constants=constants_instance,
        )
        result = raw_biomass_density_kg_m2(fg, "madingley")

        assert result == pytest.approx(density_m2 * adult_mass_kg)

        # Confirm the allometric result is genuinely different, so the test
        # does not pass vacuously.
        exponent, scalar = fg.population_density_terms
        mass_g = adult_mass_kg * 1000.0
        allometric = scalar * mass_g**exponent / 1e9
        assert result != pytest.approx(allometric)

    def test_damuth_path_returns_positive_float(self):
        """Damuth path returns a positive float."""
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
        from virtual_ecosystem.models.animal.model_config import AnimalConstants
        from virtual_ecosystem.models.animal.scaling_functions import (
            raw_biomass_density_kg_m2,
        )

        damuth_constants = AnimalConstants(density_scaling_method="damuth")
        fg = FunctionalGroup(
            name="damuth_fg",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="damuth_fg",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=10.0,
            constants=damuth_constants,
        )
        result = raw_biomass_density_kg_m2(fg, "damuth")
        assert isinstance(result, float)
        assert result > 0.0

    def test_unrecognised_method_raises_value_error(
        self, herbivore_functional_group_instance
    ):
        """Unrecognised density_scaling_method raises ValueError."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            raw_biomass_density_kg_m2,
        )

        with pytest.raises(ValueError, match="Unrecognised density_scaling_method"):
            raw_biomass_density_kg_m2(
                herbivore_functional_group_instance, "not_a_method"
            )


class TestHeterotrophNormalizationFactor:
    """Tests for heterotroph_normalization_factor."""

    def test_single_fg_gets_full_budget(self, herbivore_functional_group_instance):
        """A single FG receives the entire budget: factor = target / raw_biomass."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            heterotroph_normalization_factor,
            raw_biomass_density_kg_m2,
        )

        fg = herbivore_functional_group_instance
        target = 0.151
        expected = target / raw_biomass_density_kg_m2(fg, "madingley")
        assert heterotroph_normalization_factor(
            [fg], target, "madingley"
        ) == pytest.approx(expected)

    def test_factor_correct_for_multiple_fgs(self, functional_group_list_instance):
        """Factor equals target divided by the sum of all raw biomass densities."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            heterotroph_normalization_factor,
            raw_biomass_density_kg_m2,
        )

        fgs = functional_group_list_instance
        target = 0.151
        total_raw = sum(raw_biomass_density_kg_m2(fg, "madingley") for fg in fgs)
        expected = target / total_raw
        assert heterotroph_normalization_factor(
            fgs, target, "madingley"
        ) == pytest.approx(expected)

    def test_equal_mass_fgs_share_budget_evenly(
        self, herbivore_functional_group_instance
    ):
        """Two identical FGs each receive half the budget: factor = target / (2 * B)."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            heterotroph_normalization_factor,
            raw_biomass_density_kg_m2,
        )

        fg = herbivore_functional_group_instance
        target = 0.151
        single_raw = raw_biomass_density_kg_m2(fg, "madingley")
        factor = heterotroph_normalization_factor([fg, fg], target, "madingley")
        assert factor == pytest.approx(target / (2.0 * single_raw))

    def test_empirical_fgs_contribute_to_budget(
        self, herbivore_functional_group_instance, constants_instance
    ):
        """Empirical FGs participate in the budget alongside allometric FGs."""
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
        from virtual_ecosystem.models.animal.scaling_functions import (
            heterotroph_normalization_factor,
            raw_biomass_density_kg_m2,
        )

        empirical_fg = FunctionalGroup(
            name="empirical_fg",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="empirical_fg",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=10.0,
            density_individuals_m2=0.005,
            constants=constants_instance,
        )
        fgs = [herbivore_functional_group_instance, empirical_fg]
        target = 0.151
        total_raw = sum(raw_biomass_density_kg_m2(fg, "madingley") for fg in fgs)
        assert heterotroph_normalization_factor(
            fgs, target, "madingley"
        ) == pytest.approx(target / total_raw)

    def test_all_empirical_fgs_normalizes_correctly(self, constants_instance):
        """All-empirical FGs still produce the correct normalization factor."""
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
        from virtual_ecosystem.models.animal.scaling_functions import (
            heterotroph_normalization_factor,
            raw_biomass_density_kg_m2,
        )

        fg1 = FunctionalGroup(
            name="empirical_fg1",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="empirical_fg1",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=10.0,
            density_individuals_m2=0.005,
            constants=constants_instance,
        )
        fg2 = FunctionalGroup(
            name="empirical_fg2",
            taxa="mammal",
            diet="carnivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="empirical_fg2",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=1.0,
            adult_mass=50.0,
            density_individuals_m2=0.001,
            constants=constants_instance,
        )
        fgs = [fg1, fg2]
        target = 0.151
        total_raw = sum(raw_biomass_density_kg_m2(fg, "madingley") for fg in fgs)
        assert heterotroph_normalization_factor(
            fgs, target, "madingley"
        ) == pytest.approx(target / total_raw)

    def test_zero_total_biomass_raises_value_error(self, constants_instance):
        """Zero sum of raw biomass densities raises ValueError."""
        from virtual_ecosystem.models.animal.functional_group import FunctionalGroup
        from virtual_ecosystem.models.animal.scaling_functions import (
            heterotroph_normalization_factor,
        )

        zero_fg = FunctionalGroup(
            name="zero_fg",
            taxa="mammal",
            diet="herbivore",
            metabolic_type="endothermic",
            reproductive_environment="terrestrial",
            reproductive_type="iteroparous",
            development_type="direct",
            development_status="adult",
            offspring_functional_group="zero_fg",
            excretion_type="ureotelic",
            migration_type="none",
            vertical_occupancy="ground",
            birth_mass=0.01,
            adult_mass=0.1,
            density_individuals_m2=0.0,
            constants=constants_instance,
        )
        with pytest.raises(ValueError, match="zero"):
            heterotroph_normalization_factor([zero_fg], 0.151, "madingley")


class TestBiomassDensityToIndividuals:
    """Tests for biomass_density_to_individuals."""

    def test_correct_individual_count(self):
        """Returns the correct individual count for known inputs."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            biomass_density_to_individuals,
        )

        # 0.01 kg/m² ÷ 10 kg/individual x 1000 m² = 1.0 individual → ceil = 1
        assert (
            biomass_density_to_individuals(
                biomass_density_kg_m2=0.01,
                adult_mass_kg=10.0,
                total_area_m2=1000.0,
            )
            == 1
        )

    def test_ceil_rounds_fractional_result_up(self):
        """A fractional individual count is rounded up, not truncated."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            biomass_density_to_individuals,
        )

        # 0.015 kg/m² ÷ 10 kg/individual x 1000 m² = 1.5 individuals → ceil = 2
        assert (
            biomass_density_to_individuals(
                biomass_density_kg_m2=0.015,
                adult_mass_kg=10.0,
                total_area_m2=1000.0,
            )
            == 2
        )

    def test_very_small_biomass_returns_at_least_one(self):
        """Any positive biomass density produces at least one individual."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            biomass_density_to_individuals,
        )

        assert (
            biomass_density_to_individuals(
                biomass_density_kg_m2=1e-12,
                adult_mass_kg=1000.0,
                total_area_m2=1.0,
            )
            == 1
        )

    def test_zero_or_negative_adult_mass_raises_value_error(self):
        """adult_mass_kg <= 0 raises ValueError."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            biomass_density_to_individuals,
        )

        with pytest.raises(ValueError, match="adult_mass_kg"):
            biomass_density_to_individuals(
                biomass_density_kg_m2=0.1,
                adult_mass_kg=0.0,
                total_area_m2=1000.0,
            )

        with pytest.raises(ValueError, match="adult_mass_kg"):
            biomass_density_to_individuals(
                biomass_density_kg_m2=0.1,
                adult_mass_kg=-5.0,
                total_area_m2=1000.0,
            )


class TestHeterotrophNormalizationSystem:
    """Integration tests verifying the three normalization functions compose correctly.

    These tests confirm the core invariant of the system: total heterotroph biomass
    density after normalization approximates the target regardless of how many
    functional groups are defined. The small positive bias from ceiling rounding
    in biomass_density_to_individuals is bounded by a 5% relative tolerance.
    """

    @pytest.mark.parametrize("n_fgs", [1, 3, 10])
    def test_budget_invariant_holds_for_n_identical_fgs(
        self, n_fgs, herbivore_functional_group_instance
    ):
        """Total biomass density after normalization approximates target for any N."""
        from virtual_ecosystem.models.animal.scaling_functions import (
            biomass_density_to_individuals,
            heterotroph_normalization_factor,
            raw_biomass_density_kg_m2,
        )

        target = 0.151
        total_area_m2 = 100_000.0
        fgs = [herbivore_functional_group_instance] * n_fgs
        factor = heterotroph_normalization_factor(fgs, target, "madingley")

        total_biomass_kg = sum(
            biomass_density_to_individuals(
                raw_biomass_density_kg_m2(fg, "madingley") * factor,
                fg.adult_mass,
                total_area_m2,
            )
            * fg.adult_mass
            for fg in fgs
        )
        actual_density = total_biomass_kg / total_area_m2

        assert actual_density == pytest.approx(target, rel=0.05)


@pytest.fixture
def territory_grid():
    """A 5x5 square grid of 10 m cells with nearest-neighbour adjacency set.

    Uses the same neighbour definition as model startup, so cell ids run row-major
    from the top-left and each interior cell has four rook neighbours.
    """
    from virtual_ecosystem.core.grid import Grid

    grid = Grid(grid_type="square", cell_area=100.0, cell_nx=5, cell_ny=5)
    grid.set_closest_neighbours()
    return grid


def _is_contiguous(territory: list[int], grid) -> bool:
    """Check that every cell in a territory is rook-adjacent to another cell in it.

    Adjacency is worked out from row and column rather than read from
    ``grid.neighbours``, so the check is independent of the neighbour set the
    functions under test use. A neighbour set that wrongly included diagonals would
    fail here rather than pass silently.

    Args:
        territory: The grid cell keys making up the territory.
        grid: A square grid.

    Returns:
        True when the territory forms a single orthogonally connected region.
    """

    cell_nx, cell_ny = grid.cell_nx, grid.cell_ny
    cells = set(territory)
    if len(cells) < 2:
        return True

    for key in cells:
        row, col = divmod(key, cell_nx)
        neighbours = [(row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)]
        if not any(
            0 <= r < cell_ny and 0 <= c < cell_nx and (r * cell_nx + c) in cells
            for r, c in neighbours
        ):
            return False

    return True


def test_thermal_territory_grows_up_gradient() -> None:
    """Territory growth follows an eastward suitability gradient.

    Suitability increases with column index, so from a central centroid the
    territory must extend east rather than expanding evenly. The expected cells are
    derived by hand from the frontier ordering rather than from the implementation:

    * claim centroid 12 (row 2, col 2); frontier holds keys 7, 17 (0.2), 11 (0.1),
      13 (0.3)
    * pop 13 as the most suitable; it contributes keys 8, 18 (0.3) and 14 (0.4)
    * pop 14; it contributes keys 9 and 19 (0.4)
    * pop 9, which ties with 19 on suitability but was pushed first
    """
    import numpy as np

    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.models.animal.scaling_functions import thermal_territory

    g = Grid(cell_nx=5, cell_ny=5)
    g.set_neighbours(distance=100)

    # suitability rises with column: 0.0, 0.1, 0.2, 0.3, 0.4 across each row
    suitability = np.tile(np.arange(5) / 10.0, 5)

    result = thermal_territory(12, 4, g, suitability)

    assert result == [12, 13, 14, 9]


@pytest.mark.parametrize(
    "centroid_key, target, expected",
    [
        pytest.param(12, 1, [12], id="single_cell"),
        pytest.param(12, 5, [12, 7, 11, 13, 17], id="first_ring"),
        pytest.param(12, 9, [12, 7, 11, 13, 17, 2, 6, 8, 10], id="partial_second_ring"),
        pytest.param(0, 6, [0, 1, 5, 2, 6, 10], id="corner_centroid"),
    ],
)
def test_bfs_territory_follows_grid_neighbour_order(
    territory_grid, centroid_key: int, target: int, expected: list[int]
) -> None:
    """Breadth-first growth visits neighbours in the order the grid stores them.

    On a square grid ``grid.neighbours`` lists cells in ascending id order, so
    territories that stop part way through a ring are fixed by that order. The
    expected cells are derived by hand. From centroid 12, the queue receives 7, 11,
    13 and 17. Dequeuing 7 adds 2, 6 and 8, and dequeuing 11 adds 10 and 16, so the
    first nine cells are 12, 7, 11, 13, 17, 2, 6, 8, 10.
    """
    from virtual_ecosystem.models.animal.scaling_functions import bfs_territory

    assert bfs_territory(centroid_key, target, territory_grid) == expected


@pytest.mark.parametrize(
    "centroid_key, target",
    [
        pytest.param(12, 1, id="single_cell"),
        pytest.param(12, 5, id="small_territory"),
        pytest.param(12, 13, id="large_territory"),
        pytest.param(0, 6, id="corner_centroid"),
        pytest.param(10, 6, id="edge_centroid"),
    ],
)
def test_thermal_territory_none_matches_bfs(
    territory_grid, centroid_key: int, target: int
) -> None:
    """Passing no suitability reproduces breadth-first territory growth exactly.

    The short-circuit for ``suitability=None`` delegates straight to
    :func:`bfs_territory`, so the two must be identical for every centroid and
    target, including at the grid edges and corners.
    """
    from virtual_ecosystem.models.animal.scaling_functions import (
        bfs_territory,
        thermal_territory,
    )

    expected = bfs_territory(centroid_key, target, territory_grid)
    result = thermal_territory(centroid_key, target, territory_grid, None)

    assert result == expected


@pytest.mark.parametrize(
    "centroid_key, target",
    [
        pytest.param(12, 0, id="zero_target"),
        pytest.param(12, 1, id="single_cell"),
        pytest.param(12, 5, id="small_territory"),
        pytest.param(12, 13, id="large_territory"),
        pytest.param(12, 25, id="whole_grid"),
        pytest.param(0, 6, id="corner_centroid"),
        pytest.param(10, 6, id="edge_centroid"),
    ],
)
def test_thermal_territory_uniform_matches_bfs(
    territory_grid, centroid_key: int, target: int
) -> None:
    """Uniform suitability reproduces breadth-first territory growth exactly.

    This is the key regression guard on the priority queue itself: with all cells
    equally suitable, the monotonic tiebreak makes the heap pop in insertion order,
    degenerating to FIFO. Any divergence means the frontier ordering or the
    claim-on-pop logic has broken, independently of the None short-circuit.

    The ``zero_target`` case pins the degenerate behaviour, where both functions
    return the centroid alone.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.scaling_functions import (
        bfs_territory,
        thermal_territory,
    )

    uniform = np.full(territory_grid.n_cells, 0.5)

    expected = bfs_territory(centroid_key, target, territory_grid)
    result = thermal_territory(centroid_key, target, territory_grid, uniform)

    assert result == expected


def test_thermal_territory_prefers_suitable_cells_over_bfs(territory_grid) -> None:
    """A suitability-aware territory is thermally better than a breadth-first one.

    Compared against :func:`bfs_territory` from the same centroid and with the same
    target, greedy growth must yield a territory whose mean suitability is strictly
    higher when suitability varies across the neighbourhood.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.scaling_functions import (
        bfs_territory,
        thermal_territory,
    )

    suitability = np.tile(np.arange(5) / 10.0, 5)

    thermal = thermal_territory(12, 6, territory_grid, suitability)
    breadth_first = bfs_territory(12, 6, territory_grid)

    assert suitability[thermal].mean() > suitability[breadth_first].mean()


@pytest.mark.parametrize(
    "centroid_key, target",
    [
        pytest.param(12, 4, id="central"),
        pytest.param(12, 10, id="central_large"),
        pytest.param(0, 6, id="corner"),
        pytest.param(24, 6, id="far_corner"),
        pytest.param(10, 6, id="edge"),
    ],
)
def test_thermal_territory_structural_invariants(
    territory_grid, centroid_key: int, target: int
) -> None:
    """Territories are contiguous, centroid-anchored, in bounds and the right size.

    These hold regardless of the suitability surface: greedy growth must never
    produce a disconnected territory, drop the centroid, wrap around a grid edge,
    or claim a cell twice.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.scaling_functions import thermal_territory

    rng = np.random.default_rng(7)
    suitability = rng.random(territory_grid.n_cells)

    result = thermal_territory(centroid_key, target, territory_grid, suitability)

    assert result[0] == centroid_key
    assert len(result) == target
    assert len(result) == len(set(result))
    assert all(0 <= key < territory_grid.n_cells for key in result)
    assert _is_contiguous(result, territory_grid)


def test_thermal_territory_invariant_under_monotonic_transform(
    territory_grid,
) -> None:
    """Growth depends on the ordering of suitability, not its magnitudes.

    Selection is greedy, so any strictly increasing transform of the suitability
    surface leaves the cell ordering and therefore the territory unchanged. This is
    why the dispersal exponent and floor constants are not applied to territory
    construction.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.scaling_functions import thermal_territory

    rng = np.random.default_rng(11)
    suitability = rng.random(territory_grid.n_cells)

    plain = thermal_territory(12, 8, territory_grid, suitability)
    transformed = thermal_territory(12, 8, territory_grid, suitability**3)

    assert plain == transformed


def test_thermal_territory_all_lethal_still_grows(territory_grid) -> None:
    """A territory is still built when every cell is entirely unsuitable.

    Zero suitability everywhere is a valid surface, not an error: the cohort has to
    occupy somewhere. With no ordering signal the result degenerates to
    breadth-first growth.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.scaling_functions import (
        bfs_territory,
        thermal_territory,
    )

    lethal = np.zeros(territory_grid.n_cells)

    result = thermal_territory(12, 6, territory_grid, lethal)

    assert result == bfs_territory(12, 6, territory_grid)


def test_thermal_territory_on_hexagonal_grid() -> None:
    """Territory growth works unchanged on a hexagonal grid.

    Both territory functions read adjacency from ``grid.neighbours`` rather than
    square-grid row and column arithmetic, so a hex grid needs no special handling.
    Uniform suitability must still reproduce breadth-first growth, and a random
    surface must still grow contiguously, with each new cell adjacent to one
    already claimed.
    """
    import numpy as np

    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.models.animal.scaling_functions import (
        bfs_territory,
        thermal_territory,
    )

    grid = Grid(grid_type="hexagon", cell_area=100.0, cell_nx=5, cell_ny=5)
    grid.set_closest_neighbours()

    uniform = np.full(grid.n_cells, 0.5)
    assert thermal_territory(12, 7, grid, uniform) == bfs_territory(12, 7, grid)

    rng = np.random.default_rng(3)
    result = thermal_territory(12, 10, grid, rng.random(grid.n_cells))

    assert result[0] == 12
    assert len(result) == len(set(result)) == 10
    for i, cell in enumerate(result[1:], start=1):
        claimed = set(result[:i])
        assert claimed & set(grid.neighbours[cell].tolist())


def test_theta_opt_i_madingley_distribution():
    """Test that default parameters reproduce Madingley's theta distribution.

    Madingley draws theta = max(0.01, Normal(0.1, 0.02)). With 10,000 draws the
    standard error of the mean is about 0.0002, so rel=0.01 is about five standard
    errors. Clipping at 0.01 sits 4.5 SD below the mean and barely shifts it.
    """
    import numpy as np

    from virtual_ecosystem.models.animal.model_config import AnimalConstants
    from virtual_ecosystem.models.animal.scaling_functions import theta_opt_i

    constants = AnimalConstants()
    rng = np.random.default_rng(42)

    draws = np.array(
        [
            theta_opt_i(
                constants.theta_opt_min_f,
                constants.theta_opt_f,
                constants.sigma_opt_f,
                rng,
            )
            for _ in range(10_000)
        ]
    )

    assert draws.mean() == pytest.approx(0.1, rel=0.01, abs=0.0)
    assert draws.std() == pytest.approx(0.02, rel=0.03, abs=0.0)
    assert draws.min() >= 0.01


def test_theta_opt_i_reproducible_with_seed():
    """Test that two generators with the same seed give identical theta draws."""
    import numpy as np

    from virtual_ecosystem.models.animal.scaling_functions import theta_opt_i

    rng_a = np.random.default_rng(123)
    rng_b = np.random.default_rng(123)

    draws_a = [theta_opt_i(0.01, 0.1, 0.02, rng_a) for _ in range(20)]
    draws_b = [theta_opt_i(0.01, 0.1, 0.02, rng_b) for _ in range(20)]

    assert draws_a == draws_b
