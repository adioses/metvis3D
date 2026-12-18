"""Composición de actores y sesión en el formato nativo de Met.3D."""

from datetime import datetime
from itertools import product
from math import isfinite, log, radians, tan
from pathlib import Path
import struct
from uuid import uuid4

from jinja2 import Environment, FileSystemLoader, StrictUndefined
import numpy as np
import yaml

from .colour_bands import assign_fill_limits, encode_met3d_rgb_colour, read_colour_bands


NATIVE_DIRECTORY = Path(__file__).resolve().parent
DATASET_NAME = "standardized_data"
STREAMLINES_DATASET = "streamlines"


def qt_bytes(value: bytes) -> str:
    """Escapa la representación binaria que recibe QSettings."""
    return "".join("\\0" if byte == 0 else f"\\x{byte:02x}" for byte in value)


def qt_colour(rgba: list[int]) -> str:
    """Serializa el color y su opacidad como QColor."""
    if len(rgba) != 4 or any(type(value) is not int or not 0 <= value <= 255 for value in rgba):
        raise ValueError(f"Se esperaba un color RGBA con cuatro enteros de 0 a 255: {rgba}.")
    red, green, blue, alpha = (value * 257 for value in rgba)
    return f"@Variant({qt_bytes(struct.pack('>IB5H', 67, 1, alpha, red, green, blue, 0))})"


def qt_time(valid_time: datetime) -> str:
    """Serializa un tiempo UTC como QDateTime."""
    julian_day = valid_time.toordinal() + 1721425
    milliseconds = ((valid_time.hour * 60 + valid_time.minute) * 60 + valid_time.second) * 1000
    milliseconds += valid_time.microsecond // 1000
    # QSettings escribe el indicador de nulidad de QVariant antes de la fecha Qt.
    return f"@DateTime({qt_bytes(struct.pack('>IBQIB', 16, 0, julian_day, milliseconds, 1))})"


def qt_actor_variable(field: str, level: str, derived: bool = False) -> dict:
    """Identifica la variable del actor en la fuente nativa o derivada."""
    level_type = {"pressure": 1, "surface": 0}[level]
    level_label = {"pressure": "Pressure Levels", "surface": "Single Level"}[level]
    identifier = uuid4()
    uuid_variant = qt_bytes(struct.pack(">II", 127, 6) + b"QUuid\0" + identifier.bytes)
    return {
        "field": field,
        "level_type": level_type,
        "display_name": f"{field} ({level_label})",
        "data_source": f"{DATASET_NAME} derived" if derived else DATASET_NAME,
        "group": f"%7B{identifier}%7D",
        "uuid": f"@Variant({uuid_variant})",
    }


def qt_legend_rectangle(position: dict, description: str) -> str:
    """Serializa el rectángulo de una leyenda en coordenadas de pantalla."""
    x, y, width, height = (position[key] for key in ("x", "y", "width", "height"))
    if not (-1 <= x < x + width <= 1 and -1 <= y - height < y <= 1):
        raise ValueError(f"{description}: la leyenda debe quedar dentro de la pantalla.")
    return f"@Variant({qt_bytes(struct.pack('>I4d', 20, x, y, width, height))})"


def prepare_filled_contours(actor: dict, fields: dict, scene: dict) -> None:
    """Prepara las bandas, la leyenda y las líneas opcionales de un campo de superficie."""
    palette_file = actor["colourmap_file"]
    description = f"Relleno {actor['name']}, paleta {palette_file}"
    palette = yaml.safe_load(palette_file.read_text(encoding="utf-8"))
    bands = read_colour_bands(palette, description)
    scale = actor.get("value_scale", 1)
    if not isfinite(scale) or scale <= 0 or ("value_scale" not in actor and actor["field"]["units"] != palette["units"]):
        raise ValueError(f"{description}: se requiere value_scale positivo para convertir "
                         f"de {actor['field']['units']} a {palette['units']}.")
    draped = actor["type"] == "surface_filled_contours"
    if not draped and not scene["view_pressure"]["top_hpa"] <= actor["display_pressure_hpa"] <= scene["view_pressure"]["bottom_hpa"]:
        raise ValueError(f"{description}: el plano gráfico queda fuera de la escena.")
    lines = actor.get("lines")
    if lines is not None:
        if not isfinite(lines["width"]) or lines["width"] <= 0 or len(bands) < 2:
            raise ValueError(f"{description}: las líneas requieren grosor positivo y límites entre bandas.")
        levels = [band["upper"] / scale for band in bands[:-1]]
        if draped:
            qt_colour(lines["colour"])
            offset = float(np.float32(actor.get("interpolation_center", 0)))
            actor["line_levels"] = [float(np.float32(level) - np.float32(offset)) for level in levels]
        else:
            actor["line_variable"] = qt_actor_variable(fields["native"], "surface")
            actor["line_levels"] = ", ".join(f"{level:.17g}" for level in levels)

    legend = actor["legend"]
    x, y, width, height = (legend["position"][key] for key in ("x", "y", "width", "height"))
    spacing = legend["row_spacing"]
    if not height <= spacing or y + spacing > 1:
        raise ValueError(f"{description}: la leyenda requiere filas separadas y el título dentro de la pantalla.")
    title_position = qt_bytes(struct.pack(">I2d", 26, x, y + spacing))
    title = legend.get("title", f"{actor['name']} [{palette['units']}]")
    labels = [{"text": title, "position": f"@Variant({title_position})"}]
    tick_values = legend.get("tick_values")
    if tick_values is not None and set(tick_values) - {band["lower"] for band in bands if band["lower"] is not None}:
        raise ValueError(f"{description}: las marcas de leyenda deben coincidir con límites inferiores de las bandas.")
    high_values_at_top = legend.get("high_values_at_top", False)
    label_x = x + width + legend["label_spacing"]
    assign_fill_limits(bands, scale, actor.get("interpolation_center"), description)
    for index, band in enumerate(bands):
        row = len(bands) - 1 - index if high_values_at_top else index
        row_y = y - row * spacing
        band["legend_rectangle"] = qt_legend_rectangle(
            {"x": x, "y": row_y, "width": width, "height": height}, description)
        if tick_values is None:
            label_position = qt_bytes(struct.pack(">I2d", 26, label_x, row_y - height / 2))
            labels.append({"text": band["label"], "position": f"@Variant({label_position})"})
        elif band["lower"] in tick_values:
            boundary_y = row_y - height if high_values_at_top else row_y
            label_position = qt_bytes(struct.pack(">I2d", 26, label_x, boundary_y))
            label = band["label"] if band["extend_above"] else f"{band['lower']:g}"
            labels.append({"text": label, "position": f"@Variant({label_position})"})
        if not draped:
            band["variable"] = qt_actor_variable(fields["fill"], "surface")
        band["transfer_function"] = f"{actor['name']} - banda {band['index']:02d}"
    if draped:
        actor["topography"] = qt_actor_variable(actor["topography_field"], "surface")
        actor["shading"] = qt_actor_variable(fields["fill"], "surface")
    actor.update(bands=bands, legend_labels=labels, lines=lines)


def prepare_wind_particles(actor: dict, boxes: list[dict], area: dict, metadata: dict,
                           step_seconds: int, scene_pressure: dict) -> None:
    """Vincula los vientos isobáricos y crea una caja de siembra por nivel nativo."""
    description = f"{metadata['description']}, partículas de viento"
    if len(metadata["valid_times"]) < 2 or not actor["trail_hours"] > 0 or actor["trail_hours"] * 3600 % step_seconds:
        raise ValueError(f"{description}: el rastro debe abarcar un número entero de intervalos nativos.")
    substeps = actor["substeps_per_data_timestep"]
    if type(substeps) is not int or not 3 <= substeps <= 1000:
        raise ValueError(f"{description}: los subpasos deben ser un entero entre 3 y 1000.")
    spacing = actor["seed_spacing_degrees"]
    if not isfinite(spacing) or not spacing > 0 or not actor["sphere_radius"] > actor["tube_radius"] > 0:
        raise ValueError(f"{description}: se requiere separación positiva y radio de esfera mayor que el del rastro.")
    pressure = actor["pressure"]
    if not scene_pressure["top_hpa"] <= pressure["top_hpa"] < pressure["bottom_hpa"] <= scene_pressure["bottom_hpa"]:
        raise ValueError(f"{description}: la capa de dibujo queda fuera del volumen de escena.")
    levels = actor["seed_pressure_levels_hpa"]
    if not levels or any(not pressure["top_hpa"] <= level <= pressure["bottom_hpa"] for level in levels):
        raise ValueError(f"{description}: se requieren niveles de siembra dentro de la capa de dibujo.")
    for method, options in (("integration_method", ("euler", "runge_kutta")),
                            ("interpolation_method", ("lagranto", "trilinear"))):
        if actor[method] not in options:
            raise ValueError(f"{description}: {method} debe ser uno de {options}.")
        actor[f"{method}_index"] = options.index(actor[method])

    available = metadata["area"]
    west, east = max(area["west"], available["west"]), min(area["east"], available["east"])
    south, north = max(area["south"], available["south"]), min(area["north"], available["north"])
    if not west < east or not south < north:
        raise ValueError(f"{description}: no hay dominio común para la siembra.")
    rectangle = qt_bytes(struct.pack(">I4d", 20, west, south, east - west, north - south))
    spacing_variant = qt_bytes(struct.pack(">I3f", 84, spacing, spacing, 1.0))
    actor.update(
        box_name=f"{boxes[0]['name']}_particles", box_index=len(boxes) + 1,
        wind_variables=[qt_actor_variable(actor[role], "pressure") for role in ("wind_u", "wind_v", "wind_omega")],
        geometry_forward_hours=step_seconds / 3600, spacing_variant=f"@Variant({spacing_variant})",
        seed_boxes=[{"name": f"{boxes[0]['name']}_seed_{level:g}",
                     "pressure": {"bottom_hpa": level, "top_hpa": level},
                     "area_variant": f"@Variant({rectangle})"} for level in levels],
    )
    boxes.append({"name": actor["box_name"], "pressure": pressure})
    boxes.extend(actor["seed_boxes"])


def volume_fields(actor: dict) -> list[dict]:
    """Devuelve los campos en el orden de composición del raycaster."""
    if "fields" not in actor:
        return [actor]
    if actor.get("render_mode") != "dvr" or "field" in actor or not 1 <= len(actor["fields"]) <= 2:
        raise ValueError(f"Volumen {actor['name']}: fields requiere DVR y uno o dos campos, sin field.")
    return actor["fields"]


def prepare_referenced_dvr_scale(field: dict, style: dict, volume_name: str, actors: list[dict]) -> dict:
    """Recorta la escala HCL de una sección al umbral inclusivo del volumen."""
    description = f"DVR de {field['name']}"
    reference = style["colour_reference"]
    layers = [layer for section in actors
              if section["type"] == "horizontal_section" and section["name"] == reference["section"]
              for layer in section["layers"] if layer.get("name") == reference["layer"]]
    if len(layers) != 1 or layers[0]["type"] != "filled_contours" or layers[0]["field"] != field:
        raise ValueError(f"{description}: {reference['section']}/{reference['layer']} debe identificar "
                         "un único relleno del mismo campo que el volumen.")
    layer = layers[0]
    minimum, maximum, scale = layer["minimum"], layer["maximum"], layer["value_scale"]
    threshold = style["threshold"]
    if not all(isfinite(value) for value in (minimum, maximum, scale, threshold)) or not (
            scale > 0 and minimum < threshold <= maximum):
        raise ValueError(f"{description}: el umbral debe estar entre {minimum:g} y {maximum:g} "
                         f"{layer['units']} y superar el mínimo. La escala debe ser positiva y finita.")
    # El recorte conserva el color original del umbral dentro de la rampa de la sección.
    fraction = (threshold - minimum) / (maximum - minimum)
    threshold_luminance = layer["dark_luminance"] + fraction * (layer["light_luminance"] - layer["dark_luminance"])
    return {
        **layer,
        "colourbar_name": f"{volume_name} [{layer['units']}]",
        "label": f"{volume_name} <= {threshold:g} {layer['units']}",
        "minimum_data": minimum / scale, "maximum_data": threshold / scale,
        "light_luminance": threshold_luminance,
        "extend_below_min": True, "extend_above_max": False,
        "tick_labels": 3, "tick_marks": 3,
    }


def prepare_dvr_colourbar(definition: dict, volume_name: str, actors: list[dict]) -> dict:
    """Configura la transferencia de un campo y aplica su corte en unidades nativas."""
    field, style = definition["field"], definition["style"]
    description = f"DVR de {field['name']}"
    opacity, steps = style["opacity"], style["colour_steps"]
    if not 0 <= opacity <= 1 or type(steps) is not int or steps < 2:
        raise ValueError(f"{description}: se requiere opacidad entre 0 y 1 y al menos dos pasos de color.")

    if "colour_reference" in style:
        scale = prepare_referenced_dvr_scale(field, style, volume_name, actors)
    else:
        threshold, visible = style["threshold"], style["visible"]
        if not isfinite(threshold) or visible not in ("below", "above"):
            raise ValueError(f"{description}: el corte requiere un umbral finito y visible: below o above.")
        # Una rampa transparente empieza en el umbral exacto, con alfa cero.
        # Con opacidad constante, excluir el umbral con el siguiente float32 visible.
        if visible == "below":
            minimum = style["minimum"]
            maximum = float(np.nextafter(np.float32(threshold), np.float32(-np.inf)))
        else:
            minimum = (threshold if "colour_rgb" in style
                       else float(np.nextafter(np.float32(threshold), np.float32(np.inf))))
            maximum = style["maximum"]
        if not all(isfinite(value) for value in (minimum, maximum)) or minimum >= maximum:
            raise ValueError(f"{description}: el corte {threshold:g} deja un rango de color inválido.")
        scale = {
            **style,
            "minimum_data": minimum, "maximum_data": maximum, "value_scale": 1,
            "extend_below_min": visible == "below", "extend_above_max": visible == "above",
        }
        if "colour_rgb" in style:
            rgb = style["colour_rgb"]
            if visible != "above" or len(rgb) != 3 or any(type(value) is not int or not 0 <= value <= 255 for value in rgb):
                raise ValueError(f"{description}: la rampa creciente requiere visible: above y un color RGB de 0 a 255.")
            scale["colour_xyz"] = encode_met3d_rgb_colour(rgb)
    return {
        **scale, "opacity": opacity, "colour_steps": steps,
        "colourbar_rectangle": qt_legend_rectangle(style["legend_position"], description),
    }


def prepare_accumulation_note(note: dict, reference: datetime, suffix: str = "") -> dict:
    """Rotula el inicio del acumulado y el NoData de la inicialización."""
    position = note["position"]
    encoded_position = qt_bytes(struct.pack(">I2d", 26, position["x"], position["y"]))
    return {
        **note, "position_variant": f"@Variant({encoded_position})",
        "text": f"Precipitación desde {reference:%Y-%m-%d %H UTC} | +0 sin dato de lluvia{suffix}",
    }


def prepare_surface_shading(shading: dict, description: str) -> dict:
    """Prepara la transferencia continua de un campo de superficie."""
    minimum, maximum = shading["minimum"], shading["maximum"]
    opacity, steps = shading["opacity"], shading["colour_steps"]
    if shading.get("transparent_zero", False) is not False:
        raise ValueError(f"{description}: el pseudocolor de superficie requiere transparent_zero: false.")
    if "accumulation" in shading and minimum < 0:
        raise ValueError(f"{description}: el mínimo de precipitación acumulada debe ser no negativo.")
    if not (isfinite(minimum) and isfinite(maximum) and minimum < maximum and 0 <= opacity <= 1
            and type(steps) is int and steps >= 2):
        raise ValueError(f"{description}: rango, opacidad o número de pasos inválidos para el sombreado.")
    return {
        **shading,
        "minimum_data": minimum, "maximum_data": maximum, "value_scale": 1,
        "extend_below_min": True, "extend_above_max": True,
        "colourbar_rectangle": qt_legend_rectangle(shading["legend_position"], description),
        "variable": qt_actor_variable(shading["field"], "surface"),
    }


def fit_camera(camera: dict, area: dict, pressure: dict, output: dict) -> dict:
    """Centra la cámara y encuadra el volumen proyectado conservando sus ejes."""
    projection = camera.get("projection", "perspective")
    if projection not in ("perspective", "orthographic"):
        raise ValueError(f"Proyección de cámara desconocida: {projection}.")
    if camera["framing"] == "fixed":
        return {**camera, "far_plane": 500}
    if projection == "orthographic":
        raise ValueError("La cámara ortográfica requiere framing: fixed.")
    if camera["framing"] != "adaptive":
        raise ValueError(f"Encuadre desconocido: {camera['framing']}. Use adaptive o fixed.")

    coordinates = ("longitude", "latitude", "world_z")
    up = np.array([camera["y_axis"][key] for key in coordinates], dtype=float)
    forward = np.array([camera["z_axis"][key] for key in coordinates], dtype=float)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, up)
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)

    # Met.3D usa 45° de apertura vertical y una altura logarítmica entre 1050 y 20 hPa.
    world_z = [camera["vertical_scaling"] * log(1050 / pressure[key]) / log(1050 / 20)
               for key in ("bottom_hpa", "top_hpa")]
    corners = np.array(list(product((area["west"], area["east"]),
                                    (area["south"], area["north"]), world_z)))
    centre = corners.mean(axis=0)
    offsets = corners - centre
    aspect = output["width_px"] / output["height_px"]
    half_height = tan(radians(45 / 2)) * camera["viewport_fraction"]
    # Cada esquina debe caber en su apertura a la profundidad que tiene en la vista.
    distance = max(np.maximum(abs(offsets @ right) / (half_height * aspect),
                              abs(offsets @ up) / half_height) - offsets @ forward)
    origin = dict(zip(coordinates, centre - distance * forward))
    return {**camera, "origin": origin, "far_plane": max(500, 2 * distance)}


def resolve_area(domain: str, scene: dict, metadata: dict) -> dict:
    """Resuelve el dominio común de los actores y la preparación del viento."""
    if domain == "intersection":
        scene_area, netcdf_area = scene["area"], metadata["area"]
        area = {
            "west": max(scene_area["west"], netcdf_area["west"]),
            "south": max(scene_area["south"], netcdf_area["south"]),
            "east": min(scene_area["east"], netcdf_area["east"]),
            "north": min(scene_area["north"], netcdf_area["north"]),
        }
    elif domain == "netcdf":
        area = metadata["area"]
    elif domain == "scene":
        area = scene["area"]
    else:
        raise ValueError(f"Dominio de animación inválido: {domain!r}. Use intersection, netcdf o scene.")
    width, height = area["east"] - area["west"], area["north"] - area["south"]
    if width <= 0 or height <= 0:
        raise ValueError(f"{metadata['description']}: el dominio {domain} de la escena {scene['name']} "
                         "no tiene extensión horizontal positiva.")
    return area


def surface_contour_labels(netcdf_file: Path, actor: dict, area: dict, contour_levels: list[float]) -> list[dict]:
    """Selecciona posiciones interiores sobre las isolíneas del fotograma."""
    from contourpy import contour_generator
    from netCDF4 import Dataset

    with Dataset(netcdf_file) as source:
        longitude = np.asarray(source["longitude"][:])
        latitude = np.asarray(source["latitude"][:])
        lon_order, lat_order = np.argsort(longitude), np.argsort(latitude)
        values = source[actor["variable"]["field"]][0][np.ix_(lat_order, lon_order)]
    contours = contour_generator(x=longitude[lon_order], y=latitude[lat_order], z=values, corner_mask=False)
    west, south, east, north = (area[key] for key in ("west", "south", "east", "north"))
    origin = np.array([west, south])
    extent = np.array([east-west, north-south])
    paths = []
    for value in contour_levels:
        for line in contours.lines(value):
            if len(line) >= 12:
                length = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
                closed = np.allclose(line[0], line[-1])
                paths.append((closed, length, value, line))
    labels = []
    occupied = []
    # Los contornos cerrados ayudan a localizar los centros de presión.
    for _, _, value, line in sorted(paths, key=lambda row: row[:2], reverse=True):
        for fraction in (.50, .33, .67, .20, .80):
            point = line[round(fraction*(len(line)-1))]
            position = (point-origin)/extent
            if np.any(position < .065) or np.any(position > .935):
                continue
            if any(np.linalg.norm((position-other)/[.075, .085]) < 1 for other in occupied):
                continue
            coordinates = struct.pack(">I3f", 84, *point, actor["display_pressure_hpa"]-.1)
            labels.append({"text": f"{value:g}", "position": f"@Variant({qt_bytes(coordinates)})"})
            occupied.append(position)
            break
        if len(labels) >= actor.get("label_limit", 13):
            break
    return labels


def write_scene(runtime: Path, netcdf_file: Path, scene: dict, animation: dict,
                metadata: dict, valid_times: list[datetime], step_seconds: int,
                for_render: bool) -> list[Path]:
    """Genera cajas, actores, fuentes de datos y sesión a partir de los YAML."""
    templates = Environment(
        loader=FileSystemLoader(NATIVE_DIRECTORY), undefined=StrictUndefined,
        trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True,
    )
    templates.filters["qcolour"] = qt_colour
    domain = animation.get("domain")
    area = resolve_area(domain, scene, metadata)
    width, height = area["east"] - area["west"], area["north"] - area["south"]
    print(f"Dominio {domain}: O={area['west']:.4f} S={area['south']:.4f} "
          f"E={area['east']:.4f} N={area['north']:.4f}.", flush=True)
    rectangle = qt_bytes(struct.pack(">I4d", 20, area["west"], area["south"], width, height))
    area_variant = f"@Variant({rectangle})"
    camera = fit_camera(animation["camera"], area, scene["view_pressure"], animation["output"])

    boxes = [{"name": f"{scene['name']}_scene", "pressure": scene["view_pressure"]}]
    frames_directory = runtime / "frames"
    frames_directory.mkdir()
    session_file = runtime / "animation.session.config"
    boxes_file = runtime / "bounding_boxes.bbox.conf"
    # La interfaz limita el valor del paso. Mostrarlo en la unidad nativa más amplia.
    for step_unit, seconds_per_unit in ((3, 86400), (2, 3600), (1, 60), (0, 1)):
        if step_seconds % seconds_per_unit == 0:
            session_step = step_seconds // seconds_per_unit
            break
    context = {
        "scene": scene, "camera": camera, "boxes": boxes, "area_variant": area_variant,
        "dataset_name": DATASET_NAME, "netcdf_directory": netcdf_file.parent,
        "netcdf_filename": netcdf_file.name, "output": animation["output"],
        "streamlines_directory": metadata.get("streamlines_directory"),
        "streamlines_dataset_name": STREAMLINES_DATASET,
        "frames_directory": frames_directory, "session_file": session_file,
        "bounding_boxes_file": boxes_file, "for_render": for_render,
        "reference_time": qt_time(metadata["reference"]),
        "initial_valid_time": qt_time(valid_times[0]), "final_valid_time": qt_time(valid_times[-1]),
        "range_seconds": int((valid_times[-1] - valid_times[0]).total_seconds()),
        "step_seconds": step_seconds, "session_step": session_step, "session_step_unit": step_unit,
        "model_name": metadata["model"].upper(),
        "saved_views": f"@Variant({qt_bytes(struct.pack('>4I', 9, 1, 2, 0))})",
    }
    actor_files = []
    derived_inputs = {}
    surface_layers = []
    precipitation = (animation.get("data_preparation") or {}).get("precipitation")
    precipitation_field = precipitation["field"] if precipitation is not None else None
    precipitation_label = precipitation["labels"][precipitation["mode"]] if precipitation is not None else None

    def pressure_variable(field: dict) -> dict:
        """Vincula un campo isobárico y las entradas de su diagnóstico nativo."""
        for role, variable in field.get("derived_from", {}).items():
            if role in derived_inputs and derived_inputs[role] != variable:
                raise ValueError(f"El campo derivado {field['name']} asigna dos variables a {role}.")
            derived_inputs[role] = variable
        return qt_actor_variable(field["name"], "pressure", "derived_from" in field)

    for index, definition in enumerate(animation["actors"], 1):
        actor = dict(definition)
        actor_type = actor["type"]
        template_type = actor_type
        colourbars = []
        native_actors = []
        if actor_type in ("isosurface", "volume"):
            template_type = "volume"
            render_mode = "isosurface" if actor_type == "isosurface" else actor["render_mode"]
            if render_mode not in ("isosurface", "dvr"):
                raise ValueError(f"Modo de volumen desconocido para {actor['name']}: {render_mode}.")
            pressure = actor["pressure"]
            if not (scene["view_pressure"]["top_hpa"] <= pressure["top_hpa"]
                    < pressure["bottom_hpa"] <= scene["view_pressure"]["bottom_hpa"]):
                raise ValueError(f"La capa de {actor['name']} ({pressure}) queda fuera del volumen de escena.")
            box_name = f"{scene['name']}_volume_{index}"
            boxes.append({"name": box_name, "pressure": pressure})
            actor.update(box_index=len(boxes), box_name=box_name, render_mode=render_mode,
                         volume_variables=[])
            ray_step = actor["style"]["ray_step_size"]
            if render_mode == "dvr" and (not isfinite(ray_step) or ray_step <= 0):
                raise ValueError(f"Volumen {actor['name']}: el paso de rayo debe ser positivo y finito.")
            for field in volume_fields(actor):
                variable = pressure_variable(field["field"])
                if render_mode == "dvr":
                    colourbar = prepare_dvr_colourbar(field, actor["name"], animation["actors"])
                    variable["transfer_function"] = colourbar["colourbar_name"]
                    if any(bar["colourbar_name"] == variable["transfer_function"] for bar in colourbars):
                        raise ValueError(f"Volumen {actor['name']}: cada campo DVR requiere una función de transferencia distinta.")
                    colourbars.append(colourbar)
                actor["volume_variables"].append(variable)
        elif actor_type in ("filled_contours", "surface_filled_contours"):
            if actor["field"]["name"] == precipitation_field:
                actor["legend"] = {**actor["legend"], "title": precipitation_label}
            prepare_filled_contours(actor, metadata["filled_contour_fields"][actor["name"]], scene)
            if actor_type == "surface_filled_contours":
                # La transferencia de la primera banda identifica la paleta en el shader.
                marker = -1_000_000.0 - index * 2
                first_band = actor["bands"][0]
                first_band.update(transfer_minimum=marker, transfer_maximum=marker + 1)
                actor.update(palette_marker=marker, shading_transfer=first_band["transfer_function"])
                surface_layers.append(actor)
            native_actors.extend(("colour_band", f"{index:02d}_colour_band_{band['index']:02d}", band)
                                 for band in actor["bands"])
            native_actors.append(("band_legend", f"{index:02d}_band_legend", actor))
            if note := actor.get("accumulation_note"):
                native_actors.append(("accumulation_note", f"{index:02d}_accumulation_note",
                                      prepare_accumulation_note(note, metadata["reference"])))
        elif actor_type == "surface_contours":
            minimum, maximum, step = (float(actor[key]) for key in ("min", "max", "step"))
            if not all(map(isfinite, (minimum, maximum, step))) or not (minimum <= maximum and step > 0):
                raise ValueError(f"Contornos de {actor['field']}: se requiere min <= max y step positivo.")
            if not scene["view_pressure"]["top_hpa"] <= actor["display_pressure_hpa"] <= scene["view_pressure"]["bottom_hpa"]:
                raise ValueError(f"Contornos de {actor['field']}: el plano gráfico queda fuera de la escena.")
            count = int(np.floor((maximum-minimum)/step + 1e-9)) + 1
            levels = [minimum+i*step for i in range(count)]
            actor["line_levels"] = ", ".join(f"{level:.12g}" for level in levels)
            actor["variable"] = qt_actor_variable(metadata["surface_contour_fields"][actor["name"]], "surface")
            if actor.get("labels") and len(valid_times) == 1:
                labels = surface_contour_labels(netcdf_file, actor, area, levels)
                if labels:
                    native_actors.append(("surface_contour_labels", f"{index:02d}_contour_labels",
                                          {**actor, "labels": labels}))
            actor["edge_labels"] = actor.get("labels", False) and len(valid_times) > 1
        elif actor_type == "precomputed_streamlines":
            colour = actor["vorticity_colourbar"]
            limit = colour["limit_1e5_s1"]
            if not isfinite(limit) or limit <= 0 or len(colour["colours"]) != 3:
                raise ValueError(f"{actor['name']}: la vorticidad requiere un límite positivo y tres colores.")
            colourbar_name = f"{actor['name']} − Vorticidad relativa"
            actor["colourbar_name"] = colourbar_name
            nodes = [
                {"position": position, "xyz": encode_met3d_rgb_colour(colour["colours"][i])}
                for position, i in ((0, 0), (1, 2), (.5, 1))
            ]
            colourbars.append({
                "colourbar_name": colourbar_name, "label": "Vorticidad relativa (10⁻⁵ s⁻¹)",
                "colour_nodes": nodes, "opacity": 1.0, "orientation": 1,
                "extend_above_max": True, "extend_below_min": True,
                "minimum_data": -limit, "maximum_data": limit, "value_scale": 1.,
                "colour_steps": 256, "label_size": 15, "tick_labels": 3, "tick_marks": 5,
                "colourbar_rectangle": qt_legend_rectangle(colour["position"], colourbar_name),
            })
        elif actor_type == "wind_particles":
            prepare_wind_particles(actor, boxes, area, metadata, step_seconds, scene["view_pressure"])
        elif actor_type == "horizontal_section":
            actor["effective_pressure_hpa"] = metadata["section_levels"][actor["name"]]
            actor["fields"] = []
            actor["wind"] = None
            for layer in actor["layers"]:
                if layer["type"] == "wind_barbs":
                    actor["wind"] = layer
                    for component in ("wind_u", "wind_v"):
                        variable = qt_actor_variable(layer[component], "pressure")
                        actor[component] = variable
                        actor["fields"].append({"variable": variable, "layer": layer,
                                                "render_mode": "disabled"})
                    continue

                layer = dict(layer)
                scale = layer["value_scale"]
                if not scale > 0 or not layer["minimum"] < layer["maximum"]:
                    raise ValueError(f"Sección {actor['name']}: rango o escala inválidos para {layer['field']['name']}.")
                layer["minimum_data"] = layer["minimum"] / scale
                layer["maximum_data"] = layer["maximum"] / scale
                if layer["type"] == "filled_contours":
                    layer["colourbar_rectangle"] = qt_legend_rectangle(layer["legend_position"],
                                                                      f"Sección {actor['name']}")
                    layer["colourbar_name"] = f"{actor['name']} {layer['label']}"
                    colourbars.append(layer)
                    render_mode = "filled contours"
                else:
                    if not layer["interval"] > 0:
                        raise ValueError(f"Sección {actor['name']}: el intervalo de contornos debe ser positivo.")
                    layer["interval_data"] = layer["interval"] / scale
                    render_mode = "line contours"
                actor["fields"].append({"variable": pressure_variable(layer["field"]), "layer": layer,
                                        "render_mode": render_mode})
        elif actor_type == "surface_topography":
            actor["variable"] = qt_actor_variable(actor["field"], "surface")
            if shading := actor.get("shading"):
                if shading["field"] == precipitation_field:
                    shading = {**shading, "colourbar_name": precipitation_label, "label": precipitation_label}
                description = f"{metadata['description']}, {shading['field']} sobre {actor['field']}"
                actor["shading"] = prepare_surface_shading(shading, description)
                native_actors.append(("colourbar", f"{index:02d}_surface_colourbar", actor["shading"]))
                if "accumulation" in shading:
                    suffix = f" | Color saturado >= {shading['maximum']} mm"
                    note = prepare_accumulation_note(shading["note"], metadata["reference"], suffix)
                    native_actors.append(("accumulation_note", f"{index:02d}_accumulation_note", note))
        elif actor_type == "valid_time":
            position = actor["position"]
            encoded_position = qt_bytes(struct.pack(">I2d", 26, position["x"], position["y"]))
            actor["position_variant"] = f"@Variant({encoded_position})"
            if footer := actor.get("footer"):
                point = footer["position"]
                encoded_footer = qt_bytes(struct.pack(">I2d", 26, point["x"], point["y"]))
                actor["footer_position"] = f"@Variant({encoded_footer})"
        elif actor_type not in ("basemap", "volume_frame"):
            raise ValueError(f"Tipo de actor Met.3D desconocido: {actor_type}.")
        native_actors.extend(
            ("colourbar", f"{index:02d}_colourbar_{number}", layer)
            for number, layer in enumerate(colourbars, 1)
        )
        native_actors.append((template_type, f"{index:02d}_{actor_type}", actor))
        for template_type, basename, properties in native_actors:
            actor_file = runtime / f"{basename}.actor.conf"
            template = templates.get_template(f"templates/{template_type}.actor.conf.j2")
            actor_file.write_text(template.render(**context, actor=properties), encoding="utf-8")
            actor_files.append(actor_file)

    context["derived_variable_mappings"] = [f"{role}:{name}" for role, name in derived_inputs.items()]
    for template_name, destination in (
        ("templates/bounding_boxes.bbox.conf.j2", boxes_file),
        ("sessions/base.session.config.j2", session_file),
        ("templates/dataset.dataset.conf.j2", runtime / "dataset.dataset.conf"),
        ("templates/met3d.ini.j2", runtime / "config" / "met3d" / "met3d.ini"),
    ):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(templates.get_template(template_name).render(context), encoding="utf-8")
    if for_render:
        batch_template = templates.get_template("templates/batch_mode.batch.conf.j2")
        (runtime / "batch_mode.batch.conf").write_text(batch_template.render(context), encoding="utf-8")
    if context["streamlines_directory"] is not None:
        template = templates.get_template("templates/trajectories.dataset.conf.j2")
        (runtime / "trajectories.dataset.conf").write_text(template.render(context), encoding="utf-8")
    if surface_layers:
        shader = templates.get_template("templates/surface_colours.glsl.j2")
        (runtime / "surface_colours.glsl").write_text(shader.render(layers=surface_layers), encoding="utf-8")
    return actor_files
