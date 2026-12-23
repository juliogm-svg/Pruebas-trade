"""Prueba histórica: escribe historico.json con los resultados (no guarda precios)."""
import json, sys, datetime as dt
import numpy as np
from motor import *

M = Mercado(descargar())
ini = int(max(np.argmax(np.isfinite(M.ma200[:, M.w])), np.argmax(np.isfinite(M.mom12[:, M.w]))))
fin = M.n - 1
corte = int(np.searchsorted(M.dias.values, np.datetime64("2018-07-01")))
print("Desde", M.dias[ini].date(), "hasta", M.dias[fin].date())
for s, i in M.ix.items():
    b = M.cl[:, i]; ok = np.isfinite(b)
    r = np.abs(np.diff(np.log(b[ok])))
    print(f"{s:8} primero {M.dias[ok.argmax()].date()} último {b[-1]:.2f} EUR, salto máx {r.max():.2f}, días sin dato {(~M.real[ok.argmax():, i]).sum()}")
VENT = 756  # 3 años
arr = list(range(ini, fin - VENT + 1, 21))
grupos = [("actual", actuales()), ("nueva", nuevas()), ("referencia", referencias())]
ref = {}
def ventanas(r): return np.array([ (lambda c: c.valor[-1] / c.metido - 1)(Cartera(M, r, a, a + VENT - 1)) for a in arr])
refv = {r.nombre: ventanas(r) for r in referencias()}
salida = []
for g, rs in grupos:
    for r in rs:
        c = Cartera(M, r, ini, fin); s = c.resumen()
        nav = np.cumprod(c.twr)
        k = corte - ini
        a1 = nav[k] ** (252 / (k + 1)) - 1; a2 = (nav[-1] / nav[k]) ** (252 / (len(nav) - k - 1)) - 1
        v = refv.get(r.nombre); v = ventanas(r) if v is None else v
        años = {}
        for y in sorted(set(M.dias[ini:fin + 1].year)):
            w = M.dias[ini:fin + 1].year == y; años[int(y)] = round(float(np.prod(np.array(c.twr)[w]) - 1), 4)
        s.update(estilo=r.nombre, grupo=g, anual_1=a1, anual_2=a2, v3_media=float(np.median(v)), v3_peor=float(v.min()), v3_mejor=float(v.max()),
                 v3_pierde=float((v < 0).mean()), v3_gana_fondo=float((v > refv["Fondo mundial"]).mean()), v3_gana_10=float((v > refv["Las 10 a partes iguales"]).mean()), años=años)
        idx = list(range(0, len(c.valor), 63)); idx = idx + [len(c.valor) - 1] if idx[-1] != len(c.valor) - 1 else idx
        s["curva"] = [round(float(nav[j]), 3) for j in idx]
        s = {a: (round(b, 4) if isinstance(b, float) else b) for a, b in s.items()}
        salida.append(s)
        print({a: b for a, b in s.items() if a not in ("curva", "años")}); sys.stdout.flush()
json.dump(dict(generado=dt.date.today().isoformat(), desde=str(M.dias[ini].date()), hasta=str(M.dias[fin].date()), corte="2018-07-01", ventanas=len(arr),
               fechas=[str(M.dias[ini + j].date()) for j in idx], estilos=salida), open("historico.json", "w"), ensure_ascii=False, indent=1)
