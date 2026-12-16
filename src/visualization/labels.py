"""Bilingual display text shared by static plots."""

from __future__ import annotations

from .energy import energy_style


TEXT = {
    "class": {"zh": "类别", "en": "Class"},
    "total_capacity": {"zh": "总容量", "en": "Total capacity"},
    "junction": {"zh": "线路连接点", "en": "Junction"},
    "station_ac": {"zh": "交流站点母线", "en": "AC station bus"},
    "station_dc": {"zh": "直流站点母线", "en": "DC station bus"},
    "virtual_ac": {"zh": "虚拟交流母线", "en": "Virtual AC bus"},
    "external_bus": {"zh": "虚拟外部母线", "en": "Virtual external bus"},
    "station": {"zh": "变电站", "en": "Station"},
    "standard_spatial": {
        "zh": "标准空间单元（{count:,}）",
        "en": "Standard spatial units ({count:,})",
    },
    "mapped_spatial": {
        "zh": "映射空间单元（{count:,}）",
        "en": "Mapped spatial cells ({count:,})",
    },
    "standard_network": {
        "zh": "标准电网：{buses:,}个母线，{branches:,}条支路",
        "en": "Standard network: {buses:,} buses, {branches:,} branches",
    },
    "mapped_network": {
        "zh": "映射电网：{buses:,}个母线，{branches:,}条支路",
        "en": "Mapped network: {buses:,} buses, {branches:,} branches",
    },
    "case_network": {
        "zh": "算例电网：{buses:,}个母线，{branches:,}条支路",
        "en": "Case network: {buses:,} buses, {branches:,} branches",
    },
    "standard_generator": {
        "zh": "标准发电设备",
        "en": "Generator assets by class",
    },
    "standard_storage": {
        "zh": "标准储能设备",
        "en": "Storage assets by class",
    },
    "mapped_generator": {"zh": "映射后发电设备", "en": "Mapped generator"},
    "mapped_storage": {"zh": "映射后储能设备", "en": "Mapped storage"},
    "case_generator": {"zh": "算例发电设备", "en": "Case generator"},
    "case_storage": {"zh": "算例储能设备", "en": "Case storage"},
    "asset_cell_share": {
        "zh": "{title}：各空间单元类别占比（圆面积表示总容量）",
        "en": "{title}: class share by cell (circle size = total capacity)",
    },
    "standard_population": {
        "zh": "标准源网格人口",
        "en": "Population by standardized source cell",
    },
    "mapped_population": {
        "zh": "映射至标准空间单元的人口",
        "en": "Population mapped to standard spatial cells",
    },
    "population_label": {
        "zh": "log10（人口 + 1）",
        "en": "log10(population + 1)",
    },
    "load_title": {
        "zh": "{class_label}：{year}年用电量",
        "en": "{class_label}: annual electricity demand, {year}",
    },
    "load_label": {
        "zh": "{year}年用电量（TWh）",
        "en": "Annual {class_label} demand (TWh)",
    },
    "resource_title": {
        "zh": "{class_label}：{year}年平均容量因子",
        "en": "{class_label}: annual mean capacity factor, {year}",
    },
    "resource_label": {
        "zh": "{year}年平均容量因子（p.u.）",
        "en": "Annual mean {class_label} capacity factor (p.u.)",
    },
    "load_period_title": {"zh": "{class_label}：时段用电量", "en": "{class_label}: period electricity demand"},
    "load_period_label": {"zh": "时段用电量（TWh）", "en": "Period electricity demand (TWh)"},
    "resource_period_title": {
        "zh": "{class_label}：平均容量因子（{start} 至 {end}）",
        "en": "{class_label}: mean capacity factor ({start} to {end})",
    },
    "resource_period_label": {
        "zh": "平均容量因子（p.u.）",
        "en": "Mean capacity factor (p.u.)",
    },
    "equivalent_ac": {"zh": "交流等值母线", "en": "Equivalent AC bus"},
    "equivalent_dc": {"zh": "直流等值母线", "en": "Equivalent DC bus"},
    "case_equivalent_network": {
        "zh": "算例等值电网：{buses:,}个母线，{branches:,}条支路",
        "en": "Equivalent case network: {buses:,} buses, {branches:,} branches",
    },
    "parameter_coverage": {"zh": "参数覆盖情况", "en": "Parameter coverage"},
    "parameter_records": {"zh": "参数记录数", "en": "Parameter records"},
    "uc_title": {"zh": "电力系统生产模拟", "en": "Power-system production simulation"},
    "time": {"zh": "时间", "en": "Time"},
    "power_mw": {"zh": "功率（MW）", "en": "Power (MW)"},
    "load": {"zh": "负荷", "en": "Load"},
    "peak_load": {"zh": "峰值负荷", "en": "Peak load"},
    "mean_load": {"zh": "平均负荷", "en": "Mean load"},
    "case_load_peak_title": {
        "zh": "{class_label}：母线峰值负荷（{start}至{end}）",
        "en": "{class_label}: peak bus load ({start} to {end})",
    },
    "case_load_mean_title": {
        "zh": "{class_label}：母线平均负荷（{start}至{end}）",
        "en": "{class_label}: mean bus load ({start} to {end})",
    },
    "storage_charge_class": {"zh": "{class_label}充电", "en": "{class_label} charging"},
    "storage_charging": {"zh": "储能充电", "en": "Storage charging"},
    "storage_discharge": {"zh": "{class_label}放电", "en": "{class_label} discharge"},
    "load_storage": {
        "zh": "负荷 + 储能充电",
        "en": "Load + storage charging",
    },
}


CLASS_LABELS = {
    "zh": {
        "battery": "电化学",
        "pumped_hydro": "抽水蓄能",
        "compressed_air": "压缩空气",
        "onshore": "陆上风电",
        "offshore_fixed": "海上风电",
        "offshore_floating": "海上风电",
        "offshore_unspecified": "海上风电",
        "run_of_river": "径流水电",
        "utility_scale_pv": "光伏",
        "electric_load": "电力负荷",
    },
    "en": {
        "battery": "Battery storage",
        "pumped_hydro": "Pumped storage",
        "compressed_air": "Compressed-air storage",
        "onshore": "Onshore wind",
        "offshore_fixed": "Offshore wind",
        "offshore_floating": "Floating offshore wind",
        "offshore_unspecified": "Offshore wind",
        "run_of_river": "Run-of-river hydropower",
        "utility_scale_pv": "Utility-scale PV",
        "electric_load": "Electric load",
    },
}


def text(key: str, language: str, **values: object) -> str:
    """Return one translated display string."""

    try:
        template = TEXT[key][language]
    except KeyError as error:
        raise KeyError(f"Unknown plot text key/language: {key!r}/{language!r}") from error
    return template.format(**values)


def class_label(value: object, language: str) -> str:
    """Return a translated class label with a readable fallback."""

    key = str(value)
    if key in CLASS_LABELS[language]:
        return CLASS_LABELS[language][key]
    style = energy_style(key)
    return style.en if language == "en" else style.zh
