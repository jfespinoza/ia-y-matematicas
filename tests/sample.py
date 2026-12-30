"""Sólo para el directorio temporal de pruebas. Nunca se guarda en ediciones/."""
from core import instant, slot, stamp


def sample(turn="AM"):
    d = slot(instant("2026-12-28T04:30:00-07:00"), turn)
    d.update(titulo="PRUEBA LOCAL · Sin valor informativo", cerrada=d["corte"], correcciones=[],
             fuentes={"F1": {"titulo": "Ejemplo didáctico", "url": "https://example.org/" + turn}},
             articulos=[dict(area="tda", tipo="Hipótesis", titulo="Una filtración " + turn,
                             fecha=d["corte"], huella="ejemplo-" + turn.lower(), refs=["F1"],
                             resumen="Simulación de un ciclo que aparece en un cuadrado.",
                             analisis=["Un grafo conexo con cuatro vértices y cuatro aristas tiene un ciclo independiente."],
                             pasos=["Vértices aislados", "Aristas del cuadrado", "Complejo completo"],
                             pie="Filtración de prueba.", formula=r"\beta_1 = 4 - 4 + 1 = 1")])
    return d
