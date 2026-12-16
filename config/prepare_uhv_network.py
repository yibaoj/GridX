"""Derive the network input from the curated UHV inventory."""

import csv
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from pyproj import Geod

ROOT = Path(__file__).resolve().parents[1] / "data" / "uhv"
LOCATION = ("city_adcode", "city", "province_adcode", "province", "longitude", "latitude")


def build_network(inventory):
    buses, branches = {}, []
    geod = Geod(ellps="WGS84")
    for row in inventory:
        if row["record_kind"] != "branch":
            continue
        current, voltage = row["current_type"], row["voltage_kv"]
        ends = []
        for end in ("from", "to"):
            location = {key: row[f"{end}_{key}"] for key in LOCATION}
            uid = f"uhv:bus:{location['city_adcode']}:{current.lower()}:{voltage}"
            if uid != row[f"{end}_bus_uid"]:
                raise ValueError(f"Inconsistent inventory bus UID: {row[f'{end}_bus_uid']}")
            bus = dict(uid=uid, **{"class": "bus"}, **location,
                       current_type=current, voltage_kv=voltage, status="operating",
                       geometry_wkt=f"POINT ({location['longitude']} {location['latitude']})")
            if buses.setdefault(uid, bus) != bus:
                raise ValueError(f"Conflicting data for {uid}")
            ends.append(bus)
        a, b = ends
        if a["uid"] == b["uid"]:
            continue  # The source segment is internal to one city bus.
        branch = connection(a, b, "branch")
        _, _, meters = geod.inv(*(float(x[k]) for x in ends for k in ("longitude", "latitude")))
        branch.update(
            uid=f"uhv:branch:{row['project_name']}:{row['segment_no']}",
            current_type=current, voltage_kv=voltage, name=row["project_name"],
            status=row["status"], valid_from=row["commissioned_at"],
            length_km=row["reported_length_km"] or max(1.0, round(meters * 0.0012, 2)),
            length_basis=row["length_basis"] if row["reported_length_km"] else "city_distance_proxy",
            circuits=row["circuits"], rated_power_mw=row["model_rated_power_mw"],
            rated_capacity_mva=row["model_rated_capacity_mva"], capacity_basis=row["capacity_basis"],
            capacity_source=row["capacity_source"], source_urls=row["source_urls"],
        )
        branches.append(branch)

    provinces = defaultdict(list)
    connected = {edge[f"{end}_bus_uid"] for edge in branches for end in ("from", "to")}
    buses = {uid: bus for uid, bus in buses.items() if uid in connected}
    for bus in buses.values():
        provinces[bus["province_adcode"]].append(bus)
    equipment = []
    for province, group in sorted(provinces.items()):
        group.sort(key=lambda bus: bus["uid"])
        if all(bus["current_type"] == "DC" for bus in group):
            hub = dict(group[0], uid=f"uhv:bus:hub:{province}:ac:500",
                       current_type="AC", voltage_kv="500")
            buses[hub["uid"]] = hub
            group.append(hub)
        for a, b in combinations(group, 2):
            if a["current_type"] == b["current_type"] == "DC":
                continue
            kind = "transformer" if a["current_type"] == b["current_type"] else "converter"
            item = connection(a, b, kind)
            item.update(uid=f"uhv:{kind}:{a['uid'][8:]}:{b['uid'][8:]}",
                        unbounded=True, bidirectional=True, status="operating")
            equipment.append(item)
    return [*buses.values(), *branches, *equipment]


def connection(a, b, kind):
    start, end = (f"{x['longitude']} {x['latitude']}" for x in (a, b))
    result = {"class": kind, "geometry_wkt": f"LINESTRING ({start}, {end})"
              if start != end else f"POINT ({start})"}
    for prefix, bus in (("from", a), ("to", b)):
        result.update({f"{prefix}_bus_uid": bus["uid"],
                       f"{prefix}_voltage_kv": bus["voltage_kv"],
                       f"{prefix}_current_type": bus["current_type"]})
    return result


def main():
    with (ROOT / "china_uhv_inventory.csv").open(encoding="utf-8-sig") as source:
        rows = build_network(csv.DictReader(source))
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (ROOT / "china_uhv_network.csv").open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
