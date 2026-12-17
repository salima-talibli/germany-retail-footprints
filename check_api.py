
from overpass_client import run_overpass_query

# Small test query using our known Berlin stores
query = """
[out:json][timeout:30];
(
    node(2642243462);
    way(288125111);
);
out geom;
"""

print("=== OVERPASS API CONNECTION TEST ===")

try:
    data = run_overpass_query(query)

    elements = data["elements"]

    print("\n=== API RESPONSE ===")
    print(f"Retrieved records: {len(elements)}")

    print(
        "Source timestamp:",
        data.get("osm3s", {}).get("timestamp_osm_base")
    )

    for element in elements:

        tags = element.get("tags", {})

        print(f"\nName: {tags.get('name', 'Unknown')}")
        print(f"OSM type: {element['type']}")
        print(f"OSM ID: {element['id']}")
        print(f"Brand: {tags.get('brand', 'Unknown')}")

    expected_ids = {
        ("node", 2642243462),
        ("way", 288125111)
    }

    retrieved_ids = {
        (e["type"], e["id"]) for e in elements
    }

    if retrieved_ids == expected_ids:
        print("\nAPI TEST PASSED")
    else:
        raise ValueError("Unexpected store records")

except Exception as error:

    print(f"\nAPI TEST FAILED: {error}")
    raise SystemExit(1)
