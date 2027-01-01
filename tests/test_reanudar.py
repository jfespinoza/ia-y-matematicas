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

    def test_revisar_sin_repetir_redaccion(self):
        import json
        initial = self.replay()
        initial["run"] = 456
        def service(_, body):
            return fake(body["text"]["format"]["name"])
        meter = Meter(self.p,initial,None,False,service,lambda:self.pm)
        for stage in ("elegir","redactar"):
            meter(stage,"",dict(text=dict(format=dict(name=stage))))
            meter.mark(stage,"","valida" if stage=="elegir" else "no_utilizable")
        settle(initial,meter,"fallo")
        def read(kind,n):
            if kind=="numero":
                return 1
            return self.source if n==1 else initial
        latest=reserve(self.p,initial,3,"AM",self.pm,False,[],True,read)
        latest["run"]=789
        res=latest["recuperacion"]
        calls=[]
        def review(stage,area,body):
            calls.append(stage)
            return fake(stage)
        doc=workflow(latest["ventana"],[],review,lambda:self.pm,saved=res["pistas"],replay=res["borrador"])
        self.assertTrue(doc)
        self.assertEqual(calls,["revisar"])
        self.assertEqual(latest["pendiente"]+initial["gastado"],self.p["reserva"])

    def test_agrupacion_y_formulas(self):
        from core import formula
        from research import grouped
        formula(r"\gamma_1\neq\gamma_2,\qquad \Lambda_{\gamma_1}=\Lambda_{\gamma_2}")
        formula(r"v\equiv 1,3\pmod{6}")
        formula(r"1\leq \|x\|\leq \|c\|")
        formula(r"\lVert x\rVert")
        with self.assertRaises(ValueError):
            formula(r"\|x\|\input{local}")
        with self.assertRaises(ValueError):
            formula(r"\href{a}{b}")
        refs={str(i):dict(url=f"https://example.org/{i}") for i in range(21)}
        docs=[dict(refs=[str(i)]) for i in range(21)]
        self.assertEqual([len(g) for g in grouped(docs,refs)],[7,7,7])

    def test_filtro_de_fuentes_publicas(self):
        from indices import proposals, MATHLIB
        p=dict(number=15,created_at="2026-12-29T22:00:00Z",title="feat: muestra",
               html_url=f"https://github.com/{MATHLIB}/pull/15",user=dict(email="privado"))
        rows=list(proposals([p,dict(p,draft=True),dict(p,html_url="https://otro.org/1")]))
        self.assertEqual(len(rows),1)
        self.assertNotIn("privado",str(rows))

    def test_consolidar_dictamen_sin_credencial(self):
        import json
        from ledger import finalize
        from consumo import charge
        current=self.replay()
        data=current["recuperacion"]
        data["borrador"]=dict(orden=list(data["pistas"]),
            seleccion=json.loads(fake("elegir")["output"][-1]["content"][0]["text"]),
            textos=[json.loads(fake("redactar")["output"][-1]["content"][0]["text"])])
        current["run"]=456
        event=dict(charge(fake("revisar"),"revisar",""),calidad="valida")
        old_cost=data["anterior"]["cargo"]
        summary=dict(data["anterior"],run=456,numero=2,desde_borrador=True,cargo=old_cost+event["cargo"])
        source=dict(current,pendiente=0,calidad="fallo",registro=[event],inconclusas=[],
                    importe=event["cargo"],historial=[summary],gastado=summary["cargo"])
        for modify in (dict(calidad="objecion"),dict(citas=[]),dict(estados_web=dict(searching=2))):
            bad=dict(source,registro=[dict(event,**modify)])
            with self.assertRaises(ValueError):
                finalize(deepcopy(source),3,789,[],bad,current,self.pm)
        record, doc=finalize(deepcopy(source),3,789,[],source,current,self.pm)
        self.assertEqual(record["importe"],0)
        self.assertEqual(record["gastado"],summary["cargo"])
        self.assertTrue(doc["recuperada"])
        self.assertEqual(record["historial"][-1]["noticias"],1)
        with self.assertRaises(ValueError):
            finalize(record,4,790,[],source,current,self.pm)
