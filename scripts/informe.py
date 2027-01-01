"""Informe de uso privado. El contenido en claro nunca se envía a stdout ni a un artefacto."""
from collections import Counter, defaultdict
from datetime import timedelta
import base64
import json
import os
from pathlib import Path
from statistics import mean, median
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey, X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from core import history, instant, now, require, stamp
from consumo import reconcile
from ledger import REPO, api, closure, complete, encode, finished, policy_from, recover_initial, seal

CONTEXT = (REPO + "/informe/1").encode()


def derive(secret):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=CONTEXT).derive(secret)


def public(key):
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def pack(key, data):
    ephemeral = X25519PrivateKey.generate()
    nonce = os.urandom(12)
    aead = AESGCM(derive(ephemeral.exchange(X25519PublicKey.from_public_bytes(key))))
    return public(ephemeral) + nonce + aead.encrypt(nonce, encode(data), CONTEXT)


def unpack(key, data):
    aead = AESGCM(derive(key.exchange(X25519PublicKey.from_public_bytes(data[:32]))))
    return json.loads(aead.decrypt(data[32:44], data[44:], CONTEXT))


def percentile(numbers, q):
    values = sorted(numbers)
    x = (len(values)-1)*q
    left = int(x)
    return values[left] + (x-left)*(values[min(left+1,len(values)-1)] - values[left])


def stats(rows):
    values = [r["estimacion"]/1e6 for r in rows]
    if not values:
        return "Sin observaciones."
    return (f"{len(values)} turnos, media {mean(values):.4f}, mediana {median(values):.4f}, "
            f"p90 {percentile(values,.90):.4f}, p95 {percentile(values,.95):.4f}, "
            f"máximo {max(values):.4f} y total {sum(values):.4f} USD.")


def diagnostic_rows(state):
    """Counts only; never disclose stored text, citation URLs, or source titles."""
    from research import citation
    from core import AREAS
    rows = []
    for event in state.get("registro", []):
        if event.get("etapa") != "buscar" or event.get("area") not in AREAS:
            continue
        if event.get("calidad") not in ("no_utilizable", "incompleta"):
            continue
        attempt = event.get("intento")
        if type(attempt) is not int or attempt not in (1, 2):
            continue
        text = event.get("texto") or ""
        citations = event.get("citas") or []
        valid = 0
        for annotation in citations:
            try:
                citation(annotation)
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
            valid += 1
        rows.append((event["area"], attempt, len(text.strip()), len(citations), valid,
                     len(event.get("consultas") or []), text.strip() == "SIN_HALLAZGOS"))
    return rows


def report(state, dt):
    start = instant(state["primera"]) if state["primera"] else None
    end = start + timedelta(days=14) if start else None
    first = next((i for i,r in enumerate(state["historial"]) if r.get("publicada")), None)
    warm = state["historial"][:first] if first is not None else state["historial"]
    rows = state["historial"][first:] if first is not None else []
    yes = [r for r in rows if r.get("publicada")]
    no = [r for r in rows if not r.get("publicada")]
    terminal = finished(state, dt) and not state.get("pendiente")
    lines = ["# Consumo del boletín", "", "Cierre del piloto" if terminal else "Corte provisional",
             "", f"Generado el {stamp(dt)}.", "",
             "Las cantidades en USD son estimaciones calculadas con la telemetría observada. "
             "El cargo facturado requiere conciliación con la consola. Se incluyen los intentos fallidos con uso conocido. "
             "Los consumos inciertos se identifican por separado y no se contabilizan como uso gratuito.",
             "", "## Resultados", "", "Preparación anterior a la primera publicación. " + stats(warm)]
    if start:
        lines += [f"Ventana de {stamp(start)} a {stamp(end)}. Incluye el turno inaugural y los iniciados antes del cierre.",
                  "", "Todos los turnos. " + stats(rows), "", "Publicados. " + stats(yes),
                  "", "Sin publicación. " + stats(no), "",
                  f"Éxito de publicación de {len(yes)}/{len(rows)} ({len(yes)/len(rows):.1%}). "
                  f"Turnos sin novedades {sum(r['calidad']=='sin_novedades' for r in rows)}.",
                  "", f"Coste por edición publicada, repartiendo todos los intentos del periodo, "
                  f"{sum(r['estimacion'] for r in rows)/1e6/len(yes):.4f} USD.",
                  "", f"Proyección a 44 turnos al mes con la mezcla observada de resultados, "
                  f"{44*mean(r['estimacion'] for r in rows)/1e6:.2f} USD. "
                  "La muestra excluye interrupciones sin intento medible. No es un compromiso de gasto."]
    else:
        lines += ["Aún no hay publicación verificada. El reloj de catorce días no ha comenzado."]
    lines += ["", "## Consumo por etapa", "",
              "| Etapa o área | Intentos | Reintentos | Entrada | Caché leída | Caché escrita | Salida | Razonamiento | Web | Segundos | USD estimado |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    groups = defaultdict(Counter)
    for r in state["historial"]:
        if "conciliacion" in r:
            c = r["conciliacion"]
            u = c["uso"]
            a = u["input_tokens_details"]
            groups["Investigaciones conciliadas en conjunto"].update(
                n=len(r["intentos"]), inp=u["input_tokens"], out=u["output_tokens"],
                cache=a["cached_tokens"], writes=a["cache_write_tokens"],
                sin_desglose=1, web=c["web"], usd=r["estimacion"],
                seconds=sum(e["segundos"] for e in r["intentos"]))
            continue
        for e in r["intentos"]:
            if e["calidad"] == "incierta":
                continue
            u = e["uso"]
            a = u.get("input_tokens_details") or {}
            b = u.get("output_tokens_details") or {}
            groups[e["area"] or e["etapa"]].update(n=1, retry=int(e["intento"]>1), inp=u.get("input_tokens",0),
                cache=a.get("cached_tokens") or 0, writes=a.get("cache_write_tokens") or 0, out=u.get("output_tokens",0),
                reasoning=b.get("reasoning_tokens") or 0, web=e["web"], seconds=e["segundos"], usd=e["estimacion"])
    for k,g in sorted(groups.items()):
        lines.append(f"| {k} | {g['n']} | {g['retry']} | {g['inp']} | {g['cache']} | {g['writes']} | "
                     f"{g['out']} | {g['reasoning'] if not g['sin_desglose'] else 's/d'} | {g['web']} | {g['seconds']:.1f} | {g['usd']/1e6:.5f} |")
    lines += ["", "El razonamiento ya está incluido en la salida. Los tiempos por petición se superponen. "
              "Los detalles de caché ausentes equivalen a cero informado.", "", "## Registro por turno", "",
              "| Turno | Resultado editorial | Publicación | Notas | Intentos | USD estimado | USD conservador |",
              "|---|---|---|---:|---:|---:|---:|"]
    for r in state["historial"]:
        lines.append(f"| {r['id']} | {r['calidad']} | {r.get('publicada') or 'Sin confirmar'} | "
                     f"{r['noticias']} | {len(r['intentos'])} | {r['estimacion']/1e6:.5f} | {r['cargo']/1e6:.5f} |")
    for r in state["historial"]:
        if "conciliacion" in r:
            lines += ["", f"{r['id']} · La consola del proyecto indicó "
                      f"{r['conciliacion']['consola']/1e6:.2f} USD al centavo. "
                      "Solo hay datos agregados. No se atribuyen importes por área ni tokens de razonamiento. "
                      "El número de búsquedas se dedujo del cargo web. El ajuste no habilita repetir el turno."]
    lines += ["", "## Ajustes que conviene evaluar", ""]
    if groups:
        name = max(groups, key=lambda k:groups[k]["usd"])
        lines += [f"- Revisar primero {name}, con el mayor coste acumulado. Comparar novedad, "
                  "diversidad de fuentes y calidad de las citas antes de reducir contexto o búsquedas."]
    if any(g["retry"] for g in groups.values()):
        lines += ["- Separar errores de formato y de cobertura. Afinar las instrucciones de las áreas con reintentos "
                  "y comparar su tasa de recuperación antes de cambiar límites."]
    lines += ["- Conservar las siete búsquedas y la revisión independiente. Comparar la deduplicación temprana "
              "y la reducción de antecedentes repetidos con una muestra revisada por una persona.",
              "", f"Intentos con consumo incierto {sum(e['calidad']=='incierta' for r in state['historial'] for e in r['intentos'])}. "
              f"Control pendiente de conciliación {'sí' if state.get('pendiente') else 'no'}.",
              "Los datos adjuntos permiten auditar solicitudes, tiempos y costes sin incluir claves, textos de fuentes ni saldo."]
    diagnostics = diagnostic_rows(state)
    if diagnostics:
        lines += ["", "## Diagnóstico privado de extracción del último cierre", "",
                  "| Área | Intento | Caracteres | Anotaciones | Citas válidas según filtro actual | Acciones | Sin hallazgos |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for area, attempt, chars, annotations, valid, actions, empty in diagnostics:
            lines.append(f"| {area} | {attempt} | {chars} | {annotations} | {valid} | {actions} | {'sí' if empty else 'no'} |")
        lines += ["", "Las métricas se reconstruyen del cierre cifrado; no contienen el texto ni enlaces. "
                  "No prueban la validez de todo el sobre HTTP, que no fue conservado."]
    if state.get("omisiones"):
        lines += ["", "## Turnos omitidos antes de investigar", ""]
        for r in state["omisiones"]:
            lines.append(f"- {r['id']} · {r['hora']} · {r['motivo']} · sin llamadas")
    return {"informe":"\n".join(lines)+"\n", "turnos":state["historial"], "final":terminal}


def editorial_diagnostics(state):
    elements = []
    if state.get("ventana") and state.get("historial") and not state["historial"][-1].get("publicada"):
        for e in state.get("registro", []):
            if e["etapa"] in ("redactar","elegir") and e.get("estado") == "completed":
                try:
                    draft = json.loads(e.get("texto",""))
                except ValueError:
                    continue
                if isinstance(draft,dict):
                    elements.append({k:draft[k] for k in ("titulo","articulos","notas") if k in draft})
            if e["etapa"] == "revisar" and e.get("estado") == "completed":
                elements.append(dict(dictamen=e.get("texto","")[:16000]))
        if state.get("revisada"):
            elements.append(dict(aprobada=state["revisada"]))
    return elements


def generate():
    env = os.environ
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_EVENT_NAME"] in ("schedule", "workflow_dispatch"))
    policy = policy_from(env)
    runs = json.loads(api("workflows/edicion.yml/runs?per_page=100"))["workflow_runs"]
    runs = [r for r in runs if r["run_number"] >= policy["inicio"]]
    if not runs:
        return
    latest = max(runs, key=lambda r:r["run_number"])
    require(latest["status"] == "completed")
    state = complete(recover_initial(policy, closure(policy,latest["run_number"])), history())
    reconcile(state, env.get("CONCILIACION_EDITORIAL"))
    value = report(state, now())
    receiver = env.get("RECEPTOR")
    if receiver:
        require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_ACTOR"]=="jfespinoza")
        if env.get("DIAGNOSTICO") == "true":
            # Solo el propietario obtiene su propio borrador fallido bajo cifrado efímero.
            # Excluye pesquisas, respuestas HTTP, credenciales, datos de facturación y razonamiento.
            origin = state
            if not state.get("ventana") and state["historial"]:
                last = state["historial"][-1]
                if not last.get("publicada") and last.get("numero"):
                    origin = closure(policy,last["numero"])
                    require(origin["run"] == last["run"])
            value["diagnostico"] = editorial_diagnostics(origin)
        data = pack(base64.b64decode(receiver,validate=True),value)
    else:
        data = seal(policy,value)
    Path("informe.bin").write_bytes(data)
    if value["final"]:
        print("Informe privado del piloto disponible.")
    elif state.get("pendiente") or now() > instant(policy["verificado"])+timedelta(days=5):
        print("::warning::Revisar en privado el estado del control.")


if __name__=="__main__":
    try:
        generate()
    except Exception:
        sys.exit("No fue posible confirmar la auditoría. Se conserva el último informe.")
