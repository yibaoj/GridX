"""UC application result object."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import xarray as xr

from ...case import PowerSystemCase


@dataclass(frozen=True)
class UnitCommitmentResult:
    """Solved PyPSA network and compact operation summary."""

    case: PowerSystemCase
    network: object
    data: xr.Dataset
    status: str
    condition: str
    snapshots: pd.DatetimeIndex
    summary: pd.Series

    def plot_options(self, *, start=None, end=None, admin_uids=None, spatial_uids=None) -> dict[str, list[str]]:
        """List highlight groups and IDs for the same time and area as plot()."""

        from .plot import dispatch_options, prepare_dispatch_data

        return dispatch_options(prepare_dispatch_data(
            self, start=start, end=end, admin_uids=admin_uids, spatial_uids=spatial_uids,
        ))

    def plot(self, **kwargs):
        """Return a figure from saved operation data without writing a file."""

        from .plot import plot_dispatch

        return plot_dispatch(self, **kwargs)

    def plot_snapshot(self, snapshot, **kwargs):
        """Return a network Figure or, with animate=True, a direction animation."""
        from .snapshot import plot_snapshot

        return plot_snapshot(self, snapshot, **kwargs)
