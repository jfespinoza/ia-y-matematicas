"""Confirmar que Pages sirve la última edición guardada, sin credenciales."""
from time import sleep
from urllib.request import urlopen
from core import history, require

SITE = "https://jfespinoza.github.io/ia-y-matematicas/"


def published():
    past = history()
    pages = {"": "IA y matemáticas", "archivo.html": "Archivo de ediciones",
             "metodo.html": "Criterios editoriales"}
    if past:
        latest = past[-1]["id"] + ".html"
        pages[""] = pages["archivo.html"] = pages[latest] = latest
    else:
        pages[""] = "La primera edición aún no se ha publicado"
    for name, expected in pages.items():
        with urlopen(SITE + name, timeout=20) as resp:
            require(resp.status == 200 and resp.url == SITE + name)
            require(expected in resp.read().decode())


if __name__ == "__main__":
    for i in range(8):
        try:
            published()
            print("Portada, archivo y criterios disponibles en Pages.")
            break
        except Exception:
            if i == 7:
                raise
            sleep(15)
