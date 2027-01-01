"""Contrato editorial. Toda entrada remota se considera no confiable."""
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, unquote
from zoneinfo import ZoneInfo
import ipaddress
import json
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
ZONE = ZoneInfo("America/Hermosillo")
AREAS = json.loads((ROOT / "areas.json").read_text())
KINDS = ["Anuncio", "Preprint", "Artículo publicado", "Demostración verificada",
         "Validación experimental", "Hipótesis", "Opinión"]
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
DAYS = "lunes martes miércoles jueves viernes sábado domingo".split()


def require(ok, message="Contrato editorial incumplido"):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.now(ZONE).replace(microsecond=0)


def stamp(dt):
    return dt.isoformat(timespec="seconds")


def instant(value):
    dt = datetime.fromisoformat(value)
    require(dt.tzinfo is not None)
    return dt.astimezone(ZONE)


def slot(dt, turn):
    local = dt.astimezone(ZONE)
    require(turn in ("AM", "PM") and local.weekday() < 5, "Fuera de día hábil")
    end = local.replace(hour=4 if turn == "AM" else 16, minute=30, second=0, microsecond=0)
    start = end - timedelta(hours=60 if turn == "AM" and end.weekday() == 0 else 12)
    return {"id": f"{end.date()}-{turn}", "desde": stamp(start), "corte": stamp(end)}


def active(dt, turn):
    edition = slot(dt, turn)
    elapsed = dt - instant(edition["corte"])
    require(timedelta() <= elapsed < timedelta(hours=12 if turn == 'AM' else 7.5), "Turno cerrado")
    return edition


def label(d):
    dt = instant(d["corte"])
    return f"{DAYS[dt.weekday()].capitalize()} {dt.day} de {MONTHS[dt.month-1]} de {dt.year} · {d['id'][-2:]}"


def safe_url(url):
    require(isinstance(url, str) and 8 < len(url) <= 1500 and url.isascii())
    parts = urlsplit(url)
    host = parts.hostname or ""
    require(parts.scheme == "https" and parts.netloc == host and "." in host
            and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            and not re.search(r"""[\s\\<>"'{}]|(?:token|password|signature|key|auth|session|email)=|@|[\x00-\x1f]""",
                              unquote(url), re.I), "Referencia insegura")
    require(not host.endswith((".local", ".internal", ".localhost", ".onion", ".test", ".invalid")))
    return url


def public_address(addr):
    ip = ipaddress.ip_address(addr)
    require(ip.is_global and not ip.is_multicast and not ip.is_reserved, "Dirección no pública")


def identity(url):
    p = urlsplit(safe_url(url))
    path = unquote(p.path).lower().rstrip("/")
    host = p.hostname.removeprefix("www.")
    if host in {"arxiv.org", "export.arxiv.org"}:
        return "arxiv/" + re.sub(r"(v\d+)?(\.pdf)?$", "", re.sub("^/(abs|pdf|html)/", "", path))
    if host in {"doi.org", "dx.doi.org"}:
        return "doi" + path
    query = "&".join(sorted(x for x in p.query.split("&") if not x.startswith(("utm_", "ref=", "fbclid="))))
    return host + path + ("?" + query if query else "")


def first_arxiv(url):
    p = urlsplit(safe_url(url))
    return p.hostname in {"arxiv.org","www.arxiv.org","export.arxiv.org"} and bool(
        re.fullmatch(r"/(?:abs|html|pdf)/\d{4}\.\d{4,5}(?:v1)?(?:\.pdf)?/?",p.path))


def words(s):
    return re.findall(r"\S+", s)


def clean(s, cap=5000):
    require(isinstance(s, str) and 0 < len(s.strip()) <= cap and len(s) <= cap)
    require(not re.search(r"https?://|www\.|[\x00-\x1f<>\x60\\@“”«»‘’\u202a-\u202e\u2066-\u2069]|"
                          r"\b(?:TODO:|TBD|FIXME|sk-|ghp_|github_pat_|BEGIN PRIVATE|turn\d+(?:view|search))", s, re.I))
    return s


def source_title(title):
    # Se escapa como texto en el HTML. No ejecutar los comandos TeX de un título.
    clean(title.replace(chr(92), " "), 400)
    return title


TEX_COMMANDS = frozenset(("frac sqrt sum int prod lim max min sup inf sin cos log exp det dim ker "
                   "mathbb mathcal mathrm mathbf text alpha beta gamma delta epsilon varepsilon lambda mu "
                   "pi sigma tau theta phi varphi omega Delta Sigma Omega Gamma cdot times infty "
                   "ge geq le leq ne neq approx sim equiv pm to mapsto rightarrow implies iff forall exists "
                   "in notin cup cap subset subseteq setminus partial nabla ell ldots cdots vert Vert "
                   "langle rangle left right binom overline hat bar vec perp oplus otimes cong emptyset "
                   "quad qquad Lambda pmod mod bmod rtimes ltimes Longrightarrow Rightarrow Theta mid "
                   "lVert rVert lvert rvert colon circ dots dotsc "
                   "leqslant geqslant mathsf mathfrak mathit big Big "
                   "bigl bigr Bigl Bigr iint "
                   "varrho varpi upsilon Phi Psi Xi Pi chi nu eta xi psi zeta kappa").split())


def formula(tex):
    if not tex:
        require(tex == "")
        return
    require(len(tex) <= 400 and re.fullmatch(r"[A-Za-z0-9_{}\\+\-=.,;:()^|! /\[\]*]+", tex))
    commands = set(re.findall(r"\\([a-zA-Z]+)", tex))
    require(commands <= TEX_COMMANDS and not re.search(r"\\(?![a-zA-Z,;!{}| ])", tex))
    depth = 0
    for c in re.sub(r"\\[{}]", "", tex):
        depth += (c == "{") - (c == "}")
        require(0 <= depth < 12)
    require(depth == 0 and len(re.findall(r"\\left\b", tex)) == len(re.findall(r"\\right\b", tex)))


def key(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if c.isalnum())


def validate(d, previous=()):
    if "recuperada" in d:
        require(d["recuperada"] is True)
    require(set(d) - {"recuperada"} == {"id", "desde", "corte", "cerrada", "titulo", "articulos", "fuentes", "correcciones"})
    end = instant(d["corte"])
    expected = slot(end, d["id"][-2:])
    require(d["id"] == expected["id"] and d["corte"] == expected["corte"])
    start = instant(d["desde"])
    require(start <= instant(expected["desde"]) and end <= instant(d["cerrada"]))
    require(instant(d["cerrada"]).date() == end.date())
    require(not previous or start == instant(previous[-1]["corte"]))
    clean(d["titulo"], 140)
    require(isinstance(d["correcciones"], list))
    for change in d["correcciones"]:
        clean(change, 600)
    sources = d["fuentes"]
    require(isinstance(sources, dict) and sources and isinstance(d["articulos"], list) and d["articulos"])
    for ident, ref in sources.items():
        require(re.fullmatch("F[1-9][0-9]*", ident) and set(ref) == {"titulo", "url"})
        source_title(ref["titulo"])
        safe_url(ref["url"])
    seen = {a["huella"] for old in previous for a in old["articulos"]}
    earlier = {identity(old["fuentes"][a["refs"][0]]["url"]) for old in previous for a in old["articulos"]}
    used, titles = set(), set()
    brief = long = 0
    for a in d["articulos"]:
        require(set(a) - {"origen_fecha"} == {"area", "tipo", "titulo", "resumen", "analisis", "fecha", "refs", "huella",
                           "formula", "pasos", "pie"})
        require(a["area"] in AREAS and a["tipo"] in KINDS)
        clean(a["titulo"], 140)
        require(key(a["titulo"]) not in titles)
        titles.add(key(a["titulo"]))
        require(start < instant(a["fecha"]) <= end, "Fecha fuera de ventana")
        refs = a["refs"]
        require(isinstance(refs, list) and refs and len(set(refs)) == len(refs) and set(refs) <= sources.keys())
        primary = identity(sources[refs[0]]["url"])
        if "origen_fecha" in a:
            require(a["origen_fecha"] == "arxiv_rss" and first_arxiv(sources[refs[0]]["url"]))
        require(primary not in earlier, "Fuente principal repetida")
        earlier.add(primary)
        require(re.fullmatch("[a-z0-9-]{5,110}", a["huella"]) and a["huella"] not in seen)
        seen.add(a["huella"])
        used.update(refs)
        clean(a["resumen"], 5200)
        require(isinstance(a["analisis"], list) and a["analisis"])
        for p in a["analisis"]:
            clean(p)
        formula(a["formula"])
        steps = a["pasos"]
        require(isinstance(steps, list) and (2 <= len(steps) <= 5 or not steps))
        if steps:
            for item in steps:
                clean(item, 64)
            clean(a["pie"], 280)
        else:
            require(a["pie"] == "")
        brief += len(words(a["resumen"])) + len(words(a["titulo"]))
        long += sum(len(words(p)) for p in a["analisis"] + steps + [a["pie"], a["titulo"]])
        long += 40 if a["formula"] else 0
    require(used == sources.keys() and brief <= 850 and long <= 4250, "Referencias o extensión inválidas")
    return brief, long


def history(folder=ROOT / "ediciones"):
    docs = []
    for file in sorted(folder.glob("*.json")):
        doc = json.loads(file.read_text())
        validate(doc, docs)
        require(file.stem == doc["id"] and not file.is_symlink())
        docs.append(doc)
    return docs
