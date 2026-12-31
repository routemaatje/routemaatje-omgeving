#!/usr/bin/env python3
"""Verkent meer open routebronnen: kopregels en licenties."""
import json, urllib.parse, urllib.request

UA = {"User-Agent": "Routemaatje-omgeving (info@routemaatje.nl)"}

def open_(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90)

def meld(titel, tekst):
    tekst = tekst[:8000].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::notice title={titel}::{tekst}", flush=True)

def ckan(basis, q):
    d = json.load(open_(f"{basis}/api/3/action/package_search?rows=6&q=" + urllib.parse.quote(q)))["result"]
    uit = [f"{d['count']} treffers"]
    for p in d["results"]:
        titel = p.get("title")
        uit.append(f"## {titel} | {p.get('license_id')} | {p.get('name')}")
        uit += [f"- {r.get('format')} | {r.get('url') or r.get('download_url')}"[:200] for r in p.get("resources", [])[:4]]
    return "\n".join(uit)

def fr():
    s = json.load(open_("https://www.data.gouv.fr/api/1/datasets/datatourisme-la-plateforme-nationale-des-donnees-touristiques/"))
    url = next(r["url"] for r in s["resources"] if r["title"] == "datatourisme-tour.csv")
    f = open_(url)
    return "\n".join(f.readline().decode("utf-8", "replace")[:900] for _ in range(4))

for titel, f in (("fr-kop", fr),
                 ("ch", lambda: ckan("https://ckan.opendata.swiss", "swisstlm3d wanderwege")),
                 ("ie", lambda: ckan("https://data.gov.ie", "trails")),
                 ("gb", lambda: ckan("https://ckan.publishing.service.gov.uk", "national trails")),
                 ("at", lambda: ckan("https://www.data.gv.at/katalog", "wanderwege radwege")),
                 ("it", lambda: ckan("https://dati.gov.it/opendata", "sentieri escursionistici")),
                 ("es", lambda: ckan("https://datos.gob.es/apidata", "senderos")),
                 ("de-by", lambda: ckan("https://open.bydata.de", "freizeitwege")),
                 ("se", lambda: open_("https://geodata.naturvardsverket.se/nedladdning/").read().decode("utf-8", "replace")[:3000]),
                 ("dk", lambda: open_("https://geofa.geodanmark.dk/api/v2/sql/fkg?q=" + urllib.parse.quote("select * from fkg.t_5802_fac_li limit 1") + "&srs=4326").read().decode()[:3000])):
    try:
        meld(titel, f())
    except Exception as e:
        meld(f"fout-{titel}", repr(e))
