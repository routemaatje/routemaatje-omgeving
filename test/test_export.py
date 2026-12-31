import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    import osmium  # noqa
except ImportError:
    sys.modules["osmium"] = types.ModuleType("osmium")
import export_reisplan as e

# voorbeeld uit de documentatie van het polyline-formaat
assert e.polyline([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
assert e.vereenvoudig([(50, 6), (50.000001, 6.001), (50, 6.002)]) == [(50, 6), (50, 6.002)]
assert len(e.vereenvoudig([(50, 6), (50.001, 6.001), (50, 6.002)])) == 3
assert e.plak([[(1, 1), (2, 2)], [(3, 3), (2, 2)], [(0, 0), (1, 1)]]) in ([[(0, 0), (1, 1), (2, 2), (3, 3)]], [[(3, 3), (2, 2), (1, 1), (0, 0)]])
assert [e.groep("wandel", k) for k in (5, 12, 13)] == [0, 1, 2]
dag = {i: {"soort": "wandel", "km": 4, "rondje": i % 2 == 0, "naam": "x"} for i in range(10)}
assert [r for r, _ in e.kies(dag, {i: i for i in range(10)})] == [0, 2, 4, 6]
print("ok")
import gzip, json, shutil, tempfile
d = tempfile.mkdtemp(); oud = os.getcwd(); os.chdir(d); os.makedirs("uit")
e.tegels("xx", {"n1": ("a", (49.61, 6.13))}, {"n1": [[5, 100]]}, {5: {"s": "wandel", "km": 4}})
i = json.load(open("uit/eropuit-xx.idx.json"))
assert list(i) == ["198_24"]
t = json.loads(gzip.decompress(open("uit/eropuit-xx.dat", "rb").read()))
assert t["campings"][0]["r"] == [[5, 100]] and t["routes"]["5"]["km"] == 4
os.chdir(oud); shutil.rmtree(d)
print("tegels ok")
o = [{"soort": "wandel", "lijnen": [[(52.0, 5.0), (52.0, 5.03)]]}]
r = lambda i, s, lat: {"id": i, "soort": s, "naam": i, "km": 2.1, "bron": "Bron X CC BY 4.0", "lijnen": [[(lat, 5.0), (lat, 5.03)]]}
u = e.aanvullen(o, [r("zelfde", "wandel", 52.0001), r("ver", "wandel", 52.01), r("andere-soort", "fiets", 52.0)])
assert [x["id"] for x in u] == ["ver", "andere-soort"]
u[0]["onderweg"] = []
assert e.klein(u[0])["b"] == "Bron X CC BY 4.0" and "b" not in e.klein(dict(u[0], bron=None))
print("officieel ok")
lr = {"id": 7, "soort": "fiets", "naam": "Lange weg", "km": 111.0, "compleet": True, "knooppuntnetwerk": False,
      "lijnen": [[(52.0 + i * 0.01, 5.0) for i in range(101)]]}
s = e.stukken([lr, dict(lr, id=8, km=30), dict(lr, id=9, soort="wandel")])
assert len(s) == 6 and s[0]["id"] == "7~0" and s[0]["deel"] == 111 and 17 < s[0]["km"] < 20 and s[0]["lijnen"][0][-1] == s[1]["lijnen"][0][0]
print("stukken ok")
