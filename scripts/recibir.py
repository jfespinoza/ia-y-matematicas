"""Despacho de solo lectura del informe. El par efímero no se guarda."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from core import ROOT, require
from informe import public, unpack
from ledger import REPO


def gh(*args):
    return subprocess.check_output(["gh", *args], timeout=90)


def receive(dest, diagnostic=False):
    dest = dest.resolve()
    require(not dest.exists() and not dest.is_relative_to(ROOT), "Elija una carpeta nueva fuera del repositorio")
    require(gh("api","user","--jq",".login").strip() == b"jfespinoza")
    key = X25519PrivateKey.generate()
    receiver = base64.b64encode(public(key)).decode()
    tag = public(key).hex()[:24]
    gh("workflow","run","informe.yml","-R",REPO,"--ref","main","-f","receptor="+receiver,"-f","solicitud="+tag,
       "-f","diagnostico="+str(diagnostic).lower())
    for _ in range(150):
        time.sleep(12)
        results = json.loads(gh("api",f"repos/{REPO}/actions/workflows/informe.yml/runs?event=workflow_dispatch"))
        run = next((r for r in results["workflow_runs"] if r["display_title"]=="Lectura "+tag),None)
        if run and run["status"]=="completed":
            require(run["conclusion"]=="success")
            with tempfile.TemporaryDirectory() as tmp:
                gh("run","download",str(run["id"]),"-R",REPO,"-n","informe-privado","-D",tmp)
                data = unpack(key,(Path(tmp)/"informe.bin").read_bytes())
            dest.mkdir(mode=0o700,parents=True)
            for name, body in (("informe.md",data["informe"]),("turnos.json",json.dumps(data["turnos"],indent=2))):
                file = dest / name
                file.touch(mode=0o600,exist_ok=False)
                file.write_text(body)
            if diagnostic:
                file = dest / "diagnostico.json"
                file.touch(mode=0o600,exist_ok=False)
                file.write_text(json.dumps(data["diagnostico"],ensure_ascii=False,indent=2))
            print("Informe final guardado." if data["final"] else "Corte provisional guardado.")
            return
    raise TimeoutError("Informe pendiente. Recuperarlo de nuevo no ejecuta la API.")


if __name__=="__main__":
    receive(Path(sys.argv[1]), sys.argv[2:] == ["--diagnostico"])
