"""Reduce series junctions without injections in a filtered electrical network."""

from collections import defaultdict
from dataclasses import replace

import geopandas as gpd
import pandas as pd
from shapely.ops import linemerge

from .model import CaseComponent
from .network_aggregation import _branch_members, _with_electrical_values


def contract_series(network, protected):
    """Contract two-edge paths while preserving device and injection ports."""
    buses = network.bus.data
    branches = network.branch.data
    protected = set(protected)
    for device in (network.transformer.data, network.converter.data):
        protected.update(device.from_bus_uid)
        protected.update(device.to_bus_uid)

    incident = defaultdict(list)
    edges = branches.set_index("uid")
    for uid, start, end in branches[["uid", "from_bus_uid", "to_bus_uid"]].itertuples(index=False, name=None):
        incident[start].append((uid, end))
        incident[end].append((uid, start))

    eligible = set()
    for bus in buses.loc[buses.subclass.eq("junction_bus") & ~buses.uid.isin(protected)].itertuples(index=False):
        neighbors = incident[bus.uid]
        if len(neighbors) != 2 or neighbors[0][1] == neighbors[1][1]:
            continue
        rows = edges.loc[[uid for uid, _ in neighbors]]
        if (rows.voltage_kv.eq(bus.voltage_kv) &
                rows.current_type.str.upper().eq(str(bus.current_type).upper())).fillna(False).all():
            eligible.add(bus.uid)

    chains = []
    visited = set()
    for start in sorted(incident.keys() - eligible):
        for uid, end in incident[start]:
            if uid in visited:
                continue
            path = [uid]
            junctions = []
            while end in eligible:
                junctions.append(end)
                uid, end = next(pair for pair in incident[end] if pair[0] != path[-1])
                path.append(uid)
            visited.update(path)
            if junctions and start != end:
                chains.append((start, end, path, junctions))
    if not chains:
        return network

    source = branches.reset_index(drop=True)
    route = pd.Series(buses.uid.to_numpy(), index=buses.uid)
    members = _branch_members(source, route).set_index("source_uid", drop=False)
    members["series_uid"] = members.source_uid
    members["series_order"] = 0
    removed = {}
    rows = []
    for start, end, path, junctions in chains:
        uid = f"series:{min(path)}"
        row = edges.loc[path[0]].copy()
        row["uid"] = uid
        row["from_bus_uid"], row["to_bus_uid"] = start, end
        row["geometry"] = linemerge(edges.loc[path].geometry.explode().to_list())
        row["geometry_method"] = "case_series_contraction"
        row["length_km"] = edges.loc[path].length_km.sum(min_count=len(path))
        row["circuits"] = edges.loc[path].circuits.min()
        rows.append(row)
        members.loc[path, ["series_uid", "aggregate_uid"]] = uid
        members.loc[path, "series_order"] = range(len(path))
        removed.update(dict.fromkeys(junctions, uid))

    retained = source.loc[~source.uid.isin(members.loc[members.series_uid.ne(members.source_uid), "source_uid"])]
    combined = pd.concat([retained, pd.DataFrame(rows)], ignore_index=True)
    branch = _with_electrical_values(
        replace(network.branch, data=gpd.GeoDataFrame(combined, geometry="geometry", crs=source.crs),
                membership=members.reset_index(drop=True))
    )
    bus_members = network.bus.membership.copy()
    bus_members["series_uid"] = bus_members.source_uid.map(removed)
    bus_members["assignment"] = "retained"
    bus_members.loc[bus_members.series_uid.notna(), ["aggregate_uid", "assignment"]] = [pd.NA, "series_junction"]
    bus = CaseComponent(
        buses.loc[~buses.uid.isin(removed)],
        network.bus.parameter.loc[~network.bus.parameter.uid.isin(removed)],
        bus_members,
    )
    mapping = network.branch_mapping.copy()
    mapping["source_branch_uid"] = mapping.branch_uid
    mapping["branch_uid"] = mapping.branch_uid.map(members.series_uid)
    return replace(network, branch=branch, bus=bus, branch_mapping=mapping)
