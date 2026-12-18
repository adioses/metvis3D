"""Selecciona rótulos en las isolíneas de superficie y los proyecta sobre la captura."""

from math import log, pi, tan
from pathlib import Path

from contourpy import contour_generator
from netCDF4 import Dataset
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def contour_label_style(actor: dict) -> dict:
    """Comparte el estilo del actor nativo y de los rótulos del video."""
    return {
        "label_size": actor.get("label_size", 14),
        "label_colour": actor.get("label_colour", [14, 33, 48, 255]),
        "label_background_colour": actor.get("label_background_colour", [160, 191, 207, 220]),
    }


def select_contour_labels(longitude, latitude, values, area: dict, levels: list[float],
                          label_limit: int) -> list[tuple[str, float, float]]:
    """Conserva puntos interiores y espaciados, con prioridad para isolíneas cerradas."""
    lon_order, lat_order = np.argsort(longitude), np.argsort(latitude)
    contours = contour_generator(x=longitude[lon_order], y=latitude[lat_order],
                                 z=values[np.ix_(lat_order, lon_order)], corner_mask=False)
    origin = np.array([area["west"], area["south"]])
    extent = np.array([area["east"], area["north"]]) - origin
    paths = []
    for value in levels:
        for line in contours.lines(value):
            if len(line) >= 12:
                length = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
                paths.append((np.allclose(line[0], line[-1]), length, value, line))
    labels = []
    occupied = []
    for _, _, value, line in sorted(paths, key=lambda row: row[:2], reverse=True):
        for fraction in (.50, .33, .67, .20, .80):
            point = line[round(fraction*(len(line)-1))]
            position = (point-origin)/extent
            if np.any(position < .065) or np.any(position > .935):
                continue
            if any(np.linalg.norm((position-other)/[.075, .085]) < 1 for other in occupied):
                continue
            labels.append((f"{value:g}", *point))
            occupied.append(position)
            break
        if len(labels) >= label_limit:
            break
    return labels


def annotate_surface_contours(frames: list[Path], netcdf_file: Path, camera: dict,
                              area: dict, layers: list[dict]) -> None:
    """Escribe los rótulos de cada plazo en coordenadas de la cámara usada por Met.3D."""
    from matplotlib import get_data_path

    axes = ("longitude", "latitude", "world_z")
    origin, up, forward = (np.array([camera[key][axis] for axis in axes], dtype=float)
                           for key in ("origin", "y_axis", "z_axis"))
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, up)
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    # La proyección ortográfica de Met.3D toma como referencia la profundidad del origen mundial.
    orthographic = camera.get("projection") == "orthographic"
    ortho_depth = -origin @ forward
    aperture = tan(pi / 8)
    font_file = Path(get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    fonts = [ImageFont.truetype(font_file, layer["label_size"]) for layer in layers]
    heights = [camera["vertical_scaling"] * log(1050 / layer["label_pressure_hpa"]) / log(1050 / 20)
               for layer in layers]
    with Dataset(netcdf_file) as source:
        longitude = np.asarray(source["longitude"][:])
        latitude = np.asarray(source["latitude"][:])
        for index, frame in enumerate(frames):
            with Image.open(frame) as image:
                annotated = image.convert("RGB")
            width, height = annotated.size
            draw = ImageDraw.Draw(annotated, "RGBA")
            for layer, font, world_z in zip(layers, fonts, heights):
                values = source[layer["field"]][index]
                labels = select_contour_labels(longitude, latitude, values, area,
                                               layer["levels"], layer["label_limit"])
                for text, lon, lat in labels:
                    offset = np.array([lon, lat, world_z]) - origin
                    depth = offset @ forward
                    if not 0 < depth < camera["far_plane"]:
                        continue
                    scale = height / (2 * aperture * (ortho_depth if orthographic else depth))
                    x = width/2 + scale * (offset @ right)
                    y = height/2 - scale * (offset @ up)
                    left, top, right_edge, bottom = draw.textbbox((0, 0), text, font=font)
                    text_x = round(x - (left + right_edge)/2)
                    text_y = round(y - (top + bottom)/2)
                    draw.rectangle((text_x+left-3, text_y+top-2, text_x+right_edge+2, text_y+bottom+1),
                                   fill=tuple(layer["label_background_colour"]))
                    draw.text((text_x, text_y), text, fill=tuple(layer["label_colour"]), font=font)
            prepared = frame.with_suffix(".png.tmp")
            annotated.save(prepared, format="PNG", compress_level=3)
            prepared.replace(frame)
