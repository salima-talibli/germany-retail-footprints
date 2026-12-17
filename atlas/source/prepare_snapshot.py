"""Prepare display geometry from the supplied, frozen IRIS submission.

Optional data-preparation step. Rebuilding the HTML from the supplied assets
only needs Python's standard library and build.py.
"""
import argparse
import base64
import json
import math
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

from osgeo import ogr, osr

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
ORIGIN = (500000, 5650000)
OVERLAP_UNITS = 100000
# Label positions are cartographic anchors, checked against their source polygons.
COUNTRY_LABELS = {
    "DNK": ("Denmark", 9.2, 55.18), "NLD": ("Netherlands", 5.59, 52.34),
    "BEL": ("Belgium", 4.80, 50.67), "LUX": ("Luxembourg", 6.05, 49.82),
    "FRA": ("France", 6.25, 48.65), "CHE": ("Switzerland", 8.00, 47.11),
    "AUT": ("Austria", 13.71, 47.67), "CZE": ("Czechia", 15.03, 49.86),
    "POL": ("Poland", 16.84, 52.25),
}
ogr.UseExceptions()
osr.UseExceptions()


def srs(code):
    result = osr.SpatialReference()
    result.ImportFromEPSG(code)
    result.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return result


TRANSFORM = osr.CoordinateTransformation(srs(4326), srs(25832))


def project(geom):
    geom.Transform(TRANSFORM)
    return geom


def geographic(obj):
    return ogr.CreateGeometryFromJson(json.dumps(obj))


def polygons(geom):
    if geom is None or geom.IsEmpty():
        return
    if geom.GetGeometryName() == "POLYGON":
        yield geom
    elif geom.GetGeometryName() in ("MULTIPOLYGON", "GEOMETRYCOLLECTION"):
        for i in range(geom.GetGeometryCount()):
            yield from polygons(geom.GetGeometryRef(i))


def rings(geom):
    for poly in polygons(geom):
        for i in range(poly.GetGeometryCount()):
            yield [p[:2] for p in poly.GetGeometryRef(i).GetPoints()]


def write_varint(binary, value):
    while value >= 128:
        binary.append((value & 127) | 128)
        value >>= 7
    binary.append(value)


def pack_paths(source, origin, units, closed=True):
    """Encode signed local integer deltas, retaining inner rings."""
    paths = []
    for ring in source:
        points = []
        for x, y in ring:
            pt = (round((x - origin[0]) * units), round((origin[1] - y) * units))
            if not points or pt != points[-1]:
                points.append(pt)
        if closed and len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if len(points) >= (3 if closed else 2):
            paths.append(points)
    binary = bytearray()
    write_varint(binary, len(paths))
    for ring in paths:
        write_varint(binary, len(ring))
        last = (0, 0)
        for point in ring:
            for a, b in zip(point, last):
                d = a - b
                write_varint(binary, 2 * d if d >= 0 else -2 * d - 1)
            last = point
    return base64.b64encode(binary).decode("ascii")


def packed(geom, origin, units=100):
    return pack_paths(rings(geom), origin, units)


def lines(g):
    if g is None or g.IsEmpty():
        return
    if g.GetGeometryName() in ("LINESTRING","LINEARRING"):
        yield [p[:2] for p in g.GetPoints()]
    elif g.GetGeometryName() in ("MULTILINESTRING","GEOMETRYCOLLECTION"):
        for i in range(g.GetGeometryCount()):
            yield from lines(g.GetGeometryRef(i))


def bounds(geom, origin):
    xmin, xmax, ymin, ymax = geom.GetEnvelope()
    return [round(xmin - origin[0], 3), round(origin[1] - ymax, 3),
            round(xmax - origin[0], 3), round(origin[1] - ymin, 3)]


def joined(segments):
    segments = list(segments)
    while segments:
        chain = segments.pop(0)
        while chain[0] != chain[-1]:
            for i, other in enumerate(segments):
                if chain[-1] == other[0]:
                    chain += other[1:]
                elif chain[-1] == other[-1]:
                    chain += other[-2::-1]
                elif chain[0] == other[-1]:
                    chain = other[:-1] + chain
                elif chain[0] == other[0]:
                    chain = other[:0:-1] + chain
                else:
                    continue
                segments.pop(i)
                break
            else:
                raise ValueError("Unclosed source relation")
        yield chain


def ring_polygon(points):
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in points:
        ring.AddPoint_2D(x, y)
    ring.CloseRings()
    result = ogr.Geometry(ogr.wkbPolygon)
    result.AddGeometry(ring)
    return result if result.IsValid() else result.MakeValid()


def osm_polygon(obj):
    def points(e):
        return [(p["lon"], p["lat"]) for p in e["geometry"]]

    if obj["type"] == "way":
        return project(ring_polygon(points(obj)))
    grouped = defaultdict(list)
    for member in obj["members"]:
        grouped[member.get("role") or "outer"].append(points(member))
    outer = iter(joined(grouped["outer"]))
    result = ring_polygon(next(outer))
    for pts in outer:
        result = result.Union(ring_polygon(pts))
    for pts in joined(grouped["inner"]):
        result = result.Difference(ring_polygon(pts))
    return project(result)


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(name, obj):
    (ASSETS / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf8")


def geographic_point(lon, lat):
    x, y, _ = TRANSFORM.TransformPoint(lon, lat)
    return [round(x - ORIGIN[0], 1), round(ORIGIN[1] - y, 1)]


def background():
    states, edges = [], []
    for row in read_json(ASSETS / "germany-states.geojson")["features"]:
        g = project(geographic(row["geometry"]))
        if not g.IsValid():
            g = g.MakeValid()
        edges.append((row["properties"]["name"],g.Boundary()))
    for i,(name,edge) in enumerate(edges):
        for other,partner in edges[:i]:
            common=edge.Intersection(partner)
            if not common.IsEmpty():
                paths=list(lines(common))
                if paths:
                    states.append({"name":name+" / "+other,"p":pack_paths(paths,ORIGIN,1,False)})
    neighbours, country_labels = [], []
    clip = geographic({"type":"Polygon","coordinates":[[[-27,32],[49,32],[49,68],[-27,68],[-27,32]]]})
    for row in read_json(ASSETS / "wider-europe.geojson")["features"]:
        geom = geographic(row["geometry"])
        if not geom.IsValid():
            geom = geom.MakeValid()
        geom = geom.Intersection(clip)
        if not geom.IsEmpty():
            neighbours.append({"name":row["properties"]["name"],"p":packed(project(geom).SimplifyPreserveTopology(1500), ORIGIN, 1)})
    for row in read_json(ASSETS / "europe.geojson")["features"]:
        code = row["properties"]["id"]
        g = geographic(row["geometry"])
        if not g.IsValid():
            g = g.MakeValid()
        g = g.Intersection(clip)
        if not g.IsEmpty():
            if code in COUNTRY_LABELS:
                name, lon, lat = COUNTRY_LABELS[code]
                point = ogr.Geometry(ogr.wkbPoint)
                point.AddPoint_2D(lon, lat)
                if not g.Contains(point):
                    raise ValueError(f"Invalid country label anchor for {name}")
                country_labels.append([name, *geographic_point(lon, lat)])
            neighbours.append({"name":code,"p":packed(project(g).SimplifyPreserveTopology(330), ORIGIN, 1)})
    national = project(geographic(read_json(ASSETS / "national.geojson")))
    if not national.IsValid():
        national = national.MakeValid()
    return {"states":states,"countries":neighbours,"national":packed(national.SimplifyPreserveTopology(65),ORIGIN,1),
            "bounds":bounds(national,ORIGIN), "countryLabels":country_labels,
            "cities":[[name,*geographic_point(lon,lat)] for name,lon,lat in read_json(ASSETS / "cities.json")]}


def compile_snapshot(submission, original_map):
    script_lines = original_map.read_text(encoding="utf8").splitlines()
    def embedded(name):
        line = next(l for l in script_lines if l.startswith("const " + name + "="))
        return json.loads(line.split("=",1)[1].removesuffix(";"))

    old, context = embedded("data"), embedded("context")
    with ZipFile(submission) as z:
        def read(name):
            return json.loads(z.read("TASK-CRE-35/" + name))
        source = read("output/commercial_poi_final.json")
        raw = {o["type"]+"/"+str(o["id"]):o for o in read("data/germany_nearby.json")["elements"]}
        pairs = read("output/deduplication_report.json")["review_pairs"]
    ids = {r["source_id"]:r for r in old}
    if set(ids) != {r["source_id"] for r in source}:
        raise ValueError("The supplied snapshots have different source records")
    peer_map = defaultdict(list)
    for pair in pairs:
        a,b = "osm/"+pair["first_id"], "osm/"+pair["second_id"]
        peer_map[a].append([b,pair["distance_m"]])
        peer_map[b].append([a,pair["distance_m"]])
    features, contexts = {}, {}
    index, details = [], []
    for row in source:
        key = row["source_id"]
        original = ids[key]
        for k in set(original).intersection(row):
            if original[k] != row[k]:
                raise ValueError(f"Snapshot disagreement for {key} / {k}")
        origin = (row["easting"],row["northing"])
        current = {k:row[k] for k in ("source_id","canonical_location_id","name","brand","city","street","house_number","postcode","roof_status",
                   "parking_confidence","roof_footprint_proxy_m2","parking_area_m2","estimated_parking_area_m2","duplicate_status",
                   "secondary_facility_candidate","include_in_location_view","store_geometry_type")}
        current.update(x=round(origin[0]-ORIGIN[0],2),y=round(ORIGIN[1]-origin[1],2),peers=peer_map[key])
        index.append(current)
        detail = {"shapes":{},"bounds":[0,0,0,0],"evidence":[],"context":[],"contextTotal":original["context_total"],
                  "unverified":row["unverified_parking_ids"]}
        store = ogr.CreateGeometryFromWkt(row["store_geometry_wkt"])
        for k in ("store","roof","parking","estimated_parking"):
            wkt = row[k+"_geometry_wkt"]
            if not wkt:
                continue
            g = ogr.CreateGeometryFromWkt(wkt)
            if g.GetGeometryName()!="POINT":
                detail["shapes"][k]=packed(g,origin)
            b=bounds(g,origin)
            detail["bounds"]=[min(detail["bounds"][0],b[0]), min(detail["bounds"][1],b[1]),max(detail["bounds"][2],b[2]),max(detail["bounds"][3],b[3])]
        for e in original["evidence"]:
            obj = raw[e["id"]]
            if e["id"] not in features:
                features[e["id"]] = osm_polygon(obj)
            g = features[e["id"]]
            if abs(g.GetArea()-e["area"]) > .0051 or abs(store.Distance(g)-e["distance"]) > .0051:
                raise ValueError("Evidence area or distance mismatch: " + e["id"])
            ev = dict(e,p=packed(g,origin),box=bounds(g,origin))
            if e["kind"]=="Roof" and store.GetGeometryName()!="POINT":
                inter=g.Intersection(store)
                if abs(inter.GetArea()-e["overlap"])>.0002:
                    raise ValueError("Evidence overlap mismatch: "+e["id"])
                ev.update(cut=packed(inter,origin,OVERLAP_UNITS),cutBox=bounds(inter,origin))
            detail["evidence"].append(ev)
        for c in original["context_ids"]:
            if c not in contexts:
                contexts[c] = project(geographic(context[c]["geometry"]))
            detail["context"].append([int(context[c]["parking"]),packed(contexts[c],origin,2)])
        details.append(detail)
    snapshot = {r["requested_snapshot"] for r in source}
    if len(snapshot)!=1:
        raise ValueError("Multiple observation times")
    save("catalog.json", {"snapshot":snapshot.pop(), "origin":ORIGIN, "records":index,
                          "pairCount":len(pairs), "overlapUnits":OVERLAP_UNITS})
    save("details.json",details)
    save("basemap.json",background())


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission",type=Path)
    parser.add_argument("original_map",type=Path)
    args=parser.parse_args()
    compile_snapshot(args.submission,args.original_map)
