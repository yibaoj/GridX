"""Colored stacked UC/ED production-simulation plots."""

from __future__ import annotations

from collections.abc import Iterable

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import pandas as pd

from ...visualization import configure_matplotlib, resolve_plot_settings
from ...visualization.energy import energy_style
from ...visualization.labels import class_label, text
from .model import UnitCommitmentResult


def dispatch_options(prepared: dict) -> dict[str, list[str]]:
    """Group selectable classes, including idle assets and active storage directions."""
    generation = set(prepared["generation"].columns)
    other = generation & {"imports", "load_shedding"}
    charge = prepared["storage_charge"]
    discharge = prepared["storage_discharge"]
    return {
        "generation": sorted(generation - other),
        "storage": sorted(set(charge.columns) | set(discharge.columns)),
        "load": ["load", "load_storage"],
        "other_series": sorted(other),
        "storage_directions": [
            *[f"{name} charge" for name in charge if charge[name].sum() < 0],
            *[f"{name} discharge" for name in discharge if discharge[name].sum() > 0],
        ],
    }


def plot_dispatch(
    result: UnitCommitmentResult,
    *,
    start: object = None,
    end: object = None,
    admin_uids: str | Iterable[str] | None = None,
    spatial_uids: str | Iterable[str] | None = None,
    highlight: str | Iterable[str] | None = None,
    figsize: tuple[float, float] = (12, 6),
    title: str | None = None,
    language: str | None = None,
) -> Figure:
    """Plot dispatch, optionally keeping only selected series in color.

    Pass one ID or a list, e.g. ["solar", "wind", "storage", "load"].
    A storage class selects both charging and discharging. "generation"
    selects generators excluding imports and load shedding. "load" selects
    both demand curves. None or an empty selection keeps the original palette.
    """

    settings = resolve_plot_settings(language=language)
    configure_matplotlib(settings)
    language = settings.language
    prepared = prepare_dispatch_data(
        result,
        start=start,
        end=end,
        admin_uids=admin_uids,
        spatial_uids=spatial_uids,
    )
    snapshots = prepared["snapshots"]
    production = prepared["generation"]
    discharge = prepared["storage_discharge"].rename(
        columns=lambda value: f"{value} discharge"
    )
    charging = -prepared["storage_charge"]
    charging = charging.loc[:, charging.sum().gt(0)]
    positive = pd.concat([production, discharge], axis=1)
    positive = positive.T.groupby(level=0).sum().T
    positive = positive.loc[:, positive.sum().gt(0)]
    load = prepared["load"]

    palette = _dispatch_palette(positive.columns, charging.columns, dispatch_options(prepared), highlight)
    colors = [palette[name] for name in positive.columns]
    figure, axis = plt.subplots(figsize=figsize)
    if not positive.empty:
        axis.stackplot(
            snapshots, positive.to_numpy().T,
            colors=colors, alpha=0.86, linewidth=0,
        )
    charging_total = charging.sum(axis=1) if not charging.empty else 0.0
    if not charging.empty:
        axis.stackplot(
            snapshots, -charging.to_numpy().T,
            colors=[palette[f"{name} charge"] for name in charging.columns],
            alpha=0.86, linewidth=0,
        )
    axis.plot(snapshots, load, color=palette["load"], linewidth=1.35, zorder=5)
    axis.plot(
        snapshots, load + charging_total,
        color=palette["load_storage"], linewidth=0.9, linestyle="--", zorder=5,
    )
    axis.axhline(0, color="#737c77", linewidth=0.55)
    axis.margins(x=0)
    axis.set(
        title=title or text("uc_title", language),
        xlabel=text("time", language),
        ylabel=text("power_mw", language),
    )
    axis.grid(axis="y", color="#d9dddb", linewidth=0.45, alpha=0.75)
    handles = [
            *[
                Patch(
                    facecolor=color,
                    label=_dispatch_label(name, language),
                )
                for name, color in zip(positive.columns, colors, strict=True)
            ],
            Line2D([], [], color=palette["load"], label=text("load", language)),
            Line2D(
                [], [], color=palette["load_storage"], linestyle="--",
                label=text("load_storage", language),
            ),
        ]
    handles.extend(
        Patch(facecolor=palette[f"{name} charge"],
              label=_dispatch_label(f"{name} charge", language))
        for name in charging.columns
    )
    axis.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(1.005, 1),
        frameon=False,
        fontsize=8,
    )
    figure.tight_layout()
    return figure


def prepare_dispatch_data(
    result: UnitCommitmentResult,
    *,
    start: object = None,
    end: object = None,
    admin_uids: str | Iterable[str] | None = None,
    spatial_uids: str | Iterable[str] | None = None,
) -> dict[str, object]:
    """Prepare the class-level series shared by static and web plots."""

    snapshots = result.snapshots
    start = snapshots.min() if start is None else pd.Timestamp(start)
    end = snapshots.max() if end is None else pd.Timestamp(end)
    snapshots = snapshots[(snapshots >= start) & (snapshots <= end)]
    buses = _selected_buses(result, admin_uids, spatial_uids)
    data = result.data.sel(time=snapshots)

    generator_bus = data["generator_bus"].to_series()
    generator = generator_bus.index[generator_bus.isin(buses)]
    dispatch = data["generator_p_mw"].sel(
        generator_uid=generator
    ).to_pandas().fillna(0)
    generator_class = data["generator_carrier"].sel(
        generator_uid=generator
    ).to_series().map(_base_class)
    generation = dispatch.T.groupby(generator_class).sum().T

    storage_bus = data["storage_bus"].to_series()
    storage = storage_bus.index[storage_bus.isin(buses)]
    storage_power = data["storage_p_mw"].sel(
        storage_uid=storage
    ).to_pandas().fillna(0)
    storage_class = data["storage_carrier"].sel(
        storage_uid=storage
    ).to_series().map(_base_class)
    storage_discharge = storage_power.clip(lower=0).T.groupby(storage_class).sum().T
    storage_charge = storage_power.clip(upper=0).T.groupby(storage_class).sum().T
    if "thermal_output_mw" in data:
        in_scope = data.thermal_bus.isin(list(buses))
        if in_scope.any().compute().item():
            thermal = data["thermal_output_mw"].where(in_scope, 0).sum("thermal_uid").to_pandas()
            storage_discharge["thermal_storage"] = storage_discharge.get("thermal_storage", 0) + thermal

    load_bus = data["load_bus"].to_series()
    load_uid = load_bus.index[load_bus.isin(buses)]
    load = data["load_p_set_mw"].sel(
        load_uid=load_uid
    ).to_pandas().fillna(0).sum(axis=1)
    if "link_interface_direction" in data.coords:
        for direction, bus_coordinate in (("import", "link_bus1"), ("export", "link_bus0")):
            selected = data.link_uid.where(
                ((data.link_interface_direction == direction) & data[bus_coordinate].isin(list(buses))).compute(), drop=True)
            if not selected.size:
                continue
            exchange = data["link_p0_mw"].sel(link_uid=selected).sum("link_uid").to_pandas()
            if direction == "import":
                generation["imports"] = exchange
            else:
                load = load + exchange
    return {
        "snapshots": snapshots,
        "generation": generation,
        "storage_discharge": storage_discharge,
        "storage_charge": storage_charge,
        "load": load,
    }


def _selected_buses(
    result: UnitCommitmentResult,
    admin_uids: str | Iterable[str] | None,
    spatial_uids: str | Iterable[str] | None,
) -> set[str]:
    buses = result.case.network.bus.data
    selected = pd.Series(True, index=buses.index)
    if admin_uids is not None:
        values = [admin_uids] if isinstance(admin_uids, str) else list(admin_uids)
        selected &= buses["admin_uid"].astype(str).isin(map(str, values))
    if spatial_uids is not None:
        values = [spatial_uids] if isinstance(spatial_uids, str) else list(spatial_uids)
        selected &= buses["spatial_uid"].astype(str).isin(map(str, values))
    result_uids = set(buses.loc[selected, "uid"].astype(str))
    if not result_uids:
        raise ValueError("The requested spatial scope contains no case buses.")
    return result_uids


def _base_class(carrier: object) -> str:
    return str(carrier).split(":", 1)[0]


def _dispatch_palette(positive, charging, groups, highlight):
    colors = {name: _color(name) for name in positive}
    colors.update({f"{name} charge": energy_style(name).color for name in charging})
    colors.update(load="black", load_storage="#697277")
    selected = {highlight} if isinstance(highlight, str) else set(() if highlight is None else highlight)
    if not selected:
        return colors

    available = set(groups).union(*groups.values())
    unknown = selected - available
    if unknown:
        raise ValueError(f"Unknown dispatch highlight {sorted(unknown)}. Available IDs: {sorted(available)}")
    for group, members in groups.items():
        if group in selected:
            selected.update(members)

    # Use the same gray for both directions of a storage technology.
    bases = {name: name.removesuffix(" discharge").removesuffix(" charge") for name in colors}
    muted = list(dict.fromkeys(base for name, base in bases.items()
                               if name not in selected and base not in selected and name not in ("load", "load_storage")))
    gray = {base: str(0.26 + 0.62 * i / max(1, len(muted) - 1)) for i, base in enumerate(muted)}
    accents = {"load": "#0057b8", "load_storage": "#b42357"}
    for name, base in bases.items():
        if name in selected or base in selected:
            colors[name] = accents.get(base, colors[name])
        else:
            colors[name] = gray.get(base, "#151515" if name == "load" else "#555555")
    return colors


def _color(name: str, index: int = 0) -> str:
    """Keep the notebook's index argument, but assign colors by class only."""
    return energy_style(name.removesuffix(" discharge").removesuffix(" charge")).color


def _dispatch_label(name: object, language: str) -> str:
    value = str(name)
    if value.endswith(" charge"):
        return text("storage_charge_class", language,
                    class_label=class_label(value.removesuffix(" charge"), language))
    if value.endswith(" discharge"):
        return text(
            "storage_discharge", language,
            class_label=class_label(value.removesuffix(" discharge"), language),
        )
    return class_label(value, language)
