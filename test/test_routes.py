import gzip, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import routes

XML = """<?xml version="1.0"?><osm version="0.6">
<node id="1" lat="49.800" lon="6.100" version="1"><tag k="rwn_ref" v="12"/></node>
<node id="2" lat="49.810" lon="6.100" version="1"/>
<node id="3" lat="49.805" lon="6.110" version="1"/>
<node id="4" lat="49.801" lon="6.099" version="1"><tag k="tourism" v="camp_site"/><tag k="name" v="Testcamping"/></node>
<node id="5" lat="49.8101" lon="6.1001" version="1"><tag k="tourism" v="viewpoint"/></node>
<way id="10" version="1"><nd ref="1"/><nd ref="2"/><tag k="surface" v="asphalt"/></way>
<way id="11" version="1"><nd ref="2"/><nd ref="3"/><tag k="surface" v="ground"/></way>
<way id="12" version="1"><nd ref="3"/><nd ref="1"/><tag k="surface" v="ground"/></way>
<relation id="100" version="1"><member type="way" ref="10" role=""/><member type="way" ref="11" role=""/><member type="way" ref="12" role=""/>
<tag k="type" v="route"/><tag k="route" v="hiking"/><tag k="name" v="Testrondje"/></relation>
<relation id="101" version="1"><member type="way" ref="11" role=""/><tag k="type" v="route"/><tag k="route" v="mtb"/></relation></osm>"""

with tempfile.TemporaryDirectory() as d:
    pad = os.path.join(d, "t.osm")
    open(pad, "w").write(XML)
    routes.main(pad, "test", d)
    regels = [json.loads(x) for x in gzip.open(d + "/routes-test.ndjson.gz", "rt")]
    r, m, c = regels
    assert m["soort"] == "mtb" and not m["rondje"] and m["knooppunten"] == [], m
    assert r["rondje"] and r["compleet"] and r["knooppunten"] == ["12"], r
    assert 2.4 < r["km"] < 3.0 and 30 < r["verhard_pct"] < 55, r
    assert [p["soort"] for p in r["onderweg"]] == ["uitzicht"], r
    assert c["naam"] == "Testcamping" and c["routes"]["100"] < 200, c
    print(open(d + "/rapport-test.md").read())
print("OK")
