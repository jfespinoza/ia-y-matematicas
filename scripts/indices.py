"""Metadatos de descubrimiento opcionales. No incluyen resúmenes ni sustituyen las citas."""
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from core import AREAS, identity, instant, require, stamp
from verify import verify

FICHERO = Path("build/anuncios.json")
CATEGORIES = ("math.AT+math.CO+cs.CG+math.ST+stat.ML+stat.ME+stat.AP+math.AG+math.GT+math.AP+"
              "math.PR+math.NT+math.DS+math.HO+cs.LO+cs.AI+cs.PL+cs.DC+cs.MS")
FEED = "https://rss.arxiv.org/rss/" + CATEGORIES
MAX_SIZE = 8_000_000


def parse(data):
    require(len(data) < MAX_SIZE and b"<!DOCTYPE" not in data.upper() and b"<!ENTITY" not in data.upper()
            and b"\x00" not in data)
    root = ElementTree.fromstring(data)
    require(root.tag == "rss")
    entries = {}
    for item in root.findall("channel/item"):
        if item.findtext("{http://arxiv.org/schemas/atom}announce_type") != "new":
            continue
        url = item.findtext("link") or ""
        if not re.fullmatch(r"https://arxiv\.org/abs/\d{4}\.\d{4,5}(?:v1)?", url):
            continue
        title = " ".join((item.findtext("title") or "").split())
        if not 0 < len(title) <= 500:
            continue
        try:
            dt = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError, OverflowError):
            continue
        if dt.tzinfo is None:
            continue
        tags = [t.text for t in item.findall("category") if t.text in CATEGORIES.split("+")]
        if tags:
            entries[identity(url)] = dict(url=url, titulo=title, anuncio=stamp(dt), categorias=tags)
    return entries


def within(entries, window):
    start, end = instant(window["desde"]), instant(window["corte"])
    return {k:v for k,v in entries.items() if start < instant(v["anuncio"]) <= end}


def leads(entries, area):
    require(area in AREAS)
    def match(entry):
        tags, title = set(entry["categorias"]), entry["titulo"].lower()
        if area == "tda":
            return "math.AT" in tags or re.search(r"persisten|topological data|rips|filtration|barcodes?", title)
        if area == "grafos":
            return "math.CO" in tags or re.search(r"graph theor|simplicial complex|combinatorial topolog", title)
        if area == "datos":
            return tags.intersection({"math.ST","stat.ML","stat.ME","stat.AP"}) or "time series" in title
        if area == "mat":
            return tags.intersection({"math.AG","math.GT","math.AP","math.PR","math.NT","math.DS"})
        if area == "investigacion":
            return re.search(r"automated reason|theorem prov|proof assist|proof generat|formaliz|conjectur|math.*agent|agent.*math|math.*llm|llm.*math",title)
        if area == "docencia":
            return "math.HO" in tags or re.search(r"math.*educat|tutor|pedagog|teaching|math.*student",title)
        return re.search(r"\blean\b|rocq|isabelle|proof check|scientific comput|agentic|inference serv|high.performance comput",title)

    return [[v["url"], v["titulo"], v["anuncio"]] for v in entries.values() if match(v)]


def collect():
    try:
        entries = parse(verify(FEED, {}, size=MAX_SIZE))
    except Exception:
        print("Índice complementario no disponible. Continúan las siete búsquedas independientes.")
        return
    FICHERO.parent.mkdir(exist_ok=True)
    FICHERO.write_text(json.dumps(entries, ensure_ascii=False))


if __name__ == "__main__":
    collect()
