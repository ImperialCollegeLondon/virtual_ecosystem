"""Testing of the ``array_resources`` module."""

from __future__ import annotations

from itertools import chain
from types import SimpleNamespace

import numpy as np
import pytest
from xarray import DataArray


def test_proof_of_concept_workflow():
    """Run a simple proof of concept of array resources."""

    from virtual_ecosystem.core.data import Data
    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.core.variables import VariableMetadata
    from virtual_ecosystem.models.animal.animal_traits import (
        DietType,
        VerticalOccupancy,
    )
    from virtual_ecosystem.models.animal.array_resources import (
        ArrayResource,
        ArrayResourceDefinition,
    )

    # Create a Data object
    grid = Grid(cell_nx=3, cell_ny=4)
    data = Data(grid=grid)

    # Modify the known_variables to allow some test variables
    for v in (
        "leaf_mass",
        "leaf_mass_consumed",
        "subcanopy_mass",
        "subcanopy_mass_consumed",
    ):
        data.known_variables[v] = VariableMetadata(
            name=v, description="", unit="", variable_type="float", axis=["spatial"]
        )

    # Define variables containing CNP masses in 20:2:1 ratio for a leaf mass resource
    # with 3 PFTs and a subcanopy vegetation mass with only cell id.
    cell_ids = np.arange(data.grid.n_cells)
    pfts = np.array(["pioneer", "canopy", "emergent"])
    elements = np.array(["C", "N", "P"])

    leaf_mass = DataArray(
        np.ones((data.grid.n_cells, pfts.size, elements.size)),
        dims=("cell_id", "pft", "element"),
        coords=dict(
            cell_id=cell_ids,
            pft=pfts,
            element=elements,
        ),
    ) * DataArray([20, 2, 1], dims="element", coords=dict(element=elements))

    subcanopy_mass = leaf_mass.sel(pft="pioneer").drop_vars("pft")

    data.add_from_dict(
        dict(
            leaf_mass=leaf_mass,
            subcanopy_mass=subcanopy_mass,
        )
    )

    # Define the array resources in the model source
    array_resource_definitions = [
        ArrayResourceDefinition(
            pool_array="leaf_mass",
            consumed_array="leaf_mass_consumed",
            vertical_occupancy=VerticalOccupancy.CANOPY,
            diet_type=DietType.HERBIVORE,
            partition_by_pft=True,
        ),
        ArrayResourceDefinition(
            pool_array="subcanopy_mass",
            consumed_array="subcanopy_mass_consumed",
            diet_type=DietType.HERBIVORE,
            vertical_occupancy=VerticalOccupancy.GROUND,
        ),
    ]

    # At run time, create the ArrayResource instances for each definition
    array_resources = [
        ArrayResource(definition=defn, grid=grid, data=data)
        for defn in array_resource_definitions
    ]

    # The consumed mass arrays should have been created
    assert "leaf_mass_consumed" in data
    assert "subcanopy_mass_consumed" in data

    # Get the resource pools from each resource and collapse into a flat list of
    # resource pools
    resource_pools = list(
        chain.from_iterable([res.get_pools(data=data) for res in array_resources])
    )

    assert len(resource_pools) == 4

    # Faked consumer namespace and hence a list of four consumers
    consumer = SimpleNamespace(
        functional_group=SimpleNamespace(
            mechanical_efficiency=0.9, conversion_efficiency=0.6
        )
    )

    consumers = [consumer] * 4

    rng = np.random.default_rng()

    # Starting an update, need to set the pool resources:
    for pool in resource_pools:
        pool.set_resources()

    # Testing consumption - running within an update
    for cell_id in np.arange(12):
        # Get the cell level resource for this cell from each array resource
        cell_resources = [res_pool[cell_id] for res_pool in resource_pools]

        # All consumers feed on all four resources
        for herbivore in consumers:
            for resource in cell_resources:
                resource.get_eaten(consumed_mass=rng.random(), consumer=herbivore)

    # After the loop finishes all ArrayResource instances must have non-zero consumed
    # mass.
    for res_pool in resource_pools:
        assert np.all(np.greater(res_pool.consumed_total_mass, 0))

    # The consumed mass arrays should all be zero still

    assert np.allclose(data["leaf_mass_consumed"], 0)
    assert np.allclose(data["subcanopy_mass_consumed"], 0)

    # Now use write_consumption to push the consumption value out to the Data object.
    # Note that the PFT specific resources are writing to different parts of the same
    # data array.
    for res_pool in resource_pools:
        res_pool.write_consumption()

    # The consumed masses in data should now be > 0.
    assert np.all(np.greater(data["leaf_mass_consumed"], 0))
    assert np.all(np.greater(data["subcanopy_mass_consumed"], 0))

    # And then, before starting the next loop:

    for res_pool in resource_pools:
        res_pool.set_resources()

    # The consumed masses in pool should now be > 0.
    # TODO - do we need to set consumed mass in data to zero? It will just be
    #        overwritten but the next write_consumption.
    for res_pool in resource_pools:
        assert np.allclose(res_pool.consumed_total_mass, 0)


def test_array_resources_each_map_to_one_array_foraging_channel() -> None:
    """Test every array resource is foraged through exactly one foraging channel.

    forage_cohort splits array resources between channels with a bitwise test against
    each channel mask. A resource whose diet type overlaps two masks would land in two
    lists and be foraged twice per timestep, and one overlapping none, or only a
    channel that does not draw on array resources, would be fetched by
    get_array_resources and then silently never foraged.
    """
    from virtual_ecosystem.models.animal.animal_traits import FORAGING_CHANNELS
    from virtual_ecosystem.models.animal.array_resources import ARRAY_RESOURCES

    # The channels forage_cohort routes array resources to.
    array_channels = {"herbivory", "detritivory", "fruiting_fungivory"}

    for definition in ARRAY_RESOURCES:
        matched = {
            channel
            for channel, mask in FORAGING_CHANNELS.items()
            if definition.diet_type & mask
        }

        assert len(matched) == 1, (
            f"{definition.pool_array} ({definition.diet_type}) matches "
            f"{len(matched)} foraging channels: {sorted(matched)}"
        )
        assert matched <= array_channels, (
            f"{definition.pool_array} ({definition.diet_type}) is routed to "
            f"{matched.pop()}, which forage_cohort does not forage array resources "
            "through"
        )


STOCKS = np.array(
    [
        [20.0, 2.0, 1.0],
        [6.0, 0.4, 0.15],
        [3.5, 0.3, 0.05],
    ]
)
"""Start-of-step C, N and P masses [kg] by cell for the test resource pools."""

MECHANICAL_EFFICIENCY = 0.9
"""Mechanical efficiency of the fake consumer in the test resource pools."""


@pytest.fixture
def consumer():
    """A minimal consumer providing the mechanical efficiency used by get_eaten."""

    return SimpleNamespace(
        functional_group=SimpleNamespace(mechanical_efficiency=MECHANICAL_EFFICIENCY)
    )


@pytest.fixture
def make_pool():
    """Factory returning a ResourcePool and its Data object for given stocks.

    The pool is built on a grid with one cell per row of ``stocks``. With
    ``partition_by_pft``, the stocks are placed in the second of two PFTs and the
    first PFT holds a different stock, so that writes to the wrong PFT are visible.
    """

    from virtual_ecosystem.core.data import Data
    from virtual_ecosystem.core.grid import Grid
    from virtual_ecosystem.core.variables import VariableMetadata
    from virtual_ecosystem.models.animal.animal_traits import (
        DietType,
        VerticalOccupancy,
    )
    from virtual_ecosystem.models.animal.array_resources import (
        ArrayResource,
        ArrayResourceDefinition,
    )

    def _make_pool(stocks: np.ndarray, partition_by_pft: bool = False):
        grid = Grid(cell_nx=stocks.shape[0], cell_ny=1)
        data = Data(grid=grid)
        for name in ("pool_cnp", "pool_cnp_consumed"):
            data.known_variables[name] = VariableMetadata(
                name=name, description="", unit="", variable_type="float", axis=[]
            )

        coords = dict(cell_id=np.arange(grid.n_cells), element=["C", "N", "P"])
        if partition_by_pft:
            values = np.stack([stocks[:, ::-1], stocks], axis=1)
            data["pool_cnp"] = DataArray(
                values,
                dims=("cell_id", "pft", "element"),
                coords=coords | dict(pft=["first", "second"]),
            )
        else:
            data["pool_cnp"] = DataArray(
                stocks.copy(), dims=("cell_id", "element"), coords=coords
            )

        resource = ArrayResource(
            definition=ArrayResourceDefinition(
                pool_array="pool_cnp",
                consumed_array="pool_cnp_consumed",
                vertical_occupancy=VerticalOccupancy.GROUND,
                diet_type=DietType.FOLIAGE,
                partition_by_pft=partition_by_pft,
            ),
            grid=grid,
            data=data,
        )
        pools = resource.get_pools(data=data)
        return pools[-1], data

    return _make_pool


def consumed_array(data, partition_by_pft: bool) -> np.ndarray:
    """Return the consumed masses written for the test pool, by cell and element."""

    if partition_by_pft:
        return data["pool_cnp_consumed"].sel(pft="second").to_numpy()
    return data["pool_cnp_consumed"].to_numpy()


def expected_eaten(take: float, stock: np.ndarray):
    """Expected ingested and waste CNP for a take from a stock, split by its ratios."""

    ratios = stock / stock.sum()
    ingested = take * MECHANICAL_EFFICIENCY
    waste = take - ingested
    return ratios * ingested, ratios * waste


@pytest.mark.parametrize("partition_by_pft", [False, True])
@pytest.mark.parametrize("request_fraction", [0.25, 1.0, 1.5])
def test_single_consumer_per_cell(
    make_pool, consumer, partition_by_pft, request_fraction
):
    """With one consumer per cell, intake and written consumption are unchanged.

    The take is the request capped at the stock, split by the stock's elemental
    ratios, and write_consumption writes the take split by the same ratios.
    """

    pool, data = make_pool(STOCKS, partition_by_pft=partition_by_pft)
    pool.set_resources()

    takes = np.empty(STOCKS.shape[0])
    for cell_id, stock in enumerate(STOCKS):
        cell_resource = pool[cell_id]
        assert cell_resource.mass_current == pytest.approx(
            stock.sum(), rel=1e-12, abs=0.0
        )

        request = request_fraction * stock.sum()
        ingested, waste, lignin = cell_resource.get_eaten(request, consumer)

        takes[cell_id] = min(request, stock.sum())
        exp_ingested, exp_waste = expected_eaten(takes[cell_id], stock)
        assert [ingested[el] for el in "CNP"] == pytest.approx(
            exp_ingested, rel=1e-12, abs=0.0
        )
        assert [waste[el] for el in "CNP"] == pytest.approx(
            exp_waste, rel=1e-12, abs=0.0
        )
        assert lignin == 0.0

    pool.write_consumption()

    expected_consumed = STOCKS * (takes / STOCKS.sum(axis=1))[:, None]
    assert consumed_array(data, partition_by_pft) == pytest.approx(
        expected_consumed, rel=1e-12, abs=0.0
    )


@pytest.mark.parametrize("cell_id", [0, 1, 2])
@pytest.mark.parametrize(
    "request_fractions",
    [
        pytest.param([0.3, 0.3, 0.3], id="below_remaining"),
        pytest.param([0.4, 1.0, 0.5], id="at_remaining"),
        pytest.param([0.25, 3.0, 0.5], id="above_remaining"),
        pytest.param([2.0, 0.5], id="first_above_stock"),
    ],
)
def test_sequential_consumers_deplete_cell(
    make_pool, consumer, cell_id, request_fractions
):
    """Each consumer in a cell gets at most what earlier consumers left.

    Requests are given as fractions of the mass remaining before each consumer, so
    that they fall below, at or above it. Each consumer must be offered the stock
    minus earlier takes, and get min(request, remaining), split by the stock's
    elemental ratios.
    """

    pool, _ = make_pool(STOCKS)
    pool.set_resources()

    stock = STOCKS[cell_id]
    earlier_takes = 0.0
    for fraction in request_fractions:
        remaining = stock.sum() - earlier_takes
        cell_resource = pool[cell_id]
        assert cell_resource.mass_current == pytest.approx(
            remaining, rel=1e-12, abs=1e-12
        )

        request = fraction * remaining
        ingested, waste, _ = cell_resource.get_eaten(request, consumer)

        take = min(request, remaining)
        exp_ingested, exp_waste = expected_eaten(take, stock)
        assert [ingested[el] for el in "CNP"] == pytest.approx(
            exp_ingested, rel=1e-12, abs=1e-12
        )
        assert [waste[el] for el in "CNP"] == pytest.approx(
            exp_waste, rel=1e-12, abs=1e-12
        )
        earlier_takes += take

    assert pool.consumed_total_mass[cell_id] == pytest.approx(
        earlier_takes, rel=1e-12, abs=0.0
    )


@pytest.mark.parametrize("partition_by_pft", [False, True])
@pytest.mark.parametrize(
    "n_consumers, request_fraction",
    [
        pytest.param(3, 0.2, id="under_demand"),
        pytest.param(5, 0.2, id="exact_demand"),
        pytest.param(5, 0.45, id="over_demand"),
        pytest.param(7, 1e6, id="extreme_demand"),
    ],
)
def test_consumption_conserves_mass(
    make_pool, consumer, partition_by_pft, n_consumers, request_fraction
):
    """Written consumption is the sum of actual takes and never exceeds the stock.

    Every consumer requests a fixed fraction of the start-of-step stock, so the
    combined demand can be below, equal to or above the stock.
    """

    pool, data = make_pool(STOCKS, partition_by_pft=partition_by_pft)
    pool.set_resources()

    takes = np.zeros(STOCKS.shape[0])
    for cell_id, stock in enumerate(STOCKS):
        for _ in range(n_consumers):
            ingested, waste, _ = pool[cell_id].get_eaten(
                request_fraction * stock.sum(), consumer
            )
            takes[cell_id] += sum(ingested.values()) + sum(waste.values())

    pool.write_consumption()
    consumed = consumed_array(data, partition_by_pft)

    # Written consumption equals the sum of the actual takes, split by stock ratios.
    expected_consumed = STOCKS * (takes / STOCKS.sum(axis=1))[:, None]
    assert consumed == pytest.approx(expected_consumed, rel=1e-12, abs=1e-12)

    # Consumption never exceeds the stock, and the stock left is non-negative, in
    # every cell and element.
    assert np.all(consumed.sum(axis=1) <= STOCKS.sum(axis=1))
    assert np.all(STOCKS - consumed >= 0.0)
    assert np.all(consumed >= 0.0)


@pytest.mark.parametrize("eaten_cell", [0, 1, 2])
def test_consumption_does_not_affect_other_cells(make_pool, consumer, eaten_cell):
    """Eating a cell's whole stock leaves the other cells' stocks on offer."""

    pool, _ = make_pool(STOCKS)
    pool.set_resources()

    pool[eaten_cell].get_eaten(STOCKS[eaten_cell].sum() * 2, consumer)
    assert pool[eaten_cell].mass_current == 0.0

    for cell_id, stock in enumerate(STOCKS):
        if cell_id == eaten_cell:
            continue
        cell_resource = pool[cell_id]
        assert cell_resource.mass_current == pytest.approx(
            stock.sum(), rel=1e-12, abs=0.0
        )
        assert cell_resource.elemental_mass_ratios == pytest.approx(
            stock / stock.sum(), rel=1e-12, abs=0.0
        )


def test_set_resources_restores_full_stock(make_pool, consumer):
    """After a step's consumption, set_resources offers the full stock again."""

    pool, _ = make_pool(STOCKS)
    pool.set_resources()

    for cell_id, stock in enumerate(STOCKS):
        pool[cell_id].get_eaten(stock.sum() * 0.75, consumer)
        pool[cell_id].get_eaten(stock.sum() * 0.75, consumer)
    pool.write_consumption()

    pool.set_resources()

    assert np.all(pool.consumed_total_mass == 0.0)
    for cell_id, stock in enumerate(STOCKS):
        assert pool[cell_id].mass_current == pytest.approx(
            stock.sum(), rel=1e-12, abs=0.0
        )


@pytest.mark.parametrize(
    "case",
    [
        pytest.param("zero_stock", id="zero_stock"),
        pytest.param("fully_eaten", id="fully_eaten"),
    ],
)
def test_empty_cell_gives_zero_intake(make_pool, consumer, case):
    """An empty cell gives zero intake and finite values without any division error.

    A cell is empty either because its stock is zero or because earlier consumers in
    the step ate all of it. Floating point errors are raised rather than warned, so a
    division by zero anywhere in the path fails the test.
    """

    stocks = STOCKS.copy()
    if case == "zero_stock":
        stocks[1] = 0.0

    pool, data = make_pool(stocks)

    with np.errstate(all="raise"):
        pool.set_resources()
        if case == "fully_eaten":
            pool[1].get_eaten(stocks[1].sum() * 2, consumer)

        cell_resource = pool[1]
        assert cell_resource.mass_current == 0.0
        assert np.all(np.isfinite(cell_resource.elemental_mass_ratios))

        ingested, waste, _ = cell_resource.get_eaten(1.0, consumer)
        assert all(v == 0.0 for v in ingested.values())
        assert all(v == 0.0 for v in waste.values())

        pool.write_consumption()

    consumed = consumed_array(data, partition_by_pft=False)
    assert np.all(np.isfinite(consumed))
    assert consumed[1] == pytest.approx(stocks[1], rel=1e-12, abs=0.0)


def test_cohort_forages_nothing_from_depleted_cell(
    make_pool, consumer, herbivore_cohort_instance
):
    """A cohort foraging on a fully eaten cell gains nothing, without errors.

    This runs the cell resource through the cohort's foraging path, where the
    functional response divides by the resource's available mass.
    """

    pool, _ = make_pool(STOCKS)
    pool.set_resources()
    pool[0].get_eaten(STOCKS[0].sum(), consumer)

    gain, unassimilated = herbivore_cohort_instance.forage_resource_list(
        resources=[pool[0]], adjusted_dt=30.0, resource_kind="test"
    )

    assert all(v == 0.0 for v in gain.values())
    assert all(v == 0.0 for v in unassimilated.values())
    assert pool.consumed_total_mass[0] == STOCKS[0].sum()


def test_rounding_in_final_take_cannot_exceed_stock(make_pool, consumer):
    """Rounding in the last take from a cell cannot push consumption over the stock.

    With this stock, a take of 10% followed by a take of everything left adds up to
    slightly more than the stock in floating point. write_consumption caps the
    consumed fraction at one, so the written consumption equals the stock exactly.
    """

    stocks = np.array([[0.1, 0.1, 0.3]])
    pool, data = make_pool(stocks)
    pool.set_resources()

    pool[0].get_eaten(0.1 * stocks[0].sum(), consumer)
    pool[0].get_eaten(stocks[0].sum(), consumer)
    pool.write_consumption()

    # The recorded total is over the stock by rounding only.
    assert pool.consumed_total_mass[0] == pytest.approx(
        stocks[0].sum(), rel=1e-12, abs=0.0
    )
    consumed = consumed_array(data, partition_by_pft=False)
    assert np.all(stocks - consumed >= 0.0)
    assert consumed == pytest.approx(stocks, rel=1e-12, abs=0.0)
