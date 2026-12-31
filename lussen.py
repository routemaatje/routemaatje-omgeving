#!/usr/bin/env python3
"""Rondjes over het knooppuntennetwerk (wandelen en fietsen), beginnend vlak bij een camping.
Gegevens: (c) OpenStreetMap-bijdragers, ODbL."""
import collections, heapq, math
import routes

DOEL = {"wandel": (5, 10), "fiets": (20, 35)}
BIJ = 2000  # zo ver mag het netwerk van de camping liggen (meters)

def graaf(rel, wegen, soort, knopen):
    """Knopen zijn uiteinden, kruisingen en genummerde punten; elke kant draagt zijn lijn."""
    netwerk = "hiking foot".split() if soort == "wandel" else ["bicycle"]
    ids = {w for t, leden in rel.values() if t.get("network:type") == "node_network" and t.get("route") in netwerk for w in leden if w in wegen}
    keer = collections.Counter(n for w in ids for n, _ in wegen[w][0])
    g = collections.defaultdict(list)
    for w in ids:
        punten, surface, veer = wegen[w]
        stuk = [punten[0]]
        for i, p in enumerate(punten[1:], 1):
            stuk.append(p)
            if i == len(punten) - 1 or keer[p[0]] > 1 or (soort, p[0]) in knopen:
                lijn = [q for _, q in stuk]
                m = sum(routes.meter(a, b) for a, b in zip(lijn, lijn[1:]))
                a, b = stuk[0][0], p[0]
                if a != b and m > 0:
                    nr = (w, i)
                    g[a].append((b, m, nr, lijn, surface, veer))
                    g[b].append((a, m, nr, lijn[::-1], surface, veer))
                stuk = [p]
    return g

def paden(g, start, grens, straf=frozenset()):
    """Kortste paden vanaf start. Kanten in straf tellen vijf keer zo zwaar (zo min mogelijk heen-en-weer)."""
    best, voor, rij = {start: 0.0}, {}, [(0.0, start)]
    while rij:
        d, u = heapq.heappop(rij)
        if d > best[u]:
            continue
        for kant in g[u]:
            v, m, nr = kant[0], kant[1], kant[2]
            nd = d + (m * 5 if nr in straf else m)
            if nd <= grens and nd < best.get(v, 1e18):
                best[v], voor[v] = nd, (u, kant)
                heapq.heappush(rij, (nd, v))
    return best, voor

def terug(voor, start, eind):
    uit, v = [], eind
    while v != start:
        u, kant = voor[v]
        uit.append(kant)
        v = u
    return uit[::-1]

def lus(g, start, heen, voor, km):
    """Een rondje van ongeveer km: naar twee tussenpunten op een derde van de lengte en weer terug."""
    doel = km * 1000
    ring = sorted((n for n, d in heen.items() if 0.22 * doel <= d <= 0.42 * doel), key=lambda n: (abs(heen[n] - doel / 3), n))
    beste = None
    for a in ring[::max(1, len(ring) // 6)][:6]:
        deel1 = terug(voor, start, a)
        gebruikt = {k[2] for k in deel1}
        va, voor_a = paden(g, a, doel * 0.7, gebruikt)
        kandidaten = sorted((n for n in ring if n != a and n in va and 0.2 * doel <= va[n] <= 0.5 * doel),
                            key=lambda n: (abs(va[n] + heen[n] - 2 * doel / 3), n))
        for b in kandidaten[:4]:
            deel2 = terug(voor_a, a, b)
            vb, voor_b = paden(g, b, doel * 0.9, gebruikt | {k[2] for k in deel2})
            if start not in vb:
                continue
            tocht = deel1 + deel2 + terug(voor_b, b, start)
            totaal = sum(k[1] for k in tocht)
            tel = collections.Counter(k[2] for k in tocht)
            dubbel = sum(k[1] for k in tocht if tel[k[2]] > 1) / totaal
            if 0.75 * doel <= totaal <= 1.3 * doel and dubbel <= 0.2:
                score = dubbel * 3 + abs(totaal - doel) / doel
                if not beste or score < beste[0]:
                    beste = (score, totaal, tocht)
        if beste and beste[0] < 0.15:
            break
    return beste

def lussen(rel, wegen, campings, knopen):
    for soort, lengtes in DOEL.items():
        g = graaf(rel, wegen, soort, knopen)
        if not g:
            continue
        waar = {}
        for kanten in g.values():
            for k in kanten:
                waar[k[0]] = k[3][-1]
        raster = collections.defaultdict(list)
        for n, p in waar.items():
            if (soort, n) in knopen:
                raster[routes.cel(p)].append((n, p))
        gedaan = set()
        for _, _, plek in campings:
            dichtbij = [(routes.meter(plek, p), n) for k in routes.buren(plek) for n, p in raster.get(k, ())]
            if not dichtbij or min(dichtbij)[0] > BIJ:
                continue
            start = min(dichtbij)[1]
            if start in gedaan:
                continue
            gedaan.add(start)
            heen, voor = paden(g, start, max(lengtes) * 1000 * 0.45)
            for km in lengtes:
                uit = lus(g, start, heen, voor, km)
                if not uit:
                    continue
                _, totaal, tocht = uit
                lijn, knp, punt = [tocht[0][3][0]], [knopen[(soort, start)]], start
                verhard = bekend = 0.0
                veer = False
                for v, m, _, stuk, surface, boot in tocht:
                    lijn += stuk[1:]
                    veer = veer or boot
                    if surface:
                        bekend += m
                        verhard += m if surface in routes.VERHARD else 0
                    nr = knopen.get((soort, v))
                    if nr and nr != knp[-1]:
                        knp.append(nr)
                yield {"id": f"k{soort[0]}{start}-{km}", "soort": soort, "naam": None, "km": round(totaal / 1000, 1),
                       "lijnen": [[(round(a, 5), round(b, 5)) for a, b in lijn]], "rondje": True, "compleet": True,
                       "knooppuntnetwerk": False, "knooppunten": knp, "veerpont": veer,
                       "verhard_pct": round(100 * verhard / bekend) if bekend >= 0.7 * totaal and bekend else None}
