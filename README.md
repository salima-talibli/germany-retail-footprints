# Mapping DIY stores and parking in Germany

**Salima Talibli** · Python · PostgreSQL/PostGIS · OpenStreetMap · JavaScript

[**Explore the interactive atlas →**](https://salima-talibli.github.io/germany-retail-footprints/) · [Downloadable CSV](output/commercial_poi_final.csv) · [Run the analysis](PIPELINE.md)

[![Map of 107 HORNBACH and 293 toom records in Germany and a breakdown of the parking evidence](docs/overview.png)](https://salima-talibli.github.io/germany-retail-footprints/)

## Can a nearby parking lot be linked to a particular store?

A store can share a building or a car park with several businesses. Assigning every nearby polygon to the closest shop can overstate how much land it uses. This project measures building footprints and separates parking matches by the evidence behind them.

Of 400 OpenStreetMap records, **47 had a parking match based on operator or brand**. Spatial rules supplied another 251 estimates, bringing coverage from 11.75% to 74.5%. The other 102 records have no parking estimate. Missing data does not mean there is no parking.

| Parking evidence | HORNBACH | toom | Total |
|---|---:|---:|---:|
| Operator or brand match | 19 | 28 | 47 |
| Spatial estimate | 75 | 176 | 251 |
| Unavailable | 13 | 89 | 102 |
| **Source records** | **107** | **293** | **400** |

## Try three views

1. **Compare Berlin** shows two stores at the same scale. Compare the building outlines and the evidence for each parking area.
2. **Garbsen → Zoom to overlap** shows why a match deserves scrutiny. One 292.68 m² building component overlaps the store polygon by just 0.0999 m².
3. **Review flagged records** highlights shared buildings and possible duplicates. Filter the results and select **Export CSV** to examine the records behind the map.

For offline use, download the repository, extract it and open [docs/index.html](docs/index.html) in a browser. The atlas includes its own map data.

## From OpenStreetMap to the atlas

1. **Collect.** Query Overpass for HORNBACH and toom locations in Germany and retrieve nearby building and parking features. The snapshot dates to 25 November 2026.
2. **Measure.** Validate geometry and use ETRS89 / UTM zone 32N (EPSG:25832) to measure distances in metres and areas in square metres.
3. **Match.** Associate buildings with stores and distinguish parking evidence from spatial candidates. Keep the original OSM identifiers so each result can be checked.
4. **Validate.** Check geometries and identifiers in PostGIS. Consolidate one alias into the provisional location view while retaining all 400 source records. Seven possible duplicate pairs still need review.
5. **Present.** Package the resulting geometry, filters and site details in one HTML file.

## What the results support

Building footprints were available for 399 of 400 records. They approximate gross roof area. A shared building can include other businesses, and a nearby car park may serve several sites. The results can help prioritize site visits. They cannot establish ownership, exclusive use or usable solar area.

## Reproduce and inspect the analysis

| Goal | Start here |
|---|---|
| Run the Berlin example or nationwide pipeline | [Setup and test instructions](PIPELINE.md) |
| Rebuild the interactive map | [Atlas source and tests](atlas/source/README.md) |
| Understand the output fields | [Schema](SCHEMA_MAPPING.md) |
| Check matching assumptions | [Limitations](LIMITATIONS.md) and [parking report](output/parking_quality_report.json) |
| Inspect the 399 provisional locations | [Location data](output/commercial_poi_locations.json) |

## Data and credits

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. See the [data notice](DATA_LICENSE.md). The overview and atlas use the German outline from georgique/world-geojson (GPL-3.0), state borders from Simplemaps and city labels from GeoNames (CC BY 4.0). See [map sources and licenses](atlas/source/README.md#data-and-attribution).
