"""Ajusta la hora de publicación solo si la edición termina temprano."""
from datetime import timedelta
from pathlib import Path
import json
import time
from core import instant, now, require


def delay(doc, clock):
    target = instant(doc["corte"]) + timedelta(minutes=90)
    require(target.date() == clock.date() and target.weekday() < 5)
    return max(0, (target - clock).total_seconds())


if __name__ == "__main__":
    doc = json.loads(Path("build/candidata.json").read_text())
    time.sleep(delay(doc, now()))
