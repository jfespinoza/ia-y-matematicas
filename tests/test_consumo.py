import copy
from datetime import timedelta
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from consumo import charge, reconcile
from core import AREAS
from informe import report
from ledger import Meter, freeze, load_previous, reserve, settle
from research import extract
import test_ledger
from test_research import clock, fake


class Measurement(unittest.TestCase):
    def setUp(self):
        test_ledger.Ledger.setUp(self)
        self.p["presupuesto"] *= 2
        self.s = reserve(self.p, load_previous(self.p, 1), 1, "AM", clock(), False, [])
        self.s["run"] = 34

    def uncertain(self):
        def failure(*args):
            raise ValueError()
        meter = Meter(self.p, self.s, None, False, failure, clock)
        for area in AREAS:
            with self.assertRaises(ValueError):
                meter("buscar", area, {})
        settle(self.s, meter, "fallo")
        self.values = dict(serie=1, n=1, run=34, id=self.s["ventana"]["id"], peticiones=7,
                           entrada=100000, normal=90000, lectura=6000, escritura=4000, salida=2000,
                           web=10, centavos=94, verificada=True)
        return json.dumps(self.values)

    def test_agregado_unico(self):
        raw = self.uncertain()
        s = reconcile(self.s, raw)
        self.assertEqual(s["pendiente"], 0)
        self.assertEqual(s["gastado"], 1180000)
        self.assertEqual(s["estimacion"], 942400)
        self.assertEqual(reconcile(s, raw)["gastado"], 1180000)
        with self.assertRaisesRegex(ValueError, "Turno procesado"):
            reserve(self.p, s, 2, "AM", clock(), False, [])
        pm = reserve(self.p, s, 2, "PM", clock()+timedelta(hours=12), True, [])
        self.assertEqual(pm["ventana"]["desde"], s["ventana"]["desde"])
        self.assertEqual(pm["gastado"], s["gastado"])
        audit = report(pm, clock())
        self.assertIn("s/d", audit["informe"])
        self.assertIn("0.94 USD", audit["informe"])
        self.assertTrue(all(e["cargo"] is None for e in audit["turnos"][0]["intentos"]))

    def test_control_sigue_bloqueado(self):
        raw = self.uncertain()
        for wrong in (dict(centavos=90), dict(peticiones=6), dict(verificada=False), dict(lectura=0)):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                reconcile(self.s, json.dumps(dict(self.values, **wrong)))
        for wrong in (dict(serie=5), dict(id="otra"), dict(run=35)):
            self.assertTrue(reconcile(self.s, json.dumps(dict(self.values, **wrong)))["pendiente"])
        altered = copy.deepcopy(self.s)
        altered["historial"][-1]["intentos"][0]["error"] = "TimeoutError"
        with self.assertRaises(ValueError):
            reconcile(altered, raw)
        self.assertTrue(self.s["pendiente"])
        self.assertEqual(self.s["gastado"], 0)

    def test_cierre_intermedio(self):
        raw = self.uncertain()
        blocked = freeze(self.s, 2, 35, "control")
        self.assertTrue(blocked["pendiente"])
        self.assertFalse(reconcile(blocked, raw)["pendiente"])
        self.assertEqual(blocked["historial"][0]["run"], 34)

    def test_aperturas_no_son_busquedas(self):
        r = fake("buscar")
        r["output"] += [dict(type="web_search_call", status="completed", action=dict(type="open_page"))]*8
        e = charge(r,"buscar","tda")
        self.assertEqual(e["acciones"],9)
        self.assertEqual(e["web"],1)
        self.assertEqual(e["estimacion"],350*8+170*40+10000)
        self.assertTrue(extract(r,"buscar")[1])

    def test_cache_extendida_contexto_largo_y_desglose_anomalo(self):
        r = fake("buscar")
        u = r["usage"]
        u.update(input_tokens=300000, input_tokens_details=dict(cached_tokens=10000, cache_write_tokens=3000,
                 cache_write_tokens_details=dict(ttl_30m_tokens=2000, ttl_12h_tokens=1000)))
        e = charge(r, "buscar", "mat")
        self.assertEqual(e["estimacion"], 287000*16+8000+4000*20+170*60+10000)
        self.assertGreater(e["cargo"],e["estimacion"])
        u["input_tokens_details"]["cached_tokens"] = 300001
        e = charge(r,"buscar","mat")
        self.assertEqual(e["calculo"], "cota_cache")
        self.assertEqual(e["cargo"], 300000*40+170*60+10000)

    def test_telemetria_incompleta_conserva_evidencia_sin_publicarla(self):
        r = fake("buscar")
        del r["usage"]["input_tokens"]
        r["output"].append(dict(type="reasoning", summary=["razonamiento privado"]))
        m = Meter(self.p, self.s, None, False, lambda *args:r, clock)
        with self.assertRaisesRegex(ValueError,"totales_ausentes"):
            m("buscar","datos",{})
        settle(self.s,m,"fallo")
        self.assertTrue(self.s["pendiente"])
        event = self.s["registro"][0]
        self.assertEqual(event["punto"],"medicion")
        self.assertEqual(event["uso"]["output_tokens"], 170)
        self.assertTrue(event["citas"] and event["texto"])
        self.assertNotIn("razonamiento privado", str(self.s))
        self.assertNotIn(event["texto"],str(report(self.s,clock())))
        self.assertNotIn("example.org",str(report(self.s,clock())))
