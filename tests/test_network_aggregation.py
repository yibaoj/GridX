from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow as pa
import pytest
from shapely.geometry import LineString, Point, box

from src.case.io import _read_network, _write_network
from src.case.model import CaseComponent, CaseNetwork
from src.case.network_aggregation import aggregate_network


def test_case_network_reads_arrow_list_columns(tmp_path):
    buses = gpd.GeoDataFrame(
        {"uid": ["a"], "voltage_levels_kv": pd.Series(
            [[500.0, 1000.0]], dtype=pd.ArrowDtype(pa.list_(pa.float64()))
        )},
        geometry=[Point(111, 30)], crs="EPSG:4326",
    )
    bus = CaseComponent(buses, pd.DataFrame(), pd.DataFrame())
    empty = CaseComponent(buses.iloc[:0], pd.DataFrame(), pd.DataFrame())
    network = CaseNetwork(bus, empty, empty, empty, pd.DataFrame())

    _write_network(network, tmp_path)

    assert _read_network(tmp_path).bus.data.voltage_levels_kv.iloc[0] == [500.0, 1000.0]


def test_city_network_keeps_parallel_capacity_voltage_ratio_and_membership(tmp_path):
    buses = gpd.GeoDataFrame(
        {"uid": ["a1", "a2", "b1", "d1", "d2"],
         "current_type": ["AC", "AC", "AC", "DC", "DC"],
         "voltage_kv": [500, 750, 500, 800, 600]},
        geometry=[Point(x, 30) for x in (111, 111.2, 112, 111.1, 112.1)],
        crs="EPSG:4326",
    )
    branches = gpd.GeoDataFrame(
        {"uid": ["a", "b", "internal", "dc"],
         "from_bus_uid": ["a1", "b1", "a1", "d1"], "to_bus_uid": ["b1", "a2", "a2", "d2"],
         "current_type": ["AC", "AC", "AC", "DC"], "voltage_kv": [500, 500, 500, 800],
         "length_km": [10.0, 10.0, 2.0, 20.0], "circuits": [1, 2, 1, 2]},
        geometry=[LineString([(111, 30), (112, 30)])] * 4, crs=buses.crs,
    )
    parameters = pd.DataFrame([
        (uid, name, value, unit)
        for uid in ("a", "b")
        for name, value, unit in (
            ("r_ohm_per_km", 0.1, "ohm/km"),
            ("x_ohm_per_km", 0.4, "ohm/km"),
            ("s_nom_mva_per_circuit", 500.0, "MVA/circuit"),
        )
    ] + [("dc", "p_nom_mw_per_circuit", 800.0, "MW/circuit")],
        columns=["uid", "name", "value", "unit"])
    empty_parameters = parameters.iloc[:0]
    empty = CaseComponent(branches.iloc[:0], empty_parameters, pd.DataFrame())
    network = CaseNetwork(
        CaseComponent(buses, empty_parameters, pd.DataFrame()),
        CaseComponent(branches, parameters, pd.DataFrame()), empty, empty,
        pd.DataFrame({"branch_uid": branches.uid, "spatial_uid": "original-cell"}),
    )
    cities = gpd.GeoDataFrame(
        {"uid": ["west", "east"], "level": "city"},
        geometry=[box(110, 29, 111.5, 31), box(111.5, 29, 113, 31)], crs=buses.crs,
    )
    mapped = SimpleNamespace(admin_spatial=cities)
    reduced, route = aggregate_network(network, mapped, {"abstract": "ADMIN", "aggregate_by": "city"},
                                       at="2025", metric_crs="EPSG:32649", project_root=tmp_path)
    assert len(reduced.bus.data) == 4
    assert route["a1"] == route["a2"] != route["d1"]
    assert reduced.bus.data.set_index("uid").voltage_kv.at[route["a1"]] == 750
    membership = reduced.branch.membership.set_index("source_uid")
    assert membership.at["a", "aggregate_uid"] == membership.at["b", "aggregate_uid"]
    assert pd.isna(membership.at["internal", "aggregate_uid"])
    assert membership.at["internal", "disposition"] == "internal"
    assert set(reduced.branch_mapping.source_branch_uid) == {"a", "b", "dc"}

    ac, dc = (reduced.branch.data.loc[reduced.branch.data.current_type.eq(kind)].iloc[0]
              for kind in ("AC", "DC"))
    assert ac.equivalent_transformer
    assert not dc.equivalent_transformer
    assert ac.s_nom == 1500
    assert dc.p_nom == 1600
    np.testing.assert_allclose([ac.r_pu, ac.x_pu], np.array([1.0, 4.0]) / (2 * 500 ** 2))
    assert np.isnan(ac.b_pu)


@pytest.mark.parametrize("method", ["mapping", "custom"])
def test_cell_network_configuration_modes(method, tmp_path):
    units = gpd.GeoDataFrame({"uid": ["unit"], "spatial_uid": ["unit"]},
                            geometry=[box(110, 29, 112, 31)], crs="EPSG:4326")
    buses = gpd.GeoDataFrame({"uid": ["a", "b"], "current_type": ["AC", "AC"], "voltage_kv": [750, 500]},
                             geometry=[Point(111, 30), Point(111.1, 30)], crs=units.crs)
    line_fields = ["uid", "from_bus_uid", "to_bus_uid", "current_type", "length_km", "voltage_kv", "circuits"]
    branches = gpd.GeoDataFrame(columns=line_fields, geometry=[], crs=buses.crs)
    parameters = pd.DataFrame(columns=["uid", "name", "value", "unit"])
    empty = CaseComponent(branches, parameters, pd.DataFrame())
    network = CaseNetwork(CaseComponent(buses, parameters, pd.DataFrame()), empty, empty, empty,
                          pd.DataFrame(columns=["branch_uid"]))
    path = tmp_path / "cells.geojson"
    units.to_file(path, driver="GeoJSON")
    reduced, _ = aggregate_network(
        network, SimpleNamespace(spatial=units),
        {"abstract": "cell", "aggregate_by": method, "custom_grid_file": path.name},
        at=None, metric_crs="EPSG:32649", project_root=tmp_path,
    )
    assert reduced.bus.data.uid.tolist() == [f"network:{method}:unit:ac"]
    assert reduced.branch.data.empty


def test_series_contraction_precedes_parallel_and_protects_attachments(tmp_path):
    from src.case.network_series import contract_series

    uids = ["west", "junction", "east", "attachment", "device", "station"]
    geometry = [Point(111, 30), Point(111.2, 30), Point(112, 30),
                Point(111.3, 30.1), Point(111.4, 30.2), Point(112, 30.1)]
    buses = gpd.GeoDataFrame(
        {"uid": uids, "current_type": "AC", "voltage_kv": 500,
         "subclass": ["station_bus", "junction_bus", "station_bus", "junction_bus",
                      "junction_bus", "station_bus"]},
        geometry=geometry, crs="EPSG:4326",
    )
    endpoints = [("west", "junction"), ("junction", "east"), ("west", "east"),
                 ("west", "attachment"), ("attachment", "device"), ("device", "east")]
    branch_ids = ["first", "second", "parallel", "inject1", "inject2", "inject3"]
    points = dict(zip(uids, geometry))
    branches = gpd.GeoDataFrame(
        {"uid": branch_ids, "from_bus_uid": [a for a, _ in endpoints],
         "to_bus_uid": [b for _, b in endpoints], "current_type": "AC", "voltage_kv": 500,
         "length_km": [10., 20., 30., 1., 1., 1.], "circuits": [2, 1, 1, 1, 1, 1]},
        geometry=[LineString([points[a], points[b]]) for a, b in endpoints], crs=buses.crs,
    )
    parameters = pd.DataFrame([
        (uid, name, value, unit)
        for uid, capacity in zip(branch_ids, [500., 700., 400., 10., 10., 10.])
        for name, value, unit in (
            ("r_ohm_per_km", 0.1, "ohm/km"),
            ("x_ohm_per_km", 0.3, "ohm/km"),
            ("s_nom_mva_per_circuit", capacity, "MVA/circuit"),
        )
    ], columns=["uid", "name", "value", "unit"])
    empty_parameters = parameters.iloc[:0]

    def component(data, params=empty_parameters):
        return CaseComponent(data, params, pd.DataFrame(
            {"source_uid": data.uid, "aggregate_uid": data.uid, "weight": 1.0}))

    transformer = branches.iloc[:1].assign(uid="transformer", from_bus_uid="device", to_bus_uid="station")
    network = CaseNetwork(
        component(buses), component(branches, parameters), component(transformer),
        component(branches.iloc[:0]), pd.DataFrame({"branch_uid": branches.uid}),
    )
    series = contract_series(network, {"attachment"})
    assert set(series.bus.data.uid) == set(uids) - {"junction"}
    assert set(series.branch.membership.source_uid) == set(branch_ids)
    assert series.bus.membership.set_index("source_uid").at["junction", "assignment"] == "series_junction"
    merged = series.branch.data.set_index("uid").loc["series:first"]
    assert merged.s_nom == 700
    np.testing.assert_allclose([merged.r_pu, merged.x_pu], np.array([3, 9]) / 500 ** 2)
    assert merged.length_km == 30

    cities = gpd.GeoDataFrame({"uid": ["W", "E"], "level": "city"},
                             geometry=[box(110, 29, 111.5, 31), box(111.5, 29, 113, 31)], crs=buses.crs)
    reduced, _ = aggregate_network(series, SimpleNamespace(admin_spatial=cities),
        {"abstract": "admin", "aggregate_by": "city"}, at="2025",
        metric_crs="EPSG:32649", project_root=tmp_path)
    corridor = reduced.branch.data.iloc[0]
    # Two 30 km paths and one 1 km crossing. Count the serial path's capacity once.
    assert corridor.s_nom == 1110
    np.testing.assert_allclose([corridor.r_pu, corridor.x_pu], np.array([0.1, 0.3]) / (1 + 2 / 30) / 500 ** 2)
    assert set(reduced.branch_mapping.source_branch_uid) == {"first", "second", "parallel", "inject3"}
