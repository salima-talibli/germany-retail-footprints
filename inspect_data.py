
import json
from pathlib import Path
from collections import Counter

# Locate the data folder
DATA_DIR = Path(__file__).resolve().parent / "data"

# Read both JSON files
with open(DATA_DIR / "export.json", encoding="utf-8") as file:
    stores_data = json.load(file)

with open(DATA_DIR / "berlin_buildings_parking.json",
          encoding="utf-8") as file:
    nearby_data = json.load(file)

stores = stores_data["elements"]
nearby = nearby_data["elements"]

# Identify buildings and parking areas
buildings = [
    e for e in nearby
    if "building" in e.get("tags", {})
]

parking = [
    e for e in nearby
    if e.get("tags", {}).get("amenity") == "parking"
]

# Print the dataset summary
print("=== DATASET SUMMARY ===")
print(f"Target stores: {len(stores)}")
print(f"Nearby OSM elements: {len(nearby)}")
print(f"Building records: {len(buildings)}")
print(f"Parking records: {len(parking)}")

print("\n=== OSM ELEMENT TYPES ===")
print(Counter(e["type"] for e in nearby))

print("\n=== TARGET STORES ===")

for store in stores:
    tags = store.get("tags", {})

    print(f"Name: {tags.get('name', 'Unknown')}")
    print(f"OSM type: {store['type']}")
    print(f"OSM ID: {store['id']}")
    print("-" * 35)
