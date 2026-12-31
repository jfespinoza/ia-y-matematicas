from datetime import timedelta
import json
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "scripts"))
from core import instant, active, stamp
from ledger import recover_initial, load_previous, reserve, skip, seal, unseal
from research import extract, ServiceError
from test_research import fake


class Recovery(unittest.TestCase):
    def setUp(self):
        self.dt = instant("2026-12-30T23:43:26Z")
        self.p = dict(modo="piloto", inicio=2, verificado=stamp(self.dt-timedelta(hours=4)),
                      vence=stamp(self.dt+timedelta(days=9)), confirmado=True, exclusivo=True,
                      conciliado=True, promocional=10**8, presupuesto=10**7, reserva=10**6, margen=10**7,
                      clave="aa"*32)
        self.prev = dict(load_previous(self.p,2), n=2, run=100, fin=stamp(self.dt), bloqueo="control")

    def metadata(self, path):
        self.assertEqual(path,"runs/100")
        return json.dumps(dict(event="workflow_dispatch",conclusion="failure",created_at="2026-12-30T21:12:16Z"))

    def test_turno_inicial_tardio(self):
        with self.assertRaisesRegex(ValueError,"Turno cerrado"):
            active(self.dt,"AM")
        prev = recover_initial(self.p, unseal(self.p, seal(self.p,self.prev)), self.metadata)
        self.assertEqual(prev["motivo"],"turno_cerrado")
        self.assertEqual(prev["gastado"],0)
        pm=reserve(self.p,prev,3,"PM",self.dt+timedelta(hours=1),False,[])
        self.assertEqual(pm["ventana"]["desde"],"2026-12-29T16:30:00-07:00")
        self.assertEqual(pm["ventana"]["corte"],"2026-12-30T16:30:00-07:00")
        self.assertEqual(pm["turnos"],["2026-12-30-PM"])
        self.assertEqual(pm["gastado"],0)

    def test_reserva_incierta_no_se_reinterpreta(self):
        for bad in (dict(pendiente=1),dict(gastado=1),dict(historial=["x"]),dict(control="otra")):
            prev=dict(self.prev,**bad)
            self.assertIs(recover_initial(self.p,prev,self.metadata),prev)

    def test_duplicacion_de_turno_manual_y_cron(self):
        pm=reserve(self.p,self.prev,3,"PM",self.dt,False,[])
        pm.update(pendiente=0,gastado=3)
        with self.assertRaisesRegex(ValueError,"Turno procesado"):
            reserve(self.p,pm,4,"PM",self.dt,True,[])
        current=skip(pm,4,123,"PM",self.dt,"duplicado")
        self.assertEqual(current["gastado"],3)
        am=reserve(self.p,current,5,"AM",self.dt+timedelta(hours=12),True,[])
        self.assertEqual(am["gastado"],3)
        self.assertEqual(am["ventana"]["desde"],pm["ventana"]["desde"])

    def test_errores_no_contienen_texto_privado(self):
        err=ServiceError(403,dict(code="no_publicar",message="texto_privado"))
        self.assertEqual(str(err),"http_403_sin_clasificar")
        data=fake("buscar")
        ann=data["output"][-1]["content"][0]["annotations"]
        ann[0]["title"]=r"The authors’ formula \alpha"
        ann.append(dict(type="url_citation",url="http://127.0.0.1",title="falsa"))
        self.assertEqual(len(extract(data,"buscar")[1]),1)
