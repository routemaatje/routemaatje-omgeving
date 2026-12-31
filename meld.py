#!/usr/bin/env python3
"""Zet de rapporten als melding bij de run, zodat ze via de GitHub-API te lezen zijn."""
import glob, json

def meld(titel, tekst):
    tekst = tekst[:60000].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::notice title={titel}::{tekst}")

if __name__ == "__main__":
    for pad in sorted(glob.glob("uit/rapport-*.md")):
        meld(pad[4:-3], open(pad, encoding="utf-8").read())
    for pad in glob.glob("uit/lu-overzicht.json"):
        d = json.load(open(pad, encoding="utf-8"))
        meld("lu-overzicht", "\n".join(f"{len(x['bestanden'])} | {x['licentie']} | {','.join(x.get('formaten', []))} | {x.get('fout', '')[:80]} | {x['titel']}" for x in d))
