"""Reanudación manual de un turno fallido del mismo día, con su reserva restante."""
from copy import deepcopy
from core import AREAS, instant, require, slot, stamp
from research import citation


def restored(record):
    # Las llamadas antiguas no conservaban el estado de cada apertura individual.
    # Son pistas candidatas, sujetas a una revisión web nueva e independiente.
    found = {}
    for e in record["registro"]:
        require(e["etapa"] == "buscar" and e["area"] in AREAS and e["intento"] in (1, 2)
                and e["calidad"] in ("valida","sin_novedad","no_utilizable")
                and e["estado"] == "completed" and e["servicio"] == "default" and e["cargo"] > 0
                and e["uso"]["input_tokens"] > 0 and e["uso"]["output_tokens"] > 0 and e["consultas"])
        text = e["texto"].strip()
        citations = []
        for a in e["citas"]:
            try:
                if a.get("type") == "url_citation":
                    citations.append(citation(a))
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
        if text == "SIN_HALLAZGOS":
            found.setdefault(e["area"], None)
        elif len(text) >= 18 and citations:
            found[e["area"]] = [text, citations]
    require(found and set(found) == {e["area"] for e in record["registro"]})
    return found


def prepare(policy, prev, number, turn, dt, past, read):
    require(policy["modo"] == "piloto" and prev.get("pendiente") == 0)
    window = slot(dt, turn)
    issue = window["id"]
    require(instant(window["corte"]) <= dt and issue in prev["turnos"])
    require(not any(d["id"] == issue for d in past), "Turno procesado")
    require(not past or instant(past[-1]["corte"]) < instant(window["corte"]), "Turno procesado")
    rows = [r for r in prev["historial"] if r["id"] == issue]
    require(len(rows) == 1 and not rows[0].get("reanudada"), "Turno procesado")
    row = rows[0]
    require(row["calidad"] == "fallo" and not row.get("archivada") and not row.get("publicada")
            and not row["comprometido"] and 0 < row["cargo"] < policy["reserva"])
    n = row.get("numero")
    if n is None:
        # Los primeros cierres no anotaban el número en el resumen. Resolver por run autenticado.
        n = read("numero", row["run"])
    require(policy["inicio"] <= n < number)
    source = read("cierre", n)
    require(source["run"] == row["run"] and source["ventana"] == row["ventana"]
            and not source["pendiente"] and not source["inconclusas"] and source["calidad"] == "fallo"
            and source["importe"] == row["cargo"] == sum(e["cargo"] for e in source["registro"]))
    window["desde"] = past[-1]["corte"] if past else row["ventana"]["desde"]
    require(instant(row["ventana"]["desde"]) <= instant(window["desde"])
            and window["corte"] == row["ventana"]["corte"])
    return dict(anterior=deepcopy(row), pistas=restored(source), fechas=source.get("anuncios",{}),
                ventana=window, restante=policy["reserva"]-row["cargo"], instante=stamp(dt))


def merge(state):
    recovery = state.pop("recuperacion", None)
    if not recovery:
        return
    rows = state["historial"]
    old = recovery["anterior"]
    rows.remove(old)
    latest = rows[-1]
    latest.update(reanudada=True, ejecucion_anterior=old["run"], cierre_anterior=old["fin"],
                  inicio_original=old["inicio"], trabajos_anteriores=old.get("trabajos",{}),
                  areas_recuperadas=sorted(recovery["pistas"]))
    latest["intentos"] = old["intentos"] + latest["intentos"]
    for field in ("estimacion","cargo"):
        latest[field] += old[field]
