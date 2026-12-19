# Sitio web de Visualizaciones 3D

El sitio consulta, reproduce y permite descargar animaciones meteorológicas
terminadas. Es la tercera etapa del flujo estandarización → animación → sitio
web. Un flujo externo se encarga de incorporar, reemplazar y retirar archivos.

## Archivos y catálogo

- `website/config/website.yaml` define la raíz de videos, que por defecto es
  `website/video/`. La pertenencia a **Fechas recientes** o **Eventos
  históricos** se determina por las carpetas `recent/` y `historical/`. Las
  rutas relativas se resuelven desde `website/`.
- Se muestran los MP4 ubicados directamente en esas carpetas que siguen el
  patrón `YYYYMMDD_HHZ__animacion__escena__centro-modelo__software.mp4` y cuya
  animación está registrada en `website/config/catalog.yaml`. El catálogo
  describe qué muestra cada animación y las variables representadas. Los
  archivos que quedan fuera del catálogo se omiten individualmente.
- La fecha y hora del nombre corresponden a la referencia meteorológica en UTC.
  La escena, la fuente y la herramienta se obtienen del nombre. Las etiquetas
  de presentación de esos identificadores pueden configurarse en
  `website.yaml`. Cada video se identifica por su colección y nombre completo.
- La miniatura es un JPG opcional del mismo nombre base en la misma carpeta.
  Si falta, se conserva el acceso al MP4 con el aviso visual de la vista.
- La página consulta el catálogo al abrirse o recargarse. Los filtros operan
  sobre esa lista. La recarga refleja los archivos incorporados, reemplazados
  o retirados. Una colección vacía es válida.

## Consulta, reproducción y descarga

- En la galería, el Editorial y el Panorámico, el selector principal muestra
  fechas de referencia en **Fechas recientes** y nombres de eventos en
  **Eventos históricos**. En `website/config/historical_events.yaml` cada evento
  corresponde a una sola fecha de referencia UTC y cada fecha admite como
  máximo un evento. Por ejemplo,
  `"2023-03-04": Ciclón Yaku`. Al elegir un evento se filtran los videos por su
  fecha y se conservan sus variantes de ciclo, animación, escena, fuente y
  herramienta. Las fechas históricas sin nombre configurado se muestran en
  **Sin evento asignado**.
- La galería ofrece filtros adicionales por ciclo, animación, escena y
  herramienta. El Editorial presenta una lista de animaciones y sus versiones
  como miniaturas. El Panorámico ofrece selección de modelo y versión. La
  página de revisión enlaza a las tres vistas.
- El backend lee la duración y resolución con FFprobe al seleccionar el
  video, incluida la selección inicial del Editorial y del Panorámico. Estas
  propiedades se muestran en la ficha del reproductor cuando están
  disponibles. La lista de videos se construye a partir de sus nombres y los
  JPG. Los archivos `.metadata.yaml` quedan fuera del catálogo.
- Cada descarga comprueba que el MP4 siga disponible antes de iniciarse y
  utiliza su nombre original. Si el archivo fue retirado, se indica que
  actualice la página para consultar los videos disponibles. Si se abre un
  enlace a un video retirado, los visores muestran el aviso junto al catálogo
  disponible.
- Se usa un reproductor por vista con controles de avance, repetición,
  velocidad y pantalla completa. La entrega del MP4 admite solicitudes
  parciales HTTP. Los temas claro y oscuro comparten la preferencia guardada
  en el navegador.

## Operación

El sitio se ejecuta con Flask y Gunicorn en el ambiente `metvis3d-web`, que
incluye FFprobe. El arranque de desarrollo es manual. En producción,
`prepare_crontab.py` instala el bloque de cron de la cuenta elegida. El bloque
incluye el arranque web con `@reboot` y las tareas del lote Met.3D. Los
registros web van a `website/logs/`. El arranque admite colecciones vacías.
La generación de videos y miniaturas y la gestión de los archivos de las
colecciones corresponden al flujo externo.
[Operación de las tareas de cron](../docs/website/operation.md#configurar-el-arranque-automático-con-cron).
