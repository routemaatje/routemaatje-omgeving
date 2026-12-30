#!/usr/bin/env python3
"""Haalt de officiele wandel- en fietsroutes van data.public.lu op, alleen bij een vrije licentie (CC0)."""
import json, os, time, urllib.parse, urllib.request

START = time.time()

def haal(url):
    v = urllib.request.Request(url, headers={"User-Agent": "Routemaatje-omgeving (info@routemaatje.nl)"})
    return urllib.request.urlopen(v, timeout=120).read()

os.makedirs("uit", exist_ok=True)
overzicht, gezien = [], set()
for zoek in ("sentiers de randonnee", "pistes cyclables", "vtt"):
    url = "https://data.public.lu/api/1/datasets/?page_size=60&q=" + urllib.parse.quote(zoek)
    for d in json.loads(haal(url))["data"]:
        if d["id"] in gezien:
            continue
        gezien.add(d["id"])
        regel = {"titel": d["title"], "slug": d["slug"], "licentie": d.get("license"), "bestanden": [],
                 "formaten": sorted({(r.get("format") or "?").lower() for r in d.get("resources", [])})}
        overzicht.append(regel)
        if d.get("license") != "cc-zero":
            continue
        geo = [r for r in d.get("resources", []) if any(x in ((r.get("format") or "") + " " + r.get("url", "")).lower()
                                                       for x in ("geojson", "gpkg", "shp", "shape", "kml", "gpx", "zip"))]
        geo.sort(key=lambda r: r.get("last_modified") or "", reverse=True)
        for r in geo[:3]:
            if time.time() - START > 900 or (r.get("filesize") or 0) > 100_000_000:
                continue
            print(d["slug"], r["url"], flush=True)
            staart = os.path.splitext(urllib.parse.urlparse(r["url"]).path)[1][:8] or "." + (r.get("format") or "dat").lower()
            naam = f"lu-{d['slug'][:60]}-{len(regel['bestanden'])}{staart}"
            try:
                open("uit/" + naam, "wb").write(haal(r["url"]))
                regel["bestanden"].append(naam)
            except Exception as e:
                regel.setdefault("fout", str(e))
json.dump(overzicht, open("uit/lu-overzicht.json", "w"), ensure_ascii=False, indent=1)
print(sum(len(x["bestanden"]) for x in overzicht), "bestanden uit", len(overzicht), "datasets")
