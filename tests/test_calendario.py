"""Calendario real de Actions y prevención de doble reserva."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
from threading import Barrier
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from core import AREAS, ROOT, ZONE, active, instant
from ledger import reserve, skip
import test_ledger
from test_research import clock, fake
from research import workflow


class Calendar(unittest.TestCase):
    def test_cron_anual_y_respaldo(self):
        source=(ROOT/".github/workflows/edicion.yml").read_text()
        specs=re.findall('cron: "([^"]+)"',source)
        self.assertEqual(set(specs),{f"{m} {h} * * 1-5" for h in (11,23) for m in (30,53)})
        morning=set(re.findall("github.event.schedule == '([^']+)'",source))
        self.assertEqual(morning,{"30 11 * * 1-5","53 11 * * 1-5"})
        previous=None
        ids=set()
        mondays=0
        for i in range(365):
            base=datetime(2027,1,1,tzinfo=timezone.utc)+timedelta(days=i)
            if base.weekday()>4:
                continue
            for stratum in ("AM","PM"):
                expected=None
                for spec in specs:
                    if (spec in morning) != (stratum=="AM"):
                        continue
                    minute,hour=map(int,spec.split()[:2])
                    dt=base.replace(hour=hour,minute=minute).astimezone(ZONE)
                    self.assertEqual(dt.date(),base.date())
                    window=active(dt,stratum)
                    if expected:
                        self.assertEqual(window,expected)
                        self.assertEqual(dt-instant(window["corte"]),timedelta(minutes=23))
                    else:
                        self.assertEqual(dt,instant(window["corte"]))
                        if previous:
                            self.assertEqual(window["desde"],previous)
                        if dt.weekday()==0 and stratum=="AM":
                            self.assertEqual(dt-instant(window["desde"]),timedelta(hours=60))
                            mondays+=1
                        previous=window["corte"]
                        expected=window
                    ids.add(window["id"])
        self.assertEqual((len(ids),mondays),(522,52))

    def test_sin_pago_en_verificacion_repetida(self):
        test_ledger.Ledger.setUp(self)
        self.s.update(pendiente=0,gastado=0,run=54)
        later=clock()+timedelta(minutes=23)
        with self.assertRaisesRegex(ValueError,"Turno procesado"):
            reserve(self.p,self.s,2,"AM",later,True,[])
        row=skip(self.s,2,55,"AM",later,"duplicado")
        self.assertTrue(row["omisiones"][-1]["sin_consumo"])
        next_turn=reserve(self.p,row,3,"PM",clock()+timedelta(hours=12),True,[])
        self.assertEqual(len(next_turn["turnos"]),2)
        self.assertEqual(next_turn["gastado"],0)

    def test_siete_areas_simultaneas_tras_primera_publicacion(self):
        barrier=Barrier(len(AREAS),timeout=5)
        def call(stage, area, body):
            if stage=="buscar":
                barrier.wait()
            return fake(stage)
        call.pilot=call.compatible=True
        self.assertTrue(workflow(active(clock(),"AM"),[],call,clock))
