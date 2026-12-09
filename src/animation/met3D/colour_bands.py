"""Prepara bandas discretas de color y transparencia para campos meteorológicos."""

from __future__ import annotations

import math
import re
import struct

import numpy as np


def encode_met3d_rgb_colour(rgb: list[int]) -> str:
    """Serializa sRGB en el formato XYZ del editor nativo de Met.3D 2.0.0b11."""

    # El editor conserva XYZ con blanco D65; estos coeficientes siguen su conversión sRGB.
    linear_rgb = [((value / 255 + 0.055) / 1.055) ** 2.4 if value / 255 > 0.03928 else value / 255 / 12.92 for value in rgb]
    red, green, blue = linear_rgb
    xyz = (
        100 * (0.412453 * red + 0.357580 * green + 0.180423 * blue),
        100 * (0.212671 * red + 0.715160 * green + 0.072169 * blue),
        100 * (0.019334 * red + 0.119193 * green + 0.950227 * blue),
    )
    # Met.3D guarda su estructura XYZ como bytes nativos: tres doubles y dos indicadores.
    colour = struct.pack("=3d??6x", *xyz, True, True)
    return "@ByteArray(" + "".join("\\0" if value == 0 else f"\\x{value:02x}" for value in colour) + ")"


def read_colour_bands(colourmap: dict, description: str) -> list[dict]:
    """Valida intervalos contiguos y prepara sus colores y rótulos."""

    units = colourmap.get("units")
    if not isinstance(units, str) or not units.strip() or colourmap.get("intervals") != "left_closed_right_open":
        raise ValueError(f"{description}: la paleta requiere unidades e intervalos [Li, Ls).")
    bands = colourmap.get("bands")
    if not isinstance(bands, list) or not bands:
        raise ValueError(f"{description}: se requiere al menos una banda.")

    prepared = []
    for index, band in enumerate(bands, 1):
        band_description = f"{description}, banda {index}"
        if not isinstance(band, dict) or not {"lower", "upper", "hex", "opacity"} <= band.keys():
            raise ValueError(f"{band_description}: se requiere lower, upper, hex y opacity.")
        lower, upper = band["lower"], band["upper"]
        if lower is None and upper is None:
            raise ValueError(f"{band_description}: se requiere al menos un límite finito.")
        if (lower is None and index != 1) or (upper is None and index != len(bands)):
            raise ValueError(f"{band_description}: sólo se admiten extremos abiertos en los bordes de la paleta.")
        if any(type(value) not in (int, float) or not math.isfinite(value)
               for value in (lower, upper) if value is not None):
            raise ValueError(f"{band_description}: los límites de la banda deben ser finitos.")
        if lower is not None and upper is not None and lower >= upper:
            raise ValueError(f"{band_description}: se requiere Li < Ls.")
        if prepared and lower != prepared[-1]["upper"]:
            raise ValueError(f"{band_description}: hay un hueco o solapamiento con la banda anterior.")
        if not isinstance(band["hex"], str) or re.fullmatch(r"#[0-9A-Fa-f]{6}", band["hex"]) is None:
            raise ValueError(f"{band_description}: color HEX inválido.")
        if type(band["opacity"]) not in (int, float) or not 0 <= band["opacity"] <= 1:
            raise ValueError(f"{band_description}: la opacidad debe estar entre 0 y 1.")
        rgb = [int(band["hex"][offset:offset + 2], 16) for offset in (1, 3, 5)]
        if lower is None:
            label = f"< {upper:g}"
        elif upper is None:
            label = f">= {lower:g}"
        else:
            label = f"[{lower:g}, {upper:g})"
        if band["opacity"] == 0:
            label += " sin relleno"
        prepared.append({
            **band, "index": index,
            "extend_below": lower is None, "extend_above": upper is None,
            "rgb": rgb, "colour_xyz": encode_met3d_rgb_colour(rgb), "label": label,
        })
    return prepared


def assign_fill_limits(bands: list[dict], value_scale: float, center: float | None, description: str) -> None:
    """Convierte los límites a unidades nativas y conserva la pertenencia [Li, Ls) en float32."""
    lower_edge = bands[0]["lower"]
    edges = ([lower_edge] if lower_edge is not None else []) + [
        band["upper"] for band in bands if band["upper"] is not None
    ]
    native_edges = [edge / value_scale for edge in edges]
    offset = float(np.float32(center)) if center is not None else 0.0
    cuts = {}
    for edge, native_value in zip(edges, native_edges):
        first_in_band = np.float32(native_value)
        if float(first_in_band) < native_value:
            first_in_band = np.nextafter(first_in_band, np.float32(np.inf))
        if center is None:
            cuts[edge] = first_in_band
        else:
            # El corte queda a medio camino entre muestras nativas consecutivas.
            previous = np.nextafter(first_in_band, np.float32(-np.inf))
            cuts[edge] = np.float32((float(previous) + float(first_in_band)) / 2 - offset)

    # Los extremos abiertos necesitan un intervalo gráfico finito para la transferencia.
    if len(native_edges) == 1:
        first_width = last_width = max(abs(native_edges[0]), 1)
    else:
        first_width = native_edges[1] - native_edges[0]
        last_width = native_edges[-1] - native_edges[-2]
    for band in bands:
        lower, upper = band["lower"], band["upper"]
        minimum = cuts[lower] if lower is not None else np.float32(native_edges[0] - first_width - offset)
        maximum = (np.nextafter(cuts[upper], np.float32(-np.inf)) if upper is not None
                   else np.float32(native_edges[-1] + last_width - offset))
        if not (math.isfinite(minimum) and math.isfinite(maximum) and minimum < maximum):
            raise ValueError(f"{description}, banda {band['index']}: el rango no es representable en float32.")
        band.update(minimum_data=float(minimum), maximum_data=float(maximum))
