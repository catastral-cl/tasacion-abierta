"""Tasador público por rol, «a hoy», sobre la base compacta de `etl/build_tasacion_publica.py`. Misma fórmula que `metodos/tasar_rol.py`
(que es la referencia sobre la base de investigación): casas por grilla de comparables, deptos por ancla fiscal publicada, y la
oferta publicada como insumo declarado. Carga los modelos y los pools una vez; `tasar(comuna, manzana, predio)` responde al instante.
Uso suelto (para comprobar contra tasar_rol.py):  python3 metodos/tasador.py --db <compacta.duckdb> --roles <csv> --salida <csv>"""
import numpy as np, pandas as pd, duckdb
from scipy.spatial import cKDTree
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
COLS = ["lter", "lcon", "edad", "edad2", "cal", "mat_E", "mat_B", "mat_F", "mat_C", "mat_G", "nueva"]
def X_de(d):
    X = pd.DataFrame({"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10.0, "edad2": (d.edad / 10.0) ** 2, "cal": d.cal1.astype(float)}, index=d.index)
    for m in ["E", "B", "F", "C", "G"]: X[f"mat_{m}"] = (d.mat1 == m).astype(float)
    X["nueva"] = d.nueva.astype(float); return X[COLS]

class Tasador:
    def __init__(self, con, hoy=None, meses=36, v_max=1.0, lam_eco_regiones=30, con_oferta=True):
        self.con = con; self.hoy = pd.Timestamp(hoy or pd.Timestamp.today().date()); hoy = self.hoy; self.tq_hoy = (hoy.year - 2018) * 4 + hoy.quarter - 1; self.v_max = v_max
        self.uf_clp, self.uf_fecha = con.execute(f"select uf_clp, fecha from tf_uf_dia where fecha <= date '{hoy.date()}' order by fecha desc limit 1").fetchone()
        self.IDX = {(g, s, t): v for g, t, s, v in con.execute("select geo, t, segmento, indice from vr_indice").fetchall()}
        bz = con.execute("select region, variable, beta from tm_sinav_casa_beta_limpio_lasso").fetchdf()
        self.betas = {reg: np.array([g.set_index("variable").beta.get(c, 0.0) for c in COLS]) for reg, g in bz.groupby("region")}
        self.rango = {(z, s): (q10, q90) for z, s, q10, q90 in con.execute("select zona, segmento, q10_escalado, q90_escalado from tm_grilla_casa_rango_limpio_lasso").fetchall()}
        self.pool = con.execute(f"""select h.fecha, h.uf, h.lcon, h.lter, h.edad, h.cal1, h.mat1, h.nueva, h.lat, h.lon, h.tq, h.region, h.comuna, h.manzana, h.predio, r.direccion_sii direccion
                                    from td_hed_casa h left join tp_rol r using (comuna, manzana, predio)
                                    where h.fecha < date '{hoy.date()}' and h.fecha >= date '{hoy.date()}' - interval '{meses} months'""").fetchdf()
        self.tree = cKDTree(xyz(self.pool.lat.values, self.pool.lon.values))
        modelo = lambda t: {k: v for k, *v in con.execute(f"select clave, a, b, c, m_lav, m_x, q10, q90, n from {t}").fetchall()}
        self.m_tramo, self.m_pen, self.m_base = modelo("tm_ancla_depto_tramo"), modelo(f"tm_ancla_depto_tramo_pen{lam_eco_regiones}"), modelo("tm_ancla_depto_base")
        self.cortes = {k: (c1, c2) for k, c1, c2 in con.execute("select reg_modelo, corte1, corte2 from tm_depto_tramo_cortes").fetchall()}
        self.sm2_ok = {x[0] for x in con.execute("select sm2 from td_ancla_depto where segmento = 'economico' and not es_prueba and sm2 is not null group by 1 having count(*) >= 30").fetchall()}
        dv = con.execute(f"select d.comuna, d.manzana, d.predio, d.fecha, d.uf, d.con, d.region, d.bc_comuna, d.bc_manzana, d.bc_predio, d.lat, d.lon, r.direccion_sii direccion from td_ancla_depto d left join tp_rol r using (comuna, manzana, predio) where d.fecha < date '{hoy.date()}' and d.con > 0").fetchdf()
        dv["tq"] = (dv.fecha.dt.year - 2018) * 4 + dv.fecha.dt.quarter - 1
        dv["lpm"] = np.log(dv.uf / dv.con) - np.log([self.indice(g, t, "H_copropiedad") for g, t in zip(dv.region, dv.tq)])
        dv["rol"] = dv.comuna.astype(str) + "-" + dv.manzana.astype(str) + "-" + dv.predio.astype(str); dv["edif"] = dv.bc_comuna.astype(str) + "-" + dv.bc_manzana.astype(str) + "-" + dv.bc_predio.astype(str)
        self.dv = dv; self.por_edif = dv.groupby("edif").indices; self.dvg = dv[dv.lat.notna()].reset_index(drop=True); self.tree_d = cKDTree(xyz(self.dvg.lat.values, self.dvg.lon.values))
        self.OF = {}; self.AV = {}; self.TREE = {}
        if con_oferta:
            av = con.execute(f"select id, tipo, prim, ult, pedido, m2, lat, lon from tp_avisos where prim <= date '{hoy.date()}'").fetchdf()
            av["lpm"] = np.log(av.pedido / av.m2); av["tipo"] = av.tipo.map({"casa": "casa", "departamento": "depto"}); av["ult"] = pd.to_datetime(av.ult)
            self.AV = {t: g.reset_index(drop=True) for t, g in av.groupby("tipo")}; self.TREE = {t: cKDTree(xyz(g.lat.values, g.lon.values)) for t, g in self.AV.items()}
            self.OF = {(t, z, sg): (dl, k, dp, v) for t, z, sg, dl, k, dp, v in con.execute("select tipo, zona, segmento, delta_ln, k, delta_propio_ln, v_propio from tm_oferta_insumo").fetchall()}
        self.err = {(t, z, s): (ef, eo, n) for t, z, s, ef, eo, n in con.execute("select tipo, zona, segmento, err_formula, err_con_oferta, n from tm_error_celda").fetchall()}
        self.meta = dict(con.execute("select clave, valor from tp_meta").fetchall())
        self.n_avisos = int(sum(len(g) for g in self.AV.values()))
    def indice(self, region, t, seg):
        for g in (region, "CL"):
            for tt in range(t, -1, -1):
                if (g, seg, tt) in self.IDX: return self.IDX[(g, seg, tt)]
        return 100.0
    def atributos(self, comuna, manzana, predio):
        """Fila con los atributos derivados (misma preparación que tasar_rol.py) o None si el rol no es casa ni depto."""
        d = self.con.execute("select * from tp_rol where comuna = ? and manzana = ? and predio = ?", [comuna, manzana, predio]).fetchdf()
        if d.empty: return None
        hoy = self.hoy; d["zona"] = np.where(d.region == "RM", "RM", "regiones"); d["av_uf"] = d.av_clp / self.uf_clp
        d["segmento"] = np.where(d.av_uf < 700, "economico", "general"); d["reg_modelo"] = d.region + "|" + d.segmento
        d["edad"] = np.minimum(hoy.year - d.anio.fillna(hoy.year), 100).astype(float); d["nueva"] = (d.edad <= 2)
        d["lcon"] = np.log(d.con.where(d.con > 0)); d["lter"] = np.log(d.ter.where(d.ter > 0)); d["tq"] = self.tq_hoy; d["fecha"] = hoy
        return next(d.itertuples(index=False))
    def grilla(self, s):
        b = self.betas.get(s.region)
        if b is None or not np.isfinite(s.lcon) or not np.isfinite(s.lter) or pd.isna(s.lat): return None
        xs = X_de(pd.DataFrame([s._asdict()])).values[0]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]; pool = self.pool; c = pool.iloc[[]]
        n_radio = 0; n_propio = 0
        for radio in (500.0, 1000.0, 2000.0):
            i = self.tree.query_ball_point(p0, r=radio)
            if not i: continue
            c = pool.iloc[i]; n_radio = len(c); propio = (c.comuna == s.comuna) & (c.manzana == s.manzana) & (c.predio == s.predio); n_propio = int(propio.sum())
            c = c[~propio & ((c.lcon - s.lcon).abs() <= 0.5) & ((c.lter - s.lter).abs() <= 0.7)]
            if len(c) >= 8 or radio == 2000.0: break
        self.ultimo_embudo = dict(radio_m=int(radio), en_radio=n_radio, ventas_propias=n_propio, por_tamano=n_radio - n_propio - len(c), ajuste_excesivo=0, peso_bajo=0, usados=0, lista=[])
        if len(c) < 3: return None
        aj = (xs - X_de(c).values) @ b; aj[np.abs(aj) > 1.5] = np.nan
        it = np.array([self.indice(s.region, self.tq_hoy, "H_sin_copropiedad") / self.indice(s.region, t, "H_sin_copropiedad") for t in c.tq]); padj = np.log(c.uf.values) + aj + np.log(it)
        d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
        w = np.exp(-0.5 * (d / 400.0) ** 2) * np.exp(-0.5 * (np.nan_to_num(aj, nan=9) / 0.25) ** 2); w[~np.isfinite(padj)] = 0
        if w.sum() <= 0: return None
        o = np.argsort(padj); cw = np.cumsum(w[o]) / w.sum(); med = padj[o][np.searchsorted(cw, 0.5)]; lo = padj[o][np.searchsorted(cw, 0.25)]; hi = padj[o][np.searchsorted(cw, 0.75)]
        q = self.rango.get((s.zona, s.segmento), (lo - med, hi - med)); disp = max(hi - lo, 0.05)
        if (s.zona, s.segmento) in self.rango: lo, hi = med + q[0] * disp, med + q[1] * disp
        usa = w > 0.05 * w.max(); e = self.ultimo_embudo; e.update(ajuste_excesivo=int(np.isnan(aj).sum()), peso_bajo=int((~usa & np.isfinite(padj)).sum()), usados=int(usa.sum()))
        o2 = np.argsort(-w); e["lista"] = [dict(fecha=str(c.fecha.values[k])[:10], direccion=c.direccion.values[k], comuna=int(c.comuna.values[k]), rol=f"{int(c.manzana.values[k])}-{int(c.predio.values[k])}",
                                            con=float(np.exp(c.lcon.values[k])), ter=float(np.exp(c.lter.values[k])), anio=int(hoy_anio(self.hoy) - c.edad.values[k]) if np.isfinite(c.edad.values[k]) else None,
                                            uf=float(c.uf.values[k]), uf_hoy=float(np.exp(padj[k])), dist_m=int(d[k]), peso=float(w[k] / w.max())) for k in o2 if usa[k]][:40]
        return float(np.exp(med)), float(np.exp(lo)), float(np.exp(hi)), int(usa.sum())
    def p_int(self, s):
        rol = f"{s.comuna}-{s.manzana}-{s.predio}"; edif = f"{s.bc_comuna}-{s.bc_manzana}-{s.bc_predio}"; dv = self.dv
        g = dv.iloc[self.por_edif.get(edif, [])] if pd.notna(s.bc_comuna) else dv.iloc[[]]
        g = g[(g.rol != rol) & ((g.tq - self.tq_hoy).abs() <= 12)]
        if len(g) >= 3: self.ultimo_embudo = self._lista_depto(g, "edificio"); return float(np.median(g.lpm)), len(g)
        self.ultimo_embudo = dict(fuente="edificio", usados=0, lista=[])
        if pd.isna(s.lat): return None, 0
        j = self.tree_d.query_ball_point(xyz(np.array([s.lat]), np.array([s.lon]))[0], r=300.0)
        g = self.dvg.iloc[j]; g = g[(g.rol != rol) & ((g.tq - self.tq_hoy).abs() <= 12)]
        if len(g) >= 5: self.ultimo_embudo = self._lista_depto(g, "300 m"); return float(np.median(g.lpm)), len(g)
        self.ultimo_embudo = dict(fuente="300 m", usados=len(g), lista=[]); return None, 0
    def _lista_depto(self, g, fuente):
        g = g.sort_values("fecha", ascending=False)
        return dict(fuente=fuente, usados=len(g), uf_m2_mediano_hoy=float(np.exp(np.median(g.lpm)) * self.indice(g.region.values[0], self.tq_hoy, "H_copropiedad")),
                    lista=[dict(fecha=str(r.fecha)[:10], direccion=r.direccion, comuna=int(r.comuna), rol=f"{int(r.manzana)}-{int(r.predio)}", con=float(r.con), uf=float(r.uf), uf_m2=float(r.uf / r.con),
                                uf_m2_hoy=float(np.exp(r.lpm) * self.indice(r.region, self.tq_hoy, "H_copropiedad"))) for r in g.head(40).itertuples()])
    def ancla(self, s):
        if not (s.av_uf > 0): return None
        sm = s.segmento + "|" + (s.sm2 if s.segmento == "economico" and s.sm2 in self.sm2_ok else (s.sm1 or ""))
        lp, n_int = self.p_int(s); tramo = None
        if lp is not None and s.reg_modelo in self.cortes:
            x = lp + np.log(self.indice(s.region, self.tq_hoy, "H_copropiedad")); c1, c2 = self.cortes[s.reg_modelo]; tramo = "t1_bajo" if x <= c1 else ("t2_medio" if x <= c2 else "t3_alto")
        usa_pen = (s.zona == "regiones" and s.segmento == "economico")
        m = (self.m_pen if usa_pen else self.m_tramo).get(str((sm, tramo))) if tramo else None
        if m is None: m = self.m_base.get(sm)
        if m is None: return None
        a0, b1, c1_, mlav, mx, q10, q90, n = m
        lr = a0 + b1 * (np.log(s.av_uf) - mlav) + c1_ * (float(s.nueva) - mx)
        return float(s.av_uf * np.exp(lr)), float(s.av_uf * np.exp(lr + q10)), float(s.av_uf * np.exp(lr + q90)), int(n), tramo, n_int
    def con_oferta(self, s, lf):
        prm = self.OF.get((s.tipo, s.zona, s.segmento)); hoy = self.hoy
        if prm is None or s.tipo not in self.AV or pd.isna(s.lat) or not (s.con > 0): return None
        dl, k, dp, v = prm; g = self.AV[s.tipo]; p0 = xyz(np.array([s.lat]), np.array([s.lon]))[0]
        j = self.TREE[s.tipo].query_ball_point(p0, r=300.0); lc = lf; n_av = 0; pedido = None; self.ultima_oferta = dict(n_avisos=0, pedido_m2_mediano=None, descuento_pct=float(100 * (1 - np.exp(-dl))), peso=0.0)
        if j:
            c = g.iloc[j]; d = np.linalg.norm(xyz(c.lat.values, c.lon.values) - p0, axis=1)
            vec = (c.ult >= hoy - pd.Timedelta(days=365)) & (c.m2 >= 0.8 * s.con) & (c.m2 <= 1.25 * s.con)
            if vec.any():
                cc = c[vec]; dd = d[vec.values]; w = np.exp(-0.5 * (dd / 150.0) ** 2) * np.exp(-0.5 * (np.log(cc.m2.values / s.con) / 0.15) ** 2)
                o = np.argsort(cc.lpm.values); cw = np.cumsum(w[o]) / w.sum(); med = cc.lpm.values[o][np.searchsorted(cw, 0.5)]
                lo = med + np.log(s.con) - dl; ww = w.sum() / (w.sum() + k); lc = (1 - ww) * lf + ww * lo; n_av = len(cc)
                self.ultima_oferta.update(n_avisos=n_av, pedido_m2_mediano=float(np.exp(med)), peso=float(ww), m2_min=float(cc.m2.min()), m2_max=float(cc.m2.max()))
            prop = (d <= 40.0) & (c.ult >= hoy - pd.Timedelta(days=120)).values & (c.m2 >= 0.9 * s.con).values & (c.m2 <= 1.1 * s.con).values
            if prop.any() and dp is not None and v is not None:
                i = np.argmin(np.where(prop, d, np.inf)); pedido = float(c.pedido.values[i]); vv = min(v, self.v_max)
                lc = (1 - vv) * lc + vv * (np.log(pedido) - dp); self.ultima_oferta.update(pedido_propio_uf=pedido, descuento_propio_pct=float(100 * (1 - np.exp(-dp))), peso_propio=float(vv))
        return float(lc), n_av, pedido
    def tasar(self, comuna, manzana, predio):
        """Resultado completo o None si el rol no es tasable (no es casa ni depto). Todo lo que no se puede, se declara con `motivo`."""
        s = self.atributos(comuna, manzana, predio)
        if s is None: return None
        f = dict(est_uf=None, lo_uf=None, hi_uf=None, n_comparables=None, metodo="grilla_casa" if s.tipo == "casa" else "ancla_depto_pub", tramo=None, n_pint=None, motivo=None)
        self.ultimo_embudo = None; self.ultima_oferta = None
        if s.tipo == "casa":
            g = self.grilla(s)
            if g: f.update(est_uf=g[0], lo_uf=g[1], hi_uf=g[2], n_comparables=g[3])
            else: f["motivo"] = "sin superficie o ubicación" if not (s.con > 0 and s.ter > 0 and pd.notna(s.lat)) else "sin comparables suficientes a 2 km"
        else:
            g = self.ancla(s)
            if g: f.update(est_uf=g[0], lo_uf=g[1], hi_uf=g[2], n_comparables=g[3], tramo=g[4], n_pint=g[5])
            else: f["motivo"] = "sin avalúo fiscal" if not (s.av_uf > 0) else "sin modelo para este submercado"
        o = self.con_oferta(s, np.log(f["est_uf"])) if (self.OF and f["est_uf"]) else None
        ef, eo, n_err = self.err.get((s.tipo, s.zona, s.segmento), (None, None, None))
        return dict(comuna=int(s.comuna), manzana=int(s.manzana), predio=int(s.predio), tipo=s.tipo, zona=s.zona, segmento=s.segmento, region=s.region,
                    direccion_sii=s.direccion_sii, nombre_comuna=s.nombre_comuna, con=_f(s.con), ter=_f(s.ter), anio=_i(s.anio), mat1=s.mat1, cal1=_i(s.cal1), av_uf=_f(s.av_uf),
                    sm1=s.sm1, lat=_f(s.lat), lon=_f(s.lon), **f,
                    est_con_oferta_uf=float(np.exp(o[0])) if o else None, n_avisos_vecinos=o[1] if o else 0, pedido_propio_uf=o[2] if o else None,
                    err_formula_pct=ef, err_con_oferta_pct=eo, n_error=n_err, fecha_tasacion=str(self.hoy.date()), uf_clp=float(self.uf_clp),
                    comparables=self.ultimo_embudo, oferta=self.ultima_oferta)
def hoy_anio(h): return h.year
def _f(x): return None if x is None or pd.isna(x) else float(x)
def _i(x): return None if x is None or pd.isna(x) else int(x)

if __name__ == "__main__":
    import argparse, time
    ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); ap.add_argument("--roles", required=True); ap.add_argument("--salida", required=True); ap.add_argument("--fecha", default=None)
    a = ap.parse_args(); t0 = time.time(); con = duckdb.connect(a.db, read_only=True); T = Tasador(con, a.fecha); print(f"[{time.time()-t0:5.1f}s] cargado · UF {T.uf_clp:,.0f} ({T.uf_fecha}) · pool casas {len(T.pool):,} · deptos {len(T.dv):,} · avisos {T.n_avisos:,}")
    roles = pd.read_csv(a.roles); out = [T.tasar(int(r.comuna), int(r.manzana), int(r.predio)) or dict(comuna=r.comuna, manzana=r.manzana, predio=r.predio) for r in roles.itertuples()]
    out = pd.DataFrame(out).drop(columns=["comparables", "oferta"], errors="ignore"); out.to_csv(a.salida, index=False); print(f"[{time.time()-t0:5.1f}s] tasados {int(out.est_uf.notna().sum())} de {len(out)} → {a.salida}")
