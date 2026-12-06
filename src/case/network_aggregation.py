"""Contract retained buses into spatial groups and record the source topology."""

from dataclasses import replace

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString

from .model import CaseComponent
from ..standard.time import validity_mask


def aggregate_network(network, mapped, options, *, at, metric_crs, project_root):
    mode = str(options.get("abstract", "")).strip().lower()
    method = str(options.get("aggregate_by", "")).strip().lower()
    if (mode, method) in {("admin", "province"), ("admin", "city")}:
        boundaries = mapped.admin_spatial
        if boundaries is None:
            raise ValueError("Rebuild and load standard spatial boundaries before admin abstraction.")
        units = boundaries.loc[boundaries.level.eq(method) & validity_mask(boundaries, at)]
        units = units[["uid", "geometry"]]
    elif (mode, method) == ("cell", "mapping"):
        units = mapped.spatial[["spatial_uid", "geometry"]].rename(columns={"spatial_uid": "uid"})
    elif (mode, method) == ("cell", "custom"):
        units = gpd.read_file(project_root / options["custom_grid_file"])[["uid", "geometry"]]
    else:
        raise ValueError("Choose network abstract=admin with province/city or cell with mapping/custom.")
    if units.empty or units.uid.isna().any() or not units.uid.is_unique:
        raise ValueError(f"Network abstraction requires nonempty spatial units with unique IDs ({method}).")
    if not units.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("Network abstraction requires polygonal spatial units.")

    buses = network.bus.data.copy()
    buses.geometry = buses.geometry.representative_point()
    points = buses[["uid", "geometry"]].to_crs(metric_crs)
    polygons = units.rename(columns={"uid": "unit_uid"}).to_crs(metric_crs)
    matched = points.sjoin(polygons, predicate="intersects")
    matched["assignment"] = "intersection"
    missing = points.loc[~points.uid.isin(matched.uid)]
    if not missing.empty:
        # Administrative outlines and OSM coastlines can differ slightly.
        if mode == "admin":
            coast = mapped.spatial.loc[mapped.spatial.spatial_level.eq("marine_zone"), ["spatial_uid", "geometry"]]
            offshore = missing.sjoin(coast.rename(columns={"spatial_uid": "unit_uid"}).to_crs(metric_crs),
                                     predicate="intersects")
            offshore["assignment"] = "marine_cell"
            matched = pd.concat([matched, offshore])
            missing = missing.loc[~missing.uid.isin(offshore.uid)]
        if not missing.empty and method != "custom":
            nearest = missing.sjoin_nearest(polygons, max_distance=10_000, distance_col="distance_m")
            nearest["assignment"] = "nearest_within_10_km"
            matched = pd.concat([matched, nearest])
    unassigned = points.loc[~points.uid.isin(matched.uid), ["uid"]]
    if not unassigned.empty:
        if method == "custom":
            raise ValueError(f"{len(unassigned)} buses outside custom cells; examples: {unassigned.uid.head().tolist()}")
        # Preserve external endpoints when a national extract extends beyond its polygons.
        external = unassigned.assign(unit_uid="outside:" + unassigned.uid, assignment="outside_units")
        matched = pd.concat([matched, external], ignore_index=True)
    matched = matched.sort_values(["unit_uid", "uid"]).drop_duplicates("uid").set_index("uid")
    buses = buses.assign(aggregate_unit_uid=buses.uid.map(matched.unit_uid),
                         current_type=buses.current_type.str.upper())
    if not buses.current_type.isin(["AC", "DC"]).all() or not buses.voltage_kv.gt(0).all():
        raise ValueError("Network abstraction requires AC/DC buses with positive nominal voltage.")
    buses = buses.sort_values(["voltage_kv", "uid"], ascending=[False, True])
    buses["aggregate_uid"] = (
        f"network:{method}:" + buses.aggregate_unit_uid.astype(str) + ":" + buses.current_type.str.lower()
    )
    route = buses.set_index("uid").aggregate_uid
    reps = buses.drop_duplicates("aggregate_uid").copy()
    representatives = reps.set_index("uid").aggregate_uid
    rep_uid = reps.set_index("aggregate_uid").uid
    bus_members = pd.DataFrame({
        "source_uid": buses.uid, "aggregate_uid": buses.aggregate_uid,
        "source_voltage_kv": buses.voltage_kv,
        "representative_uid": buses.aggregate_uid.map(rep_uid),
        "assignment": buses.uid.map(matched.assignment), "weight": 1.0,
    })
    if "series_uid" in network.bus.membership:
        dropped = network.bus.membership.loc[network.bus.membership.assignment.eq("series_junction")]
        bus_members = pd.concat([bus_members, dropped], ignore_index=True)
    reps["uid"] = reps.pop("aggregate_uid")
    bus_parameters = _rekey(network.bus.parameter, representatives)
    bus = CaseComponent(reps, bus_parameters, bus_members)

    nodes = reps.set_index("uid")
    branch = _aggregate_branches(network.branch, nodes, route)
    transformer = _remap_connections(network.transformer, route, nodes)
    converter = _remap_connections(network.converter, route, nodes)
    mapping = network.branch_mapping.copy()
    if "source_branch_uid" not in mapping:
        mapping["source_branch_uid"] = mapping.branch_uid
    mapping["branch_uid"] = mapping.source_branch_uid.map(branch.membership.set_index("source_uid").aggregate_uid)
    result = replace(network, bus=bus, branch=branch, transformer=transformer,
                     converter=converter, branch_mapping=mapping.loc[mapping.branch_uid.notna()])
    return result, route


def _rekey(parameters, route):
    result = parameters.loc[parameters.uid.isin(route.index)].copy()
    result["uid"] = result.uid.map(route)
    return result


def _connection_members(data, route):
    membership = pd.DataFrame({
        "source_uid": data.uid,
        "source_from_bus_uid": data.from_bus_uid,
        "source_to_bus_uid": data.to_bus_uid,
        "from_bus_uid": data.from_bus_uid.map(route),
        "to_bus_uid": data.to_bus_uid.map(route), "weight": 1.0,
    })
    membership["disposition"] = "retained"
    internal = membership.from_bus_uid.eq(membership.to_bus_uid)
    membership.loc[internal, "disposition"] = "internal"
    return membership


def _geometry(data, nodes):
    return [LineString([nodes.geometry.at[start], nodes.geometry.at[end]])
            for start, end in zip(data.from_bus_uid, data.to_bus_uid)]


def _remap_connections(component, route, nodes):
    source = component.data
    membership = _connection_members(source, route)
    retained = membership.disposition.eq("retained")
    membership["aggregate_uid"] = membership.source_uid.where(retained)
    data = source.loc[retained].copy()
    for name in ("from_bus_uid", "to_bus_uid"):
        data[name] = membership.loc[retained, name]
    data.geometry = _geometry(data, nodes)
    return CaseComponent(data, component.parameter.loc[component.parameter.uid.isin(data.uid)], membership)


def _branch_members(source, route):
    membership = _connection_members(source, route)
    for field in ("current_type", "length_km", "voltage_kv", "circuits", "class", "subclass"):
        if field in source:
            membership[field] = source[field]
    membership["aggregate_uid"] = source.uid.where(membership.disposition.eq("retained"))
    return membership


def _aggregate_branches(component, nodes, route):
    source = component.data
    membership = _branch_members(source, route)
    # Both types represent bidirectional corridors. Source orientation remains available.
    membership["current_type"] = membership.current_type.str.upper()
    reverse = membership.from_bus_uid.gt(membership.to_bus_uid)
    membership.loc[reverse, ["from_bus_uid", "to_bus_uid"]] = membership.loc[
        reverse, ["to_bus_uid", "from_bus_uid"]
    ].to_numpy()
    active = membership.disposition.eq("retained")
    membership["aggregate_uid"] = pd.Series(pd.NA, index=membership.index, dtype="string")
    membership.loc[active, "aggregate_uid"] = [
        f"corridor:{current}:{start}|{end}"
        for current, start, end in membership.loc[
            active, ["current_type", "from_bus_uid", "to_bus_uid"]
        ].itertuples(index=False, name=None)
    ]
    grouped = membership.loc[active].groupby("aggregate_uid", sort=True)
    first = membership.loc[active].drop_duplicates("aggregate_uid").sort_values("aggregate_uid")
    data = source.loc[first.index].copy()
    for field in ("from_bus_uid", "to_bus_uid"):
        data[field] = first[field]
    data["uid"] = first.aggregate_uid
    data["current_type"] = first.current_type
    data["circuits"] = data.uid.map(grouped.circuits.sum())
    data["voltage_kv"] = data.from_bus_uid.map(nodes.voltage_kv)
    data["to_voltage_kv"] = data.to_bus_uid.map(nodes.voltage_kv)
    data["equivalent_transformer"] = (
        data.current_type.str.upper().eq("AC") & data.voltage_kv.ne(data.to_voltage_kv)
    )
    data["geometry_method"] = "case_network_aggregation"
    data.geometry = _geometry(data, nodes)
    # The chord is for display; the original lengths drive electrical parameters.
    geod = data.crs.geodetic_crs.get_geod()
    data["length_km"] = [
        geod.geometry_length(geometry) / 1000
        for geometry in data.to_crs(data.crs.geodetic_crs).geometry
    ]
    if "series_uid" in component.membership:
        paths = membership.set_index("source_uid")
        membership = component.membership.copy()
        for column in ("aggregate_uid", "from_bus_uid", "to_bus_uid", "disposition"):
            membership[column] = membership.series_uid.map(paths[column])
    return _with_electrical_values(CaseComponent(data, component.parameter, membership))


def _with_electrical_values(component):
    data = component.data
    members = component.membership.loc[component.membership.aggregate_uid.notna()]
    parameters = component.parameter.loc[component.parameter.uid.isin(members.source_uid)]
    resolved = _resolved_corridor_values(members, parameters)
    for column in ("r_pu", "x_pu", "b_pu", "s_nom", "p_nom", "efficiency"):
        data[column] = data.uid.map(resolved[column])
    data.loc[data.current_type.eq("DC"), ["r_pu", "x_pu", "b_pu", "s_nom"]] = np.nan
    data.loc[data.current_type.eq("AC"), "p_nom"] = np.nan
    return CaseComponent(data, parameters, component.membership)


def _resolved_corridor_values(members, parameters):
    def values(name, units):
        named = parameters.loc[parameters.name.eq(name) & parameters.unit.isin(units)]
        named = named.dropna(subset=["value"])
        conflicts = named.groupby("uid").value.nunique()
        selected = named.loc[~named.uid.isin(conflicts[conflicts > 1].index)].drop_duplicates("uid")
        return pd.to_numeric(members.source_uid.map(selected.set_index("uid").value)).to_numpy(float)

    length = members.length_km.to_numpy(float)
    circuits = members.circuits.to_numpy(float)
    return corridor_values(members,
        r=values("r_ohm_per_km", {"ohm/km"}) * np.maximum(length, 0.001),
        x=values("x_ohm_per_km", {"ohm/km"}) * np.maximum(length, 0.001),
        b=2 * np.pi * 50 * values("c_nf_per_km", {"nF/km"}) * 1e-9 * length,
        s_nom=values("s_nom_mva_per_circuit", {"MVA/circuit"}) * circuits,
        p_nom=values("p_nom_mw_per_circuit", {"MW/circuit"}) * circuits,
        efficiency=values("efficiency", {"p.u.", "per unit"}),
    )


def corridor_values(members, *, r, x, b, s_nom, p_nom, efficiency):
    """Aggregate member ratings and series/shunt values on a 1 MVA base."""
    ac = members.current_type.eq("AC").to_numpy()
    voltage_squared = members.voltage_kv.to_numpy(float) ** 2
    frame = pd.DataFrame({
        "aggregate_uid": members.aggregate_uid.to_numpy(),
        "ac": ac,
        "z": np.where(ac, (r + 1j * x) / voltage_squared, 0.0),
        "b_pu": np.where(ac, b * voltage_squared, 0.0),
        "s_nom": np.where(ac, s_nom, 0.0),
        "p_nom": np.where(ac, 0.0, p_nom),
        "efficiency": np.where(ac, 1.0, efficiency),
    })
    if "series_uid" in members:
        frame["series_uid"] = members.series_uid.to_numpy()
        paths = frame.groupby("series_uid", sort=False)
        result = paths.agg(aggregate_uid=("aggregate_uid", "first"), ac=("ac", "first"),
                           z=("z", "sum"), b_pu=("b_pu", "sum"), s_nom=("s_nom", "min"),
                           p_nom=("p_nom", "min"), efficiency=("efficiency", "prod"))
        missing = frame[["z", "b_pu", "s_nom", "p_nom", "efficiency"]].isna().groupby(frame.series_uid).any()
        frame = result.mask(missing.reindex(columns=result.columns, fill_value=False))
    ac = frame.ac.to_numpy(bool)
    impedance = frame.z.to_numpy()
    admittance = np.zeros(len(frame), dtype=complex)
    with np.errstate(divide="ignore", invalid="ignore"):
        admittance[ac] = 1 / impedance[ac]
    frame["admittance"] = admittance
    frame["efficiency_mw"] = frame.p_nom * frame.efficiency
    frame = frame[["aggregate_uid", "admittance", "b_pu", "s_nom", "p_nom", "efficiency_mw"]]
    result = frame.groupby("aggregate_uid", sort=False).sum()
    # GroupBy.sum skips NaNs; an unresolved member makes the equivalent unknown.
    missing = frame.set_index("aggregate_uid").isna().groupby(level=0).any()
    result = result.mask(missing)
    z = result.admittance.to_numpy()
    z = np.divide(1, z, out=np.full(len(z), np.nan + 1j * np.nan), where=np.isfinite(z) & (z != 0))
    return result.assign(r_pu=z.real, x_pu=z.imag,
                         efficiency=result.efficiency_mw / result.p_nom)
