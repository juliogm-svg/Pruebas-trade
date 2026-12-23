"""Pruebas con precios inventados: comprueba las cuentas del motor."""
import numpy as np, pandas as pd
from motor import *

def falso(n=900, sem=1):
    rng = np.random.default_rng(sem); d = pd.bdate_range("2020-01-01", periods=n); b = {}
    for k, s in enumerate(list(ACCIONES) + list(FONDOS) + ["^GSPC", "EURUSD=X"]):
        c = 100 * np.exp(np.cumsum(rng.normal(.0006, .015, n))) if s != "EURUSD=X" else np.full(n, 1.1)
        o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, .002, n)) if s != "EURUSD=X" else c
        dv = np.zeros(n); dv[::63] = .3 if s == "KO" else 0
        b[s] = pd.DataFrame(dict(Open=o, Close=c, Volume=rng.integers(1e6, 2e6, n).astype(float), Dividends=dv), index=d)
    return b

b = falso(); M = Mercado(b)
for r in actuales() + nuevas() + referencias() + [r for _, r in laboratorio()]:
    c = Cartera(M, r, 260, 899)
    # El dinero cuadra: valor = metido + resultados cerrados + resultado de lo abierto
    ab = sum(p.n * M.cl[899, p.i] + p.ing - p.coste for p in c.pos)
    assert abs(c.valor[-1] - (c.metido + sum(x["res"] for x in c.cerradas) + ab)) < 1e-6, r.nombre
    assert c.caja > -1e-6, r.nombre
    # Sin mirar el futuro: cambiar los precios posteriores no cambia nada anterior
    b2 = {k: v.copy() for k, v in b.items()}
    for k in b2: b2[k].iloc[701:, :2] *= 1.5 if k != "EURUSD=X" else 1
    c1, c2 = Cartera(M, r, 260, 700), Cartera(Mercado(b2), r, 260, 700)
    assert np.allclose(c1.valor, c2.valor), "mira el futuro: " + r.nombre
    print("ok", r.nombre, c.resumen()["cerradas"])
# Caso real de la hoja: Microsoft 50 EUR, 422,6945 -> 430,238, 2 EUR de comisiones = -1,11
assert round((430.238 - 422.6945) * .1183 - 2, 2) == -1.11
