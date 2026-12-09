"""Adapta las bandas al formato de presión del lanzador anterior."""

import numpy as np

from .colour_bands import encode_met3d_rgb_colour, read_colour_bands


__all__ = ["encode_met3d_rgb_colour", "prepare_pressure_colour_bands"]


def prepare_pressure_colour_bands(colourmap: dict, description: str) -> list[dict]:
    """Conserva los límites en Pa y los identificadores de las transferencias anteriores."""
    bands = read_colour_bands(colourmap, description)
    if colourmap["units"] != "hPa" or len(bands) < 3 or bands[0]["lower"] is not None or bands[-1]["upper"] is not None:
        raise ValueError(f"{description}: la paleta de presión requiere hPa, bandas interiores y dos extremos abiertos.")
    for band in bands:
        lower, upper = band["lower"], band["upper"]
        if any(value <= 0 for value in (lower, upper) if value is not None):
            raise ValueError(f"{description}, banda {band['index']}: se requieren límites de presión positivos.")
        minimum = lower if lower is not None else 2 * upper - bands[1]["upper"]
        maximum = upper if upper is not None else 2 * lower - bands[-2]["lower"]
        minimum_pa = np.float32(minimum * 100)
        maximum_pa = np.float32(maximum * 100)
        if upper is not None:
            maximum_pa = np.nextafter(maximum_pa, np.float32(-np.inf))
        if minimum_pa >= maximum_pa:
            raise ValueError(f"{description}, banda {band['index']}: el rango no es representable en float32.")
        band.update(minimum_pa=float(minimum_pa), maximum_pa=float(maximum_pa),
                    transfer_function=f"PNM - banda {band['index']:02d}")
    return bands
