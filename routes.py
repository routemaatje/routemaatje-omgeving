#!/usr/bin/env python3
"""Proef Eropuit: bewegwijzerde wandel-, fiets- en mountainbikeroutes bij campings.
Gebruik: routes.py LAND.osm.pbf LAND [uitmap]
Gegevens: (c) OpenStreetMap-bijdragers, ODbL."""
import collections, gzip, json, math, os, sys
import osmium

SOORT = {"hiking": "wandel", "foot": "wandel", "bicycle": "fiets", "mtb": "mtb"}
BIJ_CAMPING, LANGS = 3000, 150
VERHARD = {"asphalt", "paved", "concrete", "paving_stones", "sett", "concrete:plates", "concrete:lanes"}
POI = {("tourism", "viewpoint"): "uitzicht", ("tourism", "attraction"): "bezienswaardig",
       ("historic", "castle"): "kasteel", ("man_made", "windmill"): "molen",
       ("amenity", "cafe"): "horeca", ("amenity", "restaurant"): "horeca",
       ("tourism", "picnic_site"): "picknick", ("leisure", "picnic_table"): "picknick",
       ("amenity", "drinking_water"): "water", ("amenity", "toilets"): "toilet",
       ("amenity", "charging_station"): "oplaadpunt", ("shop", "bicycle"): "fietsenmaker",
       ("tourism", "museum"): "museum", ("tourism", "artwork"): "kunstwerk",
       ("tourism", "information"): "infopunt", ("historic", "ruins"): "ruine",
       ("historic", "monument"): "monument", ("historic", "memorial"): "gedenkteken",
       ("man_made", "watermill"): "molen", ("man_made", "lighthouse"): "vuurtoren",
       ("natural", "peak"): "top", ("waterway", "waterfall"): "waterval",
       ("natural", "spring"): "bron", ("leisure", "swimming_area"): "zwemplek",
       ("leisure", "playground"): "speeltuin", ("leisure", "bird_hide"): "vogelkijkhut",
       ("amenity", "pub"): "horeca", ("amenity", "ice_cream"): "ijs",
       ("shop", "bakery"): "bakker", ("shop", "supermarket"): "supermarkt",
       ("shop", "farm"): "boerderijwinkel", ("amenity", "bench"): "bankje",
       ("amenity", "shelter"): "schuilplek", ("amenity", "parking"): "parkeren",
       ("amenity", "bicycle_repair_station"): "reparatiepunt",
       ("amenity", "bicycle_rental"): "fietsverhuur", ("emergency", "defibrillator"): "aed",}
ROUTE_EXTRA = ("description", "description:nl", "website", "wikipedia", "wikidata", "operator",
               "from", "to", "ascent", "descent", "distance", "roundtrip", "wheelchair")
POI_EXTRA = ("website", "wikipedia", "wikidata", "wheelchair", "dog", "fee", "opening_hours", "ele")

def meter(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return 111320 * math.hypot(a[0] - b[0], (a[1] - b[1]) * k)

def cel(p):
    return (int(p[0] / 0.03), int(p[1] / 0.045))

def buren(p):
    x, y = cel(p)
    return [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]

def fijn(p):
    # cellen van minstens 150 m (tot 70 graden noorderbreedte), zodat de buurcellen volstaan
    return (int(p[0] / 0.0015), int(p[1] / 0.004))

def verdicht(lijn, stap=100):
    for a, b in zip(lijn, lijn[1:]):
        n = max(1, int(meter(a, b) // stap) + 1)
        for i in range(n):
            yield (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
    if lijn:
        yield lijn[-1]

def poi_soort(t):
    for (k, v), naam in POI.items():
        if t.get(k) == v:
            if naam == "oplaadpunt" and t.get("bicycle") != "yes":
                continue
            return naam

def lees(pad):
    routes, nodig, extra = {}, set(), {}
    for r in osmium.FileProcessor(pad, osmium.osm.RELATION):
        t = dict(r.tags)
        if t.get("type") != "route" or t.get("route") not in SOORT:
            continue
        leden = [m.ref for m in r.members if m.type == "w"]
        routes[r.id] = (t, leden)
        nodig.update(leden)
    wegen, pois, campings = {}, [], []
    for o in osmium.FileProcessor(pad).with_locations():
        t = dict(o.tags)
        if o.is_node():
            p = (o.lat, o.lon)
        elif o.is_way():
            punten = [(n.ref, (n.lat, n.lon)) for n in o.nodes if n.location.valid()]
            if o.id in nodig and len(punten) > 1:
                wegen[o.id] = (punten, t.get("surface"), t.get("route") == "ferry")
            if not punten:
                continue
            p = tuple(sum(c) / len(punten) for c in zip(*[q for _, q in punten]))
        else:
            continue
        if t.get("tourism") in ("camp_site", "caravan_site"):
            campings.append((("n" if o.is_node() else "w") + str(o.id), t.get("name"), p))
        soort = poi_soort(t)
        if soort:
            meer = {k: t[k] for k in POI_EXTRA if k in t}
            if meer:
                extra[(t.get("name"), p)] = meer
            pois.append((soort, t.get("name"), p))
    knopen = {}
    for o in osmium.FileProcessor(pad, osmium.osm.NODE):
        for sleutel, s in (("rwn_ref", "wandel"), ("rcn_ref", "fiets")):
            if sleutel in o.tags:
                knopen[(s, o.id)] = o.tags[sleutel]
    return routes, wegen, pois, campings, knopen, extra

def bouw(routes, wegen, pois, knopen):
    for rid, (t, leden) in routes.items():
        delen = [wegen[w] for w in leden if w in wegen]
        if not delen:
            continue
        s = SOORT[t["route"]]
        lengte = verhard = bekend = 0.0
        einden, knp = collections.Counter(), []
        for punten, surface, veer in delen:
            d = sum(meter(a[1], b[1]) for a, b in zip(punten, punten[1:]))
            lengte += d
            if surface:
                bekend += d
                verhard += d if surface in VERHARD else 0
            einden[punten[0][0]] += 1
            einden[punten[-1][0]] += 1
            for nid, _ in punten:
                ref = knopen.get((s, nid))
                if ref and (not knp or knp[-1] != ref):
                    knp.append(ref)
        yield {"id": rid, "soort": s, "naam": t.get("name") or t.get("ref"),
               "netwerk": t.get("network"), "extra": {k: t[k] for k in ROUTE_EXTRA if k in t}, "mtb_schaal": t.get("mtb:scale"), "markering": t.get("osmc:symbol"),
               "knooppuntnetwerk": t.get("network:type") == "node_network",
               "km": round(lengte / 1000, 1),
               "compleet": len(delen) == len(leden),
               "rondje": all(n % 2 == 0 for n in einden.values()),
               "verhard_pct": round(100 * verhard / bekend) if bekend >= 0.7 * lengte and bekend else None,
               "veerpont": any(v for _, _, v in delen), "knooppunten": knp,
               "lijnen": [[(round(p[0], 5), round(p[1], 5)) for _, p in punten] for punten, _, _ in delen]}

def koppel(lijst, pois, campings, extra):
    raster = collections.defaultdict(list)
    for soort, naam, p in pois:
        raster[fijn(p)].append((soort, naam, p))
    camp = collections.defaultdict(list)
    for c in campings:
        camp[cel(c[2])].append(c)
    bij = collections.defaultdict(dict)
    for r in lijst:
        langs, gezien = {}, set()
        for lijn in r["lijnen"]:
            for q in verdicht(lijn):
                fx, fy = fijn(q)
                for k in ((fx + i, fy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                    for i, x in enumerate(raster.get(k, ())):
                        if (k, i) not in langs and meter(q, x[2]) <= LANGS:
                            langs[(k, i)] = x
                # campings: een keer per blokje van ongeveer 100 m is genoeg
                blok = (int(q[0] / 0.001), int(q[1] / 0.0015))
                if blok in gezien:
                    continue
                gezien.add(blok)
                for k in buren(q):
                    for cid, _, p in camp.get(k, ()):
                        d = meter(q, p)
                        if d <= BIJ_CAMPING and d < bij[cid].get(r["id"], 1e9):
                            bij[cid][r["id"]] = round(d)
        r["onderweg"] = [{"soort": s, "naam": n, "lat": p[0], "lon": p[1], **extra.get((n, p), {})} for s, n, p in langs.values()]
    return bij

def rapport(land, lijst, bij, campings):
    uit = [f"# Proef Eropuit {land}", "", "Gegevens: (c) OpenStreetMap-bijdragers, ODbL.", "",
           f"- Campings en camperplaatsen: {len(campings)}"]
    soort_van = {r["id"]: r["soort"] for r in lijst}
    for s in ("wandel", "fiets", "mtb"):
        rs = [r for r in lijst if r["soort"] == s]
        met = sum(1 for v in bij.values() if any(soort_van[i] == s for i in v))
        uit += ["", f"## {s}", f"- Routes: {len(rs)}",
                f"- Campings met minstens 1 route binnen 3 km: {met}"]
        for label, f in (("met naam", lambda r: r["naam"]), ("met markering", lambda r: r["markering"]),
                         ("compleet", lambda r: r["compleet"]), ("rondje", lambda r: r["rondje"]),
                         ("ondergrond bekend", lambda r: r["verhard_pct"] is not None),
                         ("met knooppunten", lambda r: r["knooppunten"]),
                         ("met iets onderweg", lambda r: r["onderweg"])):
            n = sum(1 for r in rs if f(r))
            uit.append(f"- {label}: {n} ({round(100 * n / len(rs)) if rs else 0}%)")
        # kant-en-klare dagroutes: geen los stukje van een knooppuntennetwerk, 2 tot 60 km, volledig
        dag = {r["id"]: r for r in rs if not r["knooppuntnetwerk"] and r["compleet"] and 2 <= r["km"] <= 60}
        rond = {i for i, r in dag.items() if r["rondje"]}
        uit += [f"- dagroutes: {len(dag)}", f"- dagrondjes: {len(rond)}",
                f"- campings met dagroute binnen 3 km: {sum(1 for v in bij.values() if any(i in dag for i in v))}",
                f"- campings met dagrondje binnen 3 km: {sum(1 for v in bij.values() if any(i in rond for i in v))}"]
    return "\n".join(uit) + "\n"

def main(pad, land, map_="uit"):
    routes, wegen, pois, campings, knopen, extra = lees(pad)
    lijst = list(bouw(routes, wegen, pois, knopen))
    bij = koppel(lijst, pois, campings, extra)
    os.makedirs(map_, exist_ok=True)
    gebruikt = {i for v in bij.values() for i in v}
    with gzip.open(f"{map_}/routes-{land}.ndjson.gz", "wt", encoding="utf-8") as f:
        for r in lijst:
            if r["id"] in gebruikt:
                f.write(json.dumps({"t": "route", **r}, ensure_ascii=False) + "\n")
        for cid, naam, p in campings:
            if cid in bij:
                f.write(json.dumps({"t": "camping", "id": cid, "naam": naam, "lat": p[0], "lon": p[1], "routes": bij[cid]}, ensure_ascii=False) + "\n")
    with open(f"{map_}/rapport-{land}.md", "w", encoding="utf-8") as f:
        f.write(rapport(land, lijst, bij, campings))

if __name__ == "__main__":
    main(*sys.argv[1:])
