import time

import pytest
from pyproj import Transformer

from wasl.graph import load_candidates, load_network, nearest_node
from wasl.synthetic import build_city, write_contract_files


@pytest.fixture(scope="session")
def city():
    # Session scope: built once for the whole test run (it's read-only data).
    return build_city()


@pytest.fixture(scope="session")
def contract_dir(city, tmp_path_factory):
    # Write the synthetic city as real contract files, so tests go through the loader.
    d = tmp_path_factory.mktemp("processed")
    write_contract_files(city, d)
    return d


@pytest.fixture(scope="session")
def net(contract_dir):
    return load_network(contract_dir)


@pytest.fixture(scope="session")
def candidates(contract_dir):
    return load_candidates(contract_dir)


def node_at(net, dx, dy):
    """Node index at (dx, dy) meters from the station (the synthetic layout's coordinates)."""
    sx, sy = net.xy[net.station]
    i = nearest_node(net, sx + dx, sy + dy)
    assert abs(net.xy[i][0] - sx - dx) < 1 and abs(net.xy[i][1] - sy - dy) < 1
    return i


def edge_between(net, a, b, crossing_type=None):
    """Edge index joining node indices a and b (pick by crossing_type if there are parallels)."""
    hits = [k for k in range(net.n_edges) if {net.u[k], net.v[k]} == {a, b}
            and (crossing_type is None or net.crossing_type[k] == crossing_type)]
    assert len(hits) == 1
    return hits[0]


_TO_WGS = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)


def wgs_at(net, dx, dy):
    """[lon, lat] of the point (dx, dy) meters from the station, for building test candidates."""
    sx, sy = net.xy[net.station]
    return list(_TO_WGS.transform(sx + dx, sy + dy))


@pytest.fixture(scope="session")
def buildings(contract_dir):
    # Read back from the GeoPackage, so null compound_ids arrive as they really will.
    import geopandas as gpd
    return gpd.read_file(contract_dir / "buildings_3d.gpkg")


@pytest.fixture(scope="session")
def model(net, candidates):
    from wasl.graph import CostModel
    return CostModel(net, candidates=candidates)


@pytest.fixture(scope="session")
def assignment(net, buildings):
    from wasl.demand import assign_buildings
    return assign_buildings(net, buildings)


def time_ms(fn, repeats, batches=5):
    """Best batch average, like timeit: laptop CPUs throttle mid-run, so the mean lies."""
    fn()                                                  # warm the caches
    best = float("inf")
    for _ in range(batches):
        start = time.perf_counter()
        for _ in range(repeats):
            fn()
        best = min(best, (time.perf_counter() - start) / repeats * 1000)
    return best
