"""Genera los módulos de datos de la ventanilla de consulta para uno o varios cortes de notas parciales.
Uso: python3 etl_ventanilla.py <carpeta_salida> "<fecha>|<riesgo.xlsx>|<notas.xlsx>[,<notas_adicional.xlsx>]" [...]
Ejemplo (dos cortes):
  python3 etl_ventanilla.py datos "29/10/2026|Riesgo_v1.xlsx|NOTAS/20262_..._291026.xlsx" \
                                  "30/11/2026|Riesgo_v2.xlsx|NOTAS/20262_..._301126.xlsx,NOTAS/20262_..._301126-2.xlsx"
El último corte define la lista maestra de estudiantes (ficha) y el orden de los índices.
Salida: sat_meta.js, sat_est.js, sat_ficha.js y un sat_c<k>.js por corte (asignaturas, notas, pérdida >70, parciales)."""
import sys, json, re
import numpy as np, pandas as pd

salida = sys.argv[1]
CORTES = []
for arg in sys.argv[2:]:
    fecha, riesgo, notas = arg.split("|")
    CORTES.append({"fecha": fecha, "riesgo": riesgo, "notas": notas.split(",")})
assert CORTES, "indique al menos un corte"

CONECT = {"de", "del", "la", "las", "el", "los", "y", "e", "en", "a", "al", "para", "por", "con", "o", "u"}
ACRO = {"PEAMA", "PAES", "PAET", "UNAL", "SENA", "STEM", "STEAM", "UNESCO", "IED", "I.E."}
ROMANOS = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
def _mayus1(w): return re.sub(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", lambda m: m.group(0).upper(), w, count=1)
def tit(s):
    out = []
    for i, w in enumerate(str(s).split()):
        l = w.lower()
        out.append(w.upper() if (w.upper() in ROMANOS or w.upper() in ACRO) else l if (i > 0 and l in CONECT) else _mayus1(l))
    return " ".join(out)
def nom(s):
    if pd.isna(s): return ""
    t = " ".join(str(s).split())
    return tit(t) if t.isupper() else t
def r(x, k=1): return None if pd.isna(x) else round(float(x), k)
def ni(v): return None if pd.isna(v) else int(v)
def w(nombre, var, obj, prefijo=""):
    open(f"{salida}/{nombre}", "w", encoding="utf-8").write(prefijo + f"{var}=" + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + ";")
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
def corto(fecha):
    d, m, _ = fecha.split("/"); return f"{int(d)} {MESES[int(m) - 1]}"

def leer_notas(rutas):
    partes = []
    for ruta in rutas:
        N = pd.read_pickle(ruta) if ruta.endswith(".pkl") else pd.read_excel(ruta, sheet_name="Sheet2", header=1)
        partes.append(N)
    N = pd.concat(partes, ignore_index=True)
    N = N[N.ANULADA.astype(str).str.upper().eq("N") & N.TIPO_NIVEL.astype(str).str.upper().eq("PREGRADO")].copy()
    N["COD_ASIGNATURA"] = N.COD_ASIGNATURA.astype(str); N["DOCUMENTO"] = N.DOCUMENTO.astype(str)
    N = N.drop_duplicates(["DOCUMENTO", "COD_ASIGNATURA", "GRUP_ACTA", "DESC_PRUEBA", "PORCENTAJE"])
    return N

# ---------------------------------------------------------------- lectura de todos los cortes
niv = {"Bajo": 0, "Medio": 1, "Alto": 2}
for c in CORTES:
    E = pd.read_excel(c["riesgo"], sheet_name="Matricula 2026-2S")
    E["DOCUMENTO"] = E.DOCUMENTO.astype(str); E = E.drop_duplicates("DOCUMENTO").reset_index(drop=True)
    E["PROGRAMA_CURRICULAR"] = E.PROGRAMA_CURRICULAR.map(nom); E["FACULTAD"] = E.FACULTAD.map(nom)
    A = pd.read_excel(c["riesgo"], sheet_name="Todas las asignaturas"); A["COD_ASIGNATURA"] = A.COD_ASIGNATURA.astype(str)
    c["E"], c["A"], c["N"] = E, A, leer_notas(c["notas"])
    print(c["fecha"], "estudiantes", len(E), E.NIVEL_RIESGO.value_counts().to_dict(), "filas notas", len(c["N"]))

# ---------------------------------------------------------------- catálogos comunes (maestro = último corte)
EM = CORTES[-1]["E"]
docs_prev = set().union(*[set(c["E"].DOCUMENTO) for c in CORTES[:-1]])
faltan = docs_prev - set(EM.DOCUMENTO)
if faltan: print("AVISO: estudiantes de cortes anteriores que no están en el último corte:", len(faltan))
progs = sorted(set().union(*[set(c["E"].PROGRAMA_CURRICULAR.dropna()) for c in CORTES]))
facs = sorted(set().union(*[set(c["E"].FACULTAD.dropna()) for c in CORTES]))
pi = {p: i for i, p in enumerate(progs)}; fi = {f: i for i, f in enumerate(facs)}
prog_fac = {}
for c in CORTES:
    for p, f in c["E"][["PROGRAMA_CURRICULAR", "FACULTAD"]].drop_duplicates().itertuples(index=False): prog_fac[p] = f

def norm_senal(s):
    s = s.replace("Bloqueo académico", "Bloqueo")
    s = re.sub(r"Parciales en el cuarto inferior.*", "Parciales en el cuarto inferior del grupo", s)
    s = re.sub(r"Rezago de \d+ semestres", "Rezago de 2 o más semestres", s)
    return s
todas = pd.concat([c["E"].SENALES_RIESGO.fillna("") for c in CORTES]).str.split("; ").explode()
todas = todas[todas != ""].map(norm_senal)
sens = todas.value_counts().index.tolist(); si = {s: i for i, s in enumerate(sens)}
def codif(txt):
    return sorted({si[norm_senal(s)] for s in str(txt).split("; ") if norm_senal(s) in si})

# Lista maestra: estudiantes del último corte y, al final, los que estaban en un corte anterior y ya no están (salieron).
eidx = {d: i for i, d in enumerate(EM.DOCUMENTO)}
est = []
def fila_est(x): return [x.DOCUMENTO, tit(" ".join(f"{x.NOMBRES} {x.APELLIDOS}".split())), pi[x.PROGRAMA_CURRICULAR], fi[x.FACULTAD],
                         ni(x.MATRICULAS), ni(x.EDAD), [None] * len(CORTES)]
for x in EM.itertuples(): est.append(fila_est(x))
n_salieron = 0
for c in reversed(CORTES[:-1]):
    for x in c["E"].itertuples():
        if x.DOCUMENTO not in eidx:
            eidx[x.DOCUMENTO] = len(est); est.append(fila_est(x)); n_salieron += 1
print("estudiantes que salieron (solo en cortes anteriores):", n_salieron)
for k, c in enumerate(CORTES):
    for x in c["E"].itertuples():
        if x.DOCUMENTO not in eidx: continue
        est[eidx[x.DOCUMENTO]][6][k] = [niv[x.NIVEL_RIESGO], r(x.VALOR_RIESGO), r(x.VALOR_RIESGO_BASE),
            int(x.ASIGNATURAS_INSCRITAS) if pd.notna(x.ASIGNATURAS_INSCRITAS) else 0,
            int(x.ASIGNATURAS_CON_PARCIAL) if pd.notna(x.ASIGNATURAS_CON_PARCIAL) else 0, codif(x.SENALES_RIESGO)]

meta_js = {"progs": progs, "facs": facs, "senales": sens, "prog_fac": [fi[prog_fac[p]] for p in progs],
           "periodo": "2026-2S", "umbrales": [5, 15],
           "cortes": [{"fecha": c["fecha"], "corto": corto(c["fecha"]), "n": int(len(c["E"])),
                       "etiqueta": f"Corte {k + 1} · {corto(c['fecha'])}"} for k, c in enumerate(CORTES)]}
w("sat_meta.js", "window.SAT_META", meta_js)
w("sat_est.js", "window.SAT_EST", est)
print("estudiantes maestro", len(est), "programas", len(progs), "señales", len(sens))

# ---------------------------------------------------------------- datos por corte
def procesar_corte(k, c):
    E, A, N = c["E"], c["A"], c["N"]
    N["w"] = pd.to_numeric(N.PORCENTAJE, errors="coerce")
    claves = ["DOCUMENTO", "COD_ASIGNATURA", "GRUP_ACTA"]
    base = N.groupby(claves, as_index=False).agg(asignatura=("ASIGNATURA", "first"), uab=("UAB", "first"), tip=("TIPOLOGIA", "first"))
    P = N[(N.w > 0) & (N.w < 100)].copy()
    P["cal"] = P.CALIFICACION_P.notna(); P["nw"] = P.CALIFICACION_P * P.w
    P["wc"] = np.where(P.cal, P.w, 0.0)
    gp = P.groupby(claves, as_index=False).agg(pct=("wc", "sum"), num=("nw", "sum"), ncal=("cal", "sum"), npar=("cal", "size"))
    g = base.merge(gp, on=claves, how="left").fillna({"pct": 0, "num": 0, "ncal": 0, "npar": 0})
    g["prom"] = np.where(g.pct > 0, g.num / g.pct, np.nan)
    grp = g.groupby(["COD_ASIGNATURA", "GRUP_ACTA"]).prom
    g["rank"] = grp.rank(pct=True, method="average"); g["ngr"] = grp.transform("count"); g["med"] = grp.transform("median")
    g["q1"] = ((g["rank"] <= .25) & (g.ngr >= 4) & g.prom.notna()).astype(int)
    # solo estudiantes de la matrícula maestra que están en este corte
    docs_c = set(E.DOCUMENTO) & set(eidx)
    g = g[g.DOCUMENTO.isin(docs_c)].copy()
    acod = sorted(g.COD_ASIGNATURA.unique()); ai = {a: i for i, a in enumerate(acod)}
    rows = [[eidx[x.DOCUMENTO], ai[x.COD_ASIGNATURA], str(x.GRUP_ACTA), r(x.prom, 2), r(x.med, 2),
             r(x.pct, 0), int(x.ncal), int(x.npar), int(x.q1), int(x.ngr)] for x in g.itertuples()]
    nivel_doc = dict(zip(E.DOCUMENTO, E.NIVEL_RIESGO.map(niv)))
    g["nivel"] = g.DOCUMENTO.map(nivel_doc)
    cnt = g.pivot_table(index="COD_ASIGNATURA", columns="nivel", values="DOCUMENTO", aggfunc="nunique", fill_value=0)
    for j in (0, 1, 2):
        if j not in cnt: cnt[j] = 0
    meta = g.groupby("COD_ASIGNATURA").agg(asignatura=("asignatura", "first"), uab=("uab", "first"), tip=("tip", "first"),
        insc=("DOCUMENTO", "nunique"), conp=("ncal", lambda s: int((s > 0).sum())), bajo3=("prom", lambda s: int((s < 3).sum())),
        prom=("prom", "mean"), grupos=("GRUP_ACTA", "nunique"))
    A2 = A.drop_duplicates("COD_ASIGNATURA").set_index("COD_ASIGNATURA")
    asig = []
    for a in acod:
        m = meta.loc[a]; h = A2.loc[a] if a in A2.index else None
        asig.append([a, nom(m.asignatura), nom(m.uab), m.tip, int(m.insc), int(m.grupos),
                     int(cnt.loc[a, 2]), int(cnt.loc[a, 1]), int(cnt.loc[a, 0]), int(m.conp), int(m.bajo3), r(m.prom, 2),
                     r(h.PCT_PERDIDA_HISTORICA) if h is not None else None,
                     ni(h.ESTUDIANTES_2024_2S_A_2025_2S) if h is not None else None])
    # asignaturas con más de 70 de pérdida (histórica o avance del corte)
    pb3 = meta.bajo3 / meta.conp.where(meta.conp > 0) * 100
    codigos = sorted(set(A2.index[A2.PCT_PERDIDA_HISTORICA > 70]) | set(pb3.index[pb3 > 70]))
    uab_notas = base.drop_duplicates("COD_ASIGNATURA").set_index("COD_ASIGNATURA").uab
    riesgo_asig = []
    for a in codigos:
        h = A2.loc[a] if a in A2.index else None
        m = meta.loc[a] if a in meta.index else None
        hv = (lambda key: h[key]) if h is not None else (lambda key: np.nan)
        uab_x = nom(uab_notas[a]) if a in uab_notas.index else nom(h.UAB)
        riesgo_asig.append([a, nom(m.asignatura if m is not None else h.ASIGNATURA), uab_x, (m.tip if m is not None else h.TIPOLOGIA),
            hv("PERIODOS") if isinstance(hv("PERIODOS"), str) else "", ni(hv("ESTUDIANTES_2024_2S_A_2025_2S")), ni(hv("PERDIERON")), r(hv("PCT_PERDIDA_HISTORICA")),
            r(hv("PCT_2024-2S")), r(hv("PCT_2025-1S")), r(hv("PCT_2025-2S")),
            int(m.insc) if m is not None else None, int(m.conp) if m is not None else None, r(pb3.get(a)),
            int(cnt.loc[a, 2]) if a in cnt.index else None, int(cnt.loc[a, 1]) if a in cnt.index else None])
    # porcentaje con nota bajo 3,0 en cada parcial
    P2 = P[P.cal & P.DOCUMENTO.isin(docs_c)].copy()
    P2["bajo"] = (P2.CALIFICACION_P < 3.0).astype(int)
    cols_p = sorted(P2.DESC_PRUEBA.dropna().unique())[:3]
    pp = P2[P2.DESC_PRUEBA.isin(cols_p)].groupby(["COD_ASIGNATURA", "DESC_PRUEBA"]).agg(n=("bajo", "size"), b=("bajo", "sum")).reset_index()
    info = base.drop_duplicates("COD_ASIGNATURA").set_index("COD_ASIGNATURA")
    filas_p = []
    for a, d in pp.groupby("COD_ASIGNATURA"):
        m = {x.DESC_PRUEBA: [int(x.n), int(x.b)] for x in d.itertuples()}
        filas_p.append([a, nom(info.loc[a, "asignatura"]), nom(info.loc[a, "uab"]), [m.get(key) for key in cols_p]])
    obj = {"asig": asig, "notas": rows, "riesgo": riesgo_asig, "parciales": {"parciales": cols_p, "filas": filas_p}}
    w(f"sat_c{k}.js", f"window.SAT_C[{k}]", obj, prefijo="window.SAT_C=window.SAT_C||[];")
    print(f"corte {k} ({c['fecha']}): asignaturas {len(asig)}, filas est-asig {len(rows)}, pérdida>70 {len(riesgo_asig)}, parciales {cols_p} {len(filas_p)}")

for k, c in enumerate(CORTES): procesar_corte(k, c)

# ---------------------------------------------------------------- ficha del estudiante (archivo de matrícula del último corte)
def f_txt(v): return None if pd.isna(v) or str(v).strip() == "" else nom(v)
def f_mail(v): return None if pd.isna(v) or str(v).strip() == "" else str(v).strip().lower()
def f_raw(v): return None if pd.isna(v) or str(v).strip() == "" else " ".join(str(v).split())
def f_sn(v):
    if pd.isna(v): return None
    return {"S": "Sí", "SI": "Sí", "SÍ": "Sí", "N": "No", "NO": "No"}.get(str(v).strip().upper(), nom(v))
def f_num(d):
    def f(v):
        if pd.isna(v): return None
        return f"{float(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f
def f_dinero(v): return None if pd.isna(v) else "$ " + f"{float(v):,.0f}".replace(",", ".")
def f_cod(v):
    if pd.isna(v): return None
    try: return str(int(float(v)))
    except Exception: return str(v)
def f_mapa(m): return lambda v: None if pd.isna(v) else m.get(str(v).strip().upper(), nom(v))
def f_periodo(v):
    if pd.isna(v): return None
    a, b = str(v).split("-"); return f"{a}-{int(b)}S"
def f_nivelar(v):
    if pd.isna(v): return None
    return " ".join(str(v).split()).replace("Estudiantes que ", "", 1).capitalize()

CAMPOS = [
 ("Datos personales", [("Tipo de documento", "T_DOCUMENTO", f_mapa({"CC": "Cédula de ciudadanía", "TI": "Tarjeta de identidad", "CE": "Cédula de extranjería", "PS": "Pasaporte"})),
   ("Documento", "DOCUMENTO", f_cod), ("Nombres", "NOMBRES", lambda v: None if pd.isna(v) else tit(" ".join(str(v).split()))),
   ("Apellidos", "APELLIDOS", lambda v: None if pd.isna(v) else tit(" ".join(str(v).split()))),
   ("Sexo", "SEXO", f_mapa({"M": "Masculino", "F": "Femenino"})), ("Género", "GENERO", f_txt),
   ("Fecha de nacimiento", "FECHA_NACIMIENTO", f_raw), ("Edad", "EDAD", f_cod),
   ("Nacionalidad", "NACIONALIDAD", f_txt), ("Segunda nacionalidad", "SEGUNDA_NACIONALIDAD", f_txt), ("Extranjero", "EXTRANJERO", f_sn)]),
 ("Contacto", [("Correo institucional", "CORREO", f_mail), ("Correo alterno", "CORREO_ALTERNO", f_mail), ("Teléfono", "TELEFONO", f_cod),
   ("Dirección", "DIRECCION", f_txt), ("Departamento de residencia", "DEP_RESIDENCIA", f_txt), ("Municipio de residencia", "MUN_RESIDENCIA", f_txt)]),
 ("Origen", [("País de nacimiento", "PAIS_NACIMIENTO", f_txt), ("Departamento de nacimiento", "DEP_NACIMIENTO", f_txt), ("Municipio de nacimiento", "MUN_NACIMIENTO", f_txt),
   ("Departamento de procedencia", "DEP_PROCEDENCIA", f_txt), ("Municipio de procedencia", "MUN_PROCEDENCIA", f_txt)]),
 ("Programa curricular", [("Sede", "SEDE", f_txt), ("Periodo", "PERIODO", f_periodo), ("Nivel", "NIVEL", f_txt), ("Facultad", "FACULTAD", f_txt), ("Unidad académica básica", "UAB", f_txt),
   ("Programa curricular", "PROGRAMA_CURRICULAR", f_txt), ("Plan de estudios", "PLAN", f_cod), ("Código SNIES", "SNIES", f_cod),
   ("Expediente", "EXP", f_cod), ("Código", "CODIGO", f_cod), ("Número de matrículas", "MATRICULAS", f_cod),
   ("Opción de grado", "OPCION_GRA", f_sn), ("Trasladado", "TRASLADADO", f_sn), ("Cancelación", "CANCELACION", f_txt)]),
 ("Admisión", [("Convocatoria", "CONVOCATORIA", f_raw), ("Apertura", "APERTURA", f_raw), ("Tipo de acceso", "ACCESO", f_txt), ("Subacceso", "SUBACCESO", f_txt),
   ("Nivelación al ingresar", "NODO_INICIO", f_nivelar), ("PEAMA", "PEAMA", f_sn), ("Etapa PEAMA", "ETAPA_PEAMA", f_txt)]),
 ("Condición socioeconómica y puntajes", [("Estrato", "ESTRATO", f_txt), ("Puntaje básico de matrícula (PBM)", "PBM", f_cod), ("Indicador A3", "INDICADOR_A3", f_num(2)),
   ("Indicador B2", "INDICADOR_B2", f_num(2)), ("MPVZ", "MPVZ", f_sn), ("Valor de financiación MEN (662)", "VALOR_FIN_MEN_662", f_dinero)]),
 ("Colegio", [("Tipo de colegio", "TIPCOLEGIO", f_mapa({"OFI": "Oficial", "PRV": "Privado"})), ("Código del colegio", "COD_COLEGIO", f_cod), ("Nombre del colegio", "NOMBRE_COLEGIO", f_txt)]),
]
E0 = EM
campos_meta, cols_vals = [], []
for gi, (gname, lst) in enumerate(CAMPOS):
    for et, col, fn in lst:
        vals = [fn(v) for v in E0[col]]
        if all(v is None for v in vals): continue
        u = sorted({v for v in vals if v is not None})
        if len(u) <= 800:
            ix = {v: i for i, v in enumerate(u)}
            campos_meta.append([gi, et, u]); cols_vals.append([ix[v] if v is not None else -1 for v in vals])
        else:
            campos_meta.append([gi, et, None]); cols_vals.append(vals)
filas = [list(x) for x in zip(*cols_vals)]
vacia = [-1 if c[2] is not None else None for c in campos_meta]
filas += [list(vacia) for _ in range(len(est) - len(filas))]      # sin ficha para los que salieron
w("sat_ficha.js", "window.SAT_FICHA", {"grupos": [gname for gname, _ in CAMPOS], "campos": campos_meta, "filas": filas})
print("ficha campos", len(campos_meta))
