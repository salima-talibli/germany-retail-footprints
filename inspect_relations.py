
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"

with open(
    DATA_DIR / "berlin_buildings_parking.json",
    encoding="utf-8"
) as file:
    elements = json.load(file)["elements"]

relations = [
    element for element in elements
    if element["type"] == "relation"
]

print(f"Total relations: {len(relations)}")

for relation in relations:

    print(f"\nRelation ID: {relation['id']}")
    print(f"Tags: {relation.get('tags', {})}")

    members = relation.get("members", [])

    print(f"Total members: {len(members)}")

    for member in members:

        print(f"Member type: {member.get('type')}")
        print(f"Reference ID: {member.get('ref')}")
        print(f"Role: {member.get('role')}")
        print(
            f"Coordinate count: "
            f"{len(member.get('geometry') or [])}"
        )

        print("-" * 35)
