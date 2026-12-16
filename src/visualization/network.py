"""Network display selection independent of data-layer objects."""

from __future__ import annotations

import geopandas as gpd
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import ConnectionPatch
from matplotlib.transforms import offset_copy
import numpy as np
import pandas as pd

from .labels import text


BUS_STYLES = {
    "junction": ("o", "#596267"),
    "station_ac": ("o", "#d1495b"),
    "station_dc": ("D", "#2464b4"),
    "virtual_ac": ("o", "#d1495b"),
    "equivalent_ac": ("o", "#d1495b"),
    "equivalent_dc": ("D", "#2464b4"),
    "external_bus": ("D", "#9b32b2"),
}


def bus_types(buses):
    current = buses.get("current_type", pd.Series("AC", index=buses.index)).fillna("AC").str.lower()
    if "aggregate_unit_uid" in buses:
        kinds = "equivalent_" + current
    else:
        kinds = ("station_" + current).mask(buses.subclass.eq("junction_bus"), "junction")
        kinds = kinds.mask(buses.uid.str.startswith("uhv:bus:hub:"), "virtual_ac")
    return kinds.mask(buses.subclass.eq("external_bus"), "external_bus")


def bus_offsets(buses):
    """Return display offsets in points for exact coordinate matches, ordered by UID."""
    points = buses.set_index("uid").geometry
    matches = points[points.duplicated(keep=False)].sort_index()
    offsets = {}
    for _, group in matches.groupby([matches.x, matches.y], sort=False):
        angles = 2 * np.pi * np.arange(len(group)) / len(group)
        radius = max(5, 1.3 * len(group))
        offsets.update(zip(group.index, zip(radius * np.cos(angles), radius * np.sin(angles))))
    return offsets


def _shift(axis, offset):
    return offset_copy(axis.transData, fig=axis.figure, x=offset[0], y=offset[1], units="points")


def draw_buses(axis, buses, offsets, language, *, flow=False):
    """Keep map coordinates fixed and translate only the marker artists."""
    handles = []
    dense = len(buses) > 2000
    for kind, (marker, color) in BUS_STYLES.items():
        layer = buses.loc[buses["_node_type"].eq(kind)]
        if layer.empty:
            continue
        size = (3.2 if flow else 1.2) if kind == "junction" else 4.5
        if dense and not flow:
            size *= 0.4
        hollow = kind == "virtual_ac"
        for offset, group in layer.groupby(layer.uid.map(lambda uid: offsets.get(uid, (0, 0))), sort=False):
            colors = group["_flow_color"].tolist() if flow else color
            axis.scatter(group.geometry.x, group.geometry.y, s=size**2, marker=marker,
                         facecolors="none" if hollow else colors,
                         edgecolors=colors if hollow else ("#596267" if flow else "white"),
                         linewidths=0.95 if hollow else 0.25, zorder=10,
                         transform=_shift(axis, offset))
        handles.append(Line2D([], [], marker=marker, linestyle="none",
                              markerfacecolor="none" if hollow else ("#b8bfbd" if flow else color),
                              markeredgecolor=color if not flow else "#596267", markersize=5,
                              label=text(kind, language)))
    return handles


def filter_network_voltage(
    buses: gpd.GeoDataFrame,
    branches: gpd.GeoDataFrame,
    *,
    minimum_voltage_kv: float | None = None,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Select display tables without changing inputs or network connectivity."""

    if minimum_voltage_kv is None:
        return buses.copy(), branches.copy()
    buses = buses.loc[buses["voltage_kv"].ge(minimum_voltage_kv)].copy()
    branches = branches.loc[
        branches["voltage_kv"].ge(minimum_voltage_kv)
        & branches["from_bus_uid"].isin(buses["uid"])
        & branches["to_bus_uid"].isin(buses["uid"])
    ].copy()
    return buses, branches


def draw_network_equipment(axes, buses, offsets, *, transformer, converter, language):
    """Draw subtle links between equipment terminals visible on the map."""

    points = buses.set_index("uid").geometry
    handles = []
    for devices, style, label in (
        (transformer, "--", "变压器" if language == "zh" else "Transformer"),
        (converter, ":", "换流器" if language == "zh" else "Converter"),
    ):
        if devices.empty:
            continue
        endpoints = devices.loc[
            devices["from_bus_uid"].isin(points.index)
            & devices["to_bus_uid"].isin(points.index), ["from_bus_uid", "to_bus_uid"]
        ]
        if endpoints.empty:
            continue
        segments = set()
        shifted = set()
        for start, end in endpoints.itertuples(index=False, name=None):
            pair = tuple(sorted((start, end)))
            if start in offsets or end in offsets:
                shifted.add(pair)
            else:
                segments.add(tuple(points.at[uid].coords[0][:2] for uid in pair))
        line_style = dict(color="#707982", linestyle=style, linewidth=0.65, alpha=0.75)
        for axis in axes:
            if segments:
                axis.add_collection(LineCollection(sorted(segments), zorder=1.5, **line_style))
            for start, end in sorted(shifted):
                axis.add_patch(ConnectionPatch(
                    points.at[start].coords[0][:2], points.at[end].coords[0][:2],
                    _shift(axis, offsets.get(start, (0, 0))), _shift(axis, offsets.get(end, (0, 0))),
                    clip_on=True, zorder=1.5, **line_style,
                ))
        handles.append(Line2D([], [], label=label, **line_style))
    return handles
