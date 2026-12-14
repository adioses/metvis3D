# Operación del sitio web

La [guía del sitio](../website.md) explica el arranque manual con Conda. Use
esta referencia para gestionar las colecciones, ejecutar el perfil Docker o
preparar el servicio en la máquina de destino.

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

## Ejecutar con Docker Compose

Desde la raíz del repositorio, use el perfil `web` del
[Compose](../../compose.yaml). El servicio monta el directorio
`./website` del equipo en `/workspace/website` dentro del contenedor. Con la
configuración versionada, el puerto se publica en
`http://127.0.0.1:8050/` del equipo anfitrión.

```bash
docker compose --profile web up --build -d web
docker compose --profile web logs -f web
```

Use `docker compose --profile web stop web` para detenerlo. Si ya está
ejecutando la web con Conda en el puerto 8050, detenga esa instancia antes
de iniciar el contenedor en el mismo puerto.

## Preparar systemd en la máquina de destino

Instale primero el [ambiente Conda y los módulos web](../website.md#instalar-y-arrancar)
en la máquina de destino. Con `metvis3d-web` activo, ejecute el
[preparador](../../website/scripts/prepare_service.py) desde la raíz del
repositorio con la cuenta que ejecutará el servicio.

```bash
python website/scripts/prepare_service.py
```

El comando genera `website/.local/metvis3d-web.service` a partir de la
[plantilla versionada](../../website/deploy/metvis3d-web.service.in) y escribe
el informe `website/validation/service-preparation.json`. La unidad contiene
el usuario, el grupo y las rutas de esa instalación. Para preparar una
configuración alternativa, pase `--config` al preparador.

En la máquina de destino, con permisos de administración, instale la unidad
y habilite el arranque automático.

```bash
sudo install -m 0644 website/.local/metvis3d-web.service /etc/systemd/system/metvis3d-web.service
sudo systemctl daemon-reload
sudo systemctl enable --now metvis3d-web.service
systemctl status metvis3d-web.service
journalctl -u metvis3d-web.service -n 50 --no-pager
```

Si actualiza una unidad ya instalada, reinicie el servicio después de
ejecutar `daemon-reload`. Tras instalarlo en el equipo final, compruebe su
estado y la apertura del sitio desde la red prevista. Compruebe también
el arranque automático después de un reinicio coordinado. El
[ROADMAP](../../context/ROADMAP.md#c-plataforma-web-piloto) registra el
piloto en red local. La comprobación en la máquina de destino y la
publicación en Internet corresponden al despliegue final.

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
| La página no abre | Compruebe si Gunicorn está en ejecución y revise la dirección, el puerto y el prefijo. Consulte la terminal, los registros de Compose o el diario de systemd según el arranque. |
| El MP4 no aparece | Revise la raíz configurada, la colección, la nomenclatura y la clave de animación en el catálogo. Recargue la página. |
| El histórico figura en **Sin evento asignado** | Compare la fecha de referencia UTC en el MP4 con la clave del mapa de eventos. |
| Falta la miniatura | Compruebe que el JPG esté en la misma carpeta y use el mismo nombre base. El video se puede seleccionar y reproducir. |
| Falta duración o resolución | Revise el registro del servicio y la disponibilidad de FFprobe en el ambiente web. |
| El enlace o la descarga indica que el video fue retirado | Recargue la página y elija un video de la lista actual. |
