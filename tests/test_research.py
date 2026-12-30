import json
from pathlib import Path
import sys
import threading
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from core import AREAS, instant, slot
from research import MODEL, workflow
from sample import sample
from verify import verify


def fake(stage, approved=True):
    d = sample()
    item = d["articulos"][0]
    fieldset = ("huella", "fecha", "area", "tipo", "refs")
    response = dict(model=MODEL, service_tier="default", status="completed",
                    usage=dict(input_tokens=350, output_tokens=170), output=[])
    annotations = []
    if stage in ("buscar", "revisar"):
        url = d["fuentes"]["F1"]["url"]
        response["output"].append(dict(type="web_search_call", status="completed",
                                       action=dict(type="search", queries=["prueba"], sources=[dict(url=url)])))
        annotations = [dict(type="url_citation", url=url, title="Fuente de prueba")]
        text = "APROBADA\nHecho comprobado" if approved else "RECHAZADA"
    elif stage == "elegir":
        text = json.dumps(dict(notas=[dict(motivo="muestra", **{k: item[k] for k in fieldset})]))
    else:
        text = json.dumps(dict(titulo=d["titulo"], articulos=[{k:v for k,v in item.items()
                                 if k not in fieldset or k == "huella"}]))
    response["output"].append(dict(type="message", content=[dict(type="output_text", text=text,
                                                                  annotations=annotations)]))
    return response


def clock():
    return instant(sample()["corte"])


class Pipeline(unittest.TestCase):
    def test_end_to_end(self):
        barrier = threading.Barrier(7, timeout=5)
        calls = []

        def ask(stage, area, body):
            calls.append((stage, area))
            self.assertEqual(body["reasoning"], {"effort": "high"})
            self.assertFalse(body["store"])
            if area:
                barrier.wait()
            return fake(stage)

        doc = workflow(slot(clock(), "AM"), [], ask, clock)
        self.assertEqual(doc["articulos"], sample()["articulos"])
        self.assertEqual({a for _,a in calls[:7]}, set(AREAS))
        self.assertEqual([s for s,_ in calls[7:]], ["elegir", "redactar", "revisar"])

    def test_reject(self):
        for mode in ("rechazo", "sin cita", "incompleto", "otra URL", "inventada"):
            def ask(stage, area, body):
                r = fake(stage, mode != "rechazo")
                content = r["output"][-1]["content"][0]
                if stage == "revisar" and mode == "otra URL":
                    content["annotations"][0]["url"] = "https://example.org/diferente"
                if stage == "buscar" and mode == "sin cita":
                    content["annotations"] = []
                if mode == "incompleto":
                    r["status"] = "incomplete"
                if stage == "elegir" and mode == "inventada":
                    content["text"] = content["text"].replace("F1", "F7")
                return r
            with self.subTest(mode=mode), self.assertRaises((KeyError, ValueError)):
                workflow(slot(clock(), "AM"), [], ask, clock)

    def test_empty(self):
        def ask(stage, area, body):
            self.assertEqual(stage, "buscar")
            r = fake(stage)
            r["output"][-1]["content"][0].update(text="SIN_HALLAZGOS",annotations=[])
            return r
        self.assertIsNone(workflow(slot(clock(), "AM"), [], ask, clock))

    def test_http(self):
        for status, location in [(301, "http://localhost"), (401, None), (404, None)]:
            def get(url, size):
                return (404, None, b"") if url.endswith("robots.txt") else (status, location, b"x")
            with self.assertRaises(ValueError):
                verify("https://example.org/x", {}, get)
        with self.assertRaises(ValueError):
            verify("https://example.org/x", {}, lambda u,n:(200,None,b"User-agent: *\nDisallow: /"))
        verify("https://example.org/x", {}, lambda u,n:(200,None,b"User-agent: *\nAllow: /"))
