#!/usr/bin/env python3
"""Verdeelt punten uit het Europa-bestand over landen (grenzen: Natural Earth) en maakt per land water-LAND.ndjson.gz.
Gebruik: water_rest.py grenzen.geojson invoer.geojsonseq dk,hr,si,gr"""
import json, sys
from shapely.geometry import Point, shape
from shapely.strtree import STRtree
import water

MARGE = 0.1  # graden: punten op strand of steiger net buiten de grens tellen mee

grenzen, invoer, landen = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
vormen, codes = [], []
for f in json.load(open(grenzen, encoding="utf-8"))["features"]:
    g = shape(f["geometry"])
    for deel in getattr(g, "geoms", [g]):
        vormen.append(deel)
        codes.append(f["properties"].get("ISO_A2_EH", "").lower())
boom = STRtree(vormen)
uit = {l: open(f"{l}.geojsonseq", "w", encoding="utf-8") for l in landen}
for regel in open(invoer, encoding="utf-8"):
    tekst = regel.strip("\x1e\n ")
    if not tekst:
        continue
    xy = water.punten(json.loads(tekst)["geometry"])
    p = Point(sum(x for x, _ in xy) / len(xy), sum(y for _, y in xy) / len(xy))
    i = boom.nearest(p)
    if codes[i] in uit and vormen[i].distance(p) <= MARGE:
        uit[codes[i]].write(tekst + "\n")
for l, f in uit.items():
    f.close()
    water.main(l, f"{l}.geojsonseq", f"water-{l}.ndjson.gz")
