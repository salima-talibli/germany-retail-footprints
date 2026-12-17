"""Build the offline store atlas using only the Python standard library."""
import argparse
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
NAME = "TASK-CRE-35-Footprint-Atlas.html"


def zip_entry(archive, name, data):
    item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    item.compress_type = zipfile.ZIP_DEFLATED
    item.external_attr = 0o100644 << 16
    archive.writestr(item, data)


def boundary_source():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        zip_entry(archive, "germany-source.geojson", (ASSETS / "national-source.geojson").read_bytes())
        zip_entry(archive, "germany-multipolygon.geojson", (ASSETS / "national.geojson").read_bytes())
        zip_entry(archive, "GPL-3.txt", (ASSETS / "GPL-3.txt").read_bytes())
        zip_entry(archive, "SOURCE.txt",
                  "German national outline from georgique/world-geojson (GPL-3.0).\n"
                  "https://github.com/georgique/world-geojson\n"
                  "The atlas combines the source polygons, projects them to EPSG:25832,\n"
                  "simplifies them at 65 m and rounds the drawing coordinates to 1 m.\n"
                  "The source and combined geographic geometry are both included.\n")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def island(name, obj):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    safe = raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/json" id="{name}">{safe}</script>'


def build(output):
    catalog, base, sites = [
        json.loads((ASSETS / name).read_text(encoding="utf-8"))
        for name in ("catalog.json", "basemap.json", "details.json")
    ]
    if len(catalog["records"]) != len(sites):
        raise ValueError("Site geometry must correspond to every catalog record")
    islands = [island("catalog", catalog), island("baseData", base)]
    islands.extend(island(f"site-{i}", site) for i, site in enumerate(sites))
    islands.append('<script type="application/octet-stream" id="boundaryArchive">'
                   + boundary_source() + '</script>')
    app = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in ("core.js", "map.js", "app.js"))
    if "</script" in app.lower():
        raise ValueError("Executable source contains an HTML script terminator")
    digest = base64.b64encode(hashlib.sha256(app.encode("utf-8")).digest()).decode("ascii")
    policy = (f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
              "img-src data:; font-src data:; connect-src 'none'; object-src 'none'; "
              "base-uri 'none'; form-action 'none'")
    parts = {"DATA": "\n".join(islands), "POLICY": policy, "APP": app,
             "CSS": (ROOT / "atlas.css").read_text(encoding="utf-8")}
    template = (ROOT / "view.html").read_text(encoding="utf-8")
    tokens = re.findall(r"@@(\w+)@@", template)
    if sorted(tokens) != sorted(parts):
        raise ValueError("Unexpected template placeholders")
    html = re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], template)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(html.encode("utf-8"))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=ROOT.parent / NAME)
    print(build(parser.parse_args().output))
