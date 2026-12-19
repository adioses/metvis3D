# Operación del sitio web

La [guía del sitio](../website.md) explica el arranque manual con Conda. Use
esta referencia para gestionar las colecciones y configurar el arranque
automático en la máquina Linux de destino.

## Entregar y retirar videos

El flujo externo coloca los productos terminados directamente en la
colección elegida. Con el `video_root` predeterminado, los destinos son
`website/video/recent/` para fechas recientes y `website/video/historical/`
para eventos históricos. La carpeta determina la colección. Para retirar
un producto, retire el MP4 y el JPG que lo acompaña. Los cambios se reflejan
al recargar la vista.

El MP4 usa el siguiente patrón.

```text
YYYYMMDD_HHZ__animacion__escena__centro-modelo__software.mp4
```

La fecha y el ciclo identifican la referencia meteorológica UTC. Use
identificadores ASCII en minúsculas y reserve el doble guion bajo para
separar los campos. El JPG es opcional y se coloca en la misma carpeta con
el mismo nombre base. El siguiente par corresponde a una animación del
evento **Ciclón Yaku**.

```text
website/video/historical/20230304_00Z__anticyclones__south_america__ecmwf-era5__met3d.mp4
website/video/historical/20230304_00Z__anticyclones__south_america__ecmwf-era5__met3d.jpg
```

La animación debe figurar en `catalog.yaml`. Para mostrar un nombre de evento
en Históricos, registre su fecha de referencia UTC en
`historical_events.yaml`. Revise la entrega en el navegador con la colección
y la fecha o evento correspondientes. [Configuración del catálogo y los
eventos](configuration.md) · [Salida de Met.3D](../animations.md#productos-y-entrega-a-la-web).

Para publicar el video generado con `yaku.yaml`, agregue el identificador
`yaku` al catálogo. El sitio lo agrupará bajo **Ciclón Yaku** si la referencia
UTC del NetCDF es el 4 de marzo de 2023, la fecha asociada al evento. Esa
referencia es independiente de los límites del corte y de la fecha del
primer fotograma. [Configuración del catálogo](configuration.md#catálogo-de-animaciones) ·
[Ejecución manual de Yaku](../animations.md#caso-histórico-ciclón-yaku).

## Configurar el arranque automático con cron

Instale `metvis3d-web` y los [módulos web](../website.md#instalar-y-arrancar),
además de `metvis3d` y los [requisitos de render](../animations.md#requisitos-de-entrada-y-entorno).
Ambos ambientes deben estar en el mismo directorio de ambientes Conda.
Compruebe que cron está habilitado al arrancar el equipo. Desde la cuenta que
ejecutará las tareas, compruebe que puede leer el proyecto, las configuraciones
y los NetCDF, y escribir en `.runtime/`, los destinos de video y los registros.

Con `metvis3d-web` activo, pruebe el arranque desde la raíz del repositorio.
Termine la prueba con **Ctrl+C**.

```bash
python website/scripts/run_website.py
```

Con `metvis3d-web` activo, ejecute una vez el instalador desde la raíz del
repositorio y revise el crontab de la cuenta.

```bash
python website/scripts/prepare_crontab.py
crontab -l
```

El instalador registra la raíz del proyecto en `METVIS3D_PROJECT` y el
directorio común de los ambientes en `METVIS3D_ENVS`. El bloque `metvis3d`
incluye la entrada `@reboot` de la web y dos ejecuciones diarias del lote a
las **10:00 y 12:30**, según la zona horaria de cron. El lanzador llama
directamente al Python de cada ambiente y añade el directorio `bin` de
`metvis3d` al `PATH` del lote.
[Plantilla de cron](../../website/deploy/crontab) · [Lanzador de tareas](../../scripts/run_cron.sh).

Repita la instalación si cambia la ubicación del proyecto o de los ambientes.
El instalador actualiza el bloque, migra la entrada web anterior del proyecto
y conserva las demás tareas. Si había agregado entradas del lote a mano, retire
esas entradas con `crontab -e` para evitar disparos dobles. La web carga
`website/config/website.yaml` por defecto. Para usar otra configuración, pase
`--config` al instalador con una ruta absoluta o relativa a `website/`.

El instalador crea `website/logs/` y `outputs/met3d/`. El lanzador añade la
salida web a `website/logs/metvis3d-web.log` y la salida del lote a
`outputs/met3d/batch-cron.log`. El lote registra sus fallos por separado en
`outputs/met3d/batch-errors.log`.

Al arrancar el equipo, cron lanza Gunicorn una vez. Gunicorn repone los
procesos que atienden solicitudes mientras el proceso principal siga
activo. Si el proceso principal termina, el arranque siguiente será manual
o en el próximo reinicio. La web puede arrancar con las colecciones vacías.

Después de un reinicio coordinado, compruebe la apertura del sitio desde la
red prevista y revise `website/logs/metvis3d-web.log`. Tras la primera ejecución
programada del lote, compruebe que aparece el producto si había una corrida
pendiente y consulte los registros del lote si falla.

## Catálogo y archivos por HTTP

El navegador solicita el catálogo al abrir o recargar una vista. La
aplicación lee los nombres de los MP4, busca los JPG asociados y añade la
información de los YAML. Los filtros operan sobre esa lista. Al seleccionar
un video, el navegador pide sus datos de reproducción y el servidor usa
FFprobe para obtener duración y resolución del MP4.
[Catálogo](../../website/backend/src/catalog.py) ·
[Rutas de la aplicación](../../website/backend/src/application.py).

| Solicitud | Resultado |
|---|---|
| `GET /api/videos` | Catálogo con las colecciones, sus videos y las direcciones de cada recurso. |
| `GET /api/videos/<colección>/<archivo.mp4>/playback` | Duración y resolución consultadas para el MP4 seleccionado. |
| `GET /media/<colección>/<archivo>` | MP4 o JPG. El MP4 admite solicitudes parciales HTTP mediante `Range`. |
| `HEAD /download/<colección>/<archivo.mp4>` | Comprueba la disponibilidad del archivo antes de descargarlo. |
| `GET /download/<colección>/<archivo.mp4>` | Envía el MP4 como adjunto con su nombre original. |

Si se configuró `url_prefix`, antepóngalo a las rutas. En una instalación
con proxy, este debe entregar a la aplicación las rutas con ese prefijo.
La respuesta de un archivo retirado es `404` al solicitar su recurso.

## Comprobaciones manuales

Con la configuración y la colección de ejemplo, compruebe el acceso,
la lectura parcial del video y la descarga. Sustituya `web_url` o
`web_video` si cambió el prefijo, el puerto o el contenido de la colección.

```bash
web_url=http://127.0.0.1:8050
web_video=20230304_00Z__anticyclones__south_america__ecmwf-era5__met3d.mp4
curl -fsS -o /dev/null "$web_url/api/videos"
curl -fsS -D - -o /dev/null -H 'Range: bytes=0-31' "$web_url/media/historical/$web_video"
curl -fsSI "$web_url/download/historical/$web_video"
```

La solicitud parcial devuelve `206 Partial Content` y `Content-Range`. La
comprobación de la descarga devuelve `200` y `Content-Disposition` con el
nombre original del MP4.

| Caso | Qué revisar |
|---|---|
| La página no abre | Revise la dirección, el puerto y el prefijo. Consulte la terminal en arranque manual. En arranque automático, compruebe la entrada con `crontab -l` y revise el registro indicado en ella. |
| El MP4 no aparece | Revise la raíz configurada, la colección, la nomenclatura y la clave de animación en el catálogo. Recargue la página. |
| El histórico figura en **Sin evento asignado** | Compare la fecha de referencia UTC en el MP4 con la clave del mapa de eventos. |
| Falta la miniatura | Compruebe que el JPG esté en la misma carpeta y use el mismo nombre base. El video se puede seleccionar y reproducir. |
| Falta duración o resolución | Revise el registro del servicio y la disponibilidad de FFprobe en el ambiente web. |
| El enlace o la descarga indica que el video fue retirado | Recargue la página y elija un video de la lista actual. |
