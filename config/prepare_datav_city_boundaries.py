"""Download and combine DataV's prefecture-level boundary collections."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.request import urlopen

BASE_URL = "https://geo.datav.aliyun.com/areas_v3/bound"
PROVINCE_PREFIXES = (11, 12, 13, 14, 15, 21, 22, 23, 31, 32, 33, 34, 35, 36, 37,
                     41, 42, 43, 44, 45, 46, 50, 51, 52, 53, 54, 61, 62, 63, 64, 65,
                     71, 81, 82)
SINGLE_UNIT_PREFIXES = {11, 12, 31, 50, 71, 81, 82}


def download(prefix):
    suffix = "" if prefix in SINGLE_UNIT_PREFIXES else "_full"
    with urlopen(f"{BASE_URL}/{prefix}0000{suffix}.json", timeout=30) as response:
        return json.load(response)["features"]


def main():
    path = Path(__file__).resolve().parents[1] / "data/china_cities_datav_original.geojson"
    if path.exists():
        print(f"Already available: {path}")
        return
    with ThreadPoolExecutor(max_workers=6) as workers:
        features = [feature for group in workers.map(download, PROVINCE_PREFIXES) for feature in group]
    codes = {feature["properties"]["adcode"] for feature in features}
    if len(codes) < 300 or len(codes) != len(features):
        raise ValueError("Incomplete boundary collection or duplicate DataV codes.")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".geojson.part")
    temporary.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                                    ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)
    print(f"Saved {len(features)} features to {path}")


if __name__ == "__main__":
    main()
