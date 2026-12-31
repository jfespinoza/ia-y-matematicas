from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import first_arxiv, slot, validate
from indices import leads, parse, within
from render import issue
from research import workflow
from test_research import clock, fake
from verify import verify

RSS = b"""<rss xmlns:arxiv="http://arxiv.org/schemas/atom"><channel>
<item><title>Prueba de filtraciones</title><link>https://arxiv.org/abs/0000.00000</link>
<description>Texto que no debe transmitirse</description>
<pubDate>Mon, 28 Dec 2026 00:00:00 -0500</pubDate>
<arxiv:announce_type>new</arxiv:announce_type><category>math.AT</category></item>
</channel></rss>"""


class Discovery(unittest.TestCase):
    def test_anuncio_distinto_del_envio(self):
        entries = parse(RSS)
        self.assertEqual(len(entries),1)
        self.assertNotIn("description",str(entries))
        self.assertNotIn("transmitirse",str(entries))
        self.assertEqual(len(leads(entries,"tda")),1)
        self.assertFalse(leads(entries,"grafos"))
        self.assertTrue(within(entries,slot(clock(),"AM")))
        self.assertFalse(within(entries,slot(clock(),"PM")))
        self.assertFalse(within(entries,dict(desde="2026-12-28T05:00:00Z",corte="2026-12-28T11:00:00Z")))

    def test_descartar_cruces_y_contenido_invalido(self):
        for before, after in ((b"new",b"cross"),(b"new",b"replace"),(b"arxiv.org/",b"example.org/"),
                              (b"-0500",b""),(b".00000",b".00000v2")):
            with self.subTest(before=before,after=after):
                self.assertFalse(parse(RSS.replace(before,after)))
        with self.assertRaises(ValueError):
            parse(b'<!DOCTYPE rss [<!ENTITY lee SYSTEM "file:///etc/passwd">]>'+RSS)

    def test_version_del_trabajo(self):
        self.assertTrue(first_arxiv("https://arxiv.org/pdf/2612.00001v1.pdf"))
        self.assertFalse(first_arxiv("https://arxiv.org/abs/2612.00001v2"))
        self.assertFalse(first_arxiv("https://otro.example/abs/2612.00001"))

    def test_el_indice_no_sustituye_la_anotacion(self):
        doc = workflow(slot(clock(),"AM"), [], lambda s,a,b:fake(s),clock,entries=parse(RSS))
        self.assertNotIn("origen_fecha",doc["articulos"][0])
        doc["articulos"][0]["origen_fecha"] = "arxiv_rss"
        with self.assertRaises(ValueError):
            validate(doc)

    def test_se_conserva_la_fecha_del_registro_verificado(self):
        def call(stage,area,body):
            r = fake(stage)
            if area=="tda":
                self.assertEqual(len(json.loads(body["input"])["anuncios_arxiv"]),1)
            if stage in ("buscar","revisar"):
                r["output"][-1]["content"][0]["annotations"][0]["url"]="https://arxiv.org/abs/0000.00000"
            if stage=="revisar":
                self.assertIn("arxiv_rss",body["input"])
            return r
        doc = workflow(slot(clock(),"AM"), [], call, clock, entries=parse(RSS))
        self.assertEqual(doc["articulos"][0]["fecha"],"2026-12-28T00:00:00-05:00")
        self.assertIn("Anuncio en arXiv",issue(doc))
        self.assertNotIn("Texto que no debe transmitirse",str(doc))

    def test_pausas_entre_peticiones(self):
        def get(url, size):
            return (200,None,b"User-agent: *\nCrawl-delay: 15\nAllow: /") if url.endswith("robots.txt") else (200,None,b"ok")
        hosts = {}
        with patch("verify.time.monotonic", return_value=1), patch("verify.time.sleep") as sleep:
            verify("https://example.org/1",hosts,get)
            verify("https://example.org/2",hosts,get)
            self.assertEqual(sleep.call_count,2)
            sleep.assert_called_with(15)
