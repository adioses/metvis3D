# Configuración del sitio web

La configuración web está en [website/config/](../../website/config). Las
rutas relativas declaradas en `website.yaml` se resuelven desde `website/`.
Las rutas absolutas permiten ubicar las colecciones u otros YAML fuera del
repositorio. [Guía del sitio](../website.md).

## Configuración general

[website.yaml](../../website/config/website.yaml) se lee al arrancar el
servicio. Reinicie Gunicorn al cambiar este archivo o al seleccionar otro
con `--config`.

| Clave | Uso |
|---|---|
| `title` | Nombre que se muestra en el sitio. |
| `video_root` | Raíz que contiene `recent/` e `historical/`. El valor predeterminado `video` apunta a `website/video/`. |
| `catalog` | Ruta al YAML de animaciones habilitadas. El valor predeterminado es `config/catalog.yaml`. |
| `historical_events` | Ruta al YAML de nombres de eventos por fecha UTC. Si se omite, se usa `config/historical_events.yaml`. |
| `collections.recent`, `collections.historical` | Etiquetas de las dos colecciones. Las claves conservan su correspondencia con los nombres de carpeta. |
| `server.host`, `server.port` | Dirección y puerto de escucha de Gunicorn. La configuración versionada usa `0.0.0.0` y `8050`. |
| `server.workers`, `server.threads`, `server.timeout` | Procesos, hilos por proceso y tiempo de espera del servidor, en segundos para `timeout`. |
| `url_prefix` | Prefijo de las páginas, los recursos y la API. Use una cadena vacía para servir en la raíz o un valor como `/visualizaciones`, sin barra final. |
| `playback.speeds`, `playback.initial_speed`, `playback.loop` | Velocidades disponibles, velocidad inicial y repetición inicial. Use una velocidad inicial incluida en la lista. |
| `video_labels.scene`, `video_labels.source`, `video_labels.software` | Mapas de presentación por identificador. `title` fija la etiqueta y `order` su prioridad. En las fuentes, `kind: forecast` hace que la ficha use «Corrida» para la referencia UTC. |

El lanzador usa `config/website.yaml` por defecto. Desde la raíz del repositorio
y con `metvis3d-web` activo, indique la ruta absoluta o relativa a `website/`
para seleccionar otra configuración.

```bash
python website/scripts/run_website.py \
  --config /ruta/al/website.yaml
```

## Catálogo de animaciones

En [catalog.yaml](../../website/config/catalog.yaml), agregue una entrada
bajo `animations` con el identificador que figura entre el primer y el
segundo separador `__` del nombre del MP4. Conserve las demás entradas del
mapa. Un video sólo se lista cuando su nombre cumple la nomenclatura y su
animación figura en el catálogo.

```yaml
animations:
  anticyclones:
    title: Anticiclones
    description: Visualización de presión al nivel del mar y circulación del viento sobre Sudamérica.
    order: 5
```

Si se omite `title`, el sitio presenta el identificador. El orden ascendente
de `order` determina la prioridad de presentación. La descripción explica el
producto meteorológico y puede consultarse al seleccionar un video. Las
etiquetas de escena, fuente y herramienta se configuran en `website.yaml` y
son opcionales para esos identificadores. Sus valores se extraen del nombre
del MP4.

## Eventos históricos

En [historical_events.yaml](../../website/config/historical_events.yaml),
cada clave es una fecha de referencia UTC en formato `YYYY-MM-DD` y su valor
es el nombre que verá el usuario.

```yaml
"2023-03-04": Ciclón Yaku
```

Asigne como máximo un evento a cada fecha y utilice una sola fecha de
referencia por evento. El sitio aplica la asociación a todos los ciclos y
animaciones de esa fecha que estén en `historical/`. El selector ofrece
**Todos los eventos**, los eventos con videos disponibles y, cuando
corresponde, **Sin evento asignado**. En `recent/` se sigue consultando por
fecha de referencia.

## Diseño editorial

[designs.yaml](../../website/config/designs.yaml) configura la vista
Editorial. `editorial_filters` ordena y rotula sus selectores. Las claves
disponibles son `date`, `cycle`, `scene` y `software`. La configuración
versionada muestra fecha, escena y herramienta. El selector `date` pasa a
llamarse **Evento** al elegir Históricos.

`editorial_animations` permite ajustar `title` y `short_description` de las
animaciones en esa vista. Por ejemplo, la animación `clouds` se presenta como
**Nubosidad y precipitación** en el Editorial. Su identificador en el nombre
del archivo sigue siendo `clouds`.

## Aplicar cambios

| Cambio | Acción |
|---|---|
| MP4 o JPG añadido, reemplazado o retirado | Recargue la vista. |
| Título, descripción u orden de una animación en `catalog.yaml` | Recargue la vista. |
| Nombre o fecha en `historical_events.yaml` | Recargue la vista. |
| Filtros o textos en `designs.yaml` | Recargue el Editorial. |
| Rutas, conexión, etiquetas o reproducción en `website.yaml` | Reinicie el servicio y abra la dirección resultante. |

[Operación de las colecciones y del servicio](operation.md).
