"""Genera el NetCDF de visualización y excluye niveles bajo superficie."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
from netCDF4 import Dataset, Variable, default_fillvals, num2date


def read_native_times(time) -> list[datetime]:
    """Decodifica los plazos nativos del NetCDF en UTC sin zona horaria."""
    return list(num2date(time[:], time.units, calendar=getattr(time, "calendar", "standard"),
                         only_use_cftime_datetimes=False))


def write_forecast_window(netcdf_file: Path, netcdf_output: Path, first_index: int, last_index: int) -> None:
    """Copia la ventana nativa sin modificar los campos, la malla ni los NoData."""
    with Dataset(netcdf_file, "r") as source, Dataset(netcdf_output, "w") as window:
        window.setncatts({name: source.getncattr(name) for name in source.ncattrs()})
        source.set_auto_maskandscale(False)
        for name, dimension in source.dimensions.items():
            count = last_index - first_index + 1 if name == "time" else len(dimension)
            window.createDimension(name, None if dimension.isunlimited() else count)
        for name, field in source.variables.items():
            variable = window.createVariable(name, field.dtype, field.dimensions,
                                             fill_value=getattr(field, "_FillValue", None),
                                             zlib="time" in field.dimensions and field.ndim > 1)
            variable.setncatts({key: field.getncattr(key) for key in field.ncattrs() if key != "_FillValue"})
            variable.set_auto_maskandscale(False)
            if "time" not in field.dimensions:
                variable[...] = field[...]
                continue
            leading_axes = (slice(None),) * field.dimensions.index("time")
            for index, source_index in enumerate(range(first_index, last_index + 1)):
                variable[leading_axes + (index,)] = field[leading_axes + (source_index,)]


def pressure_level_mask(
    pressure_levels_hpa: np.ndarray,
    surface_pressure_pa: np.ma.MaskedArray,
) -> np.ndarray:
    """Excluye niveles bajo tierra y columnas sin presión superficial conocida."""

    surface_pressure = np.ma.masked_invalid(surface_pressure_pa)
    pressure_pa = np.asarray(pressure_levels_hpa, dtype=float)[:, None, None] * 100.0
    return (
        (pressure_pa > surface_pressure.filled(np.nan)[None, :, :])
        | np.ma.getmaskarray(surface_pressure)[None, :, :]
    )


def terrain_on_grid(path: Path, longitude: np.ndarray, latitude: np.ndarray, area: dict) -> np.ndarray:
    """Muestrea el relieve ETOPO en los centros de la malla meteorológica."""
    from osgeo import gdal

    columns = (longitude >= area["west"]) & (longitude <= area["east"])
    rows = (latitude >= area["south"]) & (latitude <= area["north"])
    if not columns.any() or not rows.any():
        raise ValueError(f"{path}: ningún punto de la malla cae dentro del dominio {area}.")
    with gdal.ExceptionMgr(useExceptions=True):
        with gdal.Open(str(path)) as raster:
            west, dx, rotation_x, north, rotation_y, dy = raster.GetGeoTransform()
            crs = raster.GetSpatialRef()
            if crs is not None:
                crs.StripVertical()
            if (crs is None or not crs.IsGeographic() or crs.GetName() != "WGS 84"
                    or rotation_x or rotation_y or dx <= 0 or dy >= 0):
                raise ValueError(f"{path}: el relieve requiere una malla geográfica WGS 84 sin rotación.")
            x = (longitude[columns].astype(float)-west)/dx-.5
            y = (latitude[rows].astype(float)-north)/dy-.5
            i, j = np.floor(x).astype(int), np.floor(y).astype(int)
            x0, x1, y0, y1 = i.min(), i.max()+1, j.min(), j.max()+1
            if x0 < 0 or y0 < 0 or x1 >= raster.RasterXSize or y1 >= raster.RasterYSize:
                raise ValueError(f"{path}: el relieve no cubre la malla del NetCDF.")
            band = raster.GetRasterBand(1)
            elevations = band.ReadAsArray(x0, y0, x1-x0+1, y1-y0+1)
            nodata = band.GetNoDataValue()
            i, j = i-x0, j-y0
            corners = np.stack((elevations[np.ix_(j, i)], elevations[np.ix_(j, i+1)],
                                elevations[np.ix_(j+1, i)], elevations[np.ix_(j+1, i+1)]))
            if not np.isfinite(corners).all() or np.any(corners == nodata):
                raise ValueError(f"{path}: el relieve contiene NoData en la malla del NetCDF.")
    fx, fy = x-np.floor(x), (y-np.floor(y))[:, None]
    top = corners[0]*(1-fx) + corners[1]*fx
    bottom = corners[2]*(1-fx) + corners[3]*fx
    result = np.full((len(latitude), len(longitude)), np.nan, dtype="f4")
    result[np.ix_(rows, columns)] = top*(1-fy) + bottom*fy
    return result


def precipitation_frames(
    precipitation: Variable,
    source_times: list[datetime],
    time_indexes: list[int],
    reference: datetime,
    source_mode: str,
    mode: str,
) -> Iterator[np.ma.MaskedArray]:
    """Selecciona la lluvia de cada fotograma en el modo solicitado."""
    if source_mode == "timestep" and mode == "accumulated":
        # El total incluye todos los registros desde el primero, incluso si la vista empieza después.
        total = np.ma.masked_invalid(precipitation[0]).astype(np.float64)
        next_index = 1
        for index in time_indexes:
            for source_index in range(next_index, index + 1):
                total += np.ma.masked_invalid(precipitation[source_index])
            next_index = index + 1
            yield total
        return

    for index in time_indexes:
        rainfall = np.ma.masked_invalid(precipitation[index])
        if source_mode == "accumulated" and mode == "timestep" and index > 0:
            previous = np.ma.masked_invalid(precipitation[index - 1])
            # Si falta la lluvia a +0 h, el primer total ya cubre el primer paso.
            if source_times[index - 1] != reference or previous.count() > 0:
                rainfall = rainfall - previous
        yield rainfall


def prepare_visualization_data(
    netcdf_file: Path,
    netcdf_output: Path,
    variables: dict[str, dict],
    valid_times: list[datetime],
    surface_pressure_variable: str | None = None,
    reuse_netcdf: bool = False,
    *,
    offset_fields: dict[str, dict] | None = None,
    precipitation: dict | None = None,
    surface_contours: dict[str, dict] | None = None,
    terrain: np.ndarray | None = None,
    terrain_file: Path | None = None,
    terrain_area: dict | None = None,
) -> Path:
    """Prepara campos, máscaras y precipitación, o valida el NetCDF reutilizable."""

    # Revisar campos, unidades y máscaras antes de crear el NetCDF temporal.
    with Dataset(netcdf_file, "r") as source:
        description = f"{source.center}-{source.model}, corrida {source.forecast_date}, {netcdf_file.name}"
        if not variables:
            raise RuntimeError(f"{description}: se requiere al menos una variable para preparar el NetCDF.")
        precipitation_field = None
        if precipitation is not None:
            precipitation_field = precipitation.get("field")
            if precipitation_field not in variables:
                raise RuntimeError(f"{description}: el campo de precipitación {precipitation_field!r} debe declararse en variables.")
            modes = ("accumulated", "timestep")
            if precipitation.get("source_mode") not in modes or precipitation.get("mode") not in modes:
                raise RuntimeError(f"{description}, {precipitation_field}: el modelo y la receta requieren accumulated o timestep.")
        surface_dimensions = ("time", "latitude", "longitude")
        pressure_dimensions = ("time", "lev", "latitude", "longitude")
        masked_variables = []
        pressure_masks = {}
        has_pressure_fields = False
        offset_fields = offset_fields or {}
        surface_contours = surface_contours or {}
        for name, definition in surface_contours.items():
            if name in source.variables or definition["source"] not in variables:
                raise ValueError(f"{description}: el campo gráfico {name} debe tener nombre propio y un campo de origen.")
            if definition["ocean_only"] and terrain is None:
                raise ValueError(f"{description}: los contornos oceánicos de {name} requieren el relieve.")
        for name, definition in offset_fields.items():
            if name in source.variables or definition["source"] not in variables or not np.isfinite(definition["offset"]):
                raise RuntimeError(f"{description}: el campo gráfico {name} requiere un nombre distinto "
                                   "de los campos nativos, una variable preparada y un origen de escala finito.")
        for name, definition in variables.items():
            if name not in source.variables:
                raise RuntimeError(f"{description}: falta la variable requerida {name} para preparar el NetCDF.")
            if not isinstance(definition, dict) or "units" not in definition or type(definition.get("mask_below_surface")) is not bool:
                raise RuntimeError(f"{description}: {name} requiere units y mask_below_surface como booleano.")
            field = source[name]
            if field.dimensions not in (surface_dimensions, pressure_dimensions):
                raise RuntimeError(f"{description}: {name} requiere dimensiones canónicas de superficie o presión.")
            units = getattr(field, "units", "")
            if name == precipitation_field:
                if field.dimensions != surface_dimensions or units not in ("mm", "kg/m^2", "kg/m²"):
                    raise RuntimeError(f"{description}: {name} requiere dimensiones de superficie y unidades mm o kg/m²; el archivo declara {units!r}.")
                if definition["units"] != "mm" or getattr(field, "statistical_process", None) != "acc":
                    raise RuntimeError(f"{description}: {name} requiere un campo de origen con statistical_process=acc y unidades mm para la salida.")
            elif units != definition["units"]:
                raise RuntimeError(f"{description}: {name} requiere unidades {definition['units']}.")
            has_pressure_fields |= field.dimensions == pressure_dimensions
            if definition["mask_below_surface"]:
                if field.dimensions != pressure_dimensions:
                    raise RuntimeError(f"{description}: {name} es de superficie y no admite máscara de niveles isobáricos.")
                masked_variables.append(name)
            if "pressure" in definition:
                pressure = definition["pressure"]
                if field.dimensions != pressure_dimensions or not isinstance(pressure, dict) or not {"bottom_hpa", "top_hpa"} <= pressure.keys():
                    raise RuntimeError(f"{description}: la máscara vertical de {name} requiere un campo isobárico y pressure.bottom_hpa/top_hpa.")
                bottom_hpa, top_hpa = float(pressure["bottom_hpa"]), float(pressure["top_hpa"])
                if not bottom_hpa > top_hpa > 0:
                    raise RuntimeError(f"{description}: la máscara de {name} requiere bottom_hpa > top_hpa > 0.")
                pressure_masks[name] = {"bottom_hpa": bottom_hpa, "top_hpa": top_hpa}
        coordinate_names = ("time", "lev", "latitude", "longitude") if has_pressure_fields else surface_dimensions
        for name in coordinate_names:
            if name not in source.variables:
                raise RuntimeError(f"{description}: falta la coordenada requerida {name}.")
        if has_pressure_fields and getattr(source["lev"], "units", "") != "millibars":
            raise RuntimeError(f"{description}: lev requiere unidades millibars.")
        # Un renderizador multivariable comparte caja; cada campo conserva su intervalo físico.
        vertical_masks = {
            name: ((source["lev"][:] > pressure["bottom_hpa"]) | (source["lev"][:] < pressure["top_hpa"]))[:, None, None]
            for name, pressure in pressure_masks.items()
        }
        if masked_variables:
            if surface_pressure_variable not in variables:
                raise RuntimeError(f"{description}: la máscara de {', '.join(masked_variables)} requiere declarar la variable de presión superficial.")
            surface = source[surface_pressure_variable]
            if surface.dimensions != surface_dimensions or getattr(surface, "units", "") != "Pa":
                raise RuntimeError(f"{description}: {surface_pressure_variable} requiere dimensiones de superficie y unidades Pa.")

        # Asociar cada tiempo solicitado con su muestra nativa, sin interpolación temporal.
        time = source["time"]
        source_times = read_native_times(time)
        if any(later <= earlier for earlier, later in zip(source_times, source_times[1:])):
            raise RuntimeError(f"{description}: el NetCDF contiene tiempos duplicados o desordenados.")
        if not valid_times or any(later <= earlier for earlier, later in zip(valid_times, valid_times[1:])):
            raise RuntimeError(f"{description}: la selección temporal debe ser no vacía, creciente y sin duplicados.")
        available_indexes = {value: index for index, value in enumerate(source_times)}
        time_indexes = []
        for valid_time in valid_times:
            # NetCDF4 devuelve UTC sin zona para el calendario estandarizado.
            native_time = (valid_time.astimezone(timezone.utc).replace(tzinfo=None)
                           if valid_time.tzinfo is not None else valid_time)
            if native_time not in available_indexes:
                raise RuntimeError(f"{description}: no existe el tiempo nativo {valid_time} para preparar el NetCDF.")
            time_indexes.append(available_indexes[native_time])

        # La reutilización compara origen, selección y máscaras sin leer los volúmenes.
        source_stat = netcdf_file.stat()
        prepared_fields = {name: name for name in variables} | {
            name: definition["source"] for name, definition in (offset_fields | surface_contours).items()
        }
        preparation = json.dumps({
            "version": 2,
            "surface_pressure_variable": surface_pressure_variable,
            "variables": {
                name: {
                    "units": definition["units"],
                    "mask_below_surface": definition["mask_below_surface"],
                    **({"pressure": pressure_masks[name]} if name in pressure_masks else {}),
                }
                for name, definition in variables.items()
            },
            **({"offset_fields": offset_fields} if offset_fields else {}),
            **({"precipitation": precipitation} if precipitation is not None else {}),
            **({"surface_contours": surface_contours} if surface_contours else {}),
            **({"terrain": [str(terrain_file.resolve()), terrain_file.stat().st_mtime_ns, terrain_file.stat().st_size, terrain_area]}
               if terrain_file is not None and surface_contours else {}),
        }, sort_keys=True)
        if reuse_netcdf:
            instruction = "Ejecute sin --reuse-temporal para generar los datos actuales."
            if not netcdf_output.is_file():
                raise RuntimeError(f"{description}: no existe el NetCDF de visualización {netcdf_output}. {instruction}")
            try:
                with Dataset(netcdf_output, "r") as prepared:
                    reuse_description = f"{description}: no se puede reutilizar {netcdf_output.name}"
                    if getattr(prepared, "visualization_complete", None) != 1:
                        raise RuntimeError(f"{reuse_description}: preparación incompleta o sin registro de finalización. {instruction}")
                    if (
                        getattr(prepared, "visualization_source", None) != str(netcdf_file.resolve())
                        or getattr(prepared, "visualization_source_size_bytes", None) != source_stat.st_size
                        or getattr(prepared, "visualization_source_mtime_ns", None) != source_stat.st_mtime_ns
                        or any(getattr(prepared, name, None) != getattr(source, name) for name in ("center", "model", "forecast_date"))
                    ):
                        raise RuntimeError(f"{reuse_description}: el archivo de origen o la corrida cambió. {instruction}")
                    if getattr(prepared, "visualization_preparation", None) != preparation:
                        raise RuntimeError(f"{reuse_description}: la selección de variables o la preparación de datos cambió. {instruction}")
                    if set(prepared.variables) != set(coordinate_names) | set(prepared_fields):
                        raise RuntimeError(f"{reuse_description}: las variables o coordenadas no corresponden a la preparación solicitada. {instruction}")
                    for name in coordinate_names:
                        coordinate = source[name]
                        result = prepared[name]
                        expected = coordinate[time_indexes] if name == "time" else coordinate[:]
                        if (
                            result.dimensions != coordinate.dimensions
                            or getattr(result, "units", None) != getattr(coordinate, "units", None)
                            or getattr(result, "calendar", None) != getattr(coordinate, "calendar", None)
                            or not np.array_equal(result[:], expected)
                        ):
                            raise RuntimeError(f"{reuse_description}: la coordenada {name} no coincide con los niveles, malla o tiempos solicitados. {instruction}")
                    for name, source_name in prepared_fields.items():
                        field, result = source[source_name], prepared[name]
                        expected_shape = (len(valid_times), *field.shape[1:])
                        expected_units = surface_contours.get(name, variables[source_name])["units"]
                        if result.dimensions != field.dimensions or result.shape != expected_shape or result.dtype != np.dtype("f4") or getattr(result, "units", None) != expected_units:
                            raise RuntimeError(f"{reuse_description}: {name} tiene dimensiones, tamaño, precisión o unidades incompatibles. {instruction}")
                        if not hasattr(result, "_FillValue") or not hasattr(result, "missing_value") or result.missing_value != result._FillValue:
                            raise RuntimeError(f"{reuse_description}: {name} requiere missing_value igual a _FillValue para que Met.3D reconozca los datos ausentes. {instruction}")
            except OSError as error:
                raise RuntimeError(f"{description}: no se pudo leer el NetCDF de visualización {netcdf_output}: {error}. {instruction}") from error
            print(f"Datos de {description}: se reutiliza {netcdf_output} tras comparar origen, variables, coordenadas, tiempos y receta de máscaras, sin recorrer los campos.", flush=True)
            return netcdf_output

        # Mantener coordenadas y niveles nativos; time crece como en el conversor.
        with Dataset(netcdf_output, "w") as output:
            output.setncatts({name: source.getncattr(name) for name in source.ncattrs()})
            output.visualization_source = str(netcdf_file.resolve())
            output.visualization_source_size_bytes = source_stat.st_size
            output.visualization_source_mtime_ns = source_stat.st_mtime_ns
            output.visualization_preparation = preparation
            output.visualization_complete = 0
            output.visualization_mask = (
                f"Variables {', '.join(masked_variables)}: se excluye lev * 100 > {surface_pressure_variable} y columnas sin presión superficial."
                if masked_variables else "Se conservan las máscaras originales, sin exclusión por presión superficial."
            )
            if pressure_masks:
                output.visualization_pressure_masks = "; ".join(
                    f"{name}: sólo {pressure['bottom_hpa']:g}--{pressure['top_hpa']:g} hPa"
                    for name, pressure in pressure_masks.items()
                )
            for name in coordinate_names:
                coordinate = source[name]
                output.createDimension(name, None if name == "time" else len(source.dimensions[name]))
                result = output.createVariable(name, coordinate.dtype, coordinate.dimensions)
                result.setncatts({key: coordinate.getncattr(key) for key in coordinate.ncattrs() if key != "_FillValue"})
                result[:] = coordinate[time_indexes] if name == "time" else coordinate[:]
            for name, source_name in prepared_fields.items():
                field = source[source_name]
                result = output.createVariable(
                    name, "f4", field.dimensions, zlib=True,
                    fill_value=getattr(field, "_FillValue", default_fillvals["f4"]),
                )
                if name in offset_fields:
                    result.units = field.units
                    result.long_name = f"{source_name} desplazado {offset_fields[name]['offset']:g} {field.units} para el relleno gráfico"
                elif name in surface_contours:
                    result.units = surface_contours[name]["units"]
                    result.long_name = f"{source_name} para contornos de superficie"
                else:
                    result.setncatts({key: field.getncattr(key) for key in field.ncattrs() if key != "_FillValue"})
                if name == precipitation_field:
                    result.units = "mm"
                    result.precipitation_mode = precipitation["mode"]
                    result.long_name = ("Accumulated precipitation" if precipitation["mode"] == "accumulated"
                                        else "Precipitation per timestep")
                # Met.3D reconoce missing_value; usar el mismo valor que representa las celdas enmascaradas.
                result.missing_value = np.float32(result._FillValue)

            if precipitation_field is not None:
                reference = datetime.fromisoformat(source.forecast_date)
                if reference.tzinfo is not None:
                    reference = reference.astimezone(timezone.utc).replace(tzinfo=None)
                rainfall_frames = precipitation_frames(source[precipitation_field], source_times, time_indexes, reference,
                                                      precipitation["source_mode"], precipitation["mode"])
            non_ocean = (~np.isfinite(terrain) | (terrain > 0)) if terrain is not None else None
            # Calcular una sola máscara por plazo y compartirla entre los campos solicitados.
            for time_index, (source_index, valid_time) in enumerate(zip(time_indexes, valid_times)):
                if masked_variables:
                    below_surface = pressure_level_mask(source["lev"][:], source[surface_pressure_variable][source_index])
                for name, definition in variables.items():
                    if name == precipitation_field:
                        field = next(rainfall_frames)
                    else:
                        field = np.ma.masked_invalid(source[name][source_index])
                    if definition["mask_below_surface"]:
                        field = np.ma.masked_where(below_surface, field)
                    if name in vertical_masks:
                        field = np.ma.array(field, mask=np.ma.getmaskarray(field) | vertical_masks[name])
                    output[name][time_index] = field
                    for offset_name, offset_definition in offset_fields.items():
                        if offset_definition["source"] == name:
                            output[offset_name][time_index] = field.astype(np.float32) - np.float32(offset_definition["offset"])
                    for contour_name, contour in surface_contours.items():
                        if contour["source"] == name:
                            values = field.astype(np.float32)*np.float32(contour["scale"])
                            if contour["ocean_only"]:
                                values = np.ma.masked_where(non_ocean, values)
                            output[contour_name][time_index] = values
                print(f"Datos de {description}: {valid_time} preparados para visualización.", flush=True)
            # Registrar finalización sólo después de escribir todos los campos y tiempos.
            output.sync()
            output.visualization_complete = 1
    return netcdf_output
