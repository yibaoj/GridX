"""Reuse mapping-layer functions against a case-filtered network."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr

from ..mapping.network import (
    attach_bus_coordinates,
    attach_bus_mapping,
)


_BUS_COLUMNS = (
    "bus_uid", "bus_mapping_method", "bus_distance_km", "bus_same_admin",
    "bus_spatial_uid", "bus_admin_uid",
)


def remap_assets(
    data: gpd.GeoDataFrame,
    buses: gpd.GeoDataFrame,
    cells: gpd.GeoDataFrame,
    *,
    dataset_id: str,
    match_buses,
) -> gpd.GeoDataFrame:
    """Inherit surviving assignments and remap the remaining assets."""

    inherited = data["bus_uid"].isin(buses.uid) if "bus_uid" in data else pd.Series(False, index=data.index)
    if inherited.all() and "bus_uid" in data:
        return data.copy()
    source = data.loc[~inherited].drop(columns=list(_BUS_COLUMNS), errors="ignore")
    mapping = match_buses(dataset_id, source, buses, cells)
    reassigned = attach_bus_mapping(
        source, mapping, source_uid_column=f"{dataset_id}_uid"
    )
    if not inherited.any():
        return reassigned
    result = pd.concat([data.loc[inherited], reassigned], ignore_index=True)
    result = result.set_index("uid").loc[data.uid].reset_index()
    result.attrs = data.attrs.copy()
    return result


def remap_load(
    data: xr.Dataset,
    buses: gpd.GeoDataFrame,
    cells: gpd.GeoDataFrame,
    *,
    match_buses,
) -> xr.Dataset:
    """Inherit surviving assignments and remap the remaining load cells."""

    if "bus_uid" in data.coords:
        inherited = pd.Index(data.bus_uid.values).isin(buses.uid)
        if inherited.all():
            return data.copy(deep=False)
        pending = data.isel(uid=~inherited)
    else:
        pending = data
    source = cells.loc[cells["spatial_uid"].isin(pending.uid.values)].copy()
    source["geometry"] = source["centre_geometry"]
    source = source.set_geometry("geometry")
    mapping = match_buses("load", source, buses, cells)
    reassigned = attach_bus_coordinates(
        pending, mapping, source_uid_column="load_spatial_uid"
    )
    if pending.sizes["uid"] == data.sizes["uid"]:
        return reassigned

    coordinates = {}
    for name in _BUS_COLUMNS:
        replacement = reassigned.coords[name].reindex(uid=data.uid)
        if name in data.coords:
            original = data.coords[name]
            values = np.where(inherited, original.values, replacement.values)
            dtype = str if original.dtype.kind in {"U", "S"} else original.dtype
            replacement = original.copy(data=values.astype(dtype))
        coordinates[name] = replacement.variable
    return data.assign_coords(coordinates)
