from collections import Counter
from datetime import timedelta
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core import AREAS, stamp
from informe import X25519PrivateKey, pack, public, report, unpack
from ledger import Meter, charge, complete, finished, freeze, load_previous, reserve, settle
from research import LIMITS, ProtocolError, RateLimited, Reject, extract, workflow
import test_ledger
from test_research import clock, fake
from sample import sample


class Pilot(unittest.TestCase):
    def setUp(self):
        test_ledger.Ledger.setUp(self)
        self.s["run"] = 33
        self.counts = Counter()
        self.waits = []
        self.lock = threading.Lock()

    def simulate(self, defect, once=True):
        def transport(key, body):
            if "text" in body:
                stage, area = body["text"]["format"]["name"], ""
            elif body["max_tool_calls"] == LIMITS["buscar"][1]:
                stage = "buscar"
                area = next(k for k,v in AREAS.items() if v==json.loads(body["input"])["area"])
            else:
                stage, area = "revisar", ""
            with self.lock:
                self.counts[(stage,area)] += 1
                n = self.counts[(stage,area)]
            data = fake(stage)
            if not once or n == 1:
                defect(stage, area, data)
            return data
        self.m = Meter(self.p, self.s, None, True, transport, clock)
        return workflow(self.s["ventana"], [], self.m, clock, self.waits.append)

    def test_incompatibilidad_no_reintenta_ni_abre_otras_areas(self):
        def defect(stage, area, record):
            if stage == "buscar":
                record["model"] = "proveedor-distinto"
        with self.assertRaisesRegex(ProtocolError, "modelo_respuesta"):
            self.simulate(defect, False)
        self.assertEqual(sum(self.counts.values()), 1)
        self.assertEqual(self.waits, [])
        self.assertEqual(self.m.events[0]["motivo_validacion"], "modelo_respuesta")

    def test_respuesta_completa_con_busqueda_individual_fallida(self):
        r = fake("buscar")
        r["output"].insert(1, dict(type="web_search_call", status="failed", action=dict(type="search")))
        text, refs = extract(r, "buscar")
        self.assertTrue(text and refs)
        r["output"][0]["status"] = "incomplete"
        with self.assertRaises(ValueError):
            extract(r, "buscar")

    def test_estados_documentados_no_terminales_son_auxiliares(self):
        for stage in ("buscar", "revisar"):
            for status in ("in_progress", "searching", "failed", "incomplete"):
                with self.subTest(stage=stage, status=status):
                    r = fake(stage)
                    r["output"].insert(0, dict(type="web_search_call", status=status))
                    content, refs = extract(r, stage)
                    self.assertTrue(content and refs)
                    r["output"][1]["status"] = status
                    with self.assertRaisesRegex(ProtocolError, "sin_busqueda_completada"):
                        extract(r, stage)

    def test_accion_opcional_y_estado_desconocido(self):
        r = fake("buscar")
        r["output"][0].pop("action")
        self.assertTrue(extract(r, "buscar")[1])
        r["output"][0].pop("status")
        with self.assertRaisesRegex(ProtocolError, "estado_busqueda_ausente"):
            extract(r, "buscar")
        r["output"][0]["status"] = "no-documentado"
        with self.assertRaisesRegex(ProtocolError, "estado_busqueda_desconocido"):
            extract(r, "buscar")

    def test_telemetria_de_estados_segura_y_sin_reintentos(self):
        def defect(stage, area, record):
            if stage == "buscar":
                record["output"][0]["status"] = "searching"
                record["output"].insert(0, dict(type="web_search_call", status="in_progress"))
        with self.assertRaisesRegex(ProtocolError, "sin_busqueda_completada"):
            self.simulate(defect, False)
        self.assertEqual(sum(self.counts.values()), 1)
        self.assertEqual(self.m.events[0]["estados_web"], {"in_progress": 1, "searching": 1})
        self.assertEqual(self.m.events[0]["motivo_validacion"], "sin_busqueda_completada")
        charged = fake("buscar")
        charged["output"][0]["status"] = "no-documentado"
        self.assertEqual(charge(charged,"buscar","tda")["estados_web"], {"otro": 1})

    def test_busqueda_no_solicitada_o_sobre_desconocido(self):
        r = fake("elegir")
        r["output"].insert(0, dict(type="web_search_call", status="failed", action={}))
        with self.assertRaisesRegex(ProtocolError, "busqueda_no_solicitada"):
            extract(r, "elegir")
        r = fake("buscar")
        r["output"].insert(0, dict(type="desconocido"))
        with self.assertRaisesRegex(ProtocolError, "tipo_output"):
            extract(r, "buscar")

    def test_prueba_inicial_util_no_agrega_llamadas(self):
        doc = self.simulate(lambda *args: None)
        self.assertEqual(sum(self.counts.values()), 10)
        self.assertEqual(self.m.events[0]["area"], next(iter(AREAS)))
        self.assertTrue(doc["articulos"])

    def test_solo_area_incompleta(self):
        def defect(stage, area, record):
            if area == "grafos":
                record["status"]="incomplete"
        self.simulate(defect)
        self.assertEqual(self.counts[("buscar","grafos")],2)
        self.assertEqual(sum(self.counts.values()),11)
        self.assertEqual(self.waits,[15])
        self.assertEqual(len(self.m.events),11)
        self.assertIn("incompleta",[e["calidad"] for e in self.m.events])

    def test_nunca_dos_intentos_adicionales(self):
        def defect(stage, area, r):
            if stage=="elegir":
                r["output"][-1]["content"][0]["text"]="{}"
        with self.assertRaises(KeyError):
            self.simulate(defect,False)
        self.assertEqual(self.counts["elegir",""],2)
        self.assertEqual(sum(self.counts.values()),9)

    def test_corregir_formato_sin_reinvestigar(self):
        def defect(stage,area,r):
            if stage=="redactar":
                r["output"][-1]["content"][0]["text"]="[]"
        self.simulate(defect)
        self.assertEqual(self.counts[("redactar","")],2)
        self.assertEqual(self.counts[("elegir","")],1)

    def test_rechazo_no_se_sortea(self):
        def defect(stage,area,r):
            if stage=="revisar":
                r["output"][-1]["content"][0]["text"]="RECHAZADA"
        with self.assertRaises(Reject):
            self.simulate(defect)
        self.assertEqual(self.counts["revisar",""],1)

    def test_ambiguo_no_se_repite(self):
        def defect(stage,area,r):
            if area=="mat":
                raise TimeoutError()
        with self.assertRaises(TimeoutError):
            self.simulate(defect)
        settle(self.s,self.m,"fallo")
        self.assertTrue(self.s["pendiente"])
        self.assertTrue(self.s["inconclusas"])
        self.assertEqual(self.counts["buscar","mat"],1)
        with self.assertRaises(ValueError):
            reserve(self.p,self.s,2,"PM",clock()+timedelta(hours=12),True,[])

    def test_reintentar_429(self):
        def defect(stage,area,r):
            if area=="datos":
                raise RateLimited()
        self.simulate(defect)
        self.assertEqual(self.counts["buscar","datos"],2)
        self.assertTrue(any(e["calidad"]=="429" and e["cargo"]==0 for e in self.m.events))

    def test_cache_y_razonamiento(self):
        r=fake("buscar")
        r["usage"].update(input_tokens_details=dict(cached_tokens=50,cache_write_tokens=100),
                          output_tokens_details=dict(reasoning_tokens=70))
        e=charge(r,"buscar","tda")
        self.assertEqual(e["estimacion"],200*8+20+100*10+170*40+10000)
        self.assertGreater(e["cargo"],e["estimacion"])

    def test_reloj_publicacion_y_cifrado(self):
        doc=self.simulate(lambda *args: None)
        settle(self.s,self.m,"aprobada",doc)
        self.assertFalse(finished(self.s,clock()+timedelta(days=16)))
        self.assertFalse(report(self.s,clock())["final"])
        publication=clock()+timedelta(hours=2)
        data=lambda _: json.dumps(dict(jobs=[dict(status="completed",name="desplegar / verificar",
                         conclusion="success",completed_at=stamp(publication))]))
        complete(self.s,[doc],data)
        self.assertFalse(finished(self.s,publication+timedelta(days=14,seconds=-1)))
        final=report(self.s,publication+timedelta(days=14))
        self.assertTrue(final["final"])
        self.assertIn("1/1",final["informe"])
        self.assertNotIn("clave",str(final["turnos"]))
        key=X25519PrivateKey.generate()
        data=pack(public(key),final)
        self.assertNotIn(b"turnos",data)
        self.assertEqual(unpack(key,data),final)
        with self.assertRaises(Exception):
            unpack(X25519PrivateKey.generate(),data)

    def test_renovar_no_reinicia(self):
        doc=self.simulate(lambda *args:None)
        settle(self.s,self.m,"aprobada",doc)
        later=clock()+timedelta(hours=11)
        p=dict(self.p,verificado=stamp(later),conciliado=True)
        prior=self.s["gastado"]
        p["presupuesto"]=self.s["techo"]
        p["reserva"]=p["presupuesto"]-prior
        state=reserve(p,self.s,2,"PM",clock()+timedelta(hours=12),True,[doc])
        self.assertEqual(state["gastado"],prior)
        self.assertEqual(len(state["historial"]),1)
        with self.assertRaises(ValueError):
            reserve(dict(p,presupuesto=2*p["presupuesto"]),self.s,2,"PM",clock()+timedelta(hours=12),True,[doc])

    def test_no_llamar_tras_cierre(self):
        data=dict(self.prev,primera=stamp(clock()-timedelta(days=14)))
        with self.assertRaises(ValueError):
            reserve(self.p,data,1,"AM",clock(),True,[])
        locked=freeze(dict(data,pendiente=755),1,99,"control")
        self.assertEqual(locked["pendiente"],755)
