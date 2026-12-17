
import json
import time
import logging
import hashlib
import argparse

from pathlib import Path
from collections import Counter

from overpass_client import run_overpass_query

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CACHE_DIR = DATA_DIR / "nearby_cache"

BATCH_SIZE = 20
SEARCH_RADIUS = 250
REQUEST_DELAY = 30

logger = logging.getLogger(__name__)


def save_json(path, data):
    """Save JSON atomically to avoid incomplete files."""

    temporary = path.with_suffix(".tmp")

    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False
        )

    temporary.replace(path)


def build_query(stores, timestamp):
    """Create an Overpass query for a group of stores."""

    selectors = []

    for store in stores:

        element_type = store["type"]
        element_id = store["id"]

        if element_type not in ("node", "way", "relation"):
            raise ValueError("Unsupported OSM element type")

        if not isinstance(element_id, int):
            raise ValueError("Invalid OSM identifier")

        selectors.append(
            f"    {element_type}({element_id});"
        )

    selection = "\n".join(selectors)

    return f"""
[out:json][timeout:120][date:"{timestamp}"];

(
{selection}
)->.stores;

(
    .stores;

    wr["building"](around.stores:{SEARCH_RADIUS});

    nwr["amenity"="parking"]
       (around.stores:{SEARCH_RADIUS});
);

out geom;
"""



def validate_batch_response(data, stores):
    """Verify response structure and requested store coverage."""

    if not isinstance(data, dict):
        raise ValueError("Invalid response structure")

    if data.get("remark"):
        raise ValueError("Incomplete Overpass response")

    elements = data.get("elements")

    if not isinstance(elements, list):
        raise ValueError("Missing or invalid elements list")

    expected = {
        (store["type"], store["id"])
        for store in stores
    }

    returned = set()

    for element in elements:

        if (
            not isinstance(element, dict)
            or element.get("type") not in (
                "node", "way", "relation"
            )
            or not isinstance(element.get("id"), int)
        ):
            raise ValueError("Invalid OSM element")

        returned.add((
            element["type"],
            element["id"]
        ))

    missing = expected - returned

    if missing:
        raise ValueError(
            f"Missing requested stores: {sorted(missing)}"
        )


def fetch_batch(stores, timestamp, batch_number):
    """Retrieve one batch or reuse a validated cache."""

    query = build_query(stores, timestamp)

    cache_key = hashlib.sha256(
        query.encode("utf-8")
    ).hexdigest()[:16]

    cache_path = CACHE_DIR / (
        f"batch_{batch_number:03d}_{cache_key}.json"
    )

    if cache_path.exists():

        try:

            with open(
                cache_path,
                encoding="utf-8"
            ) as file:

                data = json.load(file)

            # Apply the same checks to cached responses
            validate_batch_response(data, stores)

            logger.info(
                "Using validated cached batch %s",
                batch_number
            )

            return data, True

        except (OSError, ValueError) as error:

            logger.warning(
                "Rejected cached batch %s: %s",
                batch_number,
                error
            )

    # Fetch a new response if the cache is invalid
    data = run_overpass_query(query)

    # Apply identical validation to fresh responses
    validate_batch_response(data, stores)

    # Replace cache only after successful validation
    save_json(cache_path, data)

    return data, False


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--max-batches",
        type=int,
        default=None,
        help="Limit batches for a pilot test"
    )

    args = parser.parse_args()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    with open(
        DATA_DIR / "germany_stores.json",
        encoding="utf-8"
    ) as file:
        source = json.load(file)

    stores = source["elements"]

    timestamp = source["osm3s"]["timestamp_osm_base"]

    batches = [
        stores[i:i + BATCH_SIZE]
        for i in range(0, len(stores), BATCH_SIZE)
    ]

    if args.max_batches is not None:

        if args.max_batches < 1:
            raise ValueError("Invalid batch limit")

        batches = batches[:args.max_batches]

    unique_features = {}
    completed = []
    failed = []
    processed_stores = 0
    cached_batches = 0

    print("=== SPATIAL ENRICHMENT EXTRACTION ===")
    print(f"Total source stores: {len(stores)}")
    print(f"Selected batches: {len(batches)}")
    print(f"Batch size: {BATCH_SIZE}")
    print(f"Search radius: {SEARCH_RADIUS} m")
    print(f"Requested snapshot: {timestamp}")

    for number, batch in enumerate(batches, start=1):

        print(
            f"\n=== BATCH {number}/{len(batches)} ==="
        )

        try:
            data, cached = fetch_batch(
                batch,
                timestamp,
                number
            )

            if cached:
                cached_batches += 1

            for element in data["elements"]:

                key = (
                    element["type"],
                    element["id"]
                )

                unique_features[key] = element

            completed.append(number)
            processed_stores += len(batch)

            print(f"Stores covered: {len(batch)}")
            print(
                f"Retrieved features: "
                f"{len(data['elements'])}"
            )

            if not cached:
                time.sleep(REQUEST_DELAY)

        except Exception as error:

            logger.error(
                "Batch %s failed: %s",
                number,
                error
            )

            failed.append({
                "batch": number,
                "error": str(error),
                "store_ids": [
                    f"{s['type']}/{s['id']}"
                    for s in batch
                ]
            })

            # Stop rather than repeatedly burden the API
            break

    elements = list(unique_features.values())

    counts = Counter()

    for element in elements:

        tags = element.get("tags", {})

        if tags.get("building") not in (None, "no"):
            counts["buildings"] += 1

        if tags.get("amenity") == "parking":
            counts["parking"] += 1

    complete = (
        not failed
        and processed_stores == len(stores)
    )

    result = {
        "requested_snapshot": timestamp,
        "search_radius_m": SEARCH_RADIUS,
        "complete": complete,
        "processed_stores": processed_stores,
        "completed_batches": completed,
        "failed_batches": failed,
        "elements": elements
    }

    filename = (
        "germany_nearby.json"
        if complete
        else "germany_nearby_partial.json"
    )

    output_path = DATA_DIR / filename

    save_json(output_path, result)

    print("\n=== EXTRACTION SUMMARY ===")
    print(f"Processed stores: {processed_stores}")
    print(f"Completed batches: {len(completed)}")
    print(f"Cached batches: {cached_batches}")
    print(f"Failed batches: {len(failed)}")
    print(f"Unique features: {len(elements)}")
    print(f"Building records: {counts['buildings']}")
    print(f"Parking records: {counts['parking']}")
    print(f"Nationwide extraction complete: {complete}")
    print(f"Output saved: {output_path}")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
