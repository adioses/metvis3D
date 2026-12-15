# Guía de trabajo del proyecto

Estas reglas aplican al desarrollo de `metvis3d`.

## Propósito

Preparar datos meteorológicos de modelos numéricos, generar visualizaciones
3D reproducibles y publicar sus productos. Las cuatro obligaciones del
proyecto son: estandarización de datos, visualización/animación, plataforma
web piloto e integración/documentación del flujo.

## Herramientas y ejecución

- Despliegue HPC: el mismo `environment.yml` mediante Miniconda/Conda
- `src/standardize/grib2_to_netcdf.py` contiene el conversor operativo
  `Grib2ToNetCDF`: WGRIB2 inventaría metadatos, PyGRIB lee coordenadas y
  matrices, y NetCDF4 escribe la salida.
- `scripts/utils/report_grib2_inventory.py` genera los reportes de inventario GRIB2
  y remapeos.
- Los softwares para generan videos son met3d y paraview, paraview todavia 
  esta esquematizado pero aún falta desarrollar

## Estilo de código científico

- Usar nombres en inglés asociados al dominio meteorológico y al flujo de
  datos: `grib_files`, `forecast_hours`, `pressure_levels`, `temperature`,
  `wind_u`, `wind_v` y `netcdf_output`.
- Usar comentarios, docstrings, mensajes de avance y errores en español.
- Evitar nombres o conceptos internos de arquitectura de software que no
  aporten al proceso científico, como `handler`, `payload`, `repository`,
  `factory`, `cache`, `persistence` o `atomic`.
- Cada proceso principal debe tener una función que muestre el flujo completo
  de forma lineal y legible, por ejemplo `run_conversion(...)`.
- Dentro de la función principal, separar visualmente las etapas relevantes:
  lectura de configuración, revisión de archivos, lectura GRIB, selección de
  variables, construcción de coordenadas, escritura NetCDF y resultado final.
- Crear funciones auxiliares sólo cuando representen una operación científica o
  técnica con sentido propio. Evitar dividir el flujo en funciones pequeñas que
  sólo oculten una o pocas líneas de código.
- Mantener las configuraciones meteorológicas y de productos en archivos YAML.
  No dispersar niveles, variables, rutas o parámetros físicos como valores
  fijos dentro del código.
- Antes de implementar un conversor o producto, acordar los casos que requieren
  comprobación o manejo especial.
- No hay pruebas automatizadas vigentes. Las verificaciones deben ser
  ejecuciones manuales reproducibles, registradas junto al cambio cuando
  corresponda.
- Manejar únicamente los errores esperados y definidos para ese proceso. No
  incorporar condiciones defensivas genéricas ni correcciones automáticas no
  acordadas.
- Ante un dato requerido ausente o inconsistente, detener el proceso con un
  mensaje claro que indique modelo, corrida, archivo, variable, nivel o plazo
  involucrado.
- No ocultar errores mediante valores de relleno, valores por defecto o bloques
  `except Exception` que permitan continuar sin una decisión explícita.
- Todo bloque `try/except` debe informar claramente el error asociado y detener
  el proceso. Para errores esperados, el mensaje debe indicar el contexto
  meteorológico; para errores no previstos, debe indicar que ocurrió un error
  general y conservar el detalle original.
- Nunca usar `try/except` para silenciar un error, continuar con datos
  incompletos ni devolver un resultado como si el procesamiento hubiera
  finalizado correctamente.
- Los comentarios deben explicar decisiones meteorológicas, transformaciones de
  datos o propósito de una etapa; no deben describir sintaxis evidente de
  Python.

## Reglas y requisitos del proyecto

- Las reglas de estandarización, animación y sitio web están en
  `context/standardize.md`, `context/animation.md` y `context/website.md`.
- `context/ROADMAP.md` contiene los hitos contractuales y resultados esperados.

En todo esto proyecto es una investigación y desarrollo por ende cualquier pedido de elaboración y/o codigo se considera
como temporal hasta indicar que se ha testeado y aprobado lo implementado, una vez hecho esto recien se procede a actualizar 
documentación y los archivos de context

