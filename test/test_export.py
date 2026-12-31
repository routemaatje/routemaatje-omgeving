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
