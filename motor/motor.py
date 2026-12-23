"""Motor de la bolsa de prueba (dinero ficticio).

Las mismas reglas sirven para el histórico y para el día a día:
 - Se decide con el CIERRE y se ejecuta a la APERTURA de la sesión siguiente.
 - 1 EUR por orden (0 en los planes de inversión) y 0,125 % de margen por lado.
 - Todo en euros. Los dividendos se cobran con un 15 % de retención.
"""
import math
import numpy as np
import pandas as pd

ACCIONES = {"AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon", "GOOGL": "Alphabet",
            "META": "Meta", "TSLA": "Tesla", "JPM": "JPMorgan", "V": "Visa", "KO": "Coca-Cola"}
SECTOR = {"AAPL": "tec", "MSFT": "tec", "NVDA": "tec", "GOOGL": "com", "META": "com", "AMZN": "con",
          "TSLA": "con", "KO": "con", "JPM": "fin", "V": "fin"}
# Fondos cotizados en euros (se compran en Trade Republic)
FONDOS = {"IWDA.AS": "Mundo", "SXR8.DE": "S&P 500", "EXSA.DE": "Europa", "IQQE.DE": "Emergentes", "4GLD.DE": "Oro"}
MUNDO = "IWDA.AS"
# Prueba justa: el Dow Jones tal como era en septiembre de 2010 (sin DuPont, cuyos precios antiguos no son fiables)
DOW2010 = {"HWM": "ind", "AXP": "fin", "BA": "ind", "BAC": "fin", "CAT": "ind", "CSCO": "tec", "CVX": "ene", "DIS": "con", "GE": "ind",
           "HD": "con", "HPQ": "tec", "IBM": "tec", "INTC": "tec", "JNJ": "sal", "JPM": "fin", "MDLZ": "bas", "KO": "bas", "MCD": "con",
           "MMM": "ind", "MRK": "sal", "MSFT": "tec", "PFE": "sal", "PG": "bas", "T": "com", "TRV": "fin", "RTX": "ind", "VZ": "com",
           "WMT": "bas", "XOM": "ene"}
MARGEN = 0.00125
RETENCION = 0.15


def rellenar(yf, s, h, ultimo):
    """A veces Yahoo deja en blanco la última sesión: se reconstruye con los precios por horas."""
    x = yf.Ticker(s).history(period="7d", interval="60m", auto_adjust=False)
    x = x[x["Close"].notna()]
    if not len(x): return h
    dia = pd.DatetimeIndex(x.index.tz_localize(None).normalize())
    for d in dia.unique():
        if d <= ultimo and (d not in h.index or not np.isfinite(h.loc[d, "Close"])):
            g = x[dia == d]
            for c, v in (("Open", g["Open"].iloc[0]), ("Close", g["Close"].iloc[-1]), ("Volume", g["Volume"].sum()), ("Dividends", 0.)):
                h.loc[d, c] = float(v)
            print("Rellenado por horas:", s, d.date())
    return h.sort_index()


def descargar(inicio="2008-06-01", acciones=ACCIONES):
    import yfinance as yf
    # La sesión de hoy no cuenta hasta que cierra Nueva York
    ny = pd.Timestamp.now(tz="America/New_York")
    ultimo = ny.tz_localize(None).normalize() - pd.Timedelta(days=0 if ny.hour * 60 + ny.minute >= 16 * 60 + 10 else 1)
    simbolos = list(dict.fromkeys(acciones)) + list(FONDOS) + ["^GSPC", "EURUSD=X", "^SP500TR"]
    bruto = {}
    for s in simbolos:
        for intento in range(3):
            h = yf.Ticker(s).history(start=inicio, auto_adjust=False, actions=True)
            if len(h):
                break
        if not len(h):
            raise SystemExit(f"Sin datos de {s}")
        h.index = pd.DatetimeIndex(h.index.tz_localize(None).normalize())
        h = h[~h.index.duplicated(keep="last") & (h.index <= ultimo)]
        if s != "EURUSD=X" and s != "^SP500TR":
            h = rellenar(yf, s, h, ultimo)
        bruto[s] = h
    # El fondo del S&P 500 trae precios malos en 2010: hasta 2011-02 se usa el índice con dividendos, en euros
    f, tr = bruto["SXR8.DE"], bruto.pop("^SP500TR")["Close"].dropna()
    f = f[f.index >= "2011-02-01"]
    e = (tr / bruto["EURUSD=X"]["Close"].reindex(tr.index).ffill()).dropna()
    base = e[e.index <= f.index[0]].iloc[-1]
    a = e[e.index < f.index[0]] / base * f["Close"].dropna().iloc[0]
    bruto["SXR8.DE"] = pd.concat([pd.DataFrame(dict(Open=a.shift(1), Close=a, Volume=0., Dividends=0.)), f])
    return bruto


class Mercado:
    def __init__(self, bruto, sector=SECTOR):
        # Solo sesiones de EE. UU. con cierre
        sp = bruto["^GSPC"]["Close"].dropna()
        dias = sp.index
        fx = bruto["EURUSD=X"]["Close"].dropna()
        fx = fx[(fx > 0.8) & (fx < 1.7)].reindex(dias.union(fx.index)).ffill().reindex(dias).bfill().values
        self.dias, self.n = dias, len(dias)
        self.sp = sp.values
        self.sp200 = sp.rolling(200).mean().values
        self.fx = fx
        self.sim = list(sector) + list(FONDOS)
        self.ix = {s: i for i, s in enumerate(self.sim)}
        k = len(self.sim)
        z = lambda: np.full((self.n, k), np.nan)
        self.op, self.cl, self.div = z(), z(), np.zeros((self.n, k))
        self.ma50, self.ma200, self.rsi, self.mom, self.mom12, self.volok, self.loc = z(), z(), z(), z(), z(), np.zeros((self.n, k), bool), z()
        self.real = np.zeros((self.n, k), bool)
        for s, i in self.ix.items():
            h = bruto[s]
            cl0 = h["Close"].dropna()
            cl0 = cl0[cl0 > 0]
            if s in FONDOS:  # ticks erróneos: salto de >25 % que se deshace al día siguiente
                r = cl0.pct_change().abs(); r2 = (cl0.shift(-1) / cl0.shift(1) - 1).abs()
                cl0 = cl0[~((r > .25) & (r2 < .1))]
            cl = cl0.reindex(dias.union(cl0.index)).ffill().reindex(dias)
            op = h["Open"].reindex(dias)
            op = op.where((op > 0) & ((op / cl - 1).abs() < .3))
            op = op.fillna(cl.shift(1))
            self.real[:, i] = cl0.reindex(dias).notna().values
            fac = np.ones(self.n) if s in FONDOS else 1 / fx
            self.loc[:, i] = cl.values
            self.op[:, i], self.cl[:, i] = op.values * fac, cl.values * fac
            d = h["Dividends"] if "Dividends" in h else None
            if d is not None:
                d = d[d > 0]
                pos = dias.searchsorted(d.index)
                for p, v in zip(pos, d.values):
                    if p < self.n:
                        self.div[p, i] += v * fac[p] * (1 - RETENCION)
            self.ma50[:, i] = cl.rolling(50).mean(); self.ma200[:, i] = cl.rolling(200).mean()
            self.mom[:, i] = cl.shift(21) / cl.shift(252) - 1
            self.mom12[:, i] = cl / cl.shift(252) - 1
            dif = cl.diff()
            g = dif.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
            l = (-dif.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
            self.rsi[:, i] = 100 - 100 / (1 + g / l)
            v = h["Volume"].reindex(dias)
            self.volok[:, i] = (v > v.rolling(20).mean()).values
        m = dias.month.values
        self.primer = np.r_[True, m[1:] != m[:-1]]          # primera sesión del mes
        self.iacc = [self.ix[s] for s in sector]
        self.ifon = [self.ix[s] for s in FONDOS]
        self.sec = {self.ix[s]: v for s, v in sector.items()}
        self.w = self.ix[MUNDO]


class Pos:
    __slots__ = ("i", "n", "coste", "entrada", "t0", "maxi", "stop", "mitad", "ing", "com", "motivo")

    def __init__(s, i, n, coste, entrada, t0, com, motivo):
        s.i, s.n, s.coste, s.entrada, s.t0, s.maxi, s.stop, s.mitad, s.ing, s.com, s.motivo = i, n, coste, entrada, t0, entrada, 0., False, 0., com, motivo


class Cartera:
    """Simula una estrategia entre t0 y t1. aporta=EUR al inicio y cada mes."""

    def __init__(self, M, regla, t0, t1, aporta=200., fijo=False):
        self.M, self.regla = M, regla
        self.caja = 0.; self.metido = 0.; self.pos = []; self.cerradas = []
        self.com = 0.; self.divs = 0.; self.ventas, self.compras = [], []
        self.valor, self.twr, self.mets, self.inv = [], [], [], []
        prev = 0.
        for t in range(t0, t1 + 1):
            flujo = aporta if (t == t0 or (M.primer[t] and not fijo)) else 0.
            self.caja += flujo; self.metido += flujo
            self._ejecutar(t)
            for p in self.pos:
                if M.div[t, p.i] and p.t0 < t:
                    d = p.n * M.div[t, p.i]; self.caja += d; p.ing += d; self.divs += d
            inv = sum(p.n * M.cl[t, p.i] for p in self.pos)
            v = self.caja + inv
            self.twr.append(v / (prev + flujo)); prev = v
            self.valor.append(v); self.mets.append(self.metido); self.inv.append(inv / v if v else 0)
            self.t = t
            regla.decidir(self, t, t == t0)
        self.t0, self.t1 = t0, t1

    def _ejecutar(self, t):
        M = self.M
        for p, frac, motivo in self.ventas:
            px = M.op[t, p.i] * (1 - MARGEN)
            q = p.n * frac
            bruto = q * px - 1.
            self.caja += bruto; self.com += 1; p.com += 1; p.ing += bruto; p.n -= q
            if frac < 1:
                p.mitad = True
            else:
                self.pos.remove(p)
                self.cerradas.append(dict(i=p.i, entrada=p.entrada, salida=px, t0=p.t0, t1=t, res=p.ing - p.coste, coste=p.coste, motivo=motivo))
        for i, imp, fee, motivo in self.compras:
            imp = min(imp, self.caja - fee)
            if imp < 10 or not np.isfinite(M.op[t, i]):
                continue
            px = M.op[t, i] * (1 + MARGEN)
            self.caja -= imp + fee; self.com += fee
            ya = next((p for p in self.pos if p.i == i), None) if self.regla.junta else None
            if ya:
                ya.entrada = (ya.entrada * ya.n + imp) / (ya.n + imp / px)
                ya.n += imp / px; ya.coste += imp + fee; ya.com += fee
            else:
                p = Pos(i, imp / px, imp + fee, px, t, fee, motivo)
                p.stop = px * (1 - self.regla.stop0) if self.regla.stop0 else 0.
                self.pos.append(p)
        self.ventas, self.compras = [], []

    def resumen(self):
        nav = np.cumprod(self.twr); a = (self.t1 - self.t0 + 1) / 252
        g = [c["res"] for c in self.cerradas]
        return dict(metido=self.metido, valor=self.valor[-1], anual=nav[-1] ** (1 / a) - 1,
                    caida=float((nav / np.maximum.accumulate(nav) - 1).min()), cerradas=len(g),
                    acierto=(sum(x > 0 for x in g) / len(g) if g else None), comisiones=self.com, invertido=float(np.mean(self.inv)))


def fe(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


class Señal:
    """Estilos que compran con una señal y venden con stops."""
    junta = False

    def __init__(s, nombre, stop0=.05, objetivo=None, sube=None, mitad=None, dias=None, mercado=True, volumen=True,
                 caidas=False, rsimax=70, minimo=50., parte=.2, maxpos=5):
        s.nombre, s.stop0, s.objetivo, s.sube, s.mitad, s.dias = nombre, stop0, objetivo, sube, mitad, dias
        s.mercado, s.volumen, s.caidas, s.rsimax, s.minimo, s.parte, s.maxpos = mercado, volumen, caidas, rsimax, minimo, parte, maxpos

    def decidir(s, c, t, primero):
        M = c.M
        for p in c.pos:
            x = M.cl[t, p.i]; p.maxi = max(p.maxi, x); m = None
            if s.sube and (not s.mitad or p.mitad):
                p.stop = max(p.stop, p.maxi * (1 - s.sube), p.entrada if p.mitad else 0)
            if x <= p.stop: m = "Tocó el límite de pérdida" if x < p.entrada else "Bajó desde su máximo"
            elif s.objetivo and x >= p.entrada * (1 + s.objetivo): m = "Llegó al objetivo"
            elif s.dias and t - p.t0 >= s.dias: m = f"Pasaron {s.dias} sesiones"
            if m: c.ventas.append((p, 1., m))
            elif s.mitad and not p.mitad and x >= p.entrada * (1 + s.mitad): c.ventas.append((p, .5, "Llegó a +10 %: vender la mitad"))
        if s.mercado and not M.sp[t] > M.sp200[t]: return
        cand = []
        for i in M.iacc:
            x = M.loc[t, i]
            if not np.isfinite(M.ma200[t, i]) or not M.real[t, i] or any(p.i == i for p in c.pos): continue
            if s.caidas: ok = x > M.ma200[t, i] and M.rsi[t, i] < 30
            else: ok = x > M.ma50[t, i] > M.ma200[t, i] and M.rsi[t, i] <= s.rsimax and (M.volok[t, i] or not s.volumen)
            if ok: cand.append((-(M.mom[t, i] if np.isfinite(M.mom[t, i]) else -9), i))
        libre, sec, vivos = c.caja, [M.sec[p.i] for p in c.pos], len(c.pos)
        eq = c.valor[-1]
        for _, i in sorted(cand):
            imp = max(s.minimo, s.parte * eq)
            if vivos >= s.maxpos: break
            if libre < s.minimo * .9 or sec.count(M.sec[i]) >= 2: continue
            imp = min(imp, libre - 1)
            c.compras.append((i, imp, 1., "Cayó fuerte dentro de una subida larga" if s.caidas else "Va en tendencia de subida"))
            libre -= imp + 1; vivos += 1; sec.append(M.sec[i])


class Mantener:
    """Cada mes, 4 compras iguales en las 4 acciones con más impulso. No vende."""
    junta = True; stop0 = 0
    def __init__(s, nombre="Comprar y mantener", todas=False): s.nombre, s.todas = nombre, todas
    def decidir(s, c, t, primero):
        M = c.M
        if not (primero or M.primer[t]) or c.caja < 20: return
        v = [i for i in M.iacc if np.isfinite(M.cl[t, i]) and (s.todas or np.isfinite(M.mom[t, i]))]
        if not s.todas: v = sorted(v, key=lambda i: -M.mom[t, i])[:4]
        fee = 1. if primero and not s.todas else 0.
        for i in v: c.compras.append((i, c.caja / len(v) - fee, fee, "Compra del mes"))


class Indice:
    """Plan mensual en un fondo mundial. Con media=True, sale si está bajo su media de 200."""
    junta = True; stop0 = 0
    def __init__(s, nombre, media=False, fondo=MUNDO): s.nombre, s.media, s.fondo = nombre, media, fondo
    def decidir(s, c, t, primero):
        M, w = c.M, c.M.ix[s.fondo]
        if not s.media:
            if (primero or M.primer[t]) and c.caja > 10: c.compras.append((w, c.caja, 0., "Compra del mes"))
            return
        if not (primero or M.primer[t]): return
        if M.cl[t, w] > M.ma200[t, w]:
            if c.caja > 50: c.compras.append((w, c.caja - 1, 1., "El fondo mundial va hacia arriba"))
        else:
            for p in c.pos: c.ventas.append((p, 1., "El fondo mundial va hacia abajo"))


class Impulso:
    """Una vez al mes: tener las `n` que más han subido, si van hacia arriba. Se vende la que sale del grupo `margen`."""
    junta = True; stop0 = 0
    def __init__(s, nombre, fondos=False, n=3, margen=5): s.nombre, s.fondos, s.n, s.margen = nombre, fondos, n, margen
    def lista(s, M, t):
        u, mo = (M.ifon, M.mom12) if s.fondos else (M.iacc, M.mom)
        v = [i for i in u if np.isfinite(mo[t, i]) and mo[t, i] > 0 and M.loc[t, i] > M.ma200[t, i]]
        return sorted(v, key=lambda i: -mo[t, i])
    def decidir(s, c, t, primero):
        M = c.M
        if not (primero or M.primer[t]): return
        L = s.lista(M, t); caja = c.caja; quedan = []
        for p in c.pos:
            if p.i in L[:s.margen]: quedan.append(p)
            else:
                c.ventas.append((p, 1., "Ha perdido fuerza")); caja += p.n * M.cl[t, p.i] * .985 - 1
        tengo = [p.i for p in quedan]
        nuevas = [i for i in L if i not in tengo][:s.n - len(tengo)]
        if nuevas:
            obj = (caja + sum(p.n * M.cl[t, p.i] for p in quedan)) / s.n
            for i in nuevas:
                imp = min(max(obj, 190.), caja - 1)
                if imp < 90: break
                c.compras.append((i, imp, 1., "De las que más han subido en el último año")); caja -= imp + 1
        elif quedan and caja > 150:
            p = min(quedan, key=lambda p: p.n * M.cl[t, p.i])
            c.compras.append((p.i, caja - 1, 1., "Sigue fuerte: se refuerza"))


def actuales():
    return [Señal("Stop fijo", objetivo=.10), Señal("Stop que sube", sube=.07), Señal("Venta por partes", sube=.07, mitad=.10),
            Señal("Límite de tiempo", objetivo=.10, dias=10), Mantener(), Señal("Comprar en caídas", stop0=.08, objetivo=.05, dias=10, mercado=False, caidas=True),
            Señal("Sin filtro de mercado", objetivo=.10, mercado=False), Señal("Sin filtro de volumen", objetivo=.10, volumen=False)]


def nuevas():
    return [Impulso("Las 3 más fuertes"), Impulso("El fondo más fuerte", fondos=True, n=1, margen=2),
            Indice("Mundo con freno", media=True),
            Señal("Tendencia con aire", stop0=.20, sube=.20, volumen=False, rsimax=100, minimo=200., parte=1 / 3, maxpos=3)]


def referencias():
    return [Indice("Fondo mundial"), Indice("Fondo S&P 500", fondo="SXR8.DE"), Mantener("Todas a partes iguales", todas=True)]


# Laboratorio: combinaciones que se pueden elegir en la app
LAB = dict(stop=[5, 10, 20], venta=["10", "25", "sube"], mercado=[1, 0], importe=[50, 200])


def laboratorio():
    for st in LAB["stop"]:
        for ve in LAB["venta"]:
            for me in LAB["mercado"]:
                for im in LAB["importe"]:
                    yield f"{st}|{ve}|{me}|{im}", Señal("lab", stop0=st / 100, objetivo=None if ve == "sube" else int(ve) / 100, sube=st / 100 if ve == "sube" else None,
                                                       mercado=bool(me), volumen=False, minimo=float(im), parte=.2 if im == 50 else 1 / 3, maxpos=5 if im == 50 else 3)
