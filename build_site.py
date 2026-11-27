"""Injecte le catalogue JSON dans le modèle HTML.
Usage : python build_site.py catalog.json catalogue.html
"""
import json
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
catalog = json.load(open(sys.argv[1], encoding="utf-8"))
data = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
html = open(os.path.join(here, "template.html"), encoding="utf-8").read().replace("__DATA__", data)
open(sys.argv[2], "w", encoding="utf-8").write(html)
print("OK", sys.argv[2], len(html), "octets")
