
import json

from pathlib import Path
from collections import Counter


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"


def load_records(filename):

    with open(
        OUTPUT_DIR / filename,
        encoding="utf-8"
    ) as file:

        return {
            record["source_id"]: record
            for record in json.load(file)
        }


before = load_records(
    "commercial_poi_before_improvements.json"
)

after = load_records(
    "commercial_poi_final.json"
)

assert set(before) == set(after), (
    "Source identifiers changed"
)

changes = []
unexpected_changes = []

for source_id in sorted(before):

    old = before[source_id]
    new = after[source_id]

    fields = sorted(
        field
        for field in set(old) | set(new)
        if old.get(field) != new.get(field)
    )

    if not fields:
        continue

    if "roof_status" in fields:

        changes.append({
            "source_id": source_id,
            "name": new["name"],
            "city": new["city"],
            "roof_footprint_proxy_m2": (
                new["roof_footprint_proxy_m2"]
            ),
            "previous_status": old["roof_status"],
            "updated_status": new["roof_status"]
        })

    other_fields = [
        field for field in fields
        if field != "roof_status"
    ]

    if other_fields:

        unexpected_changes.append({
            "source_id": source_id,
            "changed_fields": other_fields
        })


report = {
    "source_records_before": len(before),
    "source_records_after": len(after),

    "roof_status_before": dict(Counter(
        r["roof_status"] for r in before.values()
    )),

    "roof_status_after": dict(Counter(
        r["roof_status"] for r in after.values()
    )),

    "updated_roof_classifications": len(changes),

    "unexpected_changes": unexpected_changes,

    "classification_changes": changes,

    "passed": not unexpected_changes
}


with open(
    OUTPUT_DIR / "improvement_comparison_report.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        report,
        file,
        indent=2,
        ensure_ascii=False
    )


print("=== IMPROVEMENT COMPARISON ===")
print(json.dumps(report, indent=2))

if unexpected_changes:

    print("UNEXPECTED CHANGES DETECTED")
    raise SystemExit(1)

print("REGRESSION COMPARISON PASSED")
