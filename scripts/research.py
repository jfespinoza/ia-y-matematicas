"""Responses API sin SDK ni persistencia de las respuestas completas."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from math import ceil
from http.client import HTTPSConnection
import json
import time

from indices import leads, within
from core import AREAS, KINDS, TEX_COMMANDS, ROOT, source_title, first_arxiv, identity, now, require, safe_url, stamp, validate, words

MODEL = "gpt-6.3-astra"
PROMPTS = ROOT / "prompts"
# Salida máxima (incluye razonamiento), número máximo de herramientas por llamada
LIMITS = {"buscar": (16000, 7), "elegir": (12000, 0), "redactar": (24000, 0), "revisar": (16000, 12)}


def obj(**properties):
    return dict(type="object", properties=properties, required=list(properties), additionalProperties=False)


def array(item):
    return dict(type="array", items=item)


S = dict(type="string")
SCHEMAS = {
    "elegir": obj(notas=array(obj(area=dict(**S, enum=list(AREAS)), tipo=dict(**S, enum=KINDS),
                                 fecha=S, huella=S, motivo=S, refs=array(S)))),
    "redactar": obj(titulo=S, articulos=array(obj(huella=S, titulo=S, resumen=S, analisis=array(S),
                                                 formula=S, pasos=array(S), pie=S)))
}


def payload(stage, data):
    cap, searches = LIMITS[stage]
    system = "\n".join((PROMPTS / f"{part}.txt").read_text() for part in ("base", stage))
    if stage == "redactar":
        system += ("\nLos únicos nombres de comando TeX permitidos se enumeran a continuación, sin la barra inicial. "
                   "Para una norma admite también la barra invertida seguida de barra vertical. "
                   "Si no puedes expresar fielmente la fórmula con ellos, explica el resultado en prosa.\n"
                   + " ".join(sorted(TEX_COMMANDS)))
    prompt = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    require(len(prompt.encode()) <= 420000)
    body = dict(model=MODEL, store=False, service_tier="default", reasoning={"effort": "high"},
                instructions=system, input=prompt, max_output_tokens=cap)
    if searches:
        body.update(tools=[dict(type="web_search")], tool_choice="required",
                    max_tool_calls=searches, include=["web_search_call.action.sources"])
    else:
        body["text"] = {"format": dict(type="json_schema", name=stage, schema=SCHEMAS[stage], strict=True)}
    return body


class RateLimited(Exception):
    """429 explícito antes de procesar la solicitud."""


class ServiceError(Exception):
    """Solo se identifica el estado HTTP y una categoría, jamás el texto de error."""
    def __init__(self, status, detail):
        code = str(detail.get("code",""))
        if code not in {"invalid_api_key","model_not_found","insufficient_quota","insufficient_permissions",
                        "unsupported_parameter","invalid_value","invalid_request_error","unsupported_value",
                        "rate_limit_exceeded","context_length_exceeded","invalid_json_schema"}:
            code = "sin_clasificar"
        self.reason_code = f"http_{status}_{code}"
        super().__init__(self.reason_code)


def request(key, body):
    conn = HTTPSConnection("api.openai.com", timeout=780)
    try:
        conn.request("POST", "/v1/responses", json.dumps(body).encode(),
                     {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        response = conn.getresponse()
        if response.status != 200:
            try:
                err = json.loads(response.read(64000)).get("error", {})
            except (ValueError, AttributeError):
                err = {}
            if response.status == 429 and err.get("code") == "rate_limit_exceeded":
                raise RateLimited()
            raise ServiceError(response.status, err)
        return json.loads(response.read(12_000_000))
    finally:
        conn.close()


def citation(annotation):
    url = safe_url(annotation["url"])
    title = " ".join(annotation["title"].split())
    title = title.translate(str.maketrans({"“":'"', "”":'"', "‘":"'", "’":"'", "«":'"', "»":'"'}))
    return {"url":url, "titulo":source_title(title)}


class ProtocolError(ValueError):
    """A provider-envelope incompatibility must stop rather than repeat paid requests."""
    def __init__(self, code):
        self.reason_code = code
        super().__init__(code)


def extract(result, stage):
    status = result.get("status")
    if status == "incomplete":
        raise ValueError("respuesta_incompleta")
    if status != "completed":
        raise ProtocolError("estado_respuesta")
    model = result.get("model")
    if not isinstance(model, str) or not model.startswith(MODEL):
        raise ProtocolError("modelo_respuesta")
    if result.get("service_tier") != "default":
        raise ProtocolError("nivel_servicio")
    parts, annotations, tools = [], [], []
    unknown_tool = None
    output = result.get("output")
    if not isinstance(output, list):
        raise ProtocolError("estructura_output")
    for item in output:
        if not isinstance(item, dict):
            raise ProtocolError("estructura_item")
        kind = item.get("type")
        if kind == "web_search_call":
            if not LIMITS[stage][1]:
                raise ProtocolError("busqueda_no_solicitada")
            state = item.get("status")
            if state == "completed":
                action = item.get("action")
                # The official Response schema makes action optional. Only
                # completed tool calls satisfy the search requirement.
                if action is not None and not isinstance(action, dict):
                    raise ProtocolError("estructura_busqueda")
                tools.append(action)
            elif state in ("failed", "incomplete", "in_progress", "searching"):
                # All documented non-completed individual states contribute no
                # evidence, even when the overall response has completed.
                continue
            else:
                unknown_tool = "estado_busqueda_ausente" if state is None else "estado_busqueda_desconocido"
        elif kind == "message":
            content = item.get("content")
            if not isinstance(content, list):
                raise ProtocolError("estructura_mensaje")
            for part in content:
                if not isinstance(part, dict) or part.get("type") != "output_text":
                    raise ProtocolError("tipo_contenido")
                if not isinstance(part.get("text"), str):
                    raise ProtocolError("estructura_texto")
                parts.append(part["text"])
                for a in part.get("annotations") or []:
                    if isinstance(a, dict) and a.get("type") == "url_citation":
                        try:
                            annotations.append(citation(a))
                        except (KeyError, ValueError, TypeError, AttributeError):
                            continue
        elif kind != "reasoning":
            raise ProtocolError("tipo_output")
    text = "\n".join(parts).strip()
    limit = LIMITS[stage][1]
    if limit and not tools:
        # A completed final response without any completed search is not a
        # usable research result. Another identical request is not a repair.
        raise ProtocolError(unknown_tool or "sin_busqueda_completada")
    require(text and bool(tools) == bool(limit), "texto_o_busqueda_ausente")
    if not limit:
        return json.loads(text), []
    require(annotations or (stage == "buscar" and text == "SIN_HALLAZGOS")
            or (stage == "revisar" and text.startswith("RECHAZADA")), "citas_ausentes")
    return text, annotations

class InsufficientReserve(ValueError):
    """No se ha enviado la petición que excedería la reserva."""


class Reject(ValueError):
    """Una objeción científica explícita no se resuelve pidiendo otro veredicto."""


def checked_sources(event):
    require(event["etapa"]=="revisar" and event["calidad"]=="valida"
            and event["estado"]=="completed" and event["servicio"]=="default"
            and event["estados_web"].get("completed",0)>0 and event["cargo"]>0)
    checked=[]
    for a in event["citas"]:
        try:
            if a.get("type") == "url_citation":
                checked.append(citation(a))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    require(checked)
    return checked


def grouped(articles,refs):
    """Subdividir el trabajo de contraste en función del número de fuentes, sin cuota de noticias."""
    counts = [len({identity(refs[k]["url"]) for k in a["refs"]}) for a in articles]
    target = ceil(sum(counts) / ceil(sum(counts)/10))
    blocks, size = [[]], 0
    for article, count in zip(articles,counts):
        if size and size + count > target:
            blocks.append([])
            size = 0
        blocks[-1].append(article)
        size += count
    return blocks


def workflow(window, past, call, clock=now, wait=time.sleep, entries=None, saved=None, dates=None, replay=None, leads_extra=None, reviewed=None):
    if reviewed is not None:
        require(replay and saved and set(saved)==set(AREAS) and reviewed)
    entries = within(entries or {}, window)
    earlier = [{"huella": a["huella"], "titulo": a["titulo"]} for d in past[-40:] for a in d["articulos"]]
    pilot = getattr(call, "pilot", False)
    mark = getattr(call, "mark", lambda *args: None)

    def run(stage, data, transform, area=""):
        for attempt in range(1, 3 if pilot else 2):
            body = payload(stage, data)
            if stage == "revisar" and area:
                # Ajustar al número de obras del bloque, sin aumentar el techo por solicitud.
                count = len({identity(f["url"]) for f in data["edicion"]["fuentes"].values()})
                body["max_tool_calls"] = min(LIMITS["revisar"][1], max(8, count + 2))
            if attempt > 1:
                wait(15 * 2 ** (attempt - 2))
                body["instructions"] += ("\nEl intento anterior no fue utilizable. Corrige la estructura, "
                                         "las fechas y el respaldo de las citas. En búsqueda cambia las "
                                         "consultas y comprueba la fuente primaria. No fuerces hallazgos.")
            try:
                result = call(stage, area, body)
            except RateLimited:
                if pilot and attempt == 1:
                    continue
                raise
            try:
                value = transform(*extract(result, stage))
            except Reject:
                mark(stage, area, "objecion")
                raise
            except ProtocolError as exc:
                # An incompatible HTTP envelope is not a poor editorial answer.
                # Repeating it burns credits without correcting the decoder.
                mark(stage, area, "no_utilizable", exc.reason_code)
                raise
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                mark(stage, area, "incompleta" if result.get("status") == "incomplete" else "no_utilizable")
                if pilot and attempt == 1:
                    continue
                raise
            mark(stage, area, "sin_novedad" if not value else "valida")
            return value

    def research(text, refs):
        if text == "SIN_HALLAZGOS":
            return None
        require(refs and len(text.strip()) >= 18)
        return text, refs

    def search(area):
        data = dict(**window, area=AREAS[area], recientes=earlier[-30:])
        hints = leads(entries, area)
        if hints:
            data["anuncios_arxiv"] = hints
        if leads_extra and area in ("infra","investigacion","mat","grafos","docencia"):
            data["propuestas_mathlib"] = leads_extra
        return run("buscar", data, research, area)

    catalog, ids, reports = {}, {}, {}

    def collect(area, response):
        if response is None:
            return
        text, refs = response
        found = {}
        for ref in refs:
            rid = ids.setdefault(ref["url"], "F" + str(len(ids) + 1))
            catalog[rid] = found[rid] = ref
        reports[area] = dict(informe=text, anotaciones=found)

    areas = list(AREAS)
    if saved:
        for area in (replay["orden"] if replay else saved):
            require(area in areas)
            areas.remove(area)
            collect(area, saved[area])
    if pilot and areas and not saved and not getattr(call, "compatible", False):
        # First full investigation is a useful preflight, not an extra paid call.
        # If the envelope breaks, stop before spending on six identical failures.
        first = areas.pop(0)
        collect(first, search(first))
    with ThreadPoolExecutor(max_workers=max(1,len(areas))) as pool:
        for area, response in zip(areas, pool.map(search, areas)):
            collect(area, response)
    if not reports:
        return None

    timeline = dates if dates is not None else {k:v["anuncio"] for k,v in entries.items()}
    announcements = {k: timeline[identity(f["url"])] for k,f in catalog.items()
                     if first_arxiv(f["url"]) and identity(f["url"]) in timeline}

    times = {identity(url):stamp_time for url,_,stamp_time in leads_extra or []}
    proposals = {k:times[identity(f["url"])] for k,f in catalog.items() if identity(f["url"]) in times}

    def select(parsed, _):
        from core import instant
        notes = parsed["notas"]
        require(isinstance(notes, list))
        primary = {identity(d["fuentes"][a["refs"][0]]["url"]) for d in past for a in d["articulos"]}
        fingerprints = {a["huella"] for d in past for a in d["articulos"]}
        for note in notes:
            require(note["refs"] and note["area"] in reports and set(note["refs"]) <= catalog.keys())
            require(note["refs"][0] in reports[note["area"]]["anotaciones"])
            source = note["refs"][0]
            if source in proposals:
                require(instant(note["fecha"]) == instant(proposals[source]), "La apertura no coincide")
            if source in announcements:
                # Fecha editorial explícita del registro RSS vinculada a la URL anotada.
                note["fecha"] = announcements[source]
                note["origen_fecha"] = "arxiv_rss"
            require(instant(window["desde"]) < instant(note["fecha"]) <= instant(window["corte"]))
            url = identity(catalog[note["refs"][0]]["url"])
            require(url not in primary and note["huella"] not in fingerprints)
            primary.add(url)
            fingerprints.add(note["huella"])
        return notes

    material = dict(**window, anteriores=earlier, expedientes=reports, anuncios_arxiv=announcements, aperturas_mathlib=proposals)
    notes = select(deepcopy(replay["seleccion"]), []) if replay else run("elegir", material, select)
    if not notes:
        return None
    # Varias vistas anotadas del mismo preprint no requieren lecturas ni citas duplicadas.
    for note in notes:
        canonical = {}
        for name in note["refs"]:
            url = catalog[name]["url"]
            key = identity(url)
            if key not in canonical or (key.startswith("arxiv/") and "/abs/" in url):
                canonical[key] = name
        note["refs"] = list(canonical.values())
    refs = {r: catalog[r] for a in notes for r in a["refs"]}
    brief = dict(**window, seleccion=notes, fuentes=refs, evidencia=[
        r["informe"] for r in reports.values() if r["anotaciones"].keys() & refs.keys()])

    def write(draft, _):
        require(len(notes) == len(draft["articulos"]))
        for note, article in zip(notes, draft["articulos"]):
            require(article["huella"] == note["huella"])
            article.update({k: note[k] for k in ("area", "tipo", "fecha", "refs")})
            if "origen_fecha" in note:
                article["origen_fecha"] = note["origen_fecha"]
        doc = dict(**window, **draft, fuentes=refs, cerrada=stamp(clock()), correcciones=[])
        # Si el exceso se debe a esquemas opcionales, retirar solo esquemas completos.
        # No se truncan argumentos ni fórmulas. Validar de nuevo antes de la crítica.
        while True:
            try:
                validate(doc, past)
                return doc
            except ValueError as failure:
                if str(failure) != "Referencias o extensión inválidas":
                    raise
                optional = [a for a in doc["articulos"] if a["pasos"]]
                if not optional:
                    raise
                largest = max(optional, key=lambda a:len(words(" ".join(a["pasos"]+[a["pie"]]))))
                largest.update(pasos=[],pie="")

    def review(block, verdict, checked):
        if verdict.startswith("RECHAZADA"):
            raise Reject()
        header = verdict.splitlines()[0].strip()
        all_ids = [a["huella"] for a in block["articulos"]]
        if header == "APROBADA":
            selected = all_ids
        elif header.startswith("PUBLICABLES "):
            selected = header.split()[1:]
            if not selected or not set(selected) < set(all_ids) or len(set(selected)) != len(selected):
                raise Reject()
        else:
            raise ValueError("Formato de dictamen")
        keep = [a for a in block["articulos"] if a["huella"] in selected]
        cited = {identity(f["url"]) for f in checked}
        verified = [a for a in keep if all(identity(refs[k]["url"]) in cited for k in a["refs"])]
        require(verified, "Sin referencias completas")
        return verified

    if replay:
        for version in replay["textos"]:
            try:
                doc = write(deepcopy(version), [])
                break
            except (ValueError, KeyError, TypeError):
                continue
        else:
            raise ValueError("Ninguna redacción apta")
    else:
        doc = run("redactar", brief, write)
    # Cada bloque se juzga por separado. Las notas rechazadas no se vuelven a proponer.
    blocks = grouped(doc["articulos"],refs)
    accepted = []
    for number, articles in enumerate(blocks,1):
        keys = {k for a in articles for k in a["refs"]}
        block = dict(doc, articulos=articles, fuentes={k:v for k,v in refs.items() if k in keys})
        if len(blocks)>1:
            block["titulo"] = articles[0]["titulo"]
        tag = "revision-" + str(number) if len(blocks)>1 else ""
        if reviewed is not None:
            if tag not in reviewed:
                continue
            event = reviewed[tag]
            approved = review(block, event["texto"].strip(), checked_sources(event))
        else:
            try:
                evidence = {name:proposals[name] for name in keys if name in proposals}
                approved = run("revisar", dict(edicion=block, anteriores=earlier, aperturas_mathlib=evidence),
                               lambda verdict, checked: review(block,verdict,checked), tag)
            except Reject:
                continue
            except InsufficientReserve:
                if not accepted:
                    raise
                break
        accepted.extend(approved)
    if not accepted:
        raise Reject()
    if len(accepted)!=len(doc["articulos"]) or len(blocks)>1:
        doc["titulo"] = accepted[0]["titulo"]
        doc["articulos"] = accepted
        needed = {k for a in accepted for k in a["refs"]}
        doc["fuentes"] = {k:v for k,v in refs.items() if k in needed}
    doc["cerrada"] = stamp(clock())
    validate(doc, past)
    return doc
