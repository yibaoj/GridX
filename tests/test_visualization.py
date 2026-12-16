"""Tests for shared plotting configuration and language behavior."""

import geopandas as gpd
import matplotlib.pyplot as plt
from shapely.geometry import box

from src.standard.plot import format_network_voltage, map_axes, network_style_sort_key
from src.visualization import resolve_plot_settings
from src.visualization.labels import class_label, text


def test_plot_settings_allow_language_and_inset_overrides() -> None:
    defaults = resolve_plot_settings()
    english = resolve_plot_settings(language="en", china_inset=False)

    assert defaults.language == "zh"
    assert defaults.china_inset is True
    assert english.language == "en"
    assert english.china_inset is False


def test_plot_labels_are_bilingual() -> None:
    assert class_label("wind", "zh") == "风电"
    assert class_label("wind", "en") == "Wind"
    assert text("total_capacity", "zh") == "总容量"
    assert text("total_capacity", "en") == "Total capacity"


def test_dc_voltage_labels_keep_numeric_sort_order() -> None:
    assert format_network_voltage(500, "AC") == "500 kV"
    assert format_network_voltage(800, "DC") == "±800 kV"
    assert format_network_voltage(-660, "DC") == "±660 kV"
    assert sorted(["±800 kV DC", "±660 kV DC", "500 kV AC"],
                  key=network_style_sort_key) == ["500 kV AC", "±660 kV DC", "±800 kV DC"]


def test_complete_china_adds_inset_but_other_regions_do_not() -> None:
    adcodes = ["110000", "310000", "460000", "650000"] + [
        f"{index:06d}" for index in range(26)
    ]
    china = gpd.GeoDataFrame(
        {"level": "province", "adcode": adcodes},
        geometry=[box(73, 18, 135, 54)] * len(adcodes),
        crs="EPSG:4326",
    )
    region = gpd.GeoDataFrame(
        {"level": ["province"], "adcode": ["000001"]},
        geometry=[box(100, 20, 110, 30)],
        crs="EPSG:4326",
    )

    china_figure, china_axes = map_axes(china, china_inset=True)
    case_background = china.drop(columns="adcode").assign(
        uid=[f"province_boundaries:{value}" for value in adcodes]
    )
    case_figure, case_axes = map_axes(case_background, china_inset=True)
    region_figure, region_axes = map_axes(region, china_inset=True)
    assert len(china_axes) == 2
    assert len(case_axes) == 2
    assert len(region_axes) == 1
    plt.close(china_figure)
    plt.close(case_figure)
    plt.close(region_figure)


def test_network_voltage_filter_preserves_inputs_and_handles_empty_result():
    from types import SimpleNamespace
    from shapely.geometry import Point, LineString
    from src.standard.plot import prepare_network_plot

    buses = gpd.GeoDataFrame(
        {"uid": ["a", "b", "c"], "voltage_kv": [500., 500., 220.],
         "subclass": ["station_bus"] * 3},
        geometry=[Point(0, 0), Point(1, 0), Point(2, 0)], crs="EPSG:4326",
    )
    branches = gpd.GeoDataFrame(
        {"uid": ["ab", "bc"], "voltage_kv": [500., 220.],
         "from_bus_uid": ["a", "b"], "to_bus_uid": ["b", "c"]},
        geometry=[LineString([(0, 0), (1, 0)]), LineString([(1, 0), (2, 0)])],
        crs="EPSG:4326",
    )
    network = SimpleNamespace(bus=buses, branch=branches)
    lines, nodes, colors = prepare_network_plot(network, minimum_voltage_kv=500)
    assert lines.uid.tolist() == ["ab"]
    assert nodes.uid.tolist() == ["a", "b"]
    assert set(colors) == {"500 kV AC"}
    assert len(branches) == 2 and len(buses) == 3
    lines, nodes, colors = prepare_network_plot(network, minimum_voltage_kv=1000)
    assert lines.empty and nodes.empty and not colors


def test_standard_network_plot_draws_selected_admin_boundaries():
    from types import SimpleNamespace

    from matplotlib.colors import to_hex

    from src.standard.plot import BOUNDARY_COLOR, LOCAL_BOUNDARY_COLOR, OUTER_BOUNDARY_COLOR
    from src.visualization.api import plot_standard

    spatial = gpd.GeoDataFrame(
        {"level": ["province", "city"]},
        geometry=[box(110, 30, 113, 32), box(110, 30, 111, 32)], crs="EPSG:4326",
    )
    network = SimpleNamespace(
        bus=spatial.iloc[:0].assign(uid="", voltage_kv=0.0, subclass=""),
        branch=spatial.iloc[:0].assign(
            uid="", voltage_kv=0.0, from_bus_uid="", to_bus_uid=""),
        transformer=spatial.iloc[:0], converter=spatial.iloc[:0],
    )
    boundary_colors = {BOUNDARY_COLOR, LOCAL_BOUNDARY_COLOR, OUTER_BOUNDARY_COLOR}
    for levels, expected in (
        (["province", "city"], boundary_colors),
        (["province"], {BOUNDARY_COLOR, OUTER_BOUNDARY_COLOR}),
        (["city"], {LOCAL_BOUNDARY_COLOR}),
        ([], set()),
    ):
        figure = plot_standard(network, "network", spatial=spatial, spatial_levels=levels,
                               map_crs="EPSG:4326", china_inset=False, language="en")
        try:
            colors = {to_hex(color) for layer in figure.axes[0].collections
                      for color in layer.get_edgecolors()}
            assert colors & boundary_colors == expected
        finally:
            plt.close(figure)


def test_network_equipment_uses_visible_buses_and_sits_below_branches():
    from shapely.geometry import LineString, Point

    from src.mapping.plot import plot_network as plot_mapped_network
    from src.standard.model import StandardNetwork
    from src.standard.plot import plot_network

    buses = gpd.GeoDataFrame(
        {"uid": ["a", "b", "c"], "voltage_kv": [500, 800, 220],
         "subclass": ["station_bus"] * 3},
        geometry=[Point(110, 30), Point(111, 30), Point(112, 30)], crs="EPSG:4326",
    )
    branch = gpd.GeoDataFrame(
        {"uid": ["ab"], "from_bus_uid": ["a"], "to_bus_uid": ["b"], "voltage_kv": [500]},
        geometry=[LineString([buses.geometry.iloc[0], buses.geometry.iloc[1]])], crs=buses.crs,
    )
    network = StandardNetwork(buses, branch, branch.assign(to_bus_uid="c"), branch)
    for plotter in (plot_network, plot_mapped_network):
        for minimum, expected in ((None, {"Transformer", "Converter"}), (500, {"Converter"})):
            figure = plotter(network, minimum_voltage_kv=minimum,
                             map_crs="EPSG:4326", china_inset=False, language="en")
            try:
                axis = figure.axes[0]
                labels = {label.get_text() for label in axis.get_legend().get_texts()}
                assert labels & {"Transformer", "Converter"} == expected
                assert sum(layer.get_zorder() == 1.5 for layer in axis.collections) == len(expected)
                assert any(layer.get_zorder() > 1.5 for layer in axis.collections)
            finally:
                plt.close(figure)


def test_dispatch_storage_colors_and_bilingual_exchange_labels():
    from src.app.uc.plot import _base_class, _color, _dispatch_label
    from src.visualization.energy import energy_style

    assert _base_class('battery_storage:flow_battery') == 'battery_storage'
    assert _base_class('pumped_storage:pumped_hydro') == 'pumped_storage'
    assert _base_class('gravity_storage:battery') == 'gravity_storage'
    for category in ('battery_storage', 'pumped_storage', 'compressed_air_storage', 'gravity_storage'):
        assert _color(category + ' charge') == _color(category + ' discharge', 3) == energy_style(category).color
    assert _dispatch_label('imports', 'zh') == '外来电'
    assert _dispatch_label('imports', 'en') == 'Imports'
    assert _dispatch_label('load_shedding', 'zh') == '失负荷'
    assert _dispatch_label('load_shedding', 'en') == 'Load shedding'
    assert _dispatch_label('pumped_storage charge', 'zh') == '抽水蓄能充电'


def test_case_plot_year_uses_stored_time_and_equivalent_network():
    from types import SimpleNamespace

    import pandas as pd
    import pytest
    from shapely.geometry import LineString, Point
    import xarray as xr

    from src.case.plot import plot_case

    buses = gpd.GeoDataFrame(
        {"uid": ["a", "b"], "voltage_kv": [500., 750.], "current_type": ["AC", "AC"],
         "aggregate_unit_uid": ["one", "two"], "subclass": ["other", "station_bus"]},
        geometry=[Point(110, 30), Point(111, 30)], crs="EPSG:4326",
    )
    branch = gpd.GeoDataFrame(
        {"uid": ["ab"], "from_bus_uid": ["a"], "to_bus_uid": ["b"],
         "voltage_kv": [500.], "to_voltage_kv": [750.], "current_type": ["AC"]},
        geometry=[LineString([(110, 30), (111, 30)])], crs=buses.crs,
    )
    cells = gpd.GeoDataFrame(
        {"admin_uid": ["p"], "spatial_level": ["province"]},
        geometry=[box(109, 29, 112, 31)], crs=buses.crs,
    )
    resource = xr.Dataset(
        {"availability_pu": (("time", "uid", "class"), [[[0.2]], [[0.8]]])},
        coords={"time": pd.to_datetime(["2024-12-31", "2025-01-03"]),
                "uid": ["site"], "class": ["wind"],
                "geometry": ("uid", ["POLYGON ((110 30, 111 30, 111 31, 110 31, 110 30))"])},
        attrs={"crs": "EPSG:4326"},
    )

    def component(data):
        return SimpleNamespace(data=data)

    case = SimpleNamespace(
        spatial=cells, resource=resource, interface=None,
        network=SimpleNamespace(bus=component(buses), branch=component(branch),
                                transformer=component(branch.iloc[:0]), converter=component(branch.iloc[:0])),
    )
    options = {"language": "en", "china_inset": False}
    network = plot_case(case, "network", year=1900, **options)
    assert "2 buses, 1 branches" in network.axes[0].get_title()
    legend = [entry.get_text() for entry in network.axes[0].get_legend().get_texts()]
    assert "Equivalent AC bus" in legend
    assert r"500 kV $\leftrightarrow$ 750 kV AC" in legend
    full = plot_case(case, "resource", class_name="wind", **options)
    annual = plot_case(case, "resource", year=2025, class_name="wind", **options)
    assert "2024-12-31 to 2025-01-03" in full.axes[0].get_title()
    assert "2025-01-03 to 2025-01-03" in annual.axes[0].get_title()
    with pytest.raises(ValueError, match="year=2023"):
        plot_case(case, "resource", year=2023, **options)
    for figure in (network, full, annual):
        plt.close(figure)


def test_spatial_levels_draw_city_overlay_independently():
    from matplotlib.colors import to_rgb
    import numpy as np
    from src.standard.plot import LOCAL_BOUNDARY_COLOR, draw_background, draw_boundaries, filter_spatial_levels
    from src.visualization.spatial import spatial_background

    cells = gpd.GeoDataFrame(
        {"admin_uid": ["p"], "spatial_level": ["province"]},
        geometry=[box(110, 30, 113, 32)], crs="EPSG:4326",
    )
    boundaries = gpd.GeoDataFrame(
        {"uid": ["p", "east", "west", "outside"], "level": ["province", "city", "city", "city"]},
        geometry=[box(110, 30, 113, 32), box(111, 30, 113, 32),
                  box(110, 30, 111, 32), box(115, 30, 116, 32)],
        crs=cells.crs,
    )
    background = spatial_background(cells, boundaries)
    assert set(background.uid) == {"p", "east", "west"}
    for levels, expect_city in ((["province", "city"], True), (["city"], True),
                                (["province"], False), ([], False)):
        figure, axis = plt.subplots()
        shown = filter_spatial_levels(background, levels)
        np.testing.assert_allclose(shown.attrs["plot_bounds"], (110, 30, 113, 32), atol=1e-5, rtol=0)
        draw_background(axis, shown, map_crs="EPSG:4326")
        draw_boundaries(axis, shown, map_crs="EPSG:4326")
        city_artists = [collection for collection in axis.collections
                        if len(collection.get_edgecolor()) and np.allclose(
                            collection.get_edgecolor()[0][:3], to_rgb(LOCAL_BOUNDARY_COLOR))]
        assert bool(city_artists) == expect_city
        plt.close(figure)


def test_network_capacity_width_uses_same_scale_for_each_scope():
    import pandas as pd
    from src.standard.plot import network_capacity_widths

    branches = pd.DataFrame({"uid": ["ac", "dc", "unknown"],
                             "_current_type": ["AC", "DC", "DC"], "circuits": [2, 1, 1]})
    parameters = pd.DataFrame({
        "uid": ["ac", "dc"],
        "name": ["s_nom_mva_per_circuit", "p_nom_mw_per_circuit"],
        "unit": ["MVA/circuit", "MW/circuit"],
        "value": pd.Series([2500.0, 5000.0], dtype="double[pyarrow]"),
    })
    standard, _ = network_capacity_widths(branches, resolved=parameters)
    case, _ = network_capacity_widths(branches.assign(s_nom=[5000, None, None],
                                                     p_nom=[None, 5000, None]))
    assert standard.tolist() == case.tolist()
    assert standard.iloc[0] == standard.iloc[1] > standard.iloc[2] == 0.3
    assert network_capacity_widths(branches.iloc[:1], resolved=parameters)[0].iloc[0] == standard.iloc[0]


def test_colocated_bus_symbols_are_separated_in_display_space_only():
    from shapely.geometry import Point
    from src.visualization.network import bus_offsets, bus_types, draw_buses

    buses = gpd.GeoDataFrame(
        {"uid": ["d1", "d2", "uhv:bus:hub:540000:ac:500", "ac"],
         "subclass": ["station_bus"] * 4, "current_type": ["DC", "DC", "AC", "AC"]},
        geometry=[Point(97, 31)] * 3 + [Point(94, 30)], crs=4326,
    )
    original = buses.geometry.copy()
    buses["_node_type"] = bus_types(buses)
    assert buses["_node_type"].tolist() == ["station_dc", "station_dc", "virtual_ac", "station_ac"]
    offsets = bus_offsets(buses)
    assert offsets == bus_offsets(buses.iloc[::-1])
    assert len(set(offsets.values())) == 3 and "ac" not in offsets
    assert not bus_offsets(buses.iloc[:1])
    fig, axis = plt.subplots()
    try:
        draw_buses(axis, buses, offsets, "en")
        fig.canvas.draw()
        positions = [tuple(layer.get_offset_transform().transform((97, 31)))
                     for layer in axis.collections if layer.get_offsets()[0, 0] == 97]
        assert len(set(positions)) == 3
        assert original.equals(buses.geometry)
    finally:
        plt.close(fig)


def test_dispatch_options_follow_unregistered_classes_and_selected_scope():
    from types import SimpleNamespace

    import pandas as pd
    import pytest
    import xarray as xr
    from matplotlib.colors import to_hex, to_rgb

    from src.app.uc.model import UnitCommitmentResult
    from src.visualization.energy import energy_style

    time = pd.date_range("2025-01-01", periods=2, freq="h")
    buses = pd.DataFrame({"uid": ["a", "b"], "admin_uid": ["A", "B"]})
    case = SimpleNamespace(network=SimpleNamespace(bus=SimpleNamespace(data=buses)))
    data = xr.Dataset(
        {
            "generator_p_mw": (("time", "generator_uid"), [[5], [3]]),
            "storage_p_mw": (("time", "storage_uid"), [[-1, 0], [1, 0]]),
            "load_p_set_mw": (("time", "load_uid"), [[4], [4]]),
        },
        coords={
            "time": time, "generator_uid": ["g"], "storage_uid": ["s1", "s2"], "load_uid": ["l"],
            "generator_bus": ("generator_uid", ["a"]), "load_bus": ("load_uid", ["a"]),
            "storage_bus": ("storage_uid", ["a", "b"]),
            "generator_carrier": ("generator_uid", ["hydrogen:fuel_cell"]),
            "storage_carrier": ("storage_uid", ["gravity_storage:tower", "battery_storage:flow_battery"]),
        },
    )
    result = UnitCommitmentResult(case, None, data, "ok", "optimal", time, pd.Series())
    options = result.plot_options(admin_uids="A")
    assert options["generation"] == ["hydrogen"]
    assert options["storage"] == ["gravity_storage"]
    assert result.plot_options(end=time[0])["storage_directions"] == ["gravity_storage charge"]
    with pytest.raises(ValueError, match="Unknown dispatch highlight"):
        result.plot(admin_uids="A", highlight="battery_storage")
    figure = result.plot(highlight=options["storage"], admin_uids="A", language="en")
    try:
        legend = figure.axes[0].get_legend()
        colors = {p.get_label(): to_hex(p.get_facecolor()) for p in legend.get_patches()}
        assert colors["Gravity Storage charging"] == colors["Gravity Storage discharge"]
        assert colors["Gravity Storage charging"] == energy_style("gravity_storage").color
        assert len(set(to_rgb(colors["Hydrogen"]))) == 1
    finally:
        plt.close(figure)
