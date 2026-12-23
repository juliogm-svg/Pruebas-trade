"""Cada noche: repite la prueba desde el primer día con las reglas de siempre y escribe datos.json."""
import datetime as dt, json, os, sys
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
import pandas_market_calendars as mcal
from motor import *

INICIO = "2026-12-04"  # se decidió con este cierre; primeras compras, 7/12/2026
EN_VIVO = [("Las 3 más fuertes", Impulso("Las 3 más fuertes")), ("Comprar y mantener", Mantener()), ("Fondo S&P 500", Indice("Fondo S&P 500", fondo="SXR8.DE")), ("Fondo mundial", Indice("Fondo mundial"))]
NOMBRE = {**ACCIONES, **FONDOS, MUNDO: "Fondo mundial", "SXR8.DE": "Fondo S&P 500"}

ahora = pd.Timestamp.now(tz="UTC")
cal = mcal.get_calendar("NYSE").schedule((ahora - pd.Timedelta(days=12)).date(), (ahora + pd.Timedelta(days=45)).date())
esperada = cal[cal.market_close <= ahora - pd.Timedelta(minutes=15)].index[-1]
prox = cal.index[cal.index > esperada]
if os.path.exists("datos.json") and "--forzar" not in sys.argv:
    if json.load(open("datos.json")).get("sesion") == str(esperada.date()):
        print("Ya está al día."); sys.exit(0)

M = Mercado(descargar("2025-06-01"))
print("Último dato:", M.dias[-1].date(), "· esperado:", esperada.date())
faltan = [NOMBRE[s] for s in ACCIONES if not M.real[-1, M.ix[s]]]
if M.dias[-1] != esperada or faltan:
    print("Faltan datos:", faltan or "la última sesión", "- no se cambia nada."); sys.exit(3)

t0, t1 = int(np.searchsorted(M.dias.values, np.datetime64(INICIO))), M.n - 1
R = lambda x, d=2: round(float(x), d)
estilos, ordenes = [], []
for nombre, regla in EN_VIVO:
    c = Cartera(M, regla, t0, t1); r = c.resumen()
    pos = []
    for p in sorted(c.pos, key=lambda p: -p.n * M.cl[t1, p.i]):
        v = p.n * M.cl[t1, p.i]; g = v + p.ing - p.coste
        pos.append(dict(accion=NOMBRE[M.sim[p.i]], valor=R(v), ganado=R(g), pct=R(g / p.coste, 4), entrada=R(p.entrada), ahora=R(M.cl[t1, p.i]), hoy=R(M.cl[t1, p.i] / M.cl[t1 - 1, p.i] - 1, 4), fecha=str(M.dias[p.t0].date())))
    estilos.append(dict(estilo=nombre, metido=R(c.metido), valor=R(c.valor[-1]), ganado=R(c.valor[-1] - c.metido), rentabilidad=R(c.valor[-1] / c.metido - 1, 4), caja=R(c.caja), comisiones=R(c.com),
                        dividendos=R(c.divs), curva=[[str(M.dias[t0 + k].date()), R(c.valor[k]), R(c.mets[k])] for k in range(len(c.valor))], posiciones=pos,
                        cerradas=[dict(accion=NOMBRE[M.sim[x["i"]]], entrada=R(x["entrada"]), salida=R(x["salida"]), resultado=R(x["res"]), pct=R(x["res"] / x["coste"], 4), fecha=str(M.dias[x["t1"]].date()), motivo=x["motivo"]) for x in reversed(c.cerradas)]))
    for p, fr, mot in c.ventas: ordenes.append(dict(estilo=nombre, orden="Vender todo", accion=NOMBRE[M.sim[p.i]], importe=R(p.n * M.cl[t1, p.i]), motivo=mot))
    for i, imp, fee, mot in c.compras: ordenes.append(dict(estilo=nombre, orden="Comprar", accion=NOMBRE[M.sim[i]], importe=R(imp), motivo=mot))
L = Impulso("x").lista(M, t1)
rank = [dict(accion=NOMBRE[M.sim[i]], impulso=R(M.mom[t1, i], 4), sube=bool(M.loc[t1, i] > M.ma200[t1, i])) for i in sorted(M.iacc, key=lambda i: -M.mom[t1, i])]
# Se revisa en la primera sesión de cada mes; las órdenes se hacen en la siguiente
sig = [d for k, d in enumerate(prox) if d.month != (prox[k - 1] if k else esperada).month]
rev = sig[0]; compra = prox[list(prox).index(rev) + 1]
json.dump(dict(actualizado=dt.datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="seconds"), sesion=str(esperada.date()), proxima_sesion=str(prox[0].date()), proxima_revision=str(rev.date()),
               proxima_compra=str(compra.date()), ordenes=ordenes, estilos=estilos, ranking=rank, mercado=dict(sp=R(M.sp[t1], 0), media200=R(M.sp200[t1], 0), arriba=bool(M.sp[t1] > M.sp200[t1]))),
          open("datos.json", "w"), ensure_ascii=False, indent=1)
print(open("datos.json").read())
