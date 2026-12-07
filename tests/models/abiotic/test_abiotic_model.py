"""Test module for abiotic.abiotic_model.py."""

from contextlib import nullcontext as does_not_raise
from logging import ERROR, INFO
from unittest.mock import patch

import numpy as np
import pytest
import xarray as xr
from xarray import DataArray

from tests.conftest import log_check
from virtual_ecosystem.core.exceptions import ConfigurationError

REQUIRED_INIT_VAR_CHECKS = (
    (INFO, "abiotic model: required initial data variables checked"),
)

SETUP_MANIPULATIONS = (
    (INFO, "Adding data array for 'vapour_pressure_deficit_ref'"),
    (INFO, "Adding data array for 'vapour_pressure_ref'"),
    (INFO, "Adding data array for 'air_temperature'"),
    (INFO, "Adding data array for 'relative_humidity'"),
    (INFO, "Adding data array for 'vapour_pressure_deficit'"),
    (INFO, "Adding data array for 'wind_speed'"),
    (INFO, "Adding data array for 'vapour_pressure'"),
    (INFO, "Adding data array for 'atmospheric_pressure'"),
    (INFO, "Adding data array for 'atmospheric_co2'"),
    (INFO, "Adding data array for 'soil_temperature'"),
    (INFO, "Adding data array for 'canopy_temperature'"),
    (INFO, "Adding data array for 'diurnal_temperature_range'"),
    (INFO, "Adding data array for 'net_radiation'"),
    (INFO, "Adding data array for 'sensible_heat_flux'"),
    (INFO, "Adding data array for 'latent_heat_flux'"),
    (INFO, "Adding data array for 'longwave_emission'"),
    (INFO, "Adding data array for 'absorbed_longwave_radiation'"),
    (INFO, "Adding data array for 'ground_heat_flux'"),
)


@pytest.fixture
def fixture_abiotic_init_data(dummy_climate_data):
    """Returns a reduced dataset suitable for initialising an Abiotic Model."""
    from virtual_ecosystem.core.data import Data
    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    # Reduce to data to initialise model
    init_data = Data(grid=dummy_climate_data.grid)
    for var in AbioticModel.vars_required_for_init:
        init_data[var] = dummy_climate_data.data[var]

    return init_data


@pytest.fixture
def fixture_abiotic_init_data_cold(dummy_cold_climate_data):
    """Returns a reduced dataset suitable for initialising Abiotic Model below 0°C."""
    from virtual_ecosystem.core.data import Data
    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    # Reduce to data to initialise model
    init_data = Data(grid=dummy_cold_climate_data.grid)
    for var in AbioticModel.vars_required_for_init:
        init_data[var] = dummy_cold_climate_data.data[var]

    return init_data


def test_abiotic_model_initialization(
    caplog,
    fixture_abiotic_init_data,
    fixture_core_components,
    fixture_abiotic_constants,
):
    """Test `AbioticModel` initialization."""
    from virtual_ecosystem.core.base_model import BaseModel
    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    # Initialize model
    model = AbioticModel(
        data=fixture_abiotic_init_data,
        core_components=fixture_core_components,
        model_constants=fixture_abiotic_constants,
        latitude=0.0,
    )

    # In cases where it passes then checks that the object has the right properties
    assert isinstance(model, BaseModel)
    assert model.model_name == "abiotic"
    assert str(model) == "A abiotic model instance"
    assert repr(model) == "AbioticModel(update_interval=1209600 seconds)"

    # Final check that expected logging entries are produced
    log_check(
        caplog,
        expected_log=REQUIRED_INIT_VAR_CHECKS + SETUP_MANIPULATIONS,
    )


def test_abiotic_model_initialization_no_data(
    caplog, fixture_core_components, fixture_abiotic_constants
):
    """Test `AbioticModel` initialization with no data."""

    from virtual_ecosystem.core.data import Data
    from virtual_ecosystem.core.exceptions import InitialisationError
    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    with pytest.raises(InitialisationError):
        # Make four cell grid
        grid = Grid(cell_nx=4, cell_ny=1)
        empty_data = Data(grid)

        # Try and initialise model with empty data object
        _ = AbioticModel(
            empty_data,
            core_components=fixture_core_components,
            model_constants=fixture_abiotic_constants,
            latitude=0.0,
        )

    # Final check that expected logging entries are produced
    log_check(
        caplog,
        expected_log=(
            (
                ERROR,
                "abiotic model: input data is missing "
                "required initialisation variables:",
            ),
            (ERROR, "abiotic model: Problems with initial model data: check log."),
        ),
        match_message_start=True,
    )


@pytest.mark.parametrize(
    "cfg_string, raises, expected_log_entries",
    [
        pytest.param(
            (
                "[core]\n[core.grid]\ncell_nx = 2\ncell_ny = 2\n"
                "[core.timing]\nupdate_interval = '12 hours'\n[abiotic]\n"
            ),
            does_not_raise(),
            (
                (
                    INFO,
                    "Information required to initialise the abiotic model successfully "
                    "extracted.",
                ),
                *REQUIRED_INIT_VAR_CHECKS + SETUP_MANIPULATIONS,
            ),
            id="default_config",
        ),
        pytest.param(
            (
                "[core]\n[core.grid]\ncell_nx = 2\ncell_ny = 2\n"
                "[core.timing]\nupdate_interval = '12 hours'\n"
                "[abiotic.constants]\nzero_plane_scaling_parameter = 0.05\n"
            ),
            does_not_raise(),
            (
                (
                    INFO,
                    "Information required to initialise the abiotic model successfully "
                    "extracted.",
                ),
                *REQUIRED_INIT_VAR_CHECKS + SETUP_MANIPULATIONS,
            ),
            id="modified_config_correct",
        ),
        pytest.param(
            (
                "[core]\n[core.grid]\ncell_nx = 2\ncell_ny = 2\n"
                "[core.timing]\nupdate_interval = '1 year'\n[abiotic]\n"
            ),
            pytest.raises(ConfigurationError),
            (
                (
                    INFO,
                    "Information required to initialise the abiotic model "
                    "successfully extracted.",
                ),
                *REQUIRED_INIT_VAR_CHECKS,
                (
                    ERROR,
                    "The update interval is slower than the abiotic upper "
                    "bound of 1 month.",
                ),
            ),
            id="time interval out of bounds",
        ),
    ],
)
def test_generate_abiotic_model(
    caplog,
    fixture_abiotic_init_data,
    cfg_string,
    raises,
    expected_log_entries,
):
    """Test that the function to initialise the abiotic model behaves as expected."""

    from virtual_ecosystem.core.config_builder import (
        ConfigurationLoader,
        generate_configuration,
    )
    from virtual_ecosystem.core.core_components import CoreComponents
    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    config_data = ConfigurationLoader(cfg_strings=cfg_string)
    configuration = generate_configuration(config_data.data)
    core_components = CoreComponents(configuration.core)
    caplog.clear()

    with raises:
        AbioticModel.from_config(
            data=fixture_abiotic_init_data,
            configuration=configuration,
            core_components=core_components,
        )

    # Final check that expected logging entries are produced
    log_check(caplog, expected_log_entries)


def test_setup_and_update_abiotic_model(
    fixture_abiotic_init_data,
    dummy_climate_data,
    fixture_core_components,
):
    """Test that setup() and update() returns expected output in data object."""

    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    lyr_strct = fixture_core_components.layer_structure
    fixture_abiotic_init_data.data["relative_humidity_ref"].attrs["units"] = "%"

    # initialise model
    with xr.set_options(keep_attrs=True):
        model = AbioticModel(
            data=fixture_abiotic_init_data,
            core_components=fixture_core_components,
            latitude=0.0,
        )

    # check all variables are initialised in data object
    for var in model.vars_populated_by_init:
        assert var in model.data

    for var in ("vapour_pressure_ref", "vapour_pressure_deficit_ref"):
        assert model.data[var].attrs["unit"] == "kPa"
        assert "units" not in model.data[var].attrs

    # Test that VPD was calculated for all time steps
    xr.testing.assert_allclose(
        model.data.get_time_series("vapour_pressure_deficit_ref"),
        DataArray(
            np.array(
                [
                    [0.280251, 0.280251, 0.280251],
                    [0.535786, 0.535786, 0.535786],
                    [0.884816, 0.884816, 0.884816],
                    [1.341337, 1.341337, 1.341337],
                ]
            ),
            dims=["cell_id", "time_index"],
            coords={
                "cell_id": [0, 1, 2, 3],
                "time_index": [0, 1, 2],
            },
        ),
    )

    # Test that soil temperature was created correctly
    expected_soil_temp = lyr_strct.from_template()
    expected_soil_temp[lyr_strct.index_all_soil] = np.array(
        [
            [20.131051, 21.591324, 23.142502, 24.505557],
            [22.0, 22.5, 23.0, 24.0],
        ]
    )
    xr.testing.assert_allclose(model.data["soil_temperature"], expected_soil_temp)

    # Test that air temperature was interpolated correctly
    exp_air_temp = lyr_strct.from_template()
    exp_air_temp[lyr_strct.index_filled_atmosphere] = np.array(
        [
            [23.0, 24.0, 25.0, 26.0],
            [22.737281, 23.786638, 24.87785, np.nan],
            [21.039147, 22.270679, np.nan, np.nan],
            [18.463956, np.nan, np.nan, np.nan],
            [14.606371, 18.905246, 23.563744, 26.0],
        ]
    )
    xr.testing.assert_allclose(model.data["air_temperature"], exp_air_temp)

    # Test check fluxes initialise correctly
    for var in ["sensible_heat_flux", "latent_heat_flux"]:
        expected_vals = lyr_strct.from_template()
        expected_vals[lyr_strct.index_filled_canopy] = 0.001
        expected_vals[lyr_strct.index_surface_scalar] = 0.001
        expected_vals[lyr_strct.index_topsoil_scalar] = 0.001
        xr.testing.assert_allclose(model.data[var], expected_vals)

    # Add update data to the model data
    for var in model.vars_required_for_update:
        model.data[var] = dummy_climate_data.data[var]

    model.update(time_index=0)

    # Check that values for updated vars have changed
    vars_updated = (
        "air_temperature",
        "canopy_temperature",
        "soil_temperature",
        "vapour_pressure",
        "vapour_pressure_deficit",
        "relative_humidity",
        "wind_speed",
        "sensible_heat_flux",
        "latent_heat_flux",
        "ground_heat_flux",
        "density_air",
        "specific_heat_air",
        "latent_heat_vapourisation",
        "aerodynamic_resistance_canopy",
        "net_radiation",
        "longwave_emission",
        "diurnal_temperature_range",
        "condensation",
        "absorbed_longwave_radiation",
    )
    for var in vars_updated:
        assert np.all(model.data[var].shape == dummy_climate_data[var].shape)
        assert np.any(
            ~np.isclose(
                model.data[var].to_numpy(),
                dummy_climate_data[var].to_numpy(),
                equal_nan=True,
            )
        ), f"Expected {var} to change during the update"

    assert set(model.vars_updated).issubset(model.data.data.data_vars)
    for static_variable in (
        "wind_speed",
        "atmospheric_pressure",
        "atmospheric_co2",
        "absorbed_longwave_radiation",
    ):
        assert f"{static_variable}_hourly" not in model.vars_updated
        assert f"{static_variable}_hourly" not in model.data.data.data_vars
    for var in (name for name in model.vars_updated if name.endswith("_hourly")):
        hourly = model.data[var]
        assert hourly.dims[0] == "hour"
        assert hourly.sizes["hour"] == model.core_constants.hours_per_day
        np.testing.assert_array_equal(
            hourly["hour"],
            np.arange(model.core_constants.hours_per_day),
        )


def test_update_warns_for_fractional_days(
    fixture_abiotic_init_data,
    dummy_climate_data,
    fixture_core_components,
):
    """Test warning raised if days are not a whole number of days."""

    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    model = AbioticModel(
        data=fixture_abiotic_init_data,
        core_components=fixture_core_components,
        latitude=0.0,
    )

    model.model_timing.update_interval_seconds = 90000  # fractional day

    for var in model.vars_required_for_update:
        model.data[var] = dummy_climate_data.data[var]

    with patch(
        "virtual_ecosystem.models.abiotic.abiotic_model.LOGGER.warning"
    ) as mock_warn:
        model.update(time_index=0)

    messages = [call.args[0] for call in mock_warn.call_args_list]

    assert any("not a whole number of days" in msg for msg in messages)


def test_setup_and_update_abiotic_model_below_zero(
    fixture_abiotic_init_data_cold,
    dummy_cold_climate_data,
    fixture_core_components,
):
    """Test that abiotic model returns below zero values with below zero inputs.

    The standard dummy data is designed for tropical regions that never experience
    freezing temperatures. This test uses a modified set of dummy data that is designed
    to represent a cold climate with below zero temperatures and reduced vegetation.

    """

    from virtual_ecosystem.models.abiotic.abiotic_model import AbioticModel

    lyr_strct = fixture_core_components.layer_structure

    # initialise model
    model = AbioticModel(
        data=fixture_abiotic_init_data_cold,
        core_components=fixture_core_components,
        latitude=50.0,
    )

    # Test that soil temperature was created correctly
    np.testing.assert_allclose(
        model.data["soil_temperature"][-1],
        fixture_abiotic_init_data_cold["mean_annual_temperature"],
        rtol=1e-3,
        atol=1e-3,
    )

    # Test that air temperature was created correctly
    initial_air_temperature = np.asarray(model.data["air_temperature"]).copy()
    initial_soil_temperature = np.asarray(model.data["soil_temperature"]).copy()
    air_mask = np.isfinite(initial_air_temperature)
    assert np.all(initial_air_temperature[air_mask] < 0)

    # Add update data to the model data
    for var in model.vars_required_for_update:
        model.data[var] = dummy_cold_climate_data.data[var]

    model.update(time_index=0)

    # Test that soil temperature was updated
    soil_temp = np.asarray(model.data["soil_temperature"])
    soil_template = np.asarray(lyr_strct.from_template())

    assert soil_temp.shape == soil_template.shape

    soil_mask = np.asarray(lyr_strct.index_all_soil, dtype=bool)
    soil_values = soil_temp[soil_mask]

    # Soil temperature should only be populated in soil layers.
    assert np.all(np.isfinite(soil_values))
    assert np.all(np.isnan(soil_temp[~soil_mask]))

    # Cold-climate soil temperatures should remain within a plausible range and change.
    assert np.all((-20.0 <= soil_values) & (soil_values <= 5.0))
    assert np.any(soil_values < 0)
    assert not np.allclose(soil_values, initial_soil_temperature[soil_mask])

    # Air temperature should only be populated in filled atmosphere layers.
    air_temp = np.asarray(model.data["air_temperature"])
    air_values = air_temp[air_mask]
    assert np.all(np.isfinite(air_values))
    assert np.all(np.isnan(air_temp[~air_mask]))

    # Updated air temperatures should stay sub-zero and differ from initialization.
    assert np.all((-20.0 <= air_values) & (air_values < 0.0))
    assert not np.allclose(air_values, initial_air_temperature[air_mask])
