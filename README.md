# metvis3d

El proyecto estandariza datos meteorológicos de pronóstico y reanálisis,
produce animaciones 3D reproducibles y las publica en un sitio web.

## Decisiones iniciales

- Jupyter Lab sirve para ajustar configuraciones; la ejecución repetible se
  realiza mediante comandos Python y archivos YAML.
- ParaView y Met.3D generan videos desde configuraciones y scripts reproducibles.

## Estructura

```text
config/       Configuración versionada de conversión, análisis y animaciones.
src/          Paquetes Python de estandarización y visualización.
notebooks/    Exploración y ajuste visual; no contiene lógica operativa única.
src/animation/met3D/  Motor, sesión y plantillas nativas de Met.3D.
paraview/     Scripts de render ParaView y datos temporales descartables.
assets/       DEM, límites, paletas meteorológicas y recursos institucionales.
data/         Datos de trabajo no versionados.
outputs/      PNG, videos y productos publicados no versionados.
website/      Biblioteca web local y ambiente Conda independiente.
docs/         Especificaciones técnicas.
```

Docker Compose monta los GRIB2 originales desde `../source` como `data/raw` en
modo de sólo lectura. No deben copiarse, moverse ni modificarse desde los
procesos del proyecto. Los índices `.idx` de cfgrib se crean junto a cada GRIB
original.

La raíz del proyecto puede ubicarse en cualquier ruta de la workstation o del
HPC. En esos ambientes, los GRIB2 deben estar disponibles bajo `data/raw/` con
la jerarquía definida por los YAML de `config/models/`, preferiblemente mediante
un montaje de sólo lectura. Las configuraciones no contienen rutas de usuario
ni rutas absolutas de una máquina.

`paraview/render_data/` contiene datos temporales preparados exclusivamente
para ParaView. `paraview/render_cache/` contiene los fotogramas de trabajo.
Ambos directorios son descartables; los videos aprobados se escriben en
`outputs/`.

- [Guía de animaciones con Met.3D](docs/animations.md#met3d)
- [Referencia de las recetas oficiales de Met.3D](docs/met3D/recipes.md)
- [Guía de ParaView](docs/paraview.md)

## Estandarización

La guía de operación explica cómo convertir pronósticos GRIB2 y ventanas
ERA5 a NetCDF. El contrato define el formato que recibe la etapa de
animación. [Guía de estandarización](docs/standardize.md) ·
[Contrato NetCDF](context/standardize.md#contrato-netcdf).

## Entorno

El entorno de referencia es Conda:

```bash
conda env create -f environment.yml
conda activate metvis3d
pip install -e .
```

El entorno unificado requiere Linux y OpenGL para las visualizaciones 3D. El
archivo incluye Met.3D, ParaView y FFmpeg, por lo que el HPC usa el mismo
`environment.yml` directamente mediante Conda, sin instalaciones externas de
esos programas.

## Desarrollo local con Docker

```bash
docker compose up --build
```

Jupyter Lab quedará disponible solo en esta Mac mediante la URL con token que
aparece en los registros del contenedor. Para abrir comandos puntuales dentro
del mismo entorno:

```bash
docker compose run --rm dev wgrib2 -version
docker compose run --rm dev python -c "import pygrib, netCDF4"
```

## Visualizaciones 3D

La biblioteca web usa el ambiente independiente `metvis3d-web`. Desde la
raíz del repositorio, cree el ambiente e instale el código web una vez.

```bash
conda env create -f website/environment.yml
conda run -n metvis3d-web python -m pip install --no-build-isolation --no-deps -e ./website
```

Inicie el sitio con el lanzador web.

```bash
conda run --no-capture-output -n metvis3d-web python website/scripts/run_website.py
```

Abra `http://127.0.0.1:8050/` y termine el arranque manual con **Ctrl+C**. La
web consulta los MP4 y sus JPG opcionales en `website/video/recent/` y
`website/video/historical/`. Recargue la página después de añadir o retirar
archivos.

- [Guía del sitio y sus vistas](docs/website.md)
- [Configuración del catálogo, eventos históricos y diseño](docs/website/configuration.md)
- [Operación y arranque automático con cron](docs/website/operation.md)
