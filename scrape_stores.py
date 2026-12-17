
import json
import logging

from pathlib import Path
from collections import Counter

from overpass_client import run_overpass_query

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)

# Nationwide store discovery query
QUERY = """
[out:json][timeout:120];

area
    ["ISO3166-1"="DE"]
    ["boundary"="administrative"]
    ["admin_level"="2"]
    ->.germany;

(
    nwr["shop"="doityourself"]
       ["brand"~"^(hornbach|toom)( |$)",i]
       (area.germany);

    nwr["shop"="doityourself"]
       ["name"~"^(hornbach|toom)( |$)",i]
       (area.germany);

    nwr["shop"="doityourself"]
       ["operator"~"^(hornbach|toom)( |$)",i]
       (area.germany);
);

out geom;
"""


def identify_brand(tags):
    """Identify the target store brand."""

    for key in ("brand", "name", "operator"):

        value = str(
            tags.get(key, "")
        ).strip().casefold()

        if value == "hornbach" or value.startswith("hornbach "):
            return "hornbach"

        if value == "toom" or value.startswith("toom "):
            return "toom"

    return None


def main():

    print("=== NATIONWIDE STORE EXTRACTION ===")
    print("Country: Germany")
    print("Target brands: HORNBACH and toom")

    data = run_overpass_query(QUERY)

    # Preserve the original API response
    raw_path = DATA_DIR / "germany_stores_raw.json"

    with open(raw_path, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False
        )

    unique_stores = {}
    skipped = 0
    duplicates = 0

    for element in data["elements"]:

        tags = element.get("tags", {})
        brand = identify_brand(tags)

        if brand is None:
            skipped += 1
            continue

        element_type = element.get("type")
        element_id = element.get("id")

        if element_type not in (
            "node", "way", "relation"
        ) or not isinstance(element_id, int):

            skipped += 1
            continue

        source_id = f"{element_type}/{element_id}"

        if source_id in unique_stores:
            duplicates += 1
            continue

        unique_stores[source_id] = element

    stores = list(unique_stores.values())

    if not stores:
        raise ValueError("No target stores retrieved")

    brand_counts = Counter(
        identify_brand(e.get("tags", {}))
        for e in stores
    )

    geometry_counts = Counter(
        e["type"] for e in stores
    )

    result = {
        "version": data.get("version"),
        "generator": data.get("generator"),
        "osm3s": data.get("osm3s", {}),
        "elements": stores
    }

    output_path = DATA_DIR / "germany_stores.json"

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            indent=2,
            ensure_ascii=False
        )

    print("\n=== EXTRACTION SUMMARY ===")
    print(f"Raw records: {len(data['elements'])}")
    print(f"Unique OSM records: {len(stores)}")
    print(f"Duplicate OSM IDs removed: {duplicates}")
    print(f"Skipped records: {skipped}")

    print("\n=== BRAND COUNTS ===")

    for brand, count in sorted(brand_counts.items()):
        print(f"{brand}: {count}")

    print("\n=== OSM GEOMETRY TYPES ===")

    for element_type, count in sorted(
        geometry_counts.items()
    ):
        print(f"{element_type}: {count}")

    print("\n=== SOURCE INFORMATION ===")
    print(
        "Timestamp:",
        data.get("osm3s", {}).get("timestamp_osm_base")
    )

    print(f"\nRaw data saved: {raw_path}")
    print(f"Filtered data saved: {output_path}")

    print("\nNATIONWIDE EXTRACTION COMPLETED")


if __name__ == "__main__":

    try:
        main()

    except Exception as error:
        logger.error("Extraction failed: %s", error)
        raise SystemExit(1)
