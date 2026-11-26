# Structural Design — Concreto Armado

Aplicación web para diseño de elementos de concreto armado según **RNE E.060** y **ACI 318-19**.

**App:** https://ovc77725-lab.github.io/structural-design/

## Módulos
- **Modelo 3D** del edificio, generado o importado de ETABS.
- **Vigas:** viga continua, envolventes, flexión, corte por capacidad, deflexiones, fisuración, anclajes, detallado y cortes.
- **Columnas:** superficie de interacción biaxial por compatibilidad de deformaciones, esbeltez, confinamiento y corte por capacidad.
- **Cuadro de columnas:** diseño de todas las columnas por tipo de sección (C-1, C-2, C-3…), con el análisis de cada columna.
- **Cuadro de vigas:** diseño de todas las vigas del modelo ETABS, filtro por piso y selección del tramo a revisar.
- **Placas (muros):** diseño piso por piso desde los Pier de ETABS (o columnas tipo muro): flexocompresión biaxial con núcleos y malla, corte amplificado por capacidad, elementos de borde y cuantías mínimas.
- **Derivas (E.030):** verificación de la deriva inelástica con la tabla Story Drifts.
- **Zapatas aisladas:** presiones con momentos y sismo, punzonamiento, corte y flexión.
- **Memoria de cálculo** en PDF y **planos DXF** para AutoCAD.
- **Nube (Supabase):** cuentas y proyectos guardados.

## ETABS
- **Excel:** File → Export → ETABS Tables to Excel y súbelo con "Importar ETABS". Para placas agrega **Pier Forces** y **Pier Section Properties**; para derivas, **Story Drifts**.
- **En vivo:** descarga `conector/StructuralDesign_Conector_ETABS.zip`, descomprímelo y ejecuta `INICIAR.bat` con ETABS abierto. Lee el modelo, las fuerzas y el diseño de ETABS, y puede escribir el armado de columnas en ETABS.

## Estructura
| Archivo | Qué es |
|---|---|
| `index.html` | La app completa (un solo archivo) |
| `manifest.webmanifest`, `sw.js`, `icon-*.png` | Instalación como app y uso sin internet |
| `conector/` | Conector local con ETABS (Python, Windows) |

Autor: Ing. Oswaldo Valverde Cielo — CIP 211780
