"""Comprobación HTTP de referencias en el proceso sin credenciales."""
from http.client import HTTPSConnection
import json
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from core import ROOT, slot, active, history, instant, now, public_address, require, safe_url, validate

AGENT = "IAMatematicas/1.0 (+https://jfespinoza.github.io/ia-y-matematicas/metodo.html)"


def fetch(url, size):
    parsed = urlsplit(safe_url(url))
    host = parsed.hostname
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    require(addresses)
    for entry in addresses:
        public_address(entry[4][0])
    ip = addresses[0][4][0]
    conn = HTTPSConnection(host, timeout=15)
    try:
        with socket.create_connection((ip, 443), timeout=15) as sock:
            conn.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            path = (parsed.path or "/") + ("?" + parsed.query if parsed.query else "")
            conn.request("GET", path, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
            response = conn.getresponse()
            return response.status, response.getheader("Location"), response.read(size)
    finally:
        conn.close()


def verify(url, robots, get=fetch, size=16384):
    for _ in range(6):
        host = urlsplit(safe_url(url)).hostname
        if host not in robots:
            status, _, body = get("https://" + host + "/robots.txt", 512001)
            require(status in (200, 404, 410) and len(body) <= 512000)
            policy = RobotFileParser()
            policy.parse(body.decode(errors="ignore").splitlines() if status == 200 else [])
            delay = policy.crawl_delay(AGENT) or 0
            rate = policy.request_rate(AGENT)
            if rate:
                delay = max(delay, rate.seconds / max(rate.requests, 1))
            require(delay <= 120)
            robots[host] = (policy, delay, time.monotonic())
        policy, delay, last = robots[host]
        require(policy.can_fetch(AGENT, url))
        for attempt in range(2):
            pause = max(3 if attempt else 0, delay - (time.monotonic() - last))
            if pause:
                time.sleep(pause)
            status, location, data = get(url, size)
            last = time.monotonic()
            robots[host] = (policy, delay, last)
            if status not in (502, 503, 504):
                break
        if status in (301, 302, 303, 307, 308) and location:
            url = urljoin(url, location)
            continue
        require(status == 200 and data.strip() and not any(s in data.lower() for s in (
            b"<title>just a moment", b"<title>access denied", b"<title>sign in", b"<title>captcha")))
        return data
    raise ValueError("Demasiadas redirecciones")


def candidate(path, check_links=True):
    doc = json.loads(path.read_text())
    prior = history()
    validate(doc, prior)
    clock = now()
    check = slot if doc.get("recuperada") else active
    require(check(clock, doc["id"][-2:])["id"] == doc["id"] and instant(doc["cerrada"]) <= clock)
    require("PRUEBA LOCAL" not in doc["titulo"])
    robots = {}
    for ref in doc["fuentes"].values():
        host = urlsplit(ref["url"]).hostname
        require(host not in {"example.org", "example.net", "example.com"})
        if check_links:
            verify(ref["url"], robots)
    return doc


def save(doc):
    folder = ROOT / "ediciones"
    folder.mkdir(exist_ok=True)
    with (folder / (doc["id"] + ".json")).open("x") as file:
        json.dump(doc, file, indent=2, ensure_ascii=False)
        file.write("\n")


if __name__ == "__main__":
    import sys
    try:
        save(candidate(ROOT / "build/candidata.json", "--local" not in sys.argv))
    except Exception:
        sys.exit("La edición no superó la validación.")
