"""Spatial helpers shared by mapped and case plotting adapters."""

from __future__ import annotations

import warnings

import geopandas as gpd
import pandas as pd


def spatial_background(cells: gpd.GeoDataFrame, admin_spatial: gpd.GeoDataFrame | None = None) -> gpd.GeoDataFrame:
    """Recover the cell domain and add administrative layers inside it."""

    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="invalid value encountered in unary_union",
            category=RuntimeWarning,
        )
        frame = cells[["admin_uid", "spatial_level", "geometry"]].dissolve(
            by=["admin_uid", "spatial_level"], as_index=False
        )
    frame = frame.rename(columns={"admin_uid": "uid", "spatial_level": "level"})
    if admin_spatial is None or frame.empty:
        return frame
    boundaries = admin_spatial[["uid", "level", "geometry"]].to_crs("EPSG:6933")
    boundaries.geometry = boundaries.geometry.make_valid()
    projected = frame.to_crs(boundaries.crs).geometry.make_valid()
    # GEOS can emit a floating-point warning on national coastal boundaries
    # while still returning a usable union. Check the result before clipping.
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="invalid value encountered in unary_union_prec", category=RuntimeWarning
        )
        domain = projected.union_all(grid_size=1.0)
    if domain.is_empty or not domain.is_valid:
        raise ValueError("Cannot construct a valid map clipping boundary from the case cells.")
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="invalid value encountered in intersection", category=RuntimeWarning
        )
        clipped = gpd.clip(boundaries, domain, keep_geom_type=True).to_crs(frame.crs)
    fallback = frame.loc[~frame["level"].isin(clipped["level"])]
    return pd.concat([clipped, fallback], ignore_index=True)
