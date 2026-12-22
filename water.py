#!/usr/bin/env python3
"""Zet osmium-uitvoer (geojsonseq) om naar water-LAND.ndjson.gz voor de Routemaatje Waterwijzer.
Gebruik: water.py LAND invoer.geojsonseq uitvoer.ndjson.gz"""
import gzip, json, sys

SOORT = {"water_point": "tank", "sanitary_dump_station": "lozen", "shower": "douche"}
TAGS = ("amenity", "access", "fee", "water_point", "drinking_water", "opening_hours")


def punten(geom):
    c = geom["coordinates"]
    while isinstance(c[0], list):
        if isinstance(c[0][0], list):
            c = [p for deel in c for p in deel]
        else:
            return c
    return [c]


def main(land, invoer, uitvoer):
    uit, gezien = [], set()
    for regel in open(invoer, encoding="utf-8"):
        regel = regel.strip("\x1e\n ")
        if not regel:
            continue
        f = json.loads(regel)
        p, t = f.get("properties", {}), f.get("id")
        soort = SOORT.get(p.get("amenity"))
        if not soort or p.get("access") in ("private", "no"):
            continue
        xy = punten(f["geometry"])
        lon = (min(x for x, _ in xy) + max(x for x, _ in xy)) / 2
        lat = (min(y for _, y in xy) + max(y for _, y in xy)) / 2
        sleutel = str(t)
        if sleutel in gezien:
            continue
        gezien.add(sleutel)
        uit.append({"i": sleutel, "soort": soort, "naam": p.get("name", "")[:160],
                    "lat": round(lat, 6), "lon": round(lon, 6),
                    "tags": {k: p[k] for k in TAGS if k in p}})
    with gzip.open(uitvoer, "wt", encoding="utf-8") as g:
        g.write(json.dumps({"_meta": {"land": land, "aantal": len(uit)}}) + "\n")
        for r in uit:
            g.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(land, len(uit), "punten")


if __name__ == "__main__":
    main(*sys.argv[1:4])
