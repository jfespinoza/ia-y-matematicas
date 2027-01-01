from copy import deepcopy
from datetime import timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from core import AREAS, slot
from ledger import Meter, reserve, settle
from research import workflow
from test_research import fake, clock
import test_ledger


class Resume(unittest.TestCase):
    def setUp(self):
        test_ledger.Ledger.setUp(self)
        self.s["run"] = 123
        def response(_, body):
            return fake("buscar")
        m = Meter(self.p,self.s,None,False,response,clock)
        for area in AREAS:
            m("buscar",area,{})
            m.mark("buscar",area,"no_utilizable")
        settle(self.s,m,"fallo")
        self.source = deepcopy(self.s)
        self.pm = clock()+timedelta(hours=14)

    def replay(self,auto=False):
        return reserve(self.p,self.s,2,"AM",self.pm,auto,[],True,lambda k,n:self.source)

    def test_continuar_sin_volver_a_buscar(self):
        current=self.replay()
        self.assertEqual(len(current["turnos"]),1)
        self.assertEqual(current["pendiente"]+self.source["gastado"],self.p["reserva"])
        current["run"] = 456
        calls = []
        def transport(_, body):
            stage = body["text"]["format"]["name"] if "text" in body else "revisar"
            calls.append(stage)
            return fake(stage)
        meter = Meter(self.p,current,None,False,transport,lambda:self.pm)
        d=workflow(current["ventana"],[],meter,lambda:self.pm,saved=current["recuperacion"]["pistas"])
        self.assertEqual(calls,["elegir","redactar","revisar"])
        settle(current,meter,"aprobada",d)
        self.assertEqual(len(current["historial"]),1)
        row=current["historial"][-1]
        self.assertEqual(row["cargo"],current["gastado"])
        self.assertEqual(len(row["intentos"]),10)
        self.assertTrue(row["reanudada"])
        with self.assertRaisesRegex(ValueError,"Turno procesado"):
            reserve(self.p,current,3,"AM",self.pm,False,[],True,None)

    def test_prohibir_automatico_o_ambiguo(self):
        with self.assertRaises(ValueError):
            self.replay(True)
        for k,v in (("pendiente",123),("calidad","rechazada"),("run",0),("inconclusas",["tda"])):
            self.source=dict(self.s,**{k:v})
            with self.subTest(field=k),self.assertRaises(ValueError):
                self.replay()

    def test_solo_buscar_las_areas_ausentes(self):
        areas = []
        def call(stage,area,body):
            if stage=="buscar":
                areas.append(area)
            return fake(stage)
        data = self.replay()["recuperacion"]["pistas"]
        workflow(self.s["ventana"],[],call,clock,saved={"tda":data["tda"]})
        self.assertEqual(set(areas),set(AREAS)-{"tda"})
