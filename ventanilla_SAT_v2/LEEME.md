# Ventanilla de consulta SAT

Alertas tempranas de pérdida de calidad de estudiante, pregrado Sede Medellín, periodo 2026-2S. Versión 2 (11/12/2026): incorpora el segundo corte de notas parciales (30/11/2026) junto con el primero (29/10/2026). Usa el Kit UNAL (CDN 12112024, tema main). Es una aplicación estática: no necesita base de datos ni servidor de aplicaciones.

Pestañas: Nivel de riesgo por estudiante, Nivel de riesgo por asignatura, Asignaturas en riesgo por pérdida, Consulta individual e Información del estudiante.

## Contenido

| Ruta | Para qué sirve |
|---|---|
| `index.html` | Página de entrada |
| `css/tablero.css` | Estilos |
| `js/app.jsx` | Aplicación (React, se transpila en el navegador) |
| `vendor/` | React, ReactDOM, Babel y Apache ECharts (sin depender de internet) |
| `datos/sat_meta.js`, `sat_est.js`, `sat_ficha.js` | Catálogos, lista maestra de estudiantes con su riesgo en cada corte y ficha de matrícula |
| `datos/sat_c0.js`, `sat_c1.js` | Datos de cada corte: asignaturas, notas por estudiante y asignatura, asignaturas con pérdida mayor que 70 y parciales |
| `scripts/` | Solo para actualizar datos (`etl_ventanilla.py`, `servir.py` y `modelo/` con el cálculo del riesgo); no hace falta publicarlos |

El Kit UNAL (estilos, íconos y escudo) se carga desde `gestionapp.unal.edu.co` y `gestionapp.medellin.unal.edu.co`; el servidor y los usuarios deben poder llegar a esas direcciones.

## Desplegar

1. Publicar la carpeta completa en cualquier servidor web estático (Apache, Nginx, IIS, el portal institucional). Debe servirse por HTTP o HTTPS; abrir `index.html` con doble clic no funciona.
2. Probar en local: `python3 scripts/servir.py 8765` y abrir `http://localhost:8765`.

## Antes de publicar (obligatorio)

- **El ingreso es provisional.** La función `Ingreso` de `js/app.jsx` compara en el navegador la huella (SHA-256) de un único usuario y contraseña de demostración. No es seguridad real: la huella queda visible en el código y se puede saltar. Hay que reemplazarla por el servicio de autenticación institucional.
- **Los datos no están protegidos.** Los archivos `datos/sat_*.js` contienen documento, nombre, correos, teléfono y dirección de los estudiantes. Cualquiera que conozca la dirección puede descargarlos aunque no inicie sesión. La publicación debe exigir autenticación en el servidor (por ejemplo, acceso restringido a la carpeta `datos/`) y cumplir la Ley 1581 de 2012.

## Actualizar los datos

1. `python3 scripts/modelo/preparar_insumos.py <INSUMOS> <carpeta_de_trabajo>` convierte los insumos (matrícula, bloqueos, notas parciales) y agrega los estudiantes que solo vienen en la matrícula nueva.
2. Ejecutar en ese orden, con la variable `SAT_DATA` apuntando a la carpeta de trabajo: `scripts/modelo/build_dataset.py`, `model_final.py`, `model_notas.py`, `stage2.py` y `final_score.py` (este último también necesita `SAT_EXCEL_ANTERIOR` y `SAT_EXCEL_SALIDA`).
3. `python3 scripts/etl_ventanilla.py datos "<fecha>|<riesgo.xlsx>|<notas.xlsx>[,<notas_adicional.xlsx>]" ...` regenera `datos/sat_*.js`, un argumento por corte y en orden cronológico. El último corte define la lista de estudiantes y la ficha; quienes solo estaban en un corte anterior se conservan al final de la lista (filtro «Salieron del reporte»). Para la versión 2 se usó:

```
python3 scripts/etl_ventanilla.py datos \
  "29/10/2026|Riesgo_2026-2S_v2026-11-04/Matricula_2026-2S_riesgo_academico_completo.xlsx|NOTAS PARCIALES/20262_RE_ASI_EST_NOT_PAR_291026.xlsx" \
  "30/11/2026|Riesgo_2026-2S_v2026-11-30/Matricula_2026-2S_riesgo_academico_completo_v2.xlsx|NOTAS PARCIALES/20262_RE_ASI_EST_NOT_PAR_301126.xlsx,NOTAS PARCIALES/20262_RE_ASI_EST_NOT_PAR_301126-2.xlsx"
```

Al agregar un tercer corte basta con añadir otro argumento y otra etiqueta `<script src="datos/sat_c2.js">` en `index.html`; la aplicación se adapta sola.

## Reglas de lectura

- Parcial calificado: porcentaje entre 0 y 100 sin incluirlo, con nota. La fila P01 al 100 es el acumulado del SIA y no cuenta.
- Niveles según la probabilidad de pérdida de calidad de estudiante: bajo menor que 5, medio de 5 a menos de 15, alto 15 o más.
- Los PAET de Fonoaudiología y Terapia Ocupacional entran desde el segundo corte (Facultad de Ciencias de la Vida); en el primero figuran como «Sin medida».

## Cómo se usan los cortes en cada pestaña

- Un selector global (sobre los filtros) elige el corte que se analiza en las tres primeras pestañas; por defecto el más reciente.
- **Nivel de riesgo por estudiante**: indicadores, gráfico por programa y probabilidades del corte elegido (con el dato del otro corte debajo de cada indicador); filtro «Cambio entre cortes»; diagrama de flujo de niveles entre cortes y gráfico por facultad con ambos cortes; tabla con el nivel en cada corte. El detalle tiene filtros propios: «Movimiento entre el corte 1 y el corte 2» (entraron o salieron de cada nivel, subieron, bajaron, nuevos, salieron del reporte) y nivel en el otro corte.
- **Nivel de riesgo por asignatura**: tabla y primer gráfico del corte elegido; segundo gráfico y columna «Alto + medio» con el otro corte.
- **Asignaturas en riesgo por pérdida**: entran las que superan 70 en algún corte; barras con ambos cortes; mapa de parciales y conteos del corte elegido.
- **Consulta individual**: una tarjeta por corte (nivel, probabilidades, señales) y la tabla de asignaturas con selector propio.
- **Información del estudiante**: ficha del archivo de matrícula más reciente y tabla «Riesgo en el periodo, por corte».
