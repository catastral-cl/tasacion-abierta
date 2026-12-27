"""Red neuronal como techo de caja negra para casas (pedido de Cris, 26-12): ¿gana a la grilla si el modelo elige solo las variables y
aprende contra qué comparar?

Tres modelos sobre `td_hed_casa` (entrenamiento, dataset limpio con avalúo), evaluados en los MISMOS sujetos (`td_hed_casa_sujetos`):
  red_mlp_casa          perceptrón multicapa con embeddings de villa (AH), comuna, región y material + atributos numéricos (terreno,
                        construcción, edad, calidad, nueva, trimestre, lat, lon) + avalúo y valor AH.
  red_mlp_casa_sin_av   lo mismo sin avalúo ni valor AH.
  red_vecinos_casa      «aprende contra qué comparar»: para cada casa, las 20 ventas anteriores más cercanas; una red calcula el peso de
                        cada vecina (atención) a partir de la diferencia de atributos, la distancia y el tiempo transcurrido, y otra red
                        el ajuste a aplicarle; la tasación es la suma ponderada de los precios ajustados más un término propio. Sin avalúo.
Pérdida Huber sobre ln precio; Adam; parada temprana con 10 % de validación. Rango = cuantiles p10–p90 del residuo de validación por
segmento. Semilla fija. PyTorch en CPU.
"""
import argparse, sys, time, pathlib, numpy as np, pandas as pd, duckdb, torch, torch.nn as nn
from scipy.spatial import cKDTree
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backtest")); import arnes
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--epocas", type=int, default=40); ap.add_argument("--k", type=int, default=20); a = ap.parse_args()
t0 = time.time(); log = lambda m: print(f"[{time.time() - t0:7.1f}s] {m}", flush=True)
torch.manual_seed(20261226); np.random.seed(20261226); torch.set_num_threads(12)
con = duckdb.connect(a.out)
tr = con.execute("select * from td_hed_casa where not es_prueba and lat is not null order by fecha").fetchdf().reset_index(drop=True)
su = con.execute("select * from td_hed_casa_sujetos").fetchdf()
log(f"entrenamiento {len(tr):,} · sujetos {len(su):,}")
nah = tr.groupby(["sm1", "ah"]).size()
def villa(d): return [f"{s}|{h}" if nah.get((s, h), 0) >= 20 else s for s, h in zip(d.sm1, d.ah)]
tr["villa"] = villa(tr); su["villa"] = villa(su)
VOC = {c: {v: i + 1 for i, v in enumerate(sorted(tr[c].astype(str).unique()))} for c in ["villa", "sm1", "region", "mat1"]}  # 0 = desconocido
NUM_SIN = ["lter", "lcon", "edad", "edad2", "cal", "nueva", "t", "lat", "lon"]; NUM_CON = NUM_SIN + ["lav", "lah"]
def numericas(d):
    return pd.DataFrame({"lter": d.lter, "lcon": d.lcon, "edad": d.edad / 10, "edad2": (d.edad / 10) ** 2, "cal": d.cal1.astype(float), "nueva": d.es_primera_venta_nueva.astype(float),
                         "t": d.tq / 4, "lat": d.lat, "lon": d.lon, "lav": d.lav, "lah": d.lah}, index=d.index)
Ntr = numericas(tr); mu, sd = Ntr.mean(), Ntr.std().replace(0, 1)
def tensores(d, cols):
    X = torch.tensor(((numericas(d)[cols] - mu[cols]) / sd[cols]).values, dtype=torch.float32)
    C = torch.tensor(np.column_stack([d[c].astype(str).map(VOC[c]).fillna(0).astype(int).values for c in VOC]), dtype=torch.long)
    return X, C
y_all = torch.tensor(tr.luf.values, dtype=torch.float32); ymu, ysd = float(y_all.mean()), float(y_all.std())
n = len(tr); perm = np.random.permutation(n); iv = perm[: n // 10]; it = perm[n // 10:]

class MLP(nn.Module):
    def __init__(s, n_num):
        super().__init__()
        s.emb = nn.ModuleList([nn.Embedding(len(VOC[c]) + 1, dim) for c, dim in zip(VOC, [16, 8, 4, 3])])
        s.red = nn.Sequential(nn.Linear(n_num + 31, 256), nn.ReLU(), nn.Dropout(0.1), nn.Linear(256, 128), nn.ReLU(), nn.Linear(128, 64), nn.ReLU(), nn.Linear(64, 1))
    def forward(s, X, C): return s.red(torch.cat([X] + [e(C[:, j]) for j, e in enumerate(s.emb)], 1)).squeeze(1)

def entrenar(modelo, lotes_fn, nombre):
    opt = torch.optim.Adam(modelo.parameters(), lr=2e-3, weight_decay=1e-5); sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epocas)
    mejor, paciencia, mejor_estado = 9e9, 0, None
    for ep in range(a.epocas):
        modelo.train(); np.random.shuffle(it)
        for lote in np.array_split(it, max(1, len(it) // 1024)):
            opt.zero_grad(); pred, yv = lotes_fn(modelo, lote); loss = nn.functional.huber_loss(pred, (yv - ymu) / ysd, delta=1.0); loss.backward(); opt.step()
        sched.step(); modelo.eval()
        with torch.no_grad(): pv, yv = lotes_fn(modelo, iv); val = float(nn.functional.l1_loss(pv * ysd + ymu, yv))
        if val < mejor - 1e-4: mejor, paciencia, mejor_estado = val, 0, {k: v.clone() for k, v in modelo.state_dict().items()}
        else: paciencia += 1
        if paciencia >= 6: break
    modelo.load_state_dict(mejor_estado); modelo.eval(); log(f"{nombre}: {ep + 1} épocas, error abs medio de validación {mejor:.4f} ln")
    return modelo

def evaluar_red(nombre, predecir):
    with torch.no_grad(): rv = (y_all[iv] - (predecir(iv) * ysd + ymu)).numpy()
    seg = tr.segmento.values[iv]; q = {s: np.quantile(rv[seg == s], [.10, .90]) for s in np.unique(seg)}
    def tasar(s):
        p = float(predecir_sujeto(predecir, s)) * ysd + ymu; lo, hi = q.get(s.segmento, (np.quantile(rv, .1), np.quantile(rv, .9)))
        return float(np.exp(p)), float(np.exp(p + lo)), float(np.exp(p + hi)), 0
    arnes.evaluar(con, nombre, tasar, log, sujetos="td_hed_casa_sujetos")
    for r in arnes.metricas(con, nombre): print(" ", r)

# ── MLP con y sin avalúo ───────────────────────────────────────────────────────────────────────────────────────────────
for nombre, cols in [("red_mlp_casa", NUM_CON), ("red_mlp_casa_sin_av", NUM_SIN)]:
    Xtr, Ctr = tensores(tr, cols); m = MLP(len(cols))
    m = entrenar(m, lambda mod, idx: (mod(Xtr[idx], Ctr[idx]), y_all[idx]), nombre)
    Xsu, Csu = tensores(su, cols); su_idx = {int(i): j for j, i in enumerate(su.id)}
    def predecir_sujeto(pred, s, m=m, Xsu=Xsu, Csu=Csu, su_idx=su_idx):
        j = su_idx[int(s.id)]; 
        with torch.no_grad(): return m(Xsu[j:j + 1], Csu[j:j + 1])[0]
    evaluar_red(nombre, lambda idx, m=m: m(Xtr[idx], Ctr[idx]))

# ── red de vecinos con atención (sin avalúo) ───────────────────────────────────────────────────────────────────────────
R = 6371000.0
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon); return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]) * R
P = xyz(tr.lat.values, tr.lon.values); arbol = cKDTree(P); K = a.k
def vecinos(lat, lon, fecha, excluir=None):
    """índices de las K ventas de entrenamiento anteriores más cercanas (busca 4K y filtra por fecha); rellena con -1"""
    d, i = arbol.query(xyz(np.array([lat]), np.array([lon]))[0], k=4 * K)
    ok = [j for j in i if j < n and tr.fecha.values[j] < fecha and j != excluir][:K]
    return ok + [-1] * (K - len(ok))
log("armando vecinos de entrenamiento…")
fechas = tr.fecha.values
V = np.full((n, K), -1, dtype=np.int64)
D, I = arbol.query(P, k=4 * K + 1)
for r in range(n):
    ok = [j for j in I[r] if j != r and fechas[j] < fechas[r]][:K]; V[r, :len(ok)] = ok
log(f"vecinos listos: mediana de vecinos válidos {np.median((V >= 0).sum(1)):.0f} de {K}")
Xs, Cs = tensores(tr, NUM_SIN); luf = y_all
def paquete(idx, Xq, Cq, Vq):
    """tensores del lote: propios (X, C) y de sus vecinos (dif. de atributos, dist, Δt, ln precio, máscara)"""
    v = torch.tensor(Vq[idx]); mask = v >= 0; vv = v.clamp(min=0)
    Xn = Xs[vv]; dX = Xq[idx].unsqueeze(1) - Xn                      # (B, K, F)
    Pq = torch.tensor(P[idx] if Xq is Xs else Pq_su[idx], dtype=torch.float32); Pn = torch.tensor(P[vv.numpy()], dtype=torch.float32)
    dist = (Pq.unsqueeze(1) - Pn).norm(dim=2, keepdim=True) / 1000.0   # km
    feats = torch.cat([dX, dist, Xn], 2)                                 # diferencias + distancia + atributos del vecino
    return Xq[idx], Cq[idx], feats, luf[vv], mask
class Vecinos(nn.Module):
    def __init__(s, F):
        super().__init__()
        s.emb = nn.ModuleList([nn.Embedding(len(VOC[c]) + 1, dim) for c, dim in zip(VOC, [16, 8, 4, 3])])
        s.peso = nn.Sequential(nn.Linear(2 * F + 1, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        s.ajuste = nn.Sequential(nn.Linear(2 * F + 1, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        s.propio = nn.Sequential(nn.Linear(F + 31, 64), nn.ReLU(), nn.Linear(64, 1))
    def forward(s, X, C, feats, lufn, mask):
        sc = s.peso(feats).squeeze(2).masked_fill(~mask, -1e9); w = torch.softmax(sc, 1) * mask.any(1, keepdim=True)
        comp = (w * (lufn + s.ajuste(feats).squeeze(2))).sum(1)         # mediana ponderada aprendida de precios ajustados (en ln, estandarizado abajo)
        prop = s.propio(torch.cat([X] + [e(C[:, j]) for j, e in enumerate(s.emb)], 1)).squeeze(1)
        return (comp - ymu) / ysd * mask.any(1) + prop
F = len(NUM_SIN); mv = Vecinos(F)
mv = entrenar(mv, lambda mod, idx: (mod(*paquete(idx, Xs, Cs, V)), y_all[idx]), "red_vecinos_casa")
Xsu, Csu = tensores(su, NUM_SIN); Pq_su = xyz(su.lat.values, su.lon.values)
Vsu = np.array([vecinos(s.lat, s.lon, s.fecha) for s in su.itertuples()]); su_idx = {int(i): j for j, i in enumerate(su.id)}
def predecir_sujeto(pred, s):
    j = su_idx[int(s.id)]
    with torch.no_grad(): return mv(*paquete(np.array([j]), Xsu, Csu, Vsu))[0]
evaluar_red("red_vecinos_casa", lambda idx: mv(*paquete(idx, Xs, Cs, V)))
log("listo")
