#!/usr/bin/env python3
"""Verkent open routebronnen (NO, FI, FR): licentie, downloadadres en vorm van de gegevens."""
import json, urllib.parse, urllib.request

def haal(url):
    v = urllib.request.Request(url, headers={"User-Agent": "Routemaatje-omgeving (info@routemaatje.nl)", "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(v, timeout=120).read())

def meld(titel, tekst):
    tekst = tekst[:20000].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::notice title={titel}::{tekst}", flush=True)

def kort(o, n=60):
    if isinstance(o, dict):
        return {k: kort(v, n) for k, v in o.items()}
    if isinstance(o, list):
        return [kort(v, n) for v in o[:3]] + ([f"... {len(o)} totaal"] if len(o) > 3 else [])
    return o[:n] if isinstance(o, str) else o

def fi():
    cats = haal("https://api.lipas.fi/v2/sports-site-categories")
    lijst = cats if isinstance(cats, list) else cats.get("items", [])
    meld("fi-typen", "\n".join(f"{c.get('type-code')} {c.get('geometry-type')} {(c.get('name') or {}).get('en')}"
                               for c in lijst if str(c.get("type-code", "")).startswith("4")))
    d = haal("https://api.lipas.fi/v2/sports-sites?type-codes=4405&page-size=2&page=1")
    meld("fi-voorbeeld", json.dumps(kort(d), ensure_ascii=False))

def no():
    s = haal("https://kartkatalog.geonorge.no/api/search?limit=8&text=" + urllib.parse.quote("Tur- og friluftsruter"))
    res = s.get("Results", [])
    meld("no-zoek", "\n".join(f"{r.get('Uuid')} | {r.get('Type')} | {r.get('Title')} | {r.get('DistributionProtocol')} | {r.get('DistributionUrl')}" for r in res))
    uid = next(r["Uuid"] for r in res if r.get("Type") == "dataset")
    m = haal("https://kartkatalog.geonorge.no/api/getdata/" + uid)
    meld("no-licentie", json.dumps({k: m.get(k) for k in ("Title", "Constraints", "DistributionDetails", "DistributionUrl")}, ensure_ascii=False))
    meld("no-download", json.dumps(kort(haal("https://nedlasting.geonorge.no/api/capabilities/" + uid), 200), ensure_ascii=False))

def fr():
    s = haal("https://www.data.gouv.fr/api/1/datasets/?page_size=5&q=datatourisme")
    uit = []
    for d in s["data"]:
        uit.append(f"## {d['title']} | {d.get('license')} | {d['slug']}")
        uit += [f"- {r.get('title')} | {r.get('format')} | {r.get('filesize')} | {r.get('url')}" for r in d.get("resources", [])[:8]]
    meld("fr-bestanden", "\n".join(uit))

for f in (fi, no, fr):
    try:
        f()
    except Exception as e:
        meld(f"fout-{f.__name__}", repr(e))
