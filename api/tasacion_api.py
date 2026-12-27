#!/usr/bin/env python3
"""API de Tasación abierta (lab.catastral.cl/api/tasacion). Solo lectura sobre la base compacta; no hay personas en la base.

  GET /api/tasacion/rol/{comuna}/{manzana}/{predio}   dos cifras para un rol: fórmula pura y con oferta publicada, cada una con su error medido
  GET /api/tasacion/meta                               fecha de corte, tamaños de los pools, error por celda, registro prospectivo
  GET /api/tasacion/salud
La búsqueda de roles por dirección la hace la API de la ficha (/api/ficha/buscar), en el mismo servidor."""
import argparse, datetime, ipaddress, json, math, os, sys, threading, zoneinfo
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
import duckdb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tasador import Tasador

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True); ap.add_argument("--puerto", type=int, default=8655); ap.add_argument("--hilos", type=int, default=2)
ap.add_argument("--cuota", type=int, default=30, help="tasaciones gratuitas por IP y día (hora de Santiago); 0 = sin cuota")
args, _ = ap.parse_known_args()
con = duckdb.connect(args.db, read_only=True); con.execute(f"set threads={args.hilos}; set memory_limit='2GB'")
T = Tasador(con); lock = threading.Lock()
ERR = [dict(tipo=t, zona=z, segmento=s, ventana=v, n=n, err_formula_pct=ef, err_con_oferta_pct=eo, fecha_corrida=str(f)) for t, z, s, v, n, ef, eo, f in
       con.execute("select tipo, zona, segmento, ventana, n, err_formula, err_con_oferta, fecha_corrida from tm_error_celda order by 1, 2, 3").fetchall()]
app = FastAPI(title="Tasación abierta · catastral.cl", docs_url=None, redoc_url=None, openapi_url=None)

SANTIAGO = zoneinfo.ZoneInfo("America/Santiago")
ALTERNATIVAS = [dict(texto="licencia académica gratuita", url="https://catastral.cl/academico"), dict(texto="un plan de la plataforma", url="https://catastral.cl/precios")]
_cuotas = {}; _cuota_lock = threading.Lock()
def cuota(req: Request, tope: int):
    if not tope: return None
    ip = (req.headers.get("x-real-ip") or (req.client.host if req.client else "?")).strip()
    try:
        a = ipaddress.ip_address(ip)
        if a.version == 6: ip = str(ipaddress.ip_network(f"{ip}/64", strict=False))
    except ValueError: pass
    hoy = datetime.datetime.now(SANTIAGO).date().isoformat()
    with _cuota_lock:
        for k in [k for k in _cuotas if k[0] != hoy]: del _cuotas[k]
        n = _cuotas.get((hoy, ip), 0) + 1; _cuotas[(hoy, ip)] = n
    if n > tope:
        raise HTTPException(429, dict(mensaje=f"Llegaste a las {tope} tasaciones gratuitas de hoy desde esta conexión. El espacio abierto es para consultar predios de a uno; "
                                              "si necesitas tasaciones en volumen tienes estas vías:", alternativas=ALTERNATIVAS, cuota=dict(dia=tope, usadas=n - 1)))
    return dict(dia=tope, usadas=n)
def J(obj, max_age=300):
    def enc(o):
        if hasattr(o, "isoformat"): return o.isoformat()
        if isinstance(o, float) and (math.isnan(o) or math.isinf(o)): return None
        return str(o)
    s = json.dumps(obj, default=enc, ensure_ascii=False, allow_nan=False) if _sin_nan(obj) else json.dumps(_limpia(obj), default=enc, ensure_ascii=False)
    return Response(s, media_type="application/json", headers={"Cache-Control": f"public, max-age={max_age}"})
def _sin_nan(o):
    try: json.dumps(o, default=str, allow_nan=False); return True
    except ValueError: return False
def _limpia(o):
    if isinstance(o, dict): return {k: _limpia(v) for k, v in o.items()}
    if isinstance(o, list): return [_limpia(v) for v in o]
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)): return None
    return o

@app.get("/api/tasacion/salud")
def salud(): return J(dict(ok=True, fecha_corte=T.meta.get("fecha_corte"), uf=T.uf_clp, uf_fecha=str(T.uf_fecha), pool_casas=len(T.pool), ventas_deptos=len(T.dv), avisos=T.n_avisos), 60)

@app.get("/api/tasacion/meta")
def meta(): return J(dict(meta=T.meta, uf=T.uf_clp, uf_fecha=str(T.uf_fecha), errores=ERR, cuota_dia=args.cuota), 3600)

@app.get("/api/tasacion/rol/{comuna}/{manzana}/{predio}")
def tasar(req: Request, comuna: int, manzana: int, predio: int):
    with lock: r = T.tasar(comuna, manzana, predio)
    if r is None:
        existe = con.execute("select 1 limit 0").fetchall() is not None
        raise HTTPException(404, dict(mensaje="Este rol no es una casa ni un departamento según el catastro, o no está en la base: el tasador solo cubre esos dos tipos."))
    c = cuota(req, args.cuota)
    predio_ = dict(comuna=r["comuna"], manzana=r["manzana"], predio=r["predio"], rol=f"{r['manzana']:05d}-{r['predio']:05d}", direccion=r["direccion_sii"], nombre_comuna=r["nombre_comuna"],
                   region=r["region"], tipo=r["tipo"], m2_construidos=r["con"], m2_terreno=r["ter"], anio=r["anio"], material=r["mat1"], calidad=r["cal1"], avaluo_uf=r["av_uf"], lat=r["lat"], lon=r["lon"])
    formula = dict(est_uf=r["est_uf"], lo_uf=r["lo_uf"], hi_uf=r["hi_uf"], n_comparables=r["n_comparables"], metodo=r["metodo"], tramo=r["tramo"], n_ventas_edificio=r["n_pint"],
                   error_pct=r["err_formula_pct"], motivo=r["motivo"])
    oferta = dict(est_uf=r["est_con_oferta_uf"], n_avisos_vecinos=r["n_avisos_vecinos"], pedido_propio_uf=r["pedido_propio_uf"], error_pct=r["err_con_oferta_pct"],
                  motivo=None if r["est_con_oferta_uf"] else ("sin cifra de fórmula" if not r["est_uf"] else "sin parámetros para esta celda"))
    return J(dict(predio=predio_, celda=dict(tipo=r["tipo"], zona=r["zona"], segmento=r["segmento"], n_error=r["n_error"]), formula=formula, con_oferta=oferta,
                  comparables=r.get("comparables"), oferta_detalle=r.get("oferta"),
                  fecha_tasacion=r["fecha_tasacion"], uf_clp=r["uf_clp"], cuota=c))

if __name__ == "__main__":
    import uvicorn; uvicorn.run(app, host="127.0.0.1", port=args.puerto, log_level="warning")
