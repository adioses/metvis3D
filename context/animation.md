# Reglas generales de animación

Estas reglas aplican a las animaciones de Met.3D y ParaView dentro del flujo
`estandarización → animación → publicación`.

## Entrada

La animación recibe un NetCDF estandarizado de una corrida o ventana, con
tiempos de paso uniforme y valores NoData reconocibles por las librerías de
lectura. El flujo completo comprueba estas condiciones antes de iniciar la
animación. El motor trabaja con el archivo en modo lectura, utiliza sus
tiempos nativos y conserva la representación de los NoData. Lee únicamente
los datos y metadatos que necesita para preparar la escena y nombrar la salida.

## Escena y animación

El YAML de escena define el dominio y los recursos geográficos. El YAML de
animación referencia la escena y define las capas meteorológicas, sus
variables, niveles y estilo, la cámara y el formato del video, incluidos la
resolución y los fotogramas por segundo.

## Video y miniatura

El YAML de animación define la carpeta de salida y el patrón del nombre del
MP4. Para la web se utiliza el siguiente patrón, con la fecha y hora UTC de
referencia del NetCDF:

```text
YYYYMMDD_HHZ__animacion__escena__centro-modelo__software.mp4
```

La opción `thumbnail` controla la miniatura. Con `thumbnail: true`, se usa
el **primer fotograma del video** y se guarda como JPG en la misma carpeta,
con el mismo nombre base que el MP4. Con `thumbnail: false`, se entrega el
MP4 por sí solo.

## Entrega a la web

Para entregar una animación al catálogo web, el YAML apunta directamente a la
carpeta de la colección correspondiente, `recent` o `historical`, bajo la
raíz de videos configurada por la web. El catálogo descubre el MP4 y, cuando
existe, su JPG del mismo nombre base. La escritura en la carpeta configurada
completa la entrega.

## Procesamiento periódico de Met.3D

El lote ejecuta las recetas habilitadas en orden de referencia UTC y omite los
MP4 ya entregados. La retención se aplica en la carpeta de salida configurada
y conserva los videos válidos más recientes de cada animación, escena, fuente
y motor. El lote retira el MP4 excedente y su miniatura después de verificar
una nueva entrega de la misma serie. Ante un fallo de render o verificación,
conserva las entregas anteriores.

La [guía de animaciones](../docs/animations.md) describe el lanzador y la
[operación del lote](../docs/animations.md#automatización-de-met3d).
