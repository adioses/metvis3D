"""Selecciona el nivel nativo y comprueba los datos de las secciones."""

from datetime import timezone
from pathlib import Path

from netCDF4 import Dataset
import numpy as np

from .netcdf import read_native_times


def select_section_levels(netcdf_file: Path, metadata: dict, scene: dict,
                          actors: list[dict]) -> dict[str, float]:
    """Comprueba que cada sección tenga datos utilizables en sus plazos nativos."""
    sections = [actor for actor in actors if actor["type"] == "horizontal_section"]
    if not sections:
        return {}

    description = metadata["description"]
    section_levels = {}
    with Dataset(netcdf_file, "r") as dataset:
        if "lev" not in dataset.variables or getattr(dataset["lev"], "units", "") != "millibars":
            raise ValueError(f"{description}: las secciones requieren niveles nativos en millibars.")
        levels = np.ma.asarray(dataset["lev"][:], dtype=float).filled(np.nan)
        if not levels.size or not np.isfinite(levels).all() or np.any(np.diff(levels) >= 0):
            raise ValueError(f"{description}: los niveles nativos deben ser finitos y descendentes.")

        # El NetCDF directo conserva sus plazos anteriores a la ventana de la animación.
        native_times = read_native_times(dataset["time"])
        time_indexes = {time.replace(tzinfo=timezone.utc): index for index, time in enumerate(native_times)}
        if len(time_indexes) != len(native_times):
            raise ValueError(f"{description}: el NetCDF contiene plazos nativos duplicados.")
        selected_times = []
        for valid_time in metadata["valid_times"]:
            if valid_time not in time_indexes:
                raise ValueError(f"{description}: falta el plazo nativo {valid_time} en el NetCDF de las secciones.")
            selected_times.append((time_indexes[valid_time], valid_time))

        for section in sections:
            name = section["name"]
            section_description = f"{description}, sección {name}"
            if name in section_levels:
                raise ValueError(f"{section_description}: el nombre de sección está repetido.")
            requested = float(section["pressure_hpa"])
            selection = section["level_selection"]
            if not np.isfinite(requested) or requested <= 0 or selection not in ("exact", "nearest_native"):
                raise ValueError(f"{section_description}: se requiere una presión positiva y selección exact o nearest_native.")
            if selection == "exact" and requested not in levels:
                raise ValueError(f"{section_description}: falta el nivel nativo exacto {requested:g} hPa.")
            # Los niveles son descendentes. Ante un empate se selecciona la presión mayor.
            level_index = int(np.argmin(abs(levels - requested)))
            pressure = float(levels[level_index])
            if not scene["view_pressure"]["top_hpa"] <= pressure <= scene["view_pressure"]["bottom_hpa"]:
                raise ValueError(f"{section_description}: el nivel {pressure:g} hPa queda fuera de la escena.")

            required_fields = {}
            wind_fields = ()
            for layer in section["layers"]:
                layer_type = layer["type"]
                if layer_type == "wind_barbs":
                    if wind_fields:
                        raise ValueError(f"{section_description}: se admite una sola capa de barbas de viento.")
                    wind_fields = (layer["wind_u"], layer["wind_v"])
                    required_fields.update(dict.fromkeys(wind_fields, "m/s"))
                elif layer_type in ("filled_contours", "line_contours"):
                    field = layer["field"]
                    if "derived_from" in field:
                        for variable in field["derived_from"].values():
                            required_fields.setdefault(variable, None)
                    else:
                        required_fields[field["name"]] = layer["units"]
                else:
                    raise ValueError(f"{section_description}: tipo de capa desconocido {layer_type}.")
            if not required_fields:
                raise ValueError(f"{section_description}: se requiere al menos una capa con datos.")
            for variable, units in required_fields.items():
                if variable not in dataset.variables:
                    raise ValueError(f"{section_description}, {pressure:g} hPa: falta la variable {variable}.")
                field = dataset[variable]
                if field.dimensions != ("time", "lev", "latitude", "longitude"):
                    raise ValueError(f"{section_description}: {variable} requiere dimensiones isobáricas canónicas.")
                if units is not None and getattr(field, "units", "") != units:
                    raise ValueError(f"{section_description}: {variable} requiere unidades {units}.")

            for time_index, valid_time in selected_times:
                valid_wind = []
                for variable in required_fields:
                    values = np.ma.masked_invalid(dataset[variable][time_index, level_index])
                    if values.count() == 0:
                        raise ValueError(f"{section_description}, {variable}, {pressure:g} hPa, "
                                         f"plazo {valid_time}: sin datos utilizables.")
                    if variable in wind_fields:
                        valid_wind.append(~np.ma.getmaskarray(values))
                if valid_wind and not np.logical_and.reduce(valid_wind).any():
                    raise ValueError(f"{section_description}, {pressure:g} hPa, plazo {valid_time}: "
                                     "u/v sin puntos válidos en común.")
            section_levels[name] = pressure
            print(f"Sección {name}, {description}: solicitado {requested:g} hPa, utilizado "
                  f"{pressure:g} hPa; {len(metadata['valid_times'])} plazos comprobados.", flush=True)
    return section_levels
