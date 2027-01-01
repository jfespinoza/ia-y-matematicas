"""Sólo Quarto, la plantilla de confianza y texto escapado llegan a Pages."""
import os
import gzip
import hashlib
from html import escape as h
from html.parser import HTMLParser
from math import ceil
from pathlib import Path
import shutil
import subprocess
import tempfile

from core import AREAS, ROOT, instant, label, require, validate

ASSETS = ROOT / "assets"
VENDOR = ROOT / "vendor"
NAV = {"index": "Portada", "archivo": "Archivo", "metodo": "Criterios"}
FIGURE = (ASSETS / "figura.html").read_text()


def layout(name, body):
    nav = ""
    for slug, title in NAV.items():
        attr = ' aria-current="page"' if slug == name else ""
        nav += f'<a href="{slug}.html"{attr}>{title}</a>'
    return f"""<a class="skip" href="#contenido">Saltar al contenido</a>
<header><a class="brand" href="index.html"><img src="simbolo.svg" alt="" width="42" height="42">IA y matemáticas</a>
<nav aria-label="Principal">{nav}</nav></header>
<main id="contenido" class="ignorar">{body}</main>
<footer><p>Boletín automatizado con asistencia de IA. El contenido no expresa posiciones personales de Jesús F. Espinoza ni de la Universidad de Sonora.</p>
<a href="metodo.html#correcciones">Aviso de correcciones</a></footer>"""


def areas_section():
    areas = "".join(f'<div><h3><b>0{i}</b>{h(t)}</h3><p>{h(p)}</p></div>'
                    for i, (t, p) in enumerate(AREAS.values(), 1))
    return f'<section id="areas"><h2>Siete áreas de investigación</h2><div class="areas">{areas}</div></section>'


def welcome():
    return f"""<div class="portada"><div><span class="tag">Boletín científico · En preparación</span>
<h1>Matemáticas en tiempos de IA</h1>
<p class="lead">Un espacio para seguir nuevos resultados, examinar sus demostraciones y entender cómo cambia la práctica matemática.</p>
<p>La primera edición aún no se ha publicado. Los horarios previstos son las 06:00 y las 18:00, de lunes a viernes, hora de Hermosillo.</p>
<a class="action" href="metodo.html">Cómo se elabora el boletín →</a></div>{FIGURE}</div>
{areas_section()}"""


def method():
    return """<div class="narrow"><span class="tag">Criterios editoriales</span>
<h1>De la fuente al boletín</h1>
<p class="lead">La pregunta central es qué se sabe, con qué evidencia y qué queda por demostrar.</p>
<section><h2>Selección y contraste</h2>
<p>Siete búsquedas independientes rastrean fuentes públicas. Se da prioridad a artículos, preprints, actas, pruebas formales y repositorios. Una entrada de blog, un video o una conversación pública pueden aportar contexto y crítica. La relevancia depende de los argumentos y la evidencia disponible.</p>
<p>Se distingue entre anuncios, preprints, artículos publicados, hipótesis, validaciones experimentales, demostraciones verificadas y opiniones. Los resultados numéricos se interpretan dentro de las condiciones del experimento. Una prueba formal requiere evidencia de verificación y correspondencia con el enunciado.</p>
<p>Cuando se indica "Anuncio en arXiv", la fecha corresponde al anuncio oficial de una publicación nueva en el <a href="https://info.arxiv.org/help/rss_specifications.html">registro RSS de arXiv</a>. El envío del manuscrito puede ser anterior. La fecha del anuncio no acredita revisión por pares.</p>
<p>La IA asiste en la búsqueda, selección, escritura y revisión crítica en una sesión independiente. El sistema comprueba estructura, fechas, referencias y fórmulas. Pueden persistir errores. Las referencias directas permiten contrastar cada nota con las fuentes.</p></section>
<section><h2>Calendario y lectura</h2>
<p>Los cortes habituales son a las 04:30 y 16:30 en Hermosillo. Las ediciones AM y PM se prevén para las 06:00 y 18:00 de lunes a viernes. La del lunes por la mañana incluye el fin de semana desde el corte del viernes por la tarde.</p>
<p>El resumen se dimensiona para cinco minutos y el análisis para otros veinticinco, a unas 170 palabras por minuto. El tiempo real varía con la dificultad. Se omiten temas sin novedades suficientes. Si falla una comprobación, sigue disponible la última edición publicada.</p></section>
<section id="correcciones"><h2>Correcciones</h2>
<p>Para señalar una errata, <a href="https://github.com/jfespinoza/ia-y-matematicas/issues/new">abre un aviso público</a> con el enlace permanente, el pasaje y una fuente comprobable. Evita datos privados. Los cambios sustantivos se registran con fecha en la edición afectada.</p>
<p>La simulación representa el complejo de Čech de una nube móvil. Las partículas responden a la separación, alineación y cohesión con sus vecinas. Dos discos se cortan si la distancia entre centros no excede el doble del radio. Para una cara triangular se compara el radio del menor disco que contiene los tres centros con el radio elegido. Los solapamientos por parejas pueden dejar un hueco. La simulación calcula los dos primeros números de Betti sobre el cuerpo de dos elementos.</p>
<p>El texto emplea Palatino. Cuando el dispositivo carece de esa familia se usa la versión local de TeX Gyre Pagella, distribuida con su <a href="pagella/GUST-FONT-LICENSE.txt">licencia GUST</a>.</p>
<p>Los esquemas son de elaboración propia. Las fórmulas se presentan con MathJax 3.2.2, distribuido bajo <a href="LICENSE-MathJax.txt">licencia Apache 2.0</a>. El <a href="https://github.com/jfespinoza/ia-y-matematicas">código del boletín</a> está disponible en GitHub.</p></section></div>"""


def archive(docs):
    options = "".join(f'<option value="{k}">{h(v[0])}</option>' for k, v in AREAS.items())
    body = f"""<div style="margin-top:3em"><span class="tag">Hemeroteca</span><h1>Archivo de ediciones</h1>
<div class="filtros"><label>Buscar<input id="buscar" type="search" placeholder="Tema, título o autor"></label>
<label>Área<select><option value="">Todas</option>{options}</select></label>
<label>Turno<select><option value="">Ambos</option><option>AM</option><option>PM</option></select></label>
<label>Fecha<input type="date"></label><button id="limpiar">Limpiar</button></div>
<p class="label" id="cuenta" aria-live="polite"></p></div>"""
    if not docs:
        return body + "<section><p>El archivo se abrirá con la primera edición publicada.</p></section>"
    for d in reversed(docs):
        topics = sorted({a["area"] for a in d["articulos"]})
        index = " ".join(s for a in d["articulos"] for s in [a["resumen"], *a["analisis"], a["tipo"]])
        index += " " + " ".join(f["titulo"] for f in d["fuentes"].values())
        titles = " · ".join(h(a["titulo"]) for a in d["articulos"])
        body += f"""<div class="entrada" data-turn="{d['id'][-2:]}" data-day="{d['id'][:10]}" data-areas="{' '.join(topics)}">
<span class="tag">{label(d)}</span><h2><a href="{d['id']}.html">{h(d['titulo'])}</a></h2>
<p>{titles}</p><small>{' · '.join(AREAS[k][0] for k in topics)}</small><span hidden>{h(index)}</span></div>"""
    return body


def diagram(a):
    if not a["pasos"]:
        return ""
    return ('<figure><span class="label">Esquema</span><ol class="esquema">' +
            "".join(f"<li><span>{h(s)}</span></li>" for s in a["pasos"]) +
            f'</ol><figcaption>{h(a["pie"])} · Elaboración propia</figcaption></figure>')


def turn_links(d, editions):
    links = []
    for entry in editions:
        if entry["id"][:10] == d["id"][:10]:
            active = ' aria-current="page"' if entry["id"] == d["id"] else ""
            turn = entry["id"][-2:]
            links.append(f'<a href="{entry["id"]}.html"{active}>Edición {turn}</a>')
    if len(links) < 2:
        return ""
    return '<div class="turnos" role="group" aria-label="Turnos del día">' + "".join(links) + '</div>'


def issue(d, front=False, editions=()):
    brief, depth = validate(d)
    sources = d["fuentes"]
    numbers = {k: i for i, k in enumerate(sources, 1)}
    closed = instant(d["cerrada"]).strftime("%H:%M")
    start = instant(d["desde"]).strftime("%d/%m/%Y %H:%M")
    end = instant(d["corte"]).strftime("%d/%m/%Y %H:%M")
    top = "Última edición · " if front else ""
    if d.get("recuperada"):
        top += "Edición recuperada · "
    heading = f"""{turn_links(d, editions)}<span class="tag">{top}{label(d)}</span><h1>{h(d['titulo'])}</h1>
<p class="meta">Cierre editorial a las {closed} · Hermosillo<br>Fuentes del {start} al {end}
<br><a href="{d['id']}.html">Enlace permanente</a> · <a href="#analisis">Ir al análisis</a> · <a href="#fuentes">Fuentes</a></p>"""
    if front:
        body = f'<div class="portada frente"><div>{heading}<a href="#resumen" class="action">Leer el resumen ↓</a></div>{FIGURE}</div><article>'
    else:
        body = f"<article>{heading}"
    body += f'<section id="resumen"><span class="label">{ceil(brief/170)} min de lectura</span><h2>Resumen ejecutivo</h2><ol>'
    details = ""
    for i, a in enumerate(d["articulos"], 1):
        cites = " ".join(f'<sup><a href="#ref-{r}" aria-label="Fuente {numbers[r]}">[{numbers[r]}]</a></sup>' for r in a["refs"])
        title = h(a["titulo"])
        body += f'<li><a href="#nota-{i}">{title}</a>. {h(a["resumen"])} {cites}</li>'
        details += f'<section id="nota-{i}"><span class="tag">{AREAS[a["area"]][0]} · {a["tipo"]}</span><h3>{title}</h3>'
        if a.get("origen_fecha") == "arxiv_rss":
            date = a["fecha"][:10]
            details += f'<p class="meta">Anuncio en arXiv · {date} según el RSS oficial · <a href="metodo.html">Criterio de fecha</a></p>'
        details += "".join(f"<p>{h(p)}</p>" for p in a["analisis"])
        if a["formula"]:
            details += '<div class="formula">\\[' + h(a["formula"]) + '\\]</div>'
        details += diagram(a) + f'<p class="meta">Referencias {cites}</p></section>'
    refs = "".join(f'<li id="ref-{r}"><a href="{h(f["url"])}">{h(f["titulo"])}</a></li>' for r, f in sources.items())
    changes = "".join(f"<p>{h(c)}</p>" for c in d["correcciones"])
    return body + f"""</ol></section><div id="analisis"><span class="label">{ceil(depth/170)} min de análisis</span>
<h2>Análisis ampliado</h2>{details}</div><section id="fuentes"><h2>Fuentes</h2>
<ol class="refs">{refs}</ol></section><section class="note"><h2>Correcciones</h2>
{changes or "Sin correcciones registradas."} <a href="metodo.html#correcciones">Comunicar una errata</a></section></article>"""


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            require(attrs["id"] not in self.ids)
            self.ids.add(attrs["id"])
        for k in ("href", "src"):
            if k in attrs:
                val = attrs[k]
                if tag == "a" and val.startswith("https://"):
                    continue
                require(not val.startswith("/") and ":" not in val and ".." not in val)
                self.links.append(val)


def check(folder):
    files = {}
    for path in folder.glob("*.html"):
        page = files[path.name] = Links()
        page.feed(path.read_text())
    require(set(NAV) <= {Path(s).stem for s in files})
    for name, page in files.items():
        for url in page.links:
            target, _, anchor = url.partition("#")
            target = target or name
            require((folder / target).is_file(), "Enlace roto " + target)
            require(not anchor or anchor in files[target].ids, "Ancla inexistente")


def build(docs, dest):
    pages = {"index": issue(docs[-1], True, docs) + areas_section() if docs else welcome(),
             "archivo": archive(docs), "metodo": method()}
    for i, d in enumerate(docs):
        validate(d, docs[:i])
        pages[d["id"]] = issue(d, editions=docs)
    dest.parent.mkdir(parents=True, exist_ok=True)
    require(not dest.exists(), "El destino ya existe")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp = Path(tmp)
        for name in ("_quarto.yml", "marco.html"):
            shutil.copy(ASSETS / name, tmp)
        for name, body in pages.items():
            qmd = "---\npagetitle: " + NAV.get(name, name) + "\n---\n\n~~~{=html}\n" + layout(name, body) + "\n~~~\n"
            (tmp / (name + ".qmd")).write_text(qmd)
        subprocess.run(["quarto", "render"], check=True, cwd=tmp, env={**os.environ, "XDG_CACHE_HOME": str(tmp.resolve() / ".cache")})
        web = tmp / "web"
        shutil.copytree(VENDOR / "pagella", web / "pagella")
        for asset in ("lector.js", "cech.js", "estilo.css", "simbolo.svg"):
            shutil.copy(ASSETS / asset, web)
        shutil.copy(VENDOR / "LICENSE-MathJax.txt", web)
        mathjax = gzip.decompress((VENDOR / "tex-svg.js.gz").read_bytes())
        require(hashlib.sha256(mathjax).hexdigest() == "d4295dc33744836935c1399feece5159577b34c5c8ffb9f1c6324cd82e03a882")
        (web / "tex-svg.js").write_bytes(mathjax)
        for page in web.glob("*.html"):
            data = page.read_text()
            if not data.lstrip().lower().startswith("<!doctype html>"):
                page.write_text("<!doctype html>\n" + data)
        check(web)
        require({p.stem for p in web.glob("*.html")} == set(pages))
        web.rename(dest)
