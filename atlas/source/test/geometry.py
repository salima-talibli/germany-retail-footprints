"""Check the geometry as actually distributed in the offline atlas. No GIS package required."""
import base64
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "assets" / name).read_text(encoding="utf-8"))


def paths(encoded, units=1):
    data = iter(base64.b64decode(encoded, validate=True))
    def positive():
        result, shift = 0, 0
        for byte in data:
            result += (byte & 127) << shift
            if byte < 128:
                return result
            shift += 7
        raise ValueError("Incomplete geometry")
    def signed():
        n = positive()
        return -(n + 1) // 2 if n % 2 else n // 2
    result = []
    for _ in range(positive()):
        x = y = 0
        ring = []
        for _ in range(positive()):
            x, y = x + signed(), y + signed()
            ring.append((x / units, y / units))
        result.append(ring)
    assert next(data, None) is None
    return result


def edges(ring):
    return zip(ring, ring[1:] + ring[:1])


def inside(x, y, rings):
    return sum((ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax
               for ring in rings for (ax, ay), (bx, by) in edges(ring)) % 2 == 1


def area(rings):
    return abs(sum(ax * by - bx * ay for ring in rings
                   for (ax, ay), (bx, by) in edges(ring))) / 2


def verify():
    base, index, details = read("basemap.json"), read("catalog.json"), read("details.json")
    rings = paths(base["national"])
    outside = [r["source_id"] for r in index["records"] if not inside(r["x"], r["y"], rings)]
    assert not outside, f"Outside compiled national polygon: {outside}"
    assert len({name for state in base["states"] for name in state["name"].split(" / ")}) == 16
    state_length = sum(math.dist(a, b) for state in base["states"] for line in paths(state["p"])
                       for a, b in zip(line, line[1:]))
    assert state_length > 4_000_000
    counts = []
    for site in details:
        for _, geometry in site["context"]:
            assert all(len(r) >= 3 for r in paths(geometry, 2))
        for geometry in site["shapes"].values():
            assert paths(geometry, 100)
        for feature in site["evidence"]:
            counts.append(feature["id"])
            assert paths(feature["p"], 100)
            if feature.get("cut"):
                assert paths(feature["cut"], index["overlapUnits"])
    assert len(counts) == 884 and len(set(counts)) == 883
    i = next(i for i, row in enumerate(index["records"]) if row["source_id"] == "osm/way/89133667")
    weak = next(f for f in details[i]["evidence"] if f.get("weak"))
    overlap = area(paths(weak["cut"], index["overlapUnits"]))
    assert weak["overlap"] == 0.0999 and weak["area"] == 292.68
    assert abs(overlap - weak["overlap"]) < 0.0002, (overlap, weak["overlap"])
    print(f"{len(index['records'])} points inside the distributed national geometry. "
          f"{len(counts)} associations, {len(set(counts))} distinct features. "
          f"Garbsen display overlap {overlap:.6f} m² for the {weak['overlap']:.4f} m² source value.")


if __name__ == "__main__":
    verify()
