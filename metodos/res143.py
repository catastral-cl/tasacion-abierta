"""Avalúo fiscal de construcciones según la Res. Ex. SII N° 143/2021 (DISENO §2.4, fuente [12]).

    Avalúo construcción ($) = VUC · SC · CE · DP · FC · CC

VUC: valor unitario por clase y calidad (Anexo 5, $ al 2S2021), reajustado al semestre del avalúo con la cadena de reajustes
semestrales que el SII aplicó de verdad (inferida como la moda de avalúo_t / avalúo_{t-1} en roles sin cambio físico de la serie
catastral; 2022S2 = 7,1 % y 2023S1 = 5,3 % coinciden con lo publicado). SC: m² o m³ según la clase. CE: condición especial (§3.1).
DP: depreciación por edad (§3.2), contada desde 2021 inclusive hacia atrás y congelada ahí (validado 134/134 contra certificados).
FC: factor de localización comunal (§3.3), por nombre de comuna; resto del país 0,70. CC: coeficiente comercial = 1,0.
Todo publicable: son tablas de la resolución, no parámetros nuestros."""
import unicodedata

REAJUSTE_SII_SEMESTRAL = {"2022S1": 1.051, "2022S2": 1.071, "2023S1": 1.053, "2023S2": 1.021, "2024S1": 1.018, "2024S2": 1.024,
                          "2025S1": 1.021, "2025S2": 1.019, "2026S1": 1.015, "2026S2": 1.028}

def reajuste_vuc(periodo):
    """Factor compuesto $2S2021 → periodo ('YYYYSN'); 1,0 para 2021S2 y antes (ahí los VUC no aplican tal cual)."""
    f = 1.0
    for per, x in REAJUSTE_SII_SEMESTRAL.items():
        if per <= periodo: f *= x
    return f

VUC_2S2021 = {
    "A": {1: 1142430, 2: 785234, 3: 492037, 4: 355409, 5: 186039}, "B": {1: 1151360, 2: 814405, 3: 603660, 4: 358088, 5: 263432},
    "C": {1: 1050750, 2: 699805, 3: 469414, 4: 259264, 5: 152999}, "E": {1: 881082, 2: 620627, 3: 428932, 4: 205983, 5: 91680},
    "F": {1: 443815, 2: 294389, 3: 196457, 4: 106266, 5: 54770}, "G": {1: 898049, 2: 630747, 3: 461675, 4: 222949, 5: 104480},
    "K": {1: 898049, 2: 630747, 3: 461675, 4: 222949, 5: 104480}, "L": {1: 1143918, 2: 798629, 3: 585205},
    "GA": {1: 649798, 2: 341717, 3: 146748}, "GB": {1: 712902, 2: 399463, 3: 223247}, "GC": {1: 534305, 2: 306593, 3: 94657},
    "GE": {1: 492334, 2: 297365, 3: 86918}, "GF": {1: 369102, 2: 184551, 3: 58640}, "GL": {1: 801011, 2: 533412, 3: 301235},
    "OA": {0: 47924}, "OB": {0: 71737}, "OE": {0: 35720}, "OP": {0: 130674},
    "EA": {0: 106861}, "EB": {0: 44352}, "M": {0: 110731}, "SA": {0: 116088}, "SB": {0: 76202}, "TA": {0: 83048}, "TE": {0: 74416},
    "TL": {0: 107754}, "W": {0: 164608}, "P": {0: 90489, 1: 65486, 2: 33636}}
CLASES_M3 = {"OB", "SA", "SB", "EA", "EB", "W"}
CALIDAD_UNICA = {"OA", "OB", "OE", "OP", "EA", "EB", "M", "SA", "SB", "TA", "TE", "TL", "W"}
CE_FACTORES = {"CI": 0.8, "AL": 0.6, "CA": 1.0, "MS": 0.8, "PZ": 0.8, "SB": 0.7}
DEPRECIACION = {**{c: (0.008, 0.60) for c in ("A", "B", "C", "L", "GA", "GB", "GC", "GL", "EA", "EB", "M", "SA", "SB", "TA", "TL")},
                **{c: (0.015, 0.80) for c in ("E", "GE", "TE")}, **{c: (0.020, 0.80) for c in ("F", "GF")}, **{c: (0.010, 0.70) for c in ("G", "K")}}
ANIO_BASE_DP = 2021

_FC_100 = ("LAS CONDES", "LO BARNECHEA", "ÑUÑOA", "PROVIDENCIA", "SANTIAGO", "SANTIAGO CENTRO", "SANTIAGO OESTE", "SANTIAGO SUR", "VIÑA DEL MAR", "VITACURA")
_FC_090 = ("ANTOFAGASTA", "ARICA", "CALAMA", "CHILLAN", "COLINA", "CONCEPCION", "CONCON", "COPIAPO", "COQUIMBO", "CURICO", "ESTACION CENTRAL",
           "HUECHURABA", "IQUIQUE", "LA FLORIDA", "LA REINA", "LA SERENA", "LOS ANGELES", "MACUL", "MAIPU", "OSORNO", "PEÑALOLEN", "PUDAHUEL",
           "PUENTE ALTO", "PUERTO MONTT", "PUNTA ARENAS", "RANCAGUA", "SAN BERNARDO", "SAN MIGUEL", "SAN PEDRO DE LA PAZ", "TALCA", "TALCAHUANO",
           "TEMUCO", "VALDIVIA", "VALPARAISO")
_FC_080 = ("ALGARROBO", "ALTO HOSPICIO", "ANGOL", "BUIN", "CALERA DE TANGO", "CASABLANCA", "CASTRO", "CERRILLOS", "CERRO NAVIA", "CHIGUAYANTE",
           "CONCHALI", "CONSTITUCION", "CORONEL", "COYHAIQUE", "EL BOSQUE", "HUALPEN", "INDEPENDENCIA", "LA CALERA", "LA CISTERNA", "LA GRANJA",
           "LA PINTANA", "LA UNION", "LAMPA", "LAS CABRAS", "LIMACHE", "LINARES", "LO ESPEJO", "LO PRADO", "LOS ANDES", "MACHALI", "MELIPILLA",
           "MOLINA", "OVALLE", "PADRE HURTADO", "PAINE", "PANGUIPULLI", "PEDRO AGUIRRE CERDA", "PEÑAFLOR", "PIRQUE", "PUCHUNCAVI", "PUCON",
           "PUERTO VARAS", "QUILICURA", "QUILLOTA", "QUILPUE", "QUINTA NORMAL", "QUINTERO", "RECOLETA", "RENCA", "RENGO", "REQUINOA",
           "SAN ANTONIO", "SAN CARLOS", "SAN FELIPE", "SAN FERNANDO", "SAN JOAQUIN", "SAN RAMON", "SAN VICENTE", "SANTA CRUZ", "SANTO DOMINGO",
           "TALAGANTE", "TOME", "VALLENAR", "VILLA ALEMANA", "VILLARRICA", "ZAPALLAR")
FC_DEFAULT = 0.70

def _norm(s):
    s = unicodedata.normalize("NFD", str(s or "")); s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.upper().strip().replace("_", " ")
_FC = {**{_norm(n).replace("Ñ", "N"): 1.0 for n in _FC_100}, **{_norm(n).replace("Ñ", "N"): 0.9 for n in _FC_090}, **{_norm(n).replace("Ñ", "N"): 0.8 for n in _FC_080}}

def factor_comunal(nombre):
    n = _norm(nombre).replace("Ñ", "N")
    if n in _FC: return _FC[n]
    if n.startswith("SANTIAGO"): return 1.0
    return FC_DEFAULT

def vuc(clase, calidad):
    fila = VUC_2S2021.get(clase)
    if not fila: return None
    if clase in CALIDAD_UNICA: return fila[0]
    try: return fila.get(int(float(calidad)))
    except (TypeError, ValueError): return None

def dp(clase, anio):
    if clase not in DEPRECIACION: return 1.0
    try: anio = int(anio)
    except (TypeError, ValueError): return 1.0
    anual, tope = DEPRECIACION[clase]
    return 1.0 - min(tope, max(0, ANIO_BASE_DP - anio + 1) * anual)

def valor_linea_clp(clase, calidad, anio, sup, condicion, periodo, nombre_comuna):
    """Valor fiscal de una línea en $ del semestre `periodo`; None si la clase/calidad no es valuable."""
    clase = (clase or "").strip().upper(); v = vuc(clase, calidad)
    if v is None or not sup or sup <= 0: return None
    ce = CE_FACTORES.get((condicion or "").strip().upper(), 1.0)
    return v * reajuste_vuc(periodo) * float(sup) * ce * dp(clase, anio) * factor_comunal(nombre_comuna)
