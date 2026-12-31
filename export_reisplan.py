#!/usr/bin/env python3
"""Eropuit: per camping de routes die in het reisplan getoond worden, met vereenvoudigde lijn.
Gebruik: export_reisplan.py LAND.osm.pbf LAND
Gegevens: (c) OpenStreetMap-bijdragers, ODbL."""
import gzip, json, math, os, sys
import routes
import lussen
from meld import meld  # zet de meting als melding bij de run

# grenzen uit het bouwplan: tot en met de eerste is "kort", tot en met de tweede "halve dag"
GRENS = {"wandel": (5, 12), "fiets": (20, 45), "mtb": (20, 45)}
PER_GROEP = 4
ONDERWEG = ("uitzicht", "bezienswaardig", "kasteel", "molen", "museum", "waterval", "zwemplek", "vuurtoren",
            "ruine", "monument", "horeca", "ijs", "picknick", "water", "toilet", "oplaadpunt", "fietsenmaker",
            "boerderijwinkel", "speeltuin")

def groep(soort, km):
    a, b = GRENS[soort]
    return 0 if km <= a else 1 if km <= b else 2

def vereenvoudig(lijn, marge=8):
    """Douglas-Peucker in meters, zonder recursie."""
    if len(lijn) < 3:
        return list(lijn)
    k = math.cos(math.radians(lijn[0][0]))
    xy = [(p[1] * 111320 * k, p[0] * 111320) for p in lijn]
    houd, stapel = {0, len(lijn) - 1}, [(0, len(lijn) - 1)]
    while stapel:
        i, j = stapel.pop()
        (ax, ay), (bx, by) = xy[i], xy[j]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        ver, m = 0.0, None
        for n in range(i + 1, j):
            px, py = xy[n][0] - ax, xy[n][1] - ay
            t = max(0, min(1, (px * dx + py * dy) / l2)) if l2 else 0
            d = math.hypot(px - t * dx, py - t * dy)
            if d > ver:
                ver, m = d, n
        if ver > marge:
            houd.add(m)
            stapel += [(i, m), (m, j)]
    return [lijn[n] for n in sorted(houd)]

def plak(lijnen):
    """Aansluitende wegstukken tot langere lijnen, in beide richtingen."""
    over = [list(map(tuple, l)) for l in lijnen if len(l) > 1]
    uiteinde = {}
    for i, l in enumerate(over):
        for p in (l[0], l[-1]):
            uiteinde.setdefault(p, []).append(i)
    op, uit = set(), []
    def volg(lijn):
        while True:
            i = next((i for i in uiteinde.get(lijn[-1], ()) if i not in op), None)
            if i is None:
                return lijn
            op.add(i)
            l = over[i]
            lijn += (l if l[0] == lijn[-1] else l[::-1])[1:]
    for i, l in enumerate(over):
        if i not in op:
            op.add(i)
            uit.append(volg(volg(list(l))[::-1]))
    return uit

def stukken(lijst, lang=20, kort=5):
    """Lange of over de grens lopende fietsroutes in stukken van ongeveer 20 km, zodat er bij de camping toch iets te fietsen is."""
    uit = []
    for r in lijst:
        if r["soort"] != "fiets" or r.get("knooppuntnetwerk") or (r["compleet"] and r["km"] <= 60):
            continue
        delen = []
        for l in plak(r["lijnen"]):
            m = [0.0]
            for a, b in zip(l, l[1:]):
                m.append(m[-1] + routes.meter(a, b) / 1000)
            aantal = max(1, round(m[-1] / lang))
            begin = 0
            for n in range(1, aantal + 1):
                eind = len(l) - 1 if n == aantal else next(i for i, x in enumerate(m) if x >= m[-1] * n / aantal)
                if eind > begin and m[eind] - m[begin] >= kort:
                    delen.append((l[begin:eind + 1], round(m[eind] - m[begin], 1)))
                begin = eind
        for n, (l, km) in enumerate(delen):
            uit.append(dict(r, id=f"{r['id']}~{n}", km=km, lijnen=[l], compleet=True, rondje=False,
                            verhard_pct=None, veerpont=False, knooppunten=[], deel=round(r["km"])))
    return uit

def polyline(lijn):
    """Gecodeerde polyline, 5 decimalen."""
    uit, vorig = [], (0, 0)
    for p in lijn:
        nu = (round(p[0] * 1e5), round(p[1] * 1e5))
        for d in (nu[0] - vorig[0], nu[1] - vorig[1]):
            v = ~(d << 1) if d < 0 else d << 1
            while v >= 0x20:
                uit.append(chr((0x20 | (v & 0x1f)) + 63))
                v >>= 5
            uit.append(chr(v + 63))
        vorig = nu
    return "".join(uit)

def kies(dag, afstanden):
    """Per soort en groep de routes die het dichtstbij zijn; rondjes en routes met naam eerst."""
    bak = {}
    for rid, d in afstanden.items():
        r = dag.get(rid)
        if r:
            bak.setdefault((r["soort"], groep(r["soort"], r["km"])), []).append(
                (not r["rondje"], not r["naam"], d, str(rid), rid))
    return [[x[-1], x[2]] for k in sorted(bak) for x in sorted(bak[k])[:PER_GROEP]]

# officiele bronnen per land (zie bronnen.py); licenties staan in de bronvermelding van elke route
OFFICIEEL = {"no": ("no",), "fi": ("fi",), "se": ("se",), "dk": ("dk",), "ie": ("ie",), "de": ("by",), "fr": ("frp",), "ch": ("ch",), "it": ("it",), "gb": ("en",)}

def officieel(land):
    """Routes uit officiele bronnen. Een bron die niet lukt houdt de export niet tegen."""
    if land not in OFFICIEEL:
        return []
    import bronnen
    uit = []
    for naam in OFFICIEEL[land]:
        try:
            uit += list(getattr(bronnen, naam)())
        except Exception as e:
            meld(f"bron-mislukt-{land}", f"{naam}: {e!r}"[:500])
    return uit

def aanvullen(osm, extra, grens=50, deel=0.7):
    """Officiele routes die OpenStreetMap nog niet heeft, in dezelfde vorm als de OSM-routes."""
    punten = {id(r): [q for l in r["lijnen"] for q in routes.verdicht(l, 40)] for r in extra}
    nodig = {(r["soort"], x + i, y + j) for r in extra for x, y in map(routes.fijn, punten[id(r)])
             for i in (-1, 0, 1) for j in (-1, 0, 1)}
    raster = {}
    for r in osm:
        for l in r["lijnen"]:
            for q in routes.verdicht(l, 40):
                k = (r["soort"], *routes.fijn(q))
                if k in nodig:
                    raster.setdefault(k, []).append(q)
    def bekend(soort, q):
        x, y = routes.fijn(q)
        return any(routes.meter(q, p) <= grens for i in (-1, 0, 1) for j in (-1, 0, 1)
                   for p in raster.get((soort, x + i, y + j), ()))
    uit = []
    for r in extra:
        p = punten[id(r)][::3]
        if not p or sum(bekend(r["soort"], q) for q in p) >= deel * len(p):
            continue
        einden = {}
        for l in r["lijnen"]:
            for q in (l[0], l[-1]):
                einden[tuple(q)] = einden.get(tuple(q), 0) + 1
        uit.append({"id": r["id"], "soort": r["soort"], "naam": r["naam"], "km": r["km"], "bron": r["bron"],
                    "lijnen": r["lijnen"], "compleet": True, "knooppuntnetwerk": False,
                    "rondje": all(n % 2 == 0 for n in einden.values()), "verhard_pct": None,
                    "veerpont": False, "knooppunten": []})
    return uit

def klein(r):
    gezien, onderweg = set(), []
    for p in sorted(r["onderweg"], key=lambda p: (ONDERWEG.index(p["soort"]) if p["soort"] in ONDERWEG else 99, not p["naam"])):
        if p["soort"] not in ONDERWEG or (p["soort"], p["naam"]) in gezien:
            continue
        gezien.add((p["soort"], p["naam"]))
        onderweg.append([p["soort"], p["naam"], round(p["lat"], 5), round(p["lon"], 5)])
    uit = {"s": r["soort"], "n": r["naam"], "km": r["km"], "rond": r["rondje"], "verhard": r["verhard_pct"],
           "veer": r["veerpont"], "knp": r["knooppunten"][:40], "lijn": [polyline(vereenvoudig(l)) for l in plak(r["lijnen"])],
           "onderweg": onderweg[:25], "b": r.get("bron"), "deel": r.get("deel")}
    return {k: v for k, v in uit.items() if v not in (None, False, [])}

def tegels(land, plaatsen, keus, nodig):
    """Een bestand met gzip-blokken per tegel van 0,25 graad, plus een index: zo leest de server alleen wat nodig is."""
    bak = {}
    for cid, k in keus.items():
        lat, lon = plaatsen[cid][1]
        t = bak.setdefault(f"{math.floor(lat * 4)}_{math.floor(lon * 4)}", {"campings": [], "routes": {}})
        t["campings"].append({"lat": round(lat, 5), "lon": round(lon, 5), "r": k})
        for rid, _ in k:
            t["routes"][rid] = nodig[rid]
    idx, plek = {}, 0
    with open(f"uit/eropuit-{land}.dat", "wb") as f:
        for naam, t in sorted(bak.items()):
            blok = gzip.compress(json.dumps(t, ensure_ascii=False, separators=(",", ":")).encode(), 9)
            f.write(blok)
            idx[naam] = [plek, len(blok)]
            plek += len(blok)
    with open(f"uit/eropuit-{land}.idx.json", "w") as f:
        json.dump(idx, f, separators=(",", ":"))
    return len(bak), plek

def maat(b):
    return f"{b / 1e6:.1f} MB" if b >= 1e6 else f"{b / 1e3:.0f} kB"

def main(pad, land):
    rel, wegen, pois, campings, knopen, extra = routes.lees(pad)
    alle = list(routes.bouw(rel, wegen, pois, knopen))
    bron = officieel(land)
    erbij = aanvullen(alle, bron)
    alle += erbij
    rondjes = list(lussen.lussen(rel, wegen, campings, knopen))
    alle += rondjes
    lang = stukken(alle)
    alle += lang
    bij = routes.koppel(alle, pois, campings, extra)
    dag = {r["id"]: r for r in alle if not r["knooppuntnetwerk"] and r["compleet"] and 2 <= r["km"] <= 60}
    plaats = {cid: (naam, p) for cid, naam, p in campings}
    keus = {cid: k for cid, k in ((cid, kies(dag, a)) for cid, a in bij.items()) if k}
    nodig = {rid: klein(dag[rid]) for k in keus.values() for rid, _ in k}
    tekst = {rid: json.dumps(r, ensure_ascii=False, separators=(",", ":")) for rid, r in nodig.items()}
    pakket = sorted(len(gzip.compress(("[" + ",".join(tekst[i] for i, _ in k) + "]").encode())) for k in keus.values())
    os.makedirs("uit", exist_ok=True)
    with gzip.open(f"uit/eropuit-{land}-routes.ndjson.gz", "wt", encoding="utf-8") as f:
        for rid, t in tekst.items():
            f.write(f'{{"id":{json.dumps(rid)},{t[1:]}\n')
    with gzip.open(f"uit/eropuit-{land}-campings.ndjson.gz", "wt", encoding="utf-8") as f:
        for cid, k in keus.items():
            naam, p = plaats[cid]
            f.write(json.dumps({"id": cid, "naam": naam, "lat": round(p[0], 5), "lon": round(p[1], 5), "routes": k},
                               ensure_ascii=False) + "\n")
    aantal, groot = tegels(land, plaats, keus, nodig)
    ruw = sum(len(t.encode()) for t in tekst.values())
    meld(f"maat-{land}", "\n".join([
        f"tegelbestand: {maat(groot)} in {aantal} tegels",
        f"campings met routes: {len(keus)} van {len(campings)}", f"unieke routes: {len(nodig)}",
        f"rondjes over knooppunten: {len(rondjes)} gemaakt, {sum(1 for i in nodig if str(i).startswith('k'))} in gebruik",
        f"officiele routes: {len(bron)} gelezen, {len(erbij)} nieuw naast OSM, {sum(1 for r in nodig.values() if 'b' in r)} in gebruik",
        f"opslag routes: {maat(ruw)} (ingepakt {maat(os.path.getsize(f'uit/eropuit-{land}-routes.ndjson.gz'))})",
        f"opslag campingkoppeling: {maat(os.path.getsize(f'uit/eropuit-{land}-campings.ndjson.gz'))} ingepakt",
        (f"download per camping: midden {maat(pakket[len(pakket) // 2])}, 9 van 10 onder {maat(pakket[len(pakket) * 9 // 10])}, "
         f"grootste {maat(pakket[-1])}") if pakket else "geen pakketten"]))

if __name__ == "__main__":
    main(*sys.argv[1:])
