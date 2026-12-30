from datetime import timedelta
import json
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import stamp
from esperar import delay
from ledger import Meter, charge, load_previous, reserve, seal, unseal
from research import workflow
from test_research import clock, fake


class Ledger(unittest.TestCase):
    def setUp(self):
        self.p = dict(modo="piloto", confirmado=True, exclusivo=True, conciliado=True, inicio=1, clave=os.urandom(32).hex(),
                      verificado=stamp(clock()), vence=stamp(clock()+timedelta(days=9)),
                      promocional=3*10**7, margen=10**7, presupuesto=10**7, reserva=10**7)
        self.prev = load_previous(self.p, 1)
        self.s = reserve(self.p, self.prev, 1, "AM", clock(), False, [])

    def test_cifrado(self):
        blob = seal(self.p, self.s)
        self.assertNotIn(b"ventana", blob)
        self.assertEqual(unseal(self.p, blob), self.s)
        with self.assertRaises(Exception):
            unseal(self.p, blob[:-1]+bytes([blob[-1]^1]))

    def test_denegar(self):
        for k,v in (("verificado", stamp(clock()-timedelta(days=8))),
                    ("vence", stamp(clock()+timedelta(hours=8))), ("promocional", 1),
                    ("presupuesto", 0), ("confirmado", False), ("exclusivo", False)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                p = dict(self.p, **{k:v})
                reserve(p, load_previous(p,1), 1, "AM", clock(), False, [])
        for prev, auto in ((self.s,False), (dict(self.prev, gastado=10**7),False),
                           (dict(self.prev, turnos=["2026-12-28-AM"]),False)):
            with self.assertRaises(ValueError):
                reserve(self.p, prev, 1, "AM", clock(), auto, [])

    def test_contabilidad(self):
        def service(_, body):
            return fake(body["text"]["format"]["name"] if "text" in body else
                        "buscar" if body["max_tool_calls"] == 7 else "revisar")
        m = Meter(self.p, self.s, None, False, service, clock)
        doc = workflow(self.s["ventana"], [], m, clock)
        self.assertEqual(len(m.events), 10)
        self.assertEqual(m.total(), 10 * (350*10 + 170*40) + 8*10000)
        self.assertEqual(delay(doc, clock()), 5400)
        self.assertEqual(delay(doc, clock()+timedelta(hours=2)), 0)
        self.assertFalse(m.inflight)
        with self.assertRaises(ValueError):
            m("buscar","tda",{})

    def test_interrupcion(self):
        def failure(*args):
            raise TimeoutError()
        m = Meter(self.p, self.s, None, False, failure, clock)
        with self.assertRaises(TimeoutError):
            m("buscar", "mat", {})
        self.assertTrue(m.inflight)
        with self.assertRaises(ValueError):
            reserve(dict(self.p,modo="regular"), self.s, 2, "PM", clock()+timedelta(hours=12), True, [])

    def test_recuperar_otro_turno(self):
        p = dict(self.p, modo="regular", promocional=3*10**7, margen=10**7, presupuesto=2*10**7)
        morning = reserve(p, load_previous(p,1), 1, "AM", clock(), True, [])
        afternoon = clock() + timedelta(hours=12)
        with self.assertRaises(ValueError):
            reserve(p, morning, 2, "PM", afternoon, True, [])
        morning.update(pendiente=0, gastado=100)
        pm = reserve(p, morning, 2, "PM", afternoon, True, [])
        self.assertEqual(pm["gastado"], 100)
        self.assertEqual(pm["ventana"]["id"], "2026-12-28-PM")

    def test_presupuesto_compartido(self):
        m = Meter(self.p, dict(self.s, pendiente=1), None, False,
                  lambda *args: self.fail("No debe haber llamadas"), clock)
        with self.assertRaises(ValueError):
            m("buscar","mat",{})
