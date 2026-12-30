import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import active, identity, instant, public_address, safe_url, validate
from sample import sample


class Contract(unittest.TestCase):
    def test_horarios(self):
        for day in range(21, 26):
            am = active(instant(f"2026-12-{day}T11:30:00Z"), "AM")
            pm = active(instant(f"2026-12-{day}T23:30:00Z"), "PM")
            self.assertEqual(pm["desde"], am["corte"])
            self.assertEqual(instant(am["desde"]).day, day - (3 if day == 21 else 1))
        for day in (26, 27):
            for turn in ("AM", "PM"):
                with self.assertRaises(ValueError):
                    active(instant(f"2026-12-{day}T16:30:00-07:00"), turn)

    def test_contenido(self):
        validate(sample("PM"), [sample()])
        for name, value in (("analisis", []), ("refs", ["F3"]), ("titulo", "<script>"),
                            ("formula", r"\href{url}"), ("resumen", "uno " * 851),
                            ("formula", r"\frac{3}{"), ("fecha", "2026-12-24T06:30:00Z")):
            with self.subTest(name=name), self.assertRaises(ValueError):
                doc = sample()
                doc["articulos"][0][name] = value
                validate(doc)

    def test_identidad(self):
        self.assertEqual(identity("https://arxiv.org/abs/2512.00001v2"),
                         identity("https://arxiv.org/pdf/2512.00001.pdf"))
        doc = sample("PM")
        doc["fuentes"] = sample()["fuentes"]
        with self.assertRaises(ValueError):
            validate(doc, [sample()])

    def test_seguridad(self):
        for bad in ("file:///etc", "http://example.org", "https://example.org/?token=abc",
                    "https://foo:pass@example.org", "https://127.0.0.1/", "https://a.local/"):
            with self.assertRaises(ValueError):
                safe_url(bad)
        for addr in ("127.0.0.1", "169.254.169.254", "::1", "10.0.0.1"):
            with self.assertRaises(ValueError):
                public_address(addr)

    def test_fechas_tardias(self):
        self.assertEqual(active(instant("2026-12-28T15:59:00-07:00"),"AM")["id"],"2026-12-28-AM")
        for hour, turn in (("04:29","AM"), ("16:30","AM"), ("16:00","PM")):
            with self.assertRaises(ValueError):
                active(instant("2026-12-28T"+hour+":00-07:00"),turn)
