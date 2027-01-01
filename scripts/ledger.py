"""Estado cifrado y acumulado. Importes enteros en millonésimas de dólar."""
from datetime import timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import zipfile

from core import active, history, instant, now, require, slot, stamp
from consumo import WEB, charge, receipt, reconcile
from recuperar import merge, prepare
from research import InsufficientReserve, LIMITS, RateLimited, Reject, request, workflow

REPO = "jfespinoza/ia-y-matematicas"
BUILD = Path("build")


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def seal(policy, data):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return nonce + AESGCM(bytes.fromhex(policy["clave"])).encrypt(nonce, encode(data), REPO.encode())


def unseal(policy, blob):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return json.loads(AESGCM(bytes.fromhex(policy["clave"])).decrypt(blob[:12], blob[12:], REPO.encode()))


def digest(policy):
    return hashlib.sha256(encode(policy)).hexdigest()


def policy_from(env):
    root = json.loads(env["CONTROL_EDITORIAL"])
    period = json.loads(env["PERIODO_EDITORIAL"])
    require("clave" not in period and period["modo"] == env["MODO"])
    require(period["inicio"] > root["inicio"])
    return dict(period, clave=root["clave"])


def api(path):
    return subprocess.run(["gh", "api", f"repos/{REPO}/actions/{path}"], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60).stdout


def closure(policy, n, kind="cierre"):
    require(kind in ("cierre","reserva"))
    name = f"{kind}-{n}"
    filename = kind + ".bin"
    matches = json.loads(api("artifacts?name=" + name))["artifacts"]
    require(len(matches) == 1 and matches[0]["name"] == name and not matches[0]["expired"])
    with zipfile.ZipFile(io.BytesIO(api(f"artifacts/{int(matches[0]['id'])}/zip"))) as archive:
        require(archive.namelist() == [filename] and archive.getinfo(filename).file_size < 12_000_000)
        data = unseal(policy, archive.read(filename))
    require(data["n"] == n and data["serie"] == policy["inicio"])
    require(data["run"] == matches[0]["workflow_run"]["id"])
    return data


def complete(data, past, get=api):
    """Solo el éxito de la verificación HTTP del despliegue abre el reloj del piloto."""
    if "ventana" not in data:
        return data
    jobs = json.loads(get(f"runs/{int(data['run'])}/jobs"))["jobs"]
    require(jobs and all(job["status"] == "completed" for job in jobs))
    issue = data["ventana"]["id"]
    published = next((job["completed_at"] for job in jobs
                      if job["name"].split("/")[-1].strip() == "verificar"
                      and job["conclusion"] == "success"), None)
    archived = any(d["id"] == issue for d in past)
    if published:
        require(archived and data["calidad"] == "aprobada")
        if not data["primera"]:
            data["primera"] = published
    summary = data["historial"][-1]
    summary.update(publicada=published, archivada=archived,
                   trabajos={j["name"]:j["conclusion"] for j in jobs})
    return data


def recover_initial(policy, record, get=api):
    """Reconstruye el primer intervalo omitido solo si se prueba que no hubo gasto."""
    if record.get("bloqueo") != "control" or record["n"] != policy["inicio"]:
        return record
    if record["control"] != digest(policy) or any(record.get(k) for k in
            ("gastado", "pendiente", "turnos", "historial", "registro", "inconclusas")):
        return record
    meta = json.loads(get(f"runs/{record['run']}"))
    if meta["event"] != "workflow_dispatch" or meta["conclusion"] != "failure":
        return record
    queued, actual = instant(meta["created_at"]), instant(record["fin"])
    if queued.date() != actual.date() or queued.weekday() >= 5:
        return record
    # Antes del corte PM la única ventana hábil era AM.
    am = slot(queued, "AM")
    if not instant(am["corte"]) <= queued < instant(slot(queued, "PM")["corte"]) <= actual:
        return record
    prior = load_previous(policy,policy["inicio"])
    try:
        reserve(policy, prior, record["n"], "AM", actual, False, [])
    except ValueError as exc:
        if str(exc) != "Turno cerrado":
            return record
    else:
        return record
    reserve(policy, prior, record["n"], "PM", actual, False, [])
    return dict(record, desde_pendiente=am["desde"], motivo="turno_cerrado",
                omisiones=[dict(n=record["n"], id=am["id"], hora=record["fin"],
                                motivo="turno_cerrado", sin_consumo=True)])


def load_previous(policy, number, past=()):
    if number == policy["inicio"]:
        return dict(n=number-1, serie=number, control=digest(policy), gastado=0, turnos=[],
                    primera=None, historial=[], verificado=policy["verificado"], pendiente=0,
                    techo=policy["presupuesto"])
    require(number > policy["inicio"])
    return reconcile(complete(recover_initial(policy, closure(policy, number-1)), past),
                     os.environ.get("CONCILIACION_EDITORIAL"))


def authorize(policy, dt, auto):
    require(policy["confirmado"] is True and policy["exclusivo"] is True and policy["conciliado"] is True)
    require(policy["modo"] in ("piloto", "regular"))
    require(re.fullmatch("[0-9a-f]{64}", policy["clave"]))
    for field in ("promocional", "presupuesto", "reserva", "inicio", "margen"):
        require(type(policy[field]) is int and policy[field] > 0)
    require(policy["reserva"] <= policy["presupuesto"])
    require(policy["margen"] >= policy["reserva"])
    since, until = instant(policy["verificado"]), instant(policy["vence"])
    require(since <= dt and dt + timedelta(hours=3) < min(since + timedelta(days=7), until - timedelta(days=1)))


def finished(data, dt):
    return bool(data["primera"] and dt >= instant(data["primera"]) + timedelta(days=14))


def reserve(policy, prev, number, turn, dt, auto, past, resume=False, read=None):
    authorize(policy, dt, auto)
    require(prev["n"] == number-1 and prev["serie"] == policy["inicio"] and not prev["pendiente"])
    require(prev["techo"] == policy["presupuesto"])
    if prev["control"] != digest(policy):
        require(policy.get("conciliado") is True and instant(policy["verificado"]) > instant(prev["fin"]))
    require(policy["modo"] != "piloto" or not finished(prev, dt))
    recovery = None
    if resume:
        require(not auto)
        recovery = prepare(policy, prev, number, turn, dt, past, read)
        window = recovery["ventana"]
    else:
        window = active(dt, turn)
        if past:
            require(instant(past[-1]["corte"]) < instant(window["corte"]), "Turno procesado")
            window["desde"] = past[-1]["corte"]
        else:
            # Arranque sin edición publicada. Conservar también intervalos sin selección.
            carry = prev.get("desde_pendiente") or prev.get("ventana", {}).get("desde")
            if carry and instant(carry) < instant(window["desde"]):
                window["desde"] = carry
        require(window["id"] not in prev["turnos"], "Turno procesado")
    room = min(policy["presupuesto"], policy["promocional"] - policy["margen"])
    allocation = recovery["restante"] if resume else policy["reserva"]
    require(0 <= prev["gastado"] <= room - allocation)
    return dict(n=number, control=digest(policy), serie=policy["inicio"], gastado=prev["gastado"],
                techo=prev["techo"], verificado=policy["verificado"], ventana=window,
                turnos=prev["turnos"]+([] if resume else [window["id"]]), pendiente=allocation,
                recuperacion=recovery, inicio=stamp(dt),
                primera=prev["primera"], historial=prev["historial"], omisiones=prev.get("omisiones", []))


def projection(stage, body):
    cap, tools = LIMITS[stage]
    tools = min(tools,body.get("max_tool_calls",tools))
    # El tamaño UTF-8 se usa como estimación conservadora del texto local.
    inp = len(encode(body)) + 1500 + 8000 * tools
    return inp * (20 if inp > 272000 else 10) + cap * (60 if inp > 272000 else 40) + tools * WEB


class Meter:
    def __init__(self, policy, state, key, auto, transport=request, clock=now):
        self.policy, self.state, self.key = policy, state, key
        self.transport, self.clock, self.auto = transport, clock, auto
        self.events, self.inflight, self.lock = [], {}, threading.Lock()
        self.pilot = policy["modo"] == "piloto"
        self.compatible = bool(state.get("primera"))

    def mark(self, stage, area, quality, reason=None):
        with self.lock:
            row = next(e for e in reversed(self.events) if (e["etapa"],e["area"])==(stage,area))
            row["calidad"] = quality
            if reason:
                row["motivo_validacion"] = reason

    def __call__(self, stage, area, body):
        tag = (stage, area)
        with self.lock:
            dt = self.clock()
            authorize(self.policy, dt, self.auto)
            require(not self.pilot or not finished(self.state, dt))
            issue = self.state["ventana"]["id"]
            if self.state.get("recuperacion"):
                require(not self.auto and slot(dt,issue[-2:])["id"] == issue and dt >= instant(self.state["ventana"]["corte"]))
            else:
                require(active(dt, issue[-2:])["id"] == issue)
            previous = [e for e in self.events if (e["etapa"],e["area"]) == tag]
            require(tag not in self.inflight)
            if previous:
                require(self.pilot and len(previous) == 1 and
                        previous[-1]["calidad"] in ("no_utilizable", "incompleta", "429"))
            forecast = projection(stage, body)
            if sum(self.inflight.values()) + self.total() + forecast > self.state["pendiente"]:
                raise InsufficientReserve()
            self.inflight[tag] = forecast
        start = time.monotonic()
        captured = dict(uso={}, consultas=[], citas=[])
        point = "transporte"
        try:
            result = self.transport(self.key, body)
            point = "recepcion"
            captured.update(uso=result.get("usage") or {})
            captured = receipt(result)
            point = "medicion"
            event = charge(result, stage, area, captured)
            event["calidad"] = "recibida"
        except RateLimited:
            event = dict(etapa=stage, area=area, uso={}, consultas=[], citas=[], cargo=0,
                         estimacion=0, calidad="429")
        except Exception as exc:
            # Sin una respuesta contabilizable no se libera la reserva ni se reenvía.
            with self.lock:
                self.events.append(dict(etapa=stage, area=area, intento=len(previous)+1, **captured,
                                        error=getattr(exc,"reason_code",type(exc).__name__), punto=point,
                                        cargo=0, estimacion=0, calidad="incierta",
                                        inicio=stamp(dt), segundos=round(time.monotonic()-start, 3)))
            raise
        event.update(intento=len(previous)+1, inicio=stamp(dt), segundos=round(time.monotonic()-start, 3))
        with self.lock:
            self.events.append(event)
            del self.inflight[tag]
            require(self.total() <= self.state["pendiente"])
        if event["calidad"] == "429":
            raise RateLimited()
        return result

    def total(self):
        return sum(e["cargo"] for e in self.events)


def settle(state, meter, quality, doc=None):
    state["registro"] = meter.events
    state["fin"] = stamp(meter.clock())
    state["importe"] = meter.total()
    state["estimacion"] = sum(e["estimacion"] for e in meter.events)
    state["inconclusas"] = list(meter.inflight)
    state["calidad"] = quality
    if doc and quality == "aprobada" and not meter.inflight and meter.total() <= state["pendiente"]:
        state["revisada"] = doc
    state["gastado"] += meter.total()
    if not meter.inflight and meter.total() <= state["pendiente"]:
        state["pendiente"] = 0
    rows = [{**{k:v for k,v in e.items() if k not in ("consultas","citas","texto","respuesta")},
             "web":e.get("web",len(e["consultas"])), "referencias":len(e["citas"])} for e in meter.events]
    state["historial"].append(dict(id=state["ventana"]["id"], run=state["run"], ventana=state["ventana"],
        inicio=state["inicio"], fin=state["fin"], calidad=quality, intentos=rows,
        comprometido=state["pendiente"], estimacion=state["estimacion"], cargo=state["importe"],
        noticias=len(doc["articulos"]) if doc else 0, numero=state["n"], publicada=None))
    merge(state)


def freeze(prev, number, run_id, reason):
    # Registro sin llamadas. Nunca libra una reserva, ni altera el presupuesto o el reloj.
    record = {k:v for k,v in prev.items() if k not in ("ventana","registro","inconclusas","revisada")}
    if "ventana" in prev:
        record.setdefault("desde_pendiente", prev["ventana"]["desde"])
    record.update(n=number, run=run_id, fin=stamp(now()), bloqueo=reason)
    return record


def skip(prev, number, run_id, turn, dt, reason):
    record = freeze(prev, number, run_id, reason)
    entry = dict(n=number, hora=stamp(dt), motivo=reason, sin_consumo=True, id=f"{dt.date()}-{turn}")
    record["omisiones"] = prev.get("omisiones", []) + [entry]
    if reason == "turno_cerrado" and dt.weekday() < 5:
        window = slot(dt, turn)
        if instant(window["corte"]) <= dt:
            record.setdefault("desde_pendiente", window["desde"])
    return record


def finalize(prev, number, run, prior, source, reservation, dt):
    """Cerrar sin credencial de investigación. Solo dictámenes autónomos, completos y ya cobrados."""
    row = prev["historial"][-1]
    window = source["ventana"]
    require(prev["n"] == number-1 and not prev["pendiente"] and not source["pendiente"]
            and not source["inconclusas"] and row["id"] == window["id"]
            and slot(dt,window["id"][-2:])["id"] == window["id"] and instant(window["corte"]) <= dt)
    require(row["run"]==source["run"]==reservation["run"] and row["numero"]==source["n"]==reservation["n"]
            and row["calidad"]==source["calidad"]=="fallo" and not row.get("archivada")
            and not row.get("publicada") and row.get("desde_borrador") and not row.get("consolidada")
            and source["control"]==reservation["control"] and source["ventana"]==reservation["ventana"])
    require(not prior or prior[-1]["corte"]==window["desde"])
    recovery=reservation["recuperacion"]
    require(recovery["ventana"]==window and recovery["borrador"])
    require(source["importe"]==sum(e["cargo"] for e in source["registro"])<=reservation["pendiente"]
            and source["importe"]+recovery["anterior"]["cargo"]==row["cargo"])
    require(all(e["etapa"]=="revisar" and e["calidad"]!="incierta" for e in source["registro"]))
    reviewed={e["area"]:e for e in source["registro"] if e["calidad"]=="valida"}
    require(reviewed and not any(e["calidad"]=="objecion" and e["area"] in reviewed for e in source["registro"]))
    def forbidden(*args):
        raise ValueError("En esta fase no se permiten llamadas")
    doc=workflow(window, prior, forbidden, clock=lambda:dt, saved=recovery["pistas"],
                 dates=source.get("anuncios",{}), replay=recovery["borrador"], reviewed=reviewed)
    require(doc and doc["articulos"])
    doc["recuperada"]=True
    row.update(consolidada=True, ejecucion_critica=source["run"], trabajos_critica=row.get("trabajos",{}),
               run=run, numero=number, fin=stamp(dt), calidad="aprobada", noticias=len(doc["articulos"]))
    record=dict(prev,n=number,run=run,fin=stamp(dt),calidad="aprobada",revisada=doc,ventana=window,
                importe=0,estimacion=0,registro=[],inconclusas=[])
    return record,doc


def run(action, turn):
    env = os.environ
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_RUN_ATTEMPT"] == "1" and env["GITHUB_EVENT_NAME"] in ("schedule", "workflow_dispatch"))
    auto = env["GITHUB_EVENT_NAME"] == "schedule"
    require(auto or env["GITHUB_ACTOR"] == "jfespinoza")
    number, run_id = int(env["GITHUB_RUN_NUMBER"]), int(env["GITHUB_RUN_ID"])
    policy = policy_from(env)
    BUILD.mkdir(exist_ok=True)
    reservation = BUILD / "reserva.bin"
    past = history()
    if action == "reserve":
        prev = load_previous(policy, number, past)
        done = policy["modo"] == "piloto" and finished(prev, now())
        try:
            if not auto and env.get("REANUDAR")=="true" and prev["historial"]:
                last = prev["historial"][-1]
                if (last.get("desde_borrador") and last["calidad"]=="fallo"
                        and last["id"]==slot(now(),turn)["id"]):
                    require("OPENAI_API_KEY" not in env and last["cargo"]<=policy["reserva"])
                    n=last["numero"]
                    closed,doc=finalize(prev,number,run_id,past,closure(policy,n),
                                        closure(policy,n,"reserva"),now())
                    (BUILD / "cierre.bin").write_bytes(seal(policy,closed))
                    (BUILD / "candidata.json").write_bytes(encode(doc))
                    print("Se consolidaron exclusivamente dictámenes completos. Sin nuevas consultas.")
                    return
            def read(kind, value):
                if kind == "numero":
                    metadata = json.loads(api(f"runs/{int(value)}"))
                    require(metadata["id"] == value and metadata["conclusion"] == "failure"
                            and metadata["path"] == ".github/workflows/edicion.yml")
                    return metadata["run_number"]
                return closure(policy, value)
            state = reserve(policy, prev, number, turn, now(), auto, past, env.get("REANUDAR") == "true", read)
        except ValueError as exc:
            reason = {"Turno cerrado":"turno_cerrado", "Turno procesado":"duplicado",
                      "Fuera de día hábil":"fin_de_semana"}.get(str(exc), "control")
            if done:
                reason = "fin"
            (BUILD / "cierre.bin").write_bytes(seal(policy, skip(prev, number, run_id, turn, now(), reason)))
            if reason != "control":
                print("Sin solicitudes. El turno ya terminó, se procesó o está fuera de calendario.")
                return
            raise
        if prev.get("motivo") == "turno_cerrado":
            print("Cierre anterior verificado. Turno vencido sin solicitudes. Se recupera la cobertura.")
        if now() > instant(policy["verificado"]) + timedelta(days=5):
            print("::warning::Revisar en privado la vigencia del control.")
        state["run"] = run_id
        reservation.write_bytes(seal(policy, state))
        return
    require(action == "produce" and env["OPENAI_API_KEY"])
    state = unseal(policy, reservation.read_bytes())
    require(state["n"] == number and state["run"] == run_id and state["control"] == digest(policy)
            and 0 < state["pendiente"] <= policy["reserva"])
    recovery = state.get("recuperacion")
    require(bool(recovery) == (env.get("REANUDAR") == "true"))
    require(state["pendiente"] + (recovery["anterior"]["cargo"] if recovery else 0) == policy["reserva"])
    meter = Meter(policy, state, env["OPENAI_API_KEY"], auto)
    doc, quality = None, "fallo"
    try:
        from indices import FICHERO, PROPOSALS, within
        entries = within(json.loads(FICHERO.read_text()), state["ventana"]) if FICHERO.exists() else {}
        state["anuncios"] = {k:v["anuncio"] for k,v in entries.items()}
        if recovery:
            state["anuncios"].update({k:v for k,v in recovery["fechas"].items()
                if instant(state["ventana"]["desde"]) < instant(v) <= instant(state["ventana"]["corte"])})
        other = []
        if PROPOSALS.exists():
            other = [x for x in json.loads(PROPOSALS.read_text()) if
                     instant(state["ventana"]["desde"]) < instant(x[2]) <= instant(state["ventana"]["corte"])]
        doc = workflow(state["ventana"], past, meter, entries=entries, leads_extra=other,
                       saved=recovery["pistas"] if recovery else None, dates=state["anuncios"],
                       replay=recovery.get("borrador") if recovery else None)
        if recovery and doc:
            doc["recuperada"] = True
        quality = "aprobada" if doc else "sin_novedades"
    except Reject:
        quality = "rechazada"
        raise
    finally:
        settle(state, meter, quality, doc)
        (BUILD / "cierre.bin").write_bytes(seal(policy, state))
    if not doc:
        print("Sin novedades seleccionadas. Se conserva la edición anterior.")
    else:
        require(not state["pendiente"] and state["gastado"] <= policy["presupuesto"])
        (BUILD / "candidata.json").write_bytes(encode(doc))


if __name__ == "__main__":
    import sys
    try:
        run(sys.argv[1], os.environ["TURNO"])
    except Exception:
        print("::error::Ejecución detenida. Revisar el control y la auditoría en privado.", file=sys.stderr)
        sys.exit(1)
