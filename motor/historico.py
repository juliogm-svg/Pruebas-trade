"""Prueba histórica: escribe historico.json con los resultados (no guarda precios)."""
import json, sys, datetime as dt
import numpy as np
from motor import *

CORTE, VENT = "2018-07-01", 756  # las ventanas duran 3 años


def probar(M):
    ini = int(max(np.argmax(np.isfinite(M.ma200[:, M.w])), np.argmax(np.isfinite(M.mom12[:, M.w]))))
    fin = M.n - 1
    k = int(np.searchsorted(M.dias.values, np.datetime64(CORTE))) - ini
    print("Desde", M.dias[ini].date(), "hasta", M.dias[fin].date())
    for s, i in M.ix.items():
        b = M.cl[:, i]; ok = np.isfinite(b); r = np.abs(np.diff(np.log(b[ok])))
        print(f"{s:8} primero {M.dias[ok.argmax()].date()} último {b[-1]:.2f} EUR, salto máx {r.max():.2f} el {M.dias[ok][1:][r.argmax()].date()}, sin dato {(~M.real[ok.argmax():, i]).sum()}")
    arr = list(range(ini, fin - VENT + 1, 21))
    ventanas = lambda r: np.array([(lambda c: c.valor[-1] / c.metido - 1)(Cartera(M, r, a, a + VENT - 1)) for a in arr])
    refv = {r.nombre: ventanas(r) for r in referencias()}
    salida, año = [], M.dias[ini:fin + 1].year
    for g, rs in (("actual", actuales()), ("nueva", nuevas()), ("referencia", referencias())):
        for r in rs:
            c = Cartera(M, r, ini, fin); s = c.resumen(); nav = np.cumprod(c.twr); f = np.array(c.twr)
            v = refv[r.nombre] if r.nombre in refv else ventanas(r)
            s.update(estilo=r.nombre, grupo=g, anual_1=nav[k] ** (252 / (k + 1)) - 1, anual_2=(nav[-1] / nav[k]) ** (252 / (len(nav) - k - 1)) - 1,
                     v3_media=float(np.median(v)), v3_peor=float(v.min()), v3_mejor=float(v.max()), v3_pierde=float((v < 0).mean()),
                     v3_gana_fondo=float((v > refv["Fondo mundial"]).mean()), v3_gana_todas=float((v > refv["Todas a partes iguales"]).mean()))
            idx = list(range(0, len(nav), 63))
            if idx[-1] != len(nav) - 1: idx.append(len(nav) - 1)
            s = {a: (round(float(b), 4) if isinstance(b, float) else b) for a, b in s.items()}
            s["años"] = {int(y): round(float(np.prod(f[año == y]) - 1), 4) for y in sorted(set(año))}
            s["curva"] = [round(c.valor[j]) for j in idx]
            salida.append(s)
    metido = [round(c.mets[j]) for j in idx]
    n_vent = len(arr); arr = arr[::3]
    fondo = refv["Fondo mundial"][::3]
    lab = {}
    for clave, r in laboratorio():
        c = Cartera(M, r, ini, fin); s = c.resumen(); v = ventanas(r)
        lab[clave] = dict(valor=round(s["valor"]), anual=round(float(s["anual"]), 4), caida=round(s["caida"], 4), cerradas=s["cerradas"], acierto=round(s["acierto"], 3) if s["cerradas"] else None,
                          comisiones=round(s["comisiones"]), v3_media=round(float(np.median(v)), 4), v3_pierde=round(float((v < 0).mean()), 3),
                          v3_gana_fondo=round(float((v > fondo).mean()), 3), curva=[round(c.valor[j]) for j in idx])
    return dict(desde=str(M.dias[ini].date()), hasta=str(M.dias[fin].date()), corte=CORTE, ventanas=n_vent, metido=metido, lab=lab, fechas=[str(M.dias[ini + j].date()) for j in idx], estilos=salida)


if __name__ == "__main__":
    res = dict(generado=dt.date.today().isoformat(), justa=probar(Mercado(descargar(acciones=DOW2010), DOW2010)), tus10=probar(Mercado(descargar())))
    json.dump(res, open("historico.json", "w"), ensure_ascii=False, separators=(",", ":"))
