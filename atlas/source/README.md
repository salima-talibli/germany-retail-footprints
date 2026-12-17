# Project IRIS · Store footprint atlas

Open `TASK-CRE-35-Footprint-Atlas.html` in a desktop or mobile browser. All map geometry, application code and styles travel with the file. Internet access is needed only when following an external source link.

## Explore the evidence

- **Compare Berlin** displays HORNBACH and toom at a common projected scale. Each panel links to its source record and shows the gross building footprint, tag-matched parking and spatial estimate separately.
- **Garbsen → Zoom to overlap** shows the intersection for a retained building component. Its gross area is 292.68 m² and its intersection with the store polygon is 0.0999 m². An outlined edge makes the thin intersection visible.
- **Review flagged records** includes shared buildings, weak intersections, unresolved candidate duplicates and possible secondary facilities. A site can have several reasons. The seven unresolved pairs link in both directions.
- **Share view** creates a code you can open in another copy of this HTML. It preserves filters, coloring, camera, selected evidence and layers. **Export CSV** uses the same filtered record set and includes the snapshot time, source and representative IDs, review reasons and candidate peers.

## Rebuild and test

Run the following commands from the unpacked ZIP directory. Python 3.9+ builds the file with no third-party packages. The JavaScript tests use Node.js 20+.

```sh
python3 source/build.py TASK-CRE-35-Footprint-Atlas.html
python3 source/test/package.py TASK-CRE-35-Footprint-Atlas.html
python3 source/test/geometry.py
node --test source/test/core.test.cjs source/test/view.test.cjs
```

The tests exercise the compiled event handlers using a small DOM test double. They check all 400 site inspectors, 884 evidence associations and 864 filter combinations. The geometry test checks national containment and the small Garbsen intersection after coordinate encoding.

A separate Playwright smoke test exercises native rendering, offline loading, CSV download and widths from 320 to 1,440 pixels. It requires Playwright and the corresponding browser binaries on the machine running it.

```sh
node source/test/browser-smoke.cjs TASK-CRE-35-Footprint-Atlas.html chromium,firefox,webkit
```

## Source files

| File | Purpose |
| --- | --- |
| `view.html`, `atlas.css` | Page structure, controls, responsive layout and styles |
| `core.js` | Filtering, classification, clustering, metrics, geometry decoding, CSV and view codes |
| `map.js` | Projected map, local geometry, navigation, marker and feature selection |
| `app.js` | Site inspector, comparison, search, accessibility and downloads |
| `assets/catalog.json` | Source-level records, peer relationships and observation time |
| `assets/details.json` | Per-site display geometry, feature evidence and intersections |
| `assets/basemap.json` | Compiled geographic reference layers |
| `prepare_snapshot.py` | Optional regeneration and cross-checking against the submitted data and original v2 map |

To regenerate the data assets, run `python3 source/prepare_snapshot.py /path/to/submission.zip /path/to/original-v2.html` with the GDAL Python bindings installed. The script checks common record fields, projected areas, distances and intersections. A standard HTML rebuild uses the prepared assets directly.

## Data and attribution

The 25 November 2026 commercial snapshot contains 400 source records and 399 provisional location IDs. Counts describe the submitted OSM extract. Shared roofs contain whole-building geometry. Physical ownership, exclusive parking use and usable solar area require separate verification. Store coordinates and areas use EPSG:25832 with grid north up. Drawing coordinates preserve narrower intersections at higher precision than background context.

Retail sites, building and parking geometry are © OpenStreetMap contributors, ODbL 1.0. [OpenStreetMap copyright and licence](https://www.openstreetmap.org/copyright)

The German national outline uses georgique/world-geojson under GPL-3.0. The original German source, combined MultiPolygon and licence are included in the assets and in a downloadable archive inside the HTML. The atlas projects and generalizes the outline. [world-geojson](https://github.com/georgique/world-geojson)

Internal state boundaries are derived from Simplemaps polygons, CC BY 4.0. City label coordinates come from GeoNames, CC BY 4.0. [Simplemaps](https://simplemaps.com/gis/country/de) · [GeoNames](https://www.geonames.org/DE/largest-cities-in-germany.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Neighboring and wider European outlines use public-domain Natural Earth data at 1:50 million and 1:110 million. The wider-region source was converted from World Atlas TopoJSON. [Natural Earth](https://www.naturalearthdata.com/) · [World Atlas](https://github.com/topojson/world-atlas)
