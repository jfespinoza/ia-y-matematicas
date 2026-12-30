"""Responses API sin SDK, reenvíos ni persistencia de las respuestas completas."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection
import json
import re

from core import AREAS, KINDS, ROOT, clean, identity, now, require, safe_url, stamp, validate

MODEL = "gpt-6.3-astra"
PROMPTS = ROOT / "prompts"
# Salida máxima (incluye razonamiento), número máximo de herramientas por llamada
LIMITS = {"buscar": (3400, 4), "elegir": (3800, 0), "redactar": (10500, 0), "revisar": (5500, 6)}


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
    prompt = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    require(len(prompt.encode()) <= 180000)
    body = dict(model=MODEL, store=False, service_tier="default", reasoning={"effort": "high"},
                instructions=system, input=prompt, max_output_tokens=cap)
    if searches:
        body.update(tools=[dict(type="web_search")], tool_choice="required",
                    max_tool_calls=searches, include=["web_search_call.action.sources"])
    else:
        body["text"] = {"format": dict(type="json_schema", name=stage, schema=SCHEMAS[stage], strict=True)}
    return body


def request(key, body):
    conn = HTTPSConnection("api.openai.com", timeout=780)
    try:
        conn.request("POST", "/v1/responses", json.dumps(body).encode(),
                     {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        response = conn.getresponse()
        require(response.status == 200, "Error de servicio")
        return json.loads(response.read(12_000_000))
    finally:
        conn.close()


def extract(result, stage):
    require(result["status"] == "completed" and result["model"].startswith(MODEL))
    require(result.get("service_tier") == "default")
    parts, annotations, tools = [], [], []
    for item in result["output"]:
        if item["type"] == "web_search_call":
            require(item["status"] == "completed")
            tools.append(item["action"])
        elif item["type"] == "message":
            for part in item["content"]:
                require(part["type"] == "output_text")
                parts.append(part["text"])
                for a in part.get("annotations", []):
                    if a["type"] == "url_citation":
                        annotations.append({"url": safe_url(a["url"]), "titulo": clean(
                            " ".join(a["title"].replace("“", '"').replace("”", '"').split()), 400)})
        else:
            require(item["type"] == "reasoning")
    text = "\n".join(parts).strip()
    limit = LIMITS[stage][1]
    require(text and len(tools) <= limit and (not limit or tools))
    if not limit:
        return json.loads(text), []
    require(annotations or (stage == "buscar" and text == "SIN_HALLAZGOS")
            or (stage == "revisar" and text.startswith("RECHAZADA")))
    return text, annotations


def workflow(window, past, call, clock=now):
    """call(etapa, ámbito, solicitud) realiza el control de gasto antes de cada solicitud."""
    earlier = [{"huella": a["huella"], "titulo": a["titulo"]} for d in past[-40:] for a in d["articulos"]]

    def run(stage, data, area=""):
        return extract(call(stage, area, payload(stage, data)), stage)

    def search(area):
        return run("buscar", dict(**window, area=AREAS[area], recientes=earlier[-30:]), area)

    catalog, ids, reports = {}, {}, {}
    with ThreadPoolExecutor(max_workers=len(AREAS)) as pool:
        for area, (text, refs) in zip(AREAS, pool.map(search, AREAS)):
            found = {}
            for ref in refs:
                rid = ids.setdefault(ref["url"], "F" + str(len(ids) + 1))
                catalog[rid] = found[rid] = ref
            if found:
                reports[area] = dict(informe=text, anotaciones=found)
    if not reports:
        return None
    material = dict(**window, anteriores=earlier, expedientes=reports)
    notes = run("elegir", material)[0]["notas"]
    if not notes:
        return None
    refs = {r: catalog[r] for a in notes for r in a["refs"]}
    for note in notes:
        require(note["refs"] and note["area"] in reports)
        require(note["refs"][0] in reports[note["area"]]["anotaciones"])
    brief = dict(**window, seleccion=notes, fuentes=refs, evidencia=[
        r["informe"] for r in reports.values() if r["anotaciones"].keys() & refs.keys()])
    draft = run("redactar", brief)[0]
    require(len(notes) == len(draft["articulos"]))
    for note, article in zip(notes, draft["articulos"]):
        require(article["huella"] == note["huella"])
        article.update({k: note[k] for k in ("area", "tipo", "fecha", "refs")})
    doc = dict(**window, **draft, fuentes=refs, cerrada=stamp(clock()), correcciones=[])
    validate(doc, past)
    verdict, checked = run("revisar", dict(edicion=doc, anteriores=earlier))
    require(verdict.splitlines()[0].strip() == "APROBADA", "Revisión desfavorable")
    require({identity(f["url"]) for f in refs.values()} <= {identity(f["url"]) for f in checked},
            "Referencias sin contrastar")
    doc["cerrada"] = stamp(clock())
    validate(doc, past)
    return doc
