"""Medición por respuesta y conciliación de un lote sin desglose. Importes en micro-USD."""
import json
from core import AREAS, require

WEB = 10_000


class UsageError(ValueError):
    def __init__(self, code):
        self.reason_code = code
        super().__init__(code)


def count(value):
    return type(value) is int and value >= 0


def receipt(result):
    """Retener solo métricas, referencias y texto final, nunca razonamiento ni respuestas HTTP."""
    outputs = result.get("output") or []
    calls = [i for i in outputs if i.get("type") == "web_search_call"]
    tools = [i.get("action") or {} for i in calls]
    # Only enumerated counts, never arbitrary provider strings or raw output.
    states = {}
    for item in calls:
        value = item.get("status")
        label = value if value in ("completed", "in_progress", "searching", "failed", "incomplete") else (
            "ausente" if value is None else "otro")
        states[label] = states.get(label, 0) + 1
    parts = [p for i in outputs if i.get("type") == "message" for p in i.get("content", [])
             if p.get("type") == "output_text"]
    citations = [a for p in parts for a in p.get("annotations") or [] if a.get("type") == "url_citation"]
    return dict(uso=result.get("usage") or {}, consultas=tools, citas=citations, estados_web=states,
                respuesta=result.get("id"), estado=result.get("status"), servicio=result.get("service_tier"),
                texto="\n".join(p.get("text") or "" for p in parts))


def costs(usage, searches, actions, long_context=None):
    inp, out = usage.get("input_tokens"), usage.get("output_tokens")
    if not count(inp) or not count(out) or not inp + out:
        raise UsageError("totales_ausentes")
    if long_context is None:
        long_context = inp > 272000
    normal, write, output = (16, 20, 60) if long_context else (8, 10, 40)
    details = usage.get("input_tokens_details") or {}
    reads, writes = details.get("cached_tokens") or 0, details.get("cache_write_tokens") or 0
    ttl = details.get("cache_write_tokens_details") or {}
    extended = ttl.get("ttl_12h_tokens") or 0
    short = ttl.get("ttl_30m_tokens")
    # Para el control se cuentan también aperturas y búsquedas dentro de una página.
    # La estimación usa solo las acciones de búsqueda facturables.
    if not (all(map(count, (reads, writes, extended))) and reads + writes <= inp and extended <= writes
            and (short is None or (count(short) and short + extended == writes))):
        ceiling = inp * 2 * write + out * output + actions * WEB
        return dict(cargo=ceiling, estimacion=ceiling, calculo="cota_cache")
    amount = (inp + extended) * write + out * output + actions * WEB
    measured = (normal * (inp - reads - writes) + (normal * reads + 19) // 20
                + (writes + extended) * write + out * output + searches * WEB)
    return dict(cargo=amount, estimacion=measured, calculo="telemetria")


def charge(result, stage, area, captured=None):
    captured = receipt(result) if captured is None else captured
    actions = captured["consultas"]
    searches = sum(a.get("type") not in ("open_page", "find", "find_in_page") for a in actions)
    values = costs(captured["uso"], searches, len(actions))
    return dict(captured, etapa=stage, area=area, web=searches, acciones=len(actions), **values)


def reconcile(state, raw):
    """Aplicar una vez un cotejo privado de las siete consultas iniciales sin telemetría."""
    if not raw or not state.get("pendiente") or not state.get("historial"):
        return state
    check = json.loads(raw)
    row = state["historial"][-1]
    if (state["serie"], row["run"], row["id"]) != (check["serie"], check["run"], check["id"]):
        return state
    # No acepta cargos parciales, respuestas utilizables, más de un intento ni otros servicios.
    events = row["intentos"]
    require(state["n"] >= check["n"] >= state["serie"] and row["calidad"] == "fallo"
            and not row.get("publicada") and not row.get("archivada") and not row.get("conciliacion")
            and state["pendiente"] == row["comprometido"] and row["cargo"] == row["estimacion"] == 0)
    require(check["verificada"] is True and len(events) == check["peticiones"] == len(AREAS)
            and {e["area"] for e in events} == set(AREAS))
    require(all(e["etapa"] == "buscar" and e["intento"] == 1 and e["calidad"] == "incierta"
                and e["error"] == "ValueError" and not e["uso"] and e["cargo"] == e["estimacion"] == 0
                for e in events))
    fields = ("entrada", "normal", "lectura", "escritura", "salida", "web", "centavos")
    require(all(count(check[k]) for k in fields))
    require(check["entrada"] == check["normal"] + check["lectura"] + check["escritura"]
            and check["entrada"] and check["salida"] and check["centavos"])
    usage = dict(input_tokens=check["entrada"], output_tokens=check["salida"], input_tokens_details={
        "cached_tokens":check["lectura"], "cache_write_tokens":check["escritura"]})
    # Es la suma de peticiones cortas confirmadas en consola, no un contexto único.
    costs_seen = costs(usage, check["web"], check["web"], long_context=False)
    billed = check["centavos"] * 10000
    require(abs(billed - costs_seen["estimacion"]) <= 5000)
    debit = max(billed + 5000, costs_seen["cargo"])
    require(debit <= state["pendiente"] and state["gastado"] + debit <= state["techo"])
    row.update(comprometido=0, cargo=debit, estimacion=costs_seen["estimacion"],
               conciliacion=dict(n=check["n"], uso=usage, web=check["web"], consola=billed,
                                 tipo="agregado_sin_desglose"))
    for e in events:
        e.update(calidad="conciliada_en_lote", cargo=None, estimacion=None, web=None, referencias=None)
    state.update(pendiente=0, gastado=state["gastado"]+debit, inconclusas=[],
                 importe=debit, estimacion=costs_seen["estimacion"])
    return state
