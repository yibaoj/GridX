"""Shared styles keyed by standard asset class, independent of plot order."""

from colorsys import hls_to_rgb
from typing import NamedTuple
from zlib import crc32


class EnergyStyle(NamedTuple):
    zh: str
    en: str
    color: str
    marker: str = "o"


ENERGY_STYLES = {
    "bioenergy": EnergyStyle("生物质", "Bioenergy", "#59a14f", "P"),
    "coal": EnergyStyle("煤电", "Coal", "#4d5356", "s"),
    "gas": EnergyStyle("天然气", "Natural gas", "#f28e2b", "D"),
    "geothermal": EnergyStyle("地热", "Geothermal", "#9c6ade", "h"),
    "nuclear": EnergyStyle("核电", "Nuclear", "#d1495b", "*"),
    "hydropower": EnergyStyle("水电", "Hydropower", "#4e79a7", "v"),
    "solar": EnergyStyle("光伏", "Solar", "#edc948", "^"),
    "wind": EnergyStyle("风电", "Wind", "#2a9d8f", "X"),
    "other": EnergyStyle("其他", "Other", "#9c755f", "o"),
    "pumped_storage": EnergyStyle("抽水蓄能", "Pumped storage", "#4e79a7", "v"),
    "battery_storage": EnergyStyle("电化学", "Battery storage", "#e07a5f", "s"),
    "compressed_air_storage": EnergyStyle("压缩空气", "Compressed-air storage", "#76b7b2", "D"),
    "thermal_storage": EnergyStyle("热储能", "Thermal storage", "#edc948", "^"),
    "capacitor_storage": EnergyStyle("超级电容", "Supercapacitor storage", "#9c6ade", "P"),
    "other_storage": EnergyStyle("其他储能", "Other storage", "#8055b5", "o"),
    "imports": EnergyStyle("外来电", "Imports", "#6f8fbd", "o"),
    "load_shedding": EnergyStyle("失负荷", "Load shedding", "#c75450", "o"),
}


def energy_style(value: object) -> EnergyStyle:
    """Keep unseen classes distinct and give each a stable fallback color."""
    key = str(value)
    if key in ENERGY_STYLES:
        return ENERGY_STYLES[key]
    hue = crc32(key.encode()) / 2**32
    color = "#" + "".join(f"{round(c * 255):02x}" for c in hls_to_rgb(hue, 0.48, 0.55))
    label = key.replace("_", " ")
    return EnergyStyle(label, label.title(), color)
