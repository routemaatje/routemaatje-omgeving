#!/usr/bin/env python3
"""Officiele routebronnen naast OpenStreetMap. Gebruik: bronnen.py no|fi CAMPINGS.osm.pbf
no: (c) Kartverket, Turrutebasen, CC BY 4.0.  fi: (c) Lipas, Jyvaskylan yliopisto, CC BY 4.0."""
import collections, gzip, io, json, os, sys, urllib.request, zipfile
import xml.etree.ElementTree as ET
import routes

UA = {"User-Agent": "Routemaatje-omgeving (info@routemaatje.nl)", "Accept": "application/json"}

def haal(url, data=None):
    kop = dict(UA, **({"Content-Type": "application/json"} if data else {}))
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=kop), timeout=300).read()

def route(rid, bron, soort, naam, lijnen, extra):
    m = sum(routes.meter(a, b) for l in lijnen for a, b in zip(l, l[1:]))
    return {"id": rid, "bron": bron, "soort": soort, "naam": naam, "km": round(m / 1000, 1),
            "lijnen": [[(round(a, 5), round(b, 5)) for a, b in l] for l in lijnen], "extra": extra}

def fi():
    soorten = {4403: "wandel", 4404: "wandel", 4405: "wandel", 4411: "mtb", 4412: "fiets"}
    pagina, paginas = 1, 1
    while pagina <= paginas:
        d = json.loads(haal("https://api.lipas.fi/v2/sports-sites?type-codes=4403,4404,4405,4411,4412"
                            f"&page-size=100&page={pagina}"))
        paginas = d["pagination"]["total-pages"]
        pagina += 1
        for x in d["items"]:
            if x.get("status") != "active":
                continue
            fc = ((x.get("location") or {}).get("geometries") or {}).get("features", [])
            lijnen = [[(c[1], c[0]) for c in f["geometry"]["coordinates"]] for f in fc
                      if f.get("geometry", {}).get("type") == "LineString"]
            if lijnen:
                yield route(f"fi-{x['lipas-id']}", "Lipas CC BY 4.0", soorten[x["type"]["type-code"]], x.get("name"),
                            lijnen, {k: x[k] for k in ("www", "comment") if x.get(k)})

def no():
    from pyproj import Transformer
    uid = "d1422d17-6d95-4ef1-96ab-8af31744dd63"
    order = {"email": "info@routemaatje.nl", "usageGroup": "Næringsliv", "usagePurpose": ["friluftsliv"], "orderLines": [{
        "metadataUuid": uid, "areas": [{"code": "0000", "type": "landsdekkende", "name": "Hele landet"}],
        "formats": [{"name": "GML"}], "projections": [{"code": "25833"}]}]}
    antwoord = json.loads(haal("https://nedlasting.geonorge.no/api/order", json.dumps(order).encode()))
    naar = Transformer.from_crs(25833, 4326, always_xy=True)
    groep = collections.defaultdict(list)
    for bestand in antwoord["files"]:
        print(bestand.get("name"), bestand.get("downloadUrl"), flush=True)
        z = zipfile.ZipFile(io.BytesIO(haal(bestand["downloadUrl"])))
        for naam in z.namelist():
            if not naam.lower().endswith(".gml"):
                continue
            for _, el in ET.iterparse(z.open(naam)):
                laag = el.tag.split("}")[-1]
                if laag not in ("Fotrute", "Sykkelrute"):
                    continue
                namen, nummers, lijnen = [], [], []
                for k in el.iter():
                    t = k.tag.split("}")[-1]
                    if t == "rutenavn" and k.text:
                        namen.append(k.text.strip())
                    elif t == "rutenummer" and k.text:
                        nummers.append(k.text.strip())
                    elif t == "posList" and k.text:
                        dim = int(k.get("srsDimension") or el.get("srsDimension") or 2)
                        v = [float(a) for a in k.text.split()]
                        lon, lat = naar.transform(v[0::dim], v[1::dim])
                        lijnen.append(list(zip(lat, lon)))
                for i, rn in enumerate(namen or nummers):
                    sleutel = (laag, rn, nummers[i] if i < len(nummers) else "")
                    groep[sleutel] += lijnen
                el.clear()
    for n, ((laag, naam, nummer), lijnen) in enumerate(groep.items()):
        yield route(f"no-{n}", "Kartverket CC BY 4.0", "wandel" if laag == "Fotrute" else "fiets", naam,
                    lijnen, {"nummer": nummer} if nummer else {})

def dag(lijst, soort):
    return {r["id"] for r in lijst if r["soort"] == soort and 2 <= r["km"] <= 60}

def main(land, pad):
    officieel = list({"no": no, "fi": fi}[land]())
    rel, wegen, _, campings, knopen, _ = routes.lees(pad)
    osm = [r for r in routes.bouw(rel, wegen, [], knopen) if r["compleet"] and not r["knooppuntnetwerk"]]
    for r in osm:
        r["id"] = f"osm-{r['id']}"
    bij = routes.koppel(osm + officieel, [], campings, {})
    uit = [f"# Officiele bron {land}", f"- Campings en camperplaatsen: {len(campings)}",
           f"- Officiele routes met lijn: {len(officieel)}"]
    for s in ("wandel", "fiets", "mtb"):
        a, b = dag(osm, s), dag(officieel, s)
        met_a = {c for c, v in bij.items() if any(i in a for i in v)}
        met_b = {c for c, v in bij.items() if any(i in b for i in v)}
        uit.append(f"- {s}: officiele dagroutes {len(b)}; campings OSM {len(met_a)}, officieel {len(met_b)}, "
                   f"samen {len(met_a | met_b)} (erbij {len(met_b - met_a)})")
    os.makedirs("uit", exist_ok=True)
    with gzip.open(f"uit/officieel-{land}.ndjson.gz", "wt", encoding="utf-8") as f:
        for r in officieel:
            r.pop("onderweg", None)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    open(f"uit/rapport-bron-{land}.md", "w", encoding="utf-8").write("\n".join(uit) + "\n")

if __name__ == "__main__":
    main(*sys.argv[1:])
