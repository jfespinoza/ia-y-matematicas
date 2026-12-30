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
import zipfile

from core import active, history, instant, now, require, stamp
from research import LIMITS, request, workflow

REPO = "jfespinoza/ia-y-matematicas"
BUILD = Path("build")
# Tarifa por herramienta web, con texto Standard.
WEB = 10_000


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


def load_previous(policy, number):
    if number == policy["inicio"]:
        return {"n": number - 1, "control": digest(policy), "gastado": 0, "turnos": []}
    require(number > policy["inicio"])
    name = f"cierre-{number - 1}"

    def get(path):
        return subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts{path}"], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=50).stdout
    matches = json.loads(get("?name=" + name))["artifacts"]
    require(len(matches) == 1 and matches[0]["name"] == name and not matches[0]["expired"])
    with zipfile.ZipFile(io.BytesIO(get(f"/{int(matches[0]['id'])}/zip"))) as archive:
        require(archive.namelist() == ["cierre.bin"] and archive.getinfo("cierre.bin").file_size < 4_000_000)
        return unseal(policy, archive.read("cierre.bin"))


def authorize(policy, dt, auto):
    require(policy["confirmado"] is True and policy["exclusivo"] is True)
    require(policy["modo"] in ("piloto", "regular") and (not auto or policy["modo"] == "regular"))
    require(re.fullmatch("[0-9a-f]{64}", policy["clave"]))
    for field in ("promocional", "presupuesto", "reserva", "inicio"):
        require(type(policy[field]) is int and policy[field] > 0)
    require(policy["reserva"] <= policy["presupuesto"] <= policy["promocional"])
    since, until = instant(policy["verificado"]), instant(policy["vence"])
    require(since <= dt and dt + timedelta(hours=3) < min(since + timedelta(days=7), until - timedelta(days=1)))


def reserve(policy, prev, number, turn, dt, auto, past):
    authorize(policy, dt, auto)
    require(prev["n"] == number - 1 and prev["control"] == digest(policy) and not prev.get("pendiente"))
    require(policy["modo"] == "regular" or (number == policy["inicio"] and not prev["turnos"]))
    window = active(dt, turn)
    if past:
        require(instant(past[-1]["corte"]) < instant(window["corte"]))
        window["desde"] = past[-1]["corte"]
    require(window["id"] not in prev["turnos"])
    require(0 <= prev["gastado"] <= policy["presupuesto"] - policy["reserva"])
    # Reserva operativa y colchón independiente de crédito promocional para siete
    # solicitudes simultáneas en contexto largo y las tres etapas posteriores.
    require(policy["promocional"] - prev["gastado"] >= exposure())
    return dict(n=number, control=digest(policy), gastado=prev["gastado"], ventana=window,
                turnos=prev["turnos"] + [window["id"]], pendiente=policy["reserva"], inicio=stamp(dt))


def exposure():
    return sum((7 if k == "buscar" else 1) *
               (922000 * 20 + cap * 60 + count * WEB) for k, (cap, count) in LIMITS.items())


def charge(result, stage, area):
    usage = result["usage"]
    inp, out = usage["input_tokens"], usage["output_tokens"]
    require(type(inp) is int and type(out) is int and 0 < inp <= 922000 and 0 < out <= LIMITS[stage][0])
    searches = [i["action"] for i in result["output"] if i["type"] == "web_search_call"]
    require(len(searches) <= LIMITS[stage][1])
    details = usage.get("input_tokens_details", {})
    reads, writes = details.get("cached_tokens", 0), details.get("cache_write_tokens", 0)
    require(0 <= reads <= inp and 0 <= writes <= inp - reads)
    require(not details.get("cache_write_tokens_details", {}).get("ttl_12h_tokens", 0))
    # La cota trata toda la entrada como escritura de caché. No se descuentan aciertos.
    rate = (20, 60) if inp > 272000 else (10, 40)
    amount = inp * rate[0] + out * rate[1] + WEB * len(searches)
    unit = 16 if inp > 272000 else 8
    measured = (unit * (inp - reads - writes) + (unit * reads + 19) // 20
                + writes * rate[0] + out * rate[1] + WEB * len(searches))
    citations = [a for i in result["output"] if i["type"] == "message"
                 for p in i["content"] for a in p.get("annotations", []) if a["type"] == "url_citation"]
    return dict(etapa=stage, area=area, uso=usage, consultas=searches, citas=citations, cargo=amount, estimacion=measured)


class Meter:
    def __init__(self, policy, state, key, auto, transport=request, clock=now):
        self.policy, self.state, self.key = policy, state, key
        self.transport, self.clock, self.auto = transport, clock, auto
        self.events, self.inflight, self.lock = [], {}, threading.Lock()

    def __call__(self, stage, area, body):
        tag = (stage, area)
        with self.lock:
            authorize(self.policy, self.clock(), self.auto)
            require(active(self.clock(), self.state["ventana"]["id"][-2:])["id"] == self.state["ventana"]["id"])
            require(tag not in self.inflight and not any((e["etapa"], e["area"]) == tag for e in self.events))
            # Reserva de operación por lote. El servidor decide los tokens web devueltos.
            cap, tools = LIMITS[stage]
            forecast = (len(encode(body)) + 1000 + 8000 * tools) * 10 + cap * 40 + tools * WEB
            require(sum(self.inflight.values()) + self.total() + forecast <= self.state["pendiente"])
            self.inflight[tag] = forecast
        result = self.transport(self.key, body)
        event = charge(result, stage, area)
        with self.lock:
            self.events.append(event)
            del self.inflight[tag]
            require(self.total() <= self.state["pendiente"])
        return result

    def total(self):
        return sum(e["cargo"] for e in self.events)


def run(action, turn):
    env = os.environ
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_RUN_ATTEMPT"] == "1" and env["GITHUB_EVENT_NAME"] in ("schedule", "workflow_dispatch"))
    auto = env["GITHUB_EVENT_NAME"] == "schedule"
    number = int(env["GITHUB_RUN_NUMBER"])
    policy = json.loads(env["CONTROL_EDITORIAL"])
    require(policy["modo"] == env["MODO"])
    require(auto or env["GITHUB_ACTOR"] == "jfespinoza")
    BUILD.mkdir(exist_ok=True)
    reservation = BUILD / "reserva.bin"
    past = history()
    if action == "reserve":
        state = reserve(policy, load_previous(policy, number), number, turn, now(), auto, past)
        reservation.write_bytes(seal(policy, state))
        return
    require(action == "produce" and env["OPENAI_API_KEY"])
    state = unseal(policy, reservation.read_bytes())
    require(state["n"] == number and state["control"] == digest(policy) and state["pendiente"] == policy["reserva"])
    meter = Meter(policy, state, env["OPENAI_API_KEY"], auto)
    try:
        doc = workflow(state["ventana"], past, meter)
    finally:
        state["registro"] = meter.events
        state["fin"] = stamp(now())
        state["importe"] = meter.total()
        state["estimacion"] = sum(e["estimacion"] for e in meter.events)
        state["inconclusas"] = list(meter.inflight)
        if not meter.inflight and meter.total() <= state["pendiente"]:
            state["gastado"] += meter.total()
            state["pendiente"] = 0
        (BUILD / "cierre.bin").write_bytes(seal(policy, state))
    if not doc:
        print("Sin novedades seleccionadas. Se conserva la edición anterior.")
    if doc:
        require(not state["pendiente"] and state["gastado"] <= policy["presupuesto"])
        (BUILD / "candidata.json").write_bytes(encode(doc))


if __name__ == "__main__":
    import sys
    try:
        run(sys.argv[1], os.environ["TURNO"])
    except Exception:
        print("::error::Ejecución detenida. Comprobar en privado la vigencia del control, la disponibilidad y la última auditoría.", file=sys.stderr)
        sys.exit(1)
