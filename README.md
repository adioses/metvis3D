# metvis3d

MetVis3D prepara datos meteorológicos de pronóstico y reanálisis, genera
animaciones 3D reproducibles y permite consultarlas en un sitio web. Las
tres etapas pueden ejecutarse de forma independiente. El NetCDF conecta la
estandarización con la animación y los MP4 terminados alimentan el catálogo
web.

## Entorno

Se requiere Linux con Conda. Met.3D requiere OpenGL superior a 3.5. Para
renderizar por lotes también se necesitan Xvfb, `xvfb-run`, `xauth` y soporte
GLX. El modo interactivo usa una sesión gráfica.

Desde la raíz del repositorio, cree y active el ambiente de estandarización
y animación. Use el mismo ambiente en la estación de trabajo y en el HPC.
[Dependencias científicas y de renderizado](environment.yml).

```bash
conda env create -f environment.yml
conda activate metvis3d
```

## 1. Estandarización

El conversor de pronóstico toma los GRIB2 de una corrida de GFS, IFS, ETA o
WRF y escribe un NetCDF por corrida. Los YAML de `config/models/` definen la
ubicación de los datos, el calendario de plazos y las variables
seleccionadas. La salida se guarda por defecto en `data/standardized/`.
[Lanzador GRIB2](scripts/convert_grib2_to_netcdf.py) ·
[Guía de estandarización](docs/standardize.md) ·
[Contrato NetCDF](context/standardize.md#contrato-netcdf).

Para ERA5, primero se envían las solicitudes al Climate Data Store con
`submit_era5.py`, luego se recuperan los bloques GRIB1 con
`download_era5.py` y finalmente se convierten a NetCDF con
`convert_grib1_to_netcdf.py`. [Flujo de ERA5](docs/standardize/era5-grib1.md).

## 2. Animación

Met.3D es el motor operativo de animación. A partir de un NetCDF
estandarizado y una receta YAML, su lanzador permite abrir la escena,
exportar un fotograma de un plazo nativo o renderizar un MP4 y su miniatura
JPG cuando la receta la habilita.
[Lanzador Met.3D](scripts/run_met3d_animation.py) ·
[Guía de animaciones](docs/animations.md) ·
[Recetas de Met.3D](docs/met3D/recipes.md).

### Automatización de Met.3D

El lote procesa las corridas de `data/standardized/` de la más antigua a la
más reciente según su referencia UTC. La configuración define las recetas
habilitadas, sus modelos y los límites de ejecución en paralelo. El lote
omite los MP4 que ya existen en el destino de cada receta.

En `website/video/recent/`, la configuración conserva los tres videos válidos
más recientes por animación, escena y modelo. Después de verificar un nuevo
video, el lote retira los MP4 excedentes y sus miniaturas. Los fallos se
guardan en `outputs/met3d/batch-errors.log`.
[Configuración del lote](config/met3d/automation.yaml) ·
[Operación y retención](docs/animations.md#automatización-de-met3d).

Con el ambiente `metvis3d` activo, ejecute el lote desde la raíz del
proyecto.

```bash
python scripts/automatization_met3D_batch.py
```

Para ejecutarlo cada 15 minutos, agregue una línea como la siguiente con
`crontab -e`. Sustituya las rutas y el intervalo por los de su instalación.

```cron
*/15 * * * * /ruta/a/conda run --no-capture-output -n metvis3d python /ruta/a/metvis3D/scripts/automatization_met3D_batch.py
```

### ParaView

ParaView se conserva como piloto de animación del jet sobre Sudamérica. Su
lanzador prepara la escena para revisión interactiva o renderiza un MP4 por
lotes. [Lanzador ParaView](scripts/run_paraview_animation.py) ·
[Guía del piloto](docs/paraview.md).

## 3. Sitio web

Visualizaciones 3D permite filtrar, reproducir y descargar los videos
terminados. Con la configuración predeterminada, el catálogo consulta
`website/video/recent/` y `website/video/historical/`. Cada MP4 puede estar
acompañado por una miniatura JPG del mismo nombre base. Los cambios en
las colecciones se reflejan al recargar la página.

El sitio usa su propio ambiente Conda. Desde la raíz del repositorio,
instale el ambiente y el código web una vez por máquina.

```bash
conda env create -f website/environment.yml
conda activate metvis3d-web
python -m pip install --no-build-isolation --no-deps -e ./website
python website/scripts/run_website.py
```

Abra `http://127.0.0.1:8050/` en el equipo que ejecuta el sitio.
[Guía del sitio](docs/website.md) ·
[Catálogo y eventos históricos](docs/website/configuration.md) ·
[Operación y arranque con cron](docs/website/operation.md).

## Organización del repositorio

| Ruta | Contenido |
|---|---|
| `context/` | Reglas por etapa y hoja de ruta contractual. |
| `docs/` | Guías de operación y referencias técnicas. |
| `docs/analysis/` | Análisis no operativos realizados durante el desarrollo. |
| `scripts/` | Lanzadores de estandarización y animación. |
| `scripts/utils/` | Utilidades de diagnóstico, inspección, inventario y medición. |
| `config/`, `src/`, `assets/` | Configuraciones, código científico y recursos geográficos y visuales. |
| `paraview/` | Scripts de renderizado y temporales del piloto. |
| `website/` | Aplicación web, configuración, arranque y colecciones de video. |
| `data/`, `outputs/` | Datos de trabajo y productos generados. |
| `notebooks/` | Cuadernos de exploración. |
