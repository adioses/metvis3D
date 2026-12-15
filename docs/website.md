# Guía del sitio web de Visualizaciones 3D

El sitio es la tercera etapa del flujo **estandarización → animación → sitio web**.
Consulta, reproduce y permite descargar animaciones meteorológicas terminadas.
El flujo que genera los productos entrega los MP4 y sus miniaturas a la
colección correspondiente. [Reglas del sitio](../context/website.md) ·
[Entrega desde Met.3D](animations.md#productos-y-entrega-a-la-web).

## Instalar y arrancar

La web utiliza Flask, Jinja y Gunicorn en el ambiente independiente
`metvis3d-web`. El paquete FFmpeg de ese ambiente proporciona FFprobe para
leer la duración y la resolución de los videos. Las dependencias y sus
versiones están en [website/environment.yml](../website/environment.yml).

Desde la raíz del repositorio, cree el ambiente una vez en cada máquina.

```bash
conda env create -f website/environment.yml
```

Active el ambiente con `conda activate metvis3d-web` e instale el código web
desde la raíz del repositorio.

```bash
python -m pip install --no-build-isolation --no-deps -e ./website
```

Con el ambiente activo, inicie el
[lanzador web](../website/scripts/run_website.py) desde la raíz del proyecto.

```bash
python website/scripts/run_website.py
```

Abra `http://127.0.0.1:8050/` en la máquina que ejecuta el servicio. Con la
configuración Conda predeterminada, Gunicorn escucha en `0.0.0.0:8050`. Desde
otro equipo de la red local, use la dirección IP de la máquina que ejecuta la
web y ese mismo puerto. Termine el arranque manual con **Ctrl+C**.
[Configuración del servidor](website/configuration.md#configuración-general) ·
[Arranque automático con cron](website/operation.md#configurar-el-arranque-automático-con-cron).

## Consultar las colecciones

En **Fechas recientes**, el selector principal muestra las fechas de
referencia UTC disponibles. En **Eventos históricos**, muestra nombres de
eventos asociados a esas fechas. Por ejemplo, **Ciclón Yaku** reúne los
videos con referencia del **4 de marzo de 2023 UTC**. La opción **Sin evento
asignado** reúne videos históricos cuyas fechas carecen de un nombre
configurado. Las tarjetas y fichas conservan la fecha y el ciclo UTC de cada
video. [Configurar eventos históricos](website/configuration.md#eventos-históricos).

| Ruta | Uso |
|---|---|
| `/` | Galería principal. Muestra las colecciones con videos y filtros según la selección. Pulse una miniatura para abrir el reproductor en un diálogo. |
| `/disenos/` | Revisión de diseños. Enlaza a la galería, el Editorial y el Panorámico. |
| `/disenos/editorial` | Visor con una lista lateral de animaciones y una tira de miniaturas para elegir sus versiones, incluidas las de distintas fuentes. |
| `/disenos/panoramico` | Visor amplio con selección de modelo o fuente. Cuando hay varias versiones de la misma animación para la fuente elegida, ofrece un selector de versiones. |

El Editorial y el Panorámico muestran ambas colecciones aunque alguna esté
vacía. Los enlaces entre esos dos visores conservan el video seleccionado
cuando sigue disponible. En el Editorial, **Información de la animación**
muestra los datos de la ficha, incluida la referencia UTC.

## Reproducir y descargar

El reproductor permite pausar, desplazarse por el video, cambiar de
velocidad, repetir y abrir la pantalla completa. En la galería, pulsar la
miniatura inicia la reproducción. En el Editorial y el Panorámico, seleccione
una versión y pulse **Reproducir**. La duración y la resolución se consultan
al seleccionar el video y aparecen en la ficha si están disponibles. El
selector de tema conserva la preferencia en el navegador.

Pulse **Descargar MP4** para guardar el archivo con su nombre original.
Si el video se retiró después de cargar la página, el sitio avisa que ya
no está disponible. Recargue la página para actualizar las colecciones y
sus filtros.

## Referencias

- [Configuración del sitio, catálogo, eventos y diseño](website/configuration.md)
- [Operación y diagnóstico](website/operation.md)
