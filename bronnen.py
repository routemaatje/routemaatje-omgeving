#!/usr/bin/env python3
"""Officiele routebronnen naast OpenStreetMap. Gebruik: bronnen.py LAND CAMPINGS.osm.pbf
no: (c) Kartverket, Turrutebasen, CC BY 4.0.  fi: (c) Lipas, Jyvaskylan yliopisto, CC BY 4.0.
se: Naturvardsverket CC0. dk: GeoFA CC BY 4.0. ie: National Trails Register CC BY 4.0.
it: Emilia-Romagna CC BY 4.0. fr: DATAtourisme, Licence Ouverte 2.0."""
import collections, csv, gzip, io, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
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

def meld_tekst(titel, tekst):
    print(f"::notice title={titel}::" + tekst[:3000].replace("%", "%25").replace("\n", "%0A"), flush=True)

def lijnen_uit(geom, zet=None):
    if not geom:
        return []
    c = geom.get("coordinates") or []
    delen = [c] if geom.get("type") == "LineString" else c if geom.get("type") == "MultiLineString" else []
    uit = []
    for d in delen:
        if len(d) < 2:
            continue
        x, y = [p[0] for p in d], [p[1] for p in d]
        if zet and abs(x[0]) > 180:
            x, y = zet.transform(x, y)
        uit.append(list(zip(y, x)))
    return uit

def soort_uit(tekst):
    t = tekst.lower()
    if any(w in t for w in ("skid", "skoter", "kanot", "båt", "rodd", "snork", "ridled", "paddl", "canoe", "water", "horse", "ride")):
        return None
    if any(w in t for w in ("mtb", "mountain")):
        return "mtb"
    if any(w in t for w in ("cykel", "cycl", "ciclab", "greenway", "radweg", "radwander", "radroute", "bayernnetz")):
        return "fiets"
    return "wandel"

def se():
    from pyproj import Transformer
    d = json.loads(haal("https://geodata.naturvardsverket.se/nedladdning/friluftsliv/Leder.geojson"))
    zet = Transformer.from_crs(3006, 4326, always_xy=True)
    meld_tekst("voorbeeld-se", json.dumps([f["properties"] for f in d["features"][:3]], ensure_ascii=False))
    groep = collections.defaultdict(list)
    for f in d["features"]:
        p = {k.lower(): v for k, v in f["properties"].items()}
        naam = p.get("lednamn")
        soort = soort_uit(f"{p.get('ledtyp')} {p.get('ledkategori')}")
        if naam and soort:
            groep[(soort, naam, p.get("led_id") or "")] += lijnen_uit(f.get("geometry"), zet)
    for n, ((soort, naam, _), lijnen) in enumerate(groep.items()):
        if lijnen:
            yield route(f"se-{n}", "Naturvardsverket CC0", soort, naam, lijnen, {})

def dk():
    q = "select navn,navndels,rute_ty,rute_uty,status,offentlig,belaegn,handikap,link,geometri from fkg.t_5802_fac_li"
    d = json.loads(haal("https://geofa.geodanmark.dk/api/v2/sql/fkg?srs=4326&q=" + urllib.parse.quote(q)))
    fs = d.get("features", [])
    teller = collections.Counter((f["properties"].get("rute_ty"), f["properties"].get("status")) for f in fs)
    meld_tekst("voorbeeld-dk", f"{len(fs)} lijnen; " + str(teller.most_common(20)))
    groep, extra = collections.defaultdict(list), {}
    for f in fs:
        p = f["properties"]
        t = f"{p.get('rute_ty')} {p.get('rute_uty')}".lower()
        soort = "mtb" if "mtb" in t or "mountain" in t else "fiets" if "cykel" in t else "wandel" if "vandre" in t else None
        status = str(p.get("status")).lower()
        if not soort or not p.get("navn") or any(w in status for w in ("nedlagt", "plan", "ansøg", "kladde")):
            continue
        groep[(soort, p["navn"])] += lijnen_uit(f.get("geometry"))
        extra[(soort, p["navn"])] = {k: p[k] for k in ("handikap", "belaegn", "link") if p.get(k)}
    for n, (sleutel, lijnen) in enumerate(groep.items()):
        if lijnen:
            yield route(f"dk-{n}", "GeoFA CC BY 4.0", sleutel[0], sleutel[1], lijnen, extra[sleutel])

def ie():
    basis = "https://services-eu1.arcgis.com/z1y55jruXrgzzpdi/arcgis/rest/services/NTR_ITM_AIP_View/FeatureServer"
    lagen = json.loads(haal(basis + "?f=json"))["layers"]
    n = 0
    for laag in lagen:
        begin = 0
        while True:
            d = json.loads(haal(f"{basis}/{laag['id']}/query?where=1%3D1&outFields=*&outSR=4326&f=geojson"
                                f"&resultRecordCount=500&resultOffset={begin}"))
            fs = d.get("features", [])
            if not fs:
                break
            if not begin:
                meld_tekst(f"voorbeeld-ie-{laag['id']}", laag["name"] + " " + json.dumps(fs[0]["properties"]))
            begin += len(fs)
            for f in fs:
                p = f["properties"]
                tekst = " ".join(str(v) for k, v in p.items() if any(w in k.lower() for w in ("activ", "type", "format")))
                naam = next((v for k, v in p.items() if "name" in k.lower() and isinstance(v, str)), None)
                soort, lijnen = soort_uit(tekst), lijnen_uit(f.get("geometry"))
                if soort and lijnen:
                    n += 1
                    yield route(f"ie-{n}", "National Trails Register CC BY 4.0", soort, naam, lijnen, {})

def it():
    basis = "https://servizigis.regione.emilia-romagna.it/wfs/rete_escursionistica?service=WFS&version=2.0.0"
    cap = ET.fromstring(haal(basis + "&request=GetCapabilities"))
    typen = [e.text for t in cap.iter() if t.tag.endswith("}FeatureType") for e in t if e.tag.endswith("}Name")]
    meld_tekst("voorbeeld-it", str(typen))
    laag = next(t for t in typen if "percors" in t.lower())
    open("it.gml", "wb").write(haal(basis.replace("version=2.0.0", "version=1.0.0") + "&request=GetFeature&typeName=" + urllib.parse.quote(laag)))
    subprocess.run(["ogr2ogr", "-f", "GeoJSON", "-t_srs", "EPSG:4326", "-dim", "XY", "it.geojson", "it.gml"], check=True)
    d = json.load(open("it.geojson", encoding="utf-8"))
    meld_tekst("punt-it", json.dumps(d["features"][0]["geometry"])[:300])
    meld_tekst("voorbeeld-it-velden", json.dumps([f["properties"] for f in d["features"][:2]], ensure_ascii=False))
    groep = collections.defaultdict(list)
    for f in d["features"]:
        p = {k.lower(): v for k, v in f["properties"].items()}
        naam = next((str(v) for k, v in p.items() if ("nome" in k or "numero" in k or "sigla" in k) and v), None)
        if naam:
            groep[naam] += lijnen_uit(f.get("geometry"))
    for n, (naam, lijnen) in enumerate(groep.items()):
        if lijnen:
            yield route(f"it-{n}", "Regione Emilia-Romagna CC BY 4.0", "wandel", naam, lijnen, {})

def groepeer(features, voorvoegsel, bron, soort_vast=None):
    groep = collections.defaultdict(list)
    for f in features:
        p = {k.lower(): v for k, v in f["properties"].items()}
        naam = next((str(v) for k, v in p.items() if ("name" in k or "bez" in k) and v), None)
        soort = soort_vast or soort_uit(" ".join(str(v) for k, v in p.items() if "typ" in k or "kategorie" in k or "art" == k))
        if naam and soort:
            groep[(soort, naam)] += lijnen_uit(f.get("geometry"))
    for n, ((soort, naam), lijnen) in enumerate(groep.items()):
        if lijnen:
            yield route(f"{voorvoegsel}-{n}", bron, soort, naam, lijnen, {})

def by():
    basis = "https://geodaten.bayern.de/odd/m/2/freizeitwege/"
    for n, (deel, soort) in enumerate((("wanderwege/shape/wanderwege_shape.zip", "wandel"),
                                       ("bayernnetzradler/shape/bayernnetzradler_shape.zip", "fiets"))):
        open("deel.zip", "wb").write(haal(basis + deel))
        namen = [x for x in zipfile.ZipFile("deel.zip").namelist() if x.lower().endswith(".shp")]
        features = []
        for i, shp in enumerate(namen):
            uit = f"deel{n}-{i}.geojson"
            subprocess.run(["ogr2ogr", "-f", "GeoJSON", "-t_srs", "EPSG:4326", "-dim", "XY", uit, f"/vsizip/deel.zip/{shp}"], check=True)
            features += json.load(open(uit, encoding="utf-8"))["features"]
        meld_tekst(f"voorbeeld-by-{soort}", str(namen) + " " + json.dumps([f["properties"] for f in features[:2]], ensure_ascii=False))
        yield from groepeer(features, f"by{n}", "Bayerische Vermessungsverwaltung CC BY 4.0", soort)

def at():
    zoek = json.loads(haal("https://data-tiris.opendata.arcgis.com/api/search/v1/collections/dataset/items?q=radrouten&limit=10"))
    item = next(f for f in zoek["features"] if "radrouten" in f["properties"].get("title", "").lower() and f["properties"].get("url"))
    p = item["properties"]
    url = p["url"] if p["url"].rstrip("/")[-1].isdigit() else p["url"].rstrip("/") + "/0"
    meld_tekst("licentie-at", f"{p.get('title')} | {p.get('license')} | {str(p.get('licenseInfo'))[:500]} | {url}")
    if "creativecommons" not in str(p.get("licenseInfo", "")).lower() and "cc" not in str(p.get("license", "")).lower():
        raise ValueError("licentie niet bevestigd")
    features = []
    while True:
        d = json.loads(haal(f"{url}/query?where=1%3D1&outFields=*&outSR=4326&f=geojson&resultOffset={len(features)}"))
        if not d.get("features"):
            break
        features += d["features"]
    meld_tekst("voorbeeld-at", json.dumps([f["properties"] for f in features[:2]], ensure_ascii=False)[:2500])
    yield from groepeer(features, "at", "Land Tirol, open data")

def en():
    zipbestand = haal("https://environment.data.gov.uk/api/file/download?fileDataSetId=cd414ddc-08cc-4ff8-9454-39d5253471e5&fileName=National_Trails.geojson.zip")
    z = zipfile.ZipFile(io.BytesIO(zipbestand))
    naam_bestand = next(x for x in z.namelist() if x.lower().endswith("json"))
    open("en.geojson", "wb").write(z.read(naam_bestand))
    subprocess.run(["ogr2ogr", "-f", "GeoJSON", "-t_srs", "EPSG:4326", "-dim", "XY", "en4326.geojson", "en.geojson"], check=True)
    features = json.load(open("en4326.geojson", encoding="utf-8"))["features"]
    meld_tekst("voorbeeld-en", json.dumps([f["properties"] for f in features[:3]])[:1500])
    yield from groepeer(features, "en", "Natural England, Open Government Licence", "wandel")

def fr(pad):
    """DATAtourisme: alleen punten (start/plaats), geen routelijnen. Licence Ouverte 2.0."""
    _, _, _, campings, _, _ = routes.lees(pad)
    s = json.loads(haal("https://www.data.gouv.fr/api/1/datasets/datatourisme-la-plateforme-nationale-des-donnees-touristiques/"))
    url = next(r["url"] for r in s["resources"] if r["title"] == "datatourisme-tour.csv")
    punten = collections.defaultdict(list)
    for r in csv.DictReader(io.StringIO(haal(url).decode("utf-8", "replace"))):
        soort = next((s for w, s in (("WalkingTour", "wandel"), ("CyclingTour", "fiets")) if w in r["Categories_de_POI"]), None)
        try:
            p = (float(r["Latitude"]), float(r["Longitude"]))
        except ValueError:
            continue
        if soort:
            punten[soort].append({"soort": soort, "naam": r["Nom_du_POI"], "lat": p[0], "lon": p[1],
                                  "tekst": r["Description"], "uri": r["URI_ID_du_POI"], "maker": r["Createur_de_la_donnee"]})
    uit = ["# Officiele bron fr", f"- Campings en camperplaatsen: {len(campings)}"]
    os.makedirs("uit", exist_ok=True)
    with gzip.open("uit/officieel-fr.ndjson.gz", "wt", encoding="utf-8") as f:
        for soort, lijst in punten.items():
            raster = collections.defaultdict(list)
            for x in lijst:
                raster[routes.cel((x["lat"], x["lon"]))].append((x["lat"], x["lon"]))
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
            met = sum(1 for _, _, p in campings if any(routes.meter(p, q) <= 3000 for k in routes.buren(p) for q in raster.get(k, ())))
            uit.append(f"- {soort}: {len(lijst)} tochten als punt; campings met zo'n punt binnen 3 km: {met}")
    open("uit/rapport-bron-fr.md", "w", encoding="utf-8").write("\n".join(uit) + "\n")

def dag(lijst, soort):
    return {r["id"] for r in lijst if r["soort"] == soort and 2 <= r["km"] <= 60}

NAAMVELDEN = ("routenname", "route_name", "nom_itine", "nom_iti", "nomiti", "itineraire", "nom_circuit", "nom_boucle",
              "nom_rando", "sendero", "denomina", "nazwa", "nazw", "nzw", "nom", "name", "libelle", "label")
NIET_NAAM = ("commune", "com_", "_com", "insee", "dep", "epci", "munic", "provinc", "nadl", "rdlp", "proprie", "gestion", "auteur", "producteur")

def naam_van(p):
    for veld in NAAMVELDEN:
        for k, v in p.items():
            if veld in k and not any(n in k for n in NIET_NAAM) and isinstance(v, str) and len(v.strip()) > 2:
                return v.strip()

def soort_van(p, titel=""):
    t = (" ".join(str(v) for k, v in p.items() if any(x in k for x in ("prati", "type", "activ", "usage", "mode", "categ", "art"))) + " " + titel).lower()
    code = str(p.get("tur_line_cd") or "").upper()
    if code:
        if "DYDAK" in code or "PIESZ" in code:
            return "wandel"
        return "fiets" if "ROWER" in code else None
    if any(x in t for x in ("vtt", "btt", "mountain", "mtb")):
        return "mtb"
    if any(x in t for x in ("pedest", "pédest", "pedestre", "pied", "wander", "sender", "piesz")):
        return "wandel"
    if any(x in t for x in ("vélo", "velo", "cycl", "bici", "rower", "rad")):
        return "fiets"
    if any(x in t for x in ("equestre", "équestre", "cheval", "konn", "ski", "raquette", "canoe", "nautique")):
        return None
    return "wandel"

def bundel(features, voorvoegsel, bron, titel=""):
    codes = collections.Counter(str(f["properties"].get("tur_line_cd")) for f in features if f["properties"].get("tur_line_cd"))
    if codes:
        meld_tekst(f"codes-{voorvoegsel}", str(codes.most_common()))
    groep = collections.defaultdict(list)
    for f in features:
        p = {k.lower(): v for k, v in f["properties"].items()}
        naam, soort = naam_van(p), soort_van(p, titel)
        if naam and soort:
            groep[(soort, naam)] += lijnen_uit(f.get("geometry"))
    for n, ((soort, naam), lijnen) in enumerate(groep.items()):
        if lijnen:
            yield route(f"{voorvoegsel}-{n}", bron, soort, naam, lijnen, {})

def omzetten(bron, laag=None):
    if os.path.exists("om.geojson"):
        os.remove("om.geojson")
    subprocess.run(["ogr2ogr", "-f", "GeoJSON", "-t_srs", "EPSG:4326", "-dim", "XY", "om.geojson", bron]
                   + ([laag] if laag else []), check=True, timeout=900)
    ruw = open("om.geojson", "rb").read()
    try:
        tekst = ruw.decode("utf-8")
    except UnicodeDecodeError:  # shapefile zonder tekenset: oude Franse codering
        tekst = ruw.decode("latin-1")
    return json.loads(tekst)["features"]

def wfs_lagen(url):
    uit = subprocess.run(["ogrinfo", "-ro", "-q", "WFS:" + url], capture_output=True, text=True, timeout=600, check=True).stdout
    return [r.split(": ", 1)[1].split(" (")[0].strip() for r in uit.splitlines() if ": " in r]

def wfs(voorvoegsel, url, bron, zoek):
    lagen = wfs_lagen(url)
    meld_tekst(f"lagen-{voorvoegsel}", str(lagen))
    for n, laag in enumerate(l for l in lagen if any(z in l.lower() for z in zoek)):
        features = omzetten("WFS:" + url, laag)
        meld_tekst(f"velden-{voorvoegsel}-{laag}", f"{len(features)} " + json.dumps([f["properties"] for f in features[:2]], ensure_ascii=False)[:900])
        yield from bundel(features, f"{voorvoegsel}{n}", bron, laag)

def es():
    return wfs("es", "https://www.juntadeandalucia.es/medioambiente/mapwms/REDIAM_Equipamientos_Uso_Publico_Andalucia",
               "Junta de Andalucia (REDIAM) CC BY 4.0", ("sender", "carril", "via"))

def vbg():
    return wfs("vbg", "https://vogis.cnv.at/geoserver/vogis/wander_routen/ows", "Land Vorarlberg CC BY 4.0", ("wander",))

def pl():
    return wfs("pl", "https://mapserver.bdl.lasy.gov.pl/arcgis/services/WFS_BDL_mapa_turystyczna/MapServer/WFSServer",
               "Lasy Panstwowe / Bank Danych o Lasach", ("szlak", "sciez", "ście", "dydakt"))

def ch():
    """Wanderland en Veloland (ASTRA / SchweizMobil), opendata.swiss: vrij gebruik met bronvermelding."""
    for n, (map_, soort) in enumerate((("wanderland", "wandel"), ("veloland", "fiets"))):
        open("ch.gpkg", "wb").write(haal(f"https://data.geo.admin.ch/ch.astra.{map_}/{map_}/{map_}_2056.gpkg"))
        uit = subprocess.run(["ogrinfo", "-ro", "-q", "ch.gpkg"], capture_output=True, text=True, check=True).stdout
        lagen = [r.split(": ", 1)[1].split(" (")[0].strip() for r in uit.splitlines() if ": " in r]
        meld_tekst(f"lagen-ch-{map_}", uit)
        if "Route" not in lagen:
            raise ValueError(f"geen laag Route in {map_}: {lagen}")
        # alleen hele routes: losse wegvakken en etappes zouden dubbelen; heen en terug is dezelfde lijn
        features = [f for f in omzetten("ch.gpkg", "Route") if f["properties"].get("Abwicklung") != "Rückweg"]
        yield from groepeer(features, f"ch{n}", "ASTRA / SchweizMobil, opendata.swiss", soort)

def lees_frans(url):
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@!$'()*[]~")  # adressen met accenten
    for poging in range(3):
        try:
            data = haal(url)
            break
        except urllib.error.HTTPError:
            raise
        except OSError:
            if poging == 2:
                raise
            time.sleep(20)
    if len(data) > 80_000_000:
        raise ValueError("te groot")
    if data.lstrip()[:1] == b"{":
        open("fr.geojson", "wb").write(data)
        return omzetten("fr.geojson")
    if data[:2] == b"PK":
        open("fr.zip", "wb").write(data)
        shp = [z for z in zipfile.ZipFile("fr.zip").namelist() if z.lower().endswith((".shp", ".gpkg"))]
        return [f for z in shp[:3] for f in omzetten(f"/vsizip/fr.zip/{z}")]
    open("fr.gpkg", "wb").write(data)
    return omzetten("fr.gpkg")

def frp():
    mag = ("fr-lo", "lov2", "cc-by", "cc-zero")
    sets = {}
    for vraag in ("PDIPR", "itineraires de randonnee", "boucles de randonnee", "sentiers de randonnee"):
        url = "https://www.data.gouv.fr/api/1/datasets/?page_size=100&q=" + urllib.parse.quote(vraag)
        for _ in range(3):
            d = json.loads(haal(url))
            for x in d["data"]:
                t = x["title"].lower()
                if x.get("license") in mag and "archive" not in t and "chemins ruraux" not in t and any(w in t for w in ("rando", "pdipr", "sentier", "itin", "boucle", "vtt")):
                    sets[x["id"]] = x
            url = d.get("next_page")
            if not url:
                break
    gebruikt, fouten, mislukt = [], [], 0
    for n, x in enumerate(sets.values()):
        res = x.get("resources", [])
        kies = [r for r in res if (r.get("format") or "").lower() == "geojson"] + \
               [r for r in res if (r.get("format") or "").lower() in ("shp", "shp.zip", "zip", "gpkg")]
        if not kies:
            continue
        wie = (x.get("organization") or {}).get("name") or "onbekend"
        fout = []
        for r in kies[:4]:  # lukt het ene bestand niet, dan het volgende van dezelfde dataset
            fmt = (r.get("format") or "?").lower()
            try:
                features = lees_frans(r["url"])
                lijst = list(bundel(features, f"frp{n}", f"{wie}, open licentie ({x.get('license')})", x["title"]))
                if lijst:
                    gebruikt.append(f"{wie}: {x['title'][:60]} [{x.get('license')}] {len(lijst)}")
                    yield from lijst
                    break
                fout.append(f"{fmt} geen bruikbare lijnen")
            except Exception as e:
                fout.append(f"{fmt} {str(e)[:90]}")
                print(x["title"], repr(e)[:200], flush=True)
        else:
            if any("geen bruikbare" not in f for f in fout):
                mislukt += 1
                fouten.append(f"{x['title'][:45]}: {' / '.join(fout)[:160]}")
    meld_tekst("frp-sets", f"gevonden {len(sets)}, gebruikt {len(gebruikt)}, mislukt {mislukt}")
    meld_tekst("frp-lijst", "; ".join(gebruikt)[:3500])
    meld_tekst("frp-fouten", " ;; ".join(fouten)[:3500])

def main(land, pad):
    csv.field_size_limit(10**7)
    if land == "fr":
        return fr(pad)
    if land == "frt":
        return meld_tekst("frt-totaal", str(len(list(frp()))))
    officieel = list({"no": no, "fi": fi, "se": se, "dk": dk, "ie": ie, "it": it, "by": by, "at": at, "en": en,
                      "es": es, "vbg": vbg, "pl": pl, "frp": frp, "ch": ch}[land]())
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
    try:
        main(*sys.argv[1:])
    except Exception as e:
        meld_tekst(f"fout-{sys.argv[1]}", repr(e))
        raise
