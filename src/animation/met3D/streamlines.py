"""Calcula y exporta líneas de corriente de un campo instantáneo."""

from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from functools import partial
import json
import multiprocessing
from pathlib import Path
import shutil

from netCDF4 import Dataset
import numpy as np

from .netcdf import pressure_level_mask


EARTH_RADIUS_M = 6_371_000.
DEGREES_PER_METRE = 180 / (np.pi * EARTH_RADIUS_M)
WIND_UNITS = {"wind_u": "m/s", "wind_v": "m/s", "wind_omega": "Pa/s",
              "geopotential_height": "gpm", "surface_pressure": "Pa"}


class WindField:
    """Interpola el viento y sus derivadas en longitud, latitud y presión."""

    def __init__(self, longitude, latitude, levels, terrain, u, v, height, omega,
                 surface_pressure, maximum_height):
        self.longitude = longitude
        self.latitude = latitude
        self.levels = levels
        self.terrain = terrain
        valid = (~pressure_level_mask(levels, surface_pressure)
                 & (height > np.maximum(self.terrain, 0.)) & (height <= maximum_height)
                 & np.isfinite(u) & np.isfinite(v) & np.isfinite(height) & np.isfinite(omega))
        u, v, height, omega = [np.where(valid, field, np.nan) for field in (u, v, height, omega)]
        x = np.deg2rad(longitude) * EARTH_RADIUS_M
        y = np.deg2rad(latitude) * EARTH_RADIUS_M
        self.values = np.stack((
            u, v, height, omega, np.gradient(u, x, axis=2), np.gradient(v, x, axis=2),
            np.gradient(u, y, axis=1), np.gradient(v, y, axis=1),
        ), axis=-1).astype("f4")

    def sample(self, points):
        """Interpola en la malla y excluye los puntos que cruzan el terreno."""
        lon, lat, pressure = points.T
        x = (lon - self.longitude[0]) / (self.longitude[1] - self.longitude[0])
        y = (lat - self.latitude[0]) / (self.latitude[1] - self.latitude[0])
        last_x, last_y = len(self.longitude) - 1, len(self.latitude) - 1
        valid = (np.isfinite(points).all(axis=1) & (x >= 0) & (x <= last_x + 1e-8)
                 & (y >= 0) & (y <= last_y + 1e-8)
                 & (pressure >= self.levels[0]) & (pressure <= self.levels[-1]))
        x = np.clip(np.where(valid, x, 0), 0, last_x)
        y = np.clip(np.where(valid, y, 0), 0, last_y)
        pressure = np.where(valid, pressure, self.levels[0])
        i = np.minimum(x.astype(int), last_x - 1)
        j = np.minimum(y.astype(int), last_y - 1)
        k = np.clip(np.searchsorted(self.levels, pressure, side="right") - 1, 0, len(self.levels) - 2)
        fx, fy = (x-i)[:, None], (y-j)[:, None]
        fp = ((pressure - self.levels[k]) / (self.levels[k+1] - self.levels[k]))[:, None]

        def mix(a, b, weight):
            # Un punto de la malla no requiere el valor de su vecino.
            return np.where(weight == 0, a, np.where(weight == 1, b, a*(1-weight) + b*weight))

        def plane(level):
            return mix(mix(self.values[level, j, i], self.values[level, j, i+1], fx),
                       mix(self.values[level, j+1, i], self.values[level, j+1, i+1], fx), fy)

        values = mix(plane(k), plane(k+1), fp)
        terrain = mix(mix(self.terrain[j, i, None], self.terrain[j, i+1, None], fx),
                      mix(self.terrain[j+1, i, None], self.terrain[j+1, i+1, None], fx), fy)[:, 0]
        values[~valid | ~(values[:, 2] > np.maximum(terrain, 0.))] = np.nan
        return values


def rotation(points, values, equatorial_limit):
    """Calcula vorticidad relativa y el aporte ciclónico de Okubo–Weiss."""
    latitude = points[:, 1]
    phi = np.deg2rad(latitude)
    metric = np.tan(phi) / EARTH_RADIUS_M
    du_dx = values[:, 4] / np.cos(phi) - values[:, 1]*metric
    dv_dx = values[:, 5] / np.cos(phi) + values[:, 0]*metric
    du_dy, dv_dy = values[:, 6], values[:, 7]
    vorticity = dv_dx - du_dy
    okubo_weiss = (du_dx - dv_dy)**2 + (dv_dx + du_dy)**2 - vorticity**2
    cyclonic = (okubo_weiss < 0) & (vorticity*latitude > 0) & (np.abs(latitude) >= equatorial_limit)
    return vorticity, np.where(cyclonic, np.sqrt(np.maximum(-okubo_weiss, 0)), 0.)


def advance(points, wind, step):
    """Aplica un paso de integración en el campo instantáneo."""
    u, v, _, omega = wind[:, :4].T
    return points + np.column_stack((
        u*DEGREES_PER_METRE/np.cos(np.deg2rad(points[:, 1])), v*DEGREES_PER_METRE, omega/100.,
    )) * step[:, None]


def trace(field, seeds, steps, settings, export=False):
    """Integra en ambos sentidos y puntúa el giro a lo largo de la línea."""
    first = field.sample(seeds)
    first_valid = np.isfinite(first[:, :4]).all(axis=1)
    equatorial_limit = settings["equatorial_limit_degrees"]

    def integrate(direction):
        ids = np.flatnonzero(first_valid)
        points, wind = seeds[ids].copy(), first[ids]
        vertices = np.empty((len(seeds), steps, 4), dtype="f4") if export else None
        scores = np.zeros(len(seeds))
        counts = np.zeros(len(seeds), dtype=int)
        for index in range(steps):
            if not len(ids):
                break
            step = direction * np.minimum(
                np.minimum(settings["maximum_step_seconds"],
                           settings["maximum_horizontal_step_m"]/np.maximum(1, np.hypot(wind[:, 0], wind[:, 1]))),
                settings["maximum_pressure_step_pa"]/np.maximum(.001, np.abs(wind[:, 3])),
            )
            midpoint = field.sample(advance(points, wind, step/2))
            next_points = advance(points, midpoint, step)
            next_wind = field.sample(next_points)
            valid = (np.isfinite(midpoint[:, :4]).all(axis=1) & np.isfinite(next_wind[:, :4]).all(axis=1)
                     & (np.linalg.norm((next_points-points)*[1, 1, .01], axis=1) > 1e-7))
            ids, points, wind = ids[valid], next_points[valid], next_wind[valid]
            vorticity, contribution = rotation(points, wind, equatorial_limit)
            scores[ids] += contribution
            counts[ids] += 1
            if export:
                vertices[ids, index] = np.column_stack((points, vorticity))
        return vertices, scores, counts

    backward, score_back, count_back = integrate(-1)
    forward, score_forward, count_forward = integrate(1)
    seed_vorticity, seed_score = rotation(seeds, first, equatorial_limit)
    counts = count_back + count_forward
    scores = (score_back + score_forward + seed_score) / (counts + 1)
    valid = first_valid & np.isfinite(scores) & (counts >= settings["minimum_segments"])
    if not export:
        return [(scores[i], seeds[i]) for i in np.flatnonzero(valid & (scores > 0))]

    results = []
    for i in np.flatnonzero(valid):
        # El peso del render de referencia también selecciona las líneas visibles.
        weight = np.clip([scores[i]/settings["score_scale_s1"],
                          (counts[i]+1-settings["minimum_segments"])/settings["fade_segments"]], 0., 1.)
        if np.prod(weight**2 * (3 - 2*weight)) < settings["minimum_weight"]:
            continue
        center = count_back[i]
        line = np.concatenate((backward[i, :center][::-1], [np.r_[seeds[i], seed_vorticity[i]]],
                               forward[i, :count_forward[i]])).astype("f4")
        results.append((line, center))
    return results


def separated_seeds(candidates, settings):
    """Conserva las primeras semillas que respetan las dos separaciones."""
    horizontal = settings["seed_spacing_degrees"]
    vertical = settings["seed_spacing_hpa"]
    bins = {}
    selected = []
    for score, seed in candidates:
        lon, lat, pressure = seed
        ix, iy, ip = np.floor(seed / [horizontal, horizontal, vertical]).astype(int)
        near = any(np.hypot(lon - other[0], lat - other[1]) < horizontal
                   and abs(pressure - other[2]) < vertical
                   for x in range(ix-1, ix+2) for y in range(iy-1, iy+2) for p in range(ip-1, ip+2)
                   for other in bins.get((x, y, p), ()))
        if not near:
            bins.setdefault((ix, iy, ip), []).append(seed)
            selected.append((score, seed))
            if len(selected) == settings["seed_limit"]:
                break
    return selected


def rank_seeds(field, area, levels, settings):
    """Traza las semillas de base y refina cerca de los giros mejor puntuados."""
    west, south, east, north = area
    nx, ny = settings["seed_grid"]
    j, i, k = np.meshgrid(np.arange(ny), np.arange(nx), np.arange(len(levels)), indexing="ij")
    seeds = np.column_stack((
        west + (i.ravel()+.22+((j+k)%4).ravel()*.16)*(east-west)/nx,
        south + (j.ravel()+.22+((i+2*k)%4).ravel()*.16)*(north-south)/ny, levels[k.ravel()],
    ))
    ranked = []
    # Limitar la memoria del integrador para conservar la malla completa.
    for start in range(0, len(seeds), 2048):
        ranked.extend(trace(field, seeds[start:start+2048], settings["ranking_steps"], settings))
    ranked.sort(key=lambda candidate: candidate[0], reverse=True)
    refined = []
    seen = set()
    for _, (lon, lat, pressure) in ranked[:settings["refinement_anchors"]]:
        k = np.argmin(abs(levels-pressure))
        for level in levels[max(0, k-1):k+2]:
            for radius in (0, *settings["refinement_radii_degrees"]):
                for angle in (np.arange(4)*np.pi/2 if radius else (0,)):
                    x = lon + radius*np.cos(angle)/max(.35, np.cos(np.deg2rad(lat)))
                    y = lat + radius*np.sin(angle)
                    key = round(x, 2), round(y, 2), float(level)
                    if west <= x <= east and south <= y <= north and key not in seen:
                        seen.add(key)
                        refined.append((x, y, level))
    if refined:
        ranked.extend(trace(field, np.asarray(refined), settings["refinement_steps"], settings))
        ranked.sort(key=lambda candidate: candidate[0], reverse=True)
    return separated_seeds(ranked, settings)


def read_wind_field(source, time_index, valid_time, axes, indexes, terrain, actor):
    """Lee y comprueba las componentes de viento de un análisis."""
    level_index, latitude_index, longitude_index = indexes
    fields = {}
    for key in WIND_UNITS:
        name = actor[key]
        data = source[name][time_index]
        if key == "surface_pressure":
            data = data[np.ix_(latitude_index, longitude_index)]
        else:
            data = data[np.ix_(level_index, latitude_index, longitude_index)]
        data = np.ma.masked_invalid(np.ma.asarray(data, dtype="f4"))
        if data.count() == 0:
            raise ValueError(f"{source.filepath()}, {valid_time:%Y-%m-%d %H:%M UTC}: {name} está vacío en el dominio.")
        fields[key] = data if key == "surface_pressure" else data.filled(np.nan)
    return WindField(*axes, terrain, u=fields["wind_u"], v=fields["wind_v"],
                     height=fields["geopotential_height"], omega=fields["wind_omega"],
                     surface_pressure=fields["surface_pressure"],
                     maximum_height=actor["selection"]["maximum_geopotential_height_m"])


def rank_analysis(task, *, netcdf_file, axes, indexes, terrain, actor, area, levels):
    """Aplica la selección de semillas a un análisis del banco persistente."""
    index, valid_time = task
    with Dataset(netcdf_file) as source:
        field = read_wind_field(source, index, valid_time, axes, indexes, terrain, actor)
    return rank_seeds(field, area, levels, actor["selection"])


def write_streamlines(path, lines, reference, valid_time):
    """Escribe los vértices en el formato precalculado de Met.3D."""
    before = max((center for _, center in lines), default=2)
    after = max((len(line)-center-1 for line, center in lines), default=2)
    # Para un plazo sin líneas se escribe una fila NoData, sin un tubo visible.
    with Dataset(path, "w") as output:
        output.title = "Líneas de corriente de un campo instantáneo"
        output.description = ("El eje time ordena vértices alrededor de la semilla. "
                              "Todos corresponden al mismo análisis y no representan tiempo de viaje.")
        output.streamline_count = len(lines)
        for name, size in (("ensemble", 1), ("trajectory", max(1, len(lines))), ("time", before+1+after)):
            output.createDimension(name, size)
        output.createVariable("ensemble", "i4", ("ensemble",))[:] = 0
        time = output.createVariable("time", "f8", ("time",))
        time.standard_name = "time"
        time.units = f"seconds since {valid_time:%Y-%m-%d %H:%M:%S}"
        time.forecast_inittime = reference.isoformat()
        time.trajectory_starttime = valid_time.isoformat()
        time[:] = np.arange(-before, after+1)
        for index, (name, standard_name, units) in enumerate((
            ("lon", "longitude", "degrees_east"), ("lat", "latitude", "degrees_north"),
            ("pressure", "air_pressure", "hPa"),
            ("relative_vorticity", "atmosphere_relative_vorticity", "1e-5 s-1"),
        )):
            variable = output.createVariable(name, "f4", ("ensemble", "trajectory", "time"),
                                             zlib=True, fill_value=np.float32(-999))
            variable.standard_name, variable.units = standard_name, units
            variable.missing_value = variable._FillValue
            if name == "relative_vorticity":
                variable.auxiliary_data = "yes"
            for row, (line, center) in enumerate(lines):
                start = before-center
                values = line[:, index]*(1e5 if name == "relative_vorticity" else 1)
                variable[0, row, start:start+len(line)] = np.ma.masked_invalid(values)


def prepare_streamlines(netcdf_file: Path, directory: Path, actor: dict, area: dict,
                        terrain: np.ndarray, terrain_file: Path, source_times: list, valid_times: list,
                        reference, reuse_temporal: bool) -> None:
    """Reutiliza corrientes compatibles o calcula el banco y exporta los plazos solicitados."""
    settings = actor["selection"]
    # La geometría y la vorticidad dependen de los insumos científicos, no del estilo ni del número de procesos.
    inputs = {}
    for kind, path in (("netcdf", netcdf_file), ("terrain", terrain_file)):
        stat = path.stat()
        inputs[kind] = {"path": str(path.resolve()), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    filenames = {time: f"streamlines-{time:%Y%m%dT%H%M%SZ}.nc" for time in valid_times}
    preparation = {
        "version": 1, "inputs": inputs, "reference": reference.isoformat(), "area": area,
        "fields": {key: actor[key] for key in WIND_UNITS},
        "levels": actor["seed_pressure_levels_hpa"],
        "selection": {key: value for key, value in settings.items() if key != "workers"},
    }
    manifest_name = "streamline_preparation.json"

    def preparation_record(files: list[Path]) -> str:
        """Registra una exportación completa para los plazos de esta ventana."""
        files_info = {}
        for path in files:
            stat = path.stat()
            files_info[path.name] = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
        return json.dumps({**preparation, "files": files_info}, sort_keys=True)

    manifest = directory / manifest_name
    if reuse_temporal and manifest.is_file():
        existing = list(directory.glob("streamlines-*.nc"))
        if ({path.name for path in existing} == set(filenames.values())
                and all(path.is_file() for path in existing)
                and manifest.read_text(encoding="utf-8") == preparation_record(existing)):
            print(f"Corrientes: reutilizando los {len(existing)} plazos preparados.", flush=True)
            return
    if reuse_temporal:
        print("Corrientes: la preparación anterior no coincide con estos insumos o plazos. Se vuelve a calcular.", flush=True)

    area = tuple(area[key] for key in ("west", "south", "east", "north"))
    west, south, east, north = area
    with Dataset(netcdf_file) as source:
        longitude, latitude, pressure = (np.asarray(source[name][:]) for name in ("longitude", "latitude", "lev"))
    lon_index = np.flatnonzero((longitude >= west) & (longitude <= east))
    lat_index = np.flatnonzero((latitude >= south) & (latitude <= north))
    lon_index = lon_index[np.argsort(longitude[lon_index])]
    lat_index = lat_index[np.argsort(latitude[lat_index])]
    indexes = np.argsort(pressure), lat_index, lon_index
    axes = longitude[lon_index].astype(float), latitude[lat_index].astype(float), np.sort(pressure).astype(float)
    for axis in axes[:2]:
        spacing = np.diff(axis)
        if not len(spacing) or spacing[0] <= 0 or not np.allclose(spacing, spacing[0]):
            raise ValueError(f"{netcdf_file}: las líneas requieren una malla regular con al menos dos puntos por eje.")
    area = axes[0][0], axes[1][0], axes[0][-1], axes[1][-1]
    terrain = terrain[np.ix_(lat_index, lon_index)]
    levels = np.sort(np.asarray(actor["seed_pressure_levels_hpa"], dtype=float))
    if not len(levels) or not np.isin(levels, axes[2]).all() or np.any(np.diff(axes[2]) <= 0):
        raise ValueError(f"{netcdf_file}: faltan niveles de siembra nativos o hay presiones duplicadas ({levels}).")

    interval = settings["anchor_interval_hours"]*3600
    priority = reference + timedelta(hours=settings["priority_forecast_hour"])
    if priority not in source_times or interval <= 0:
        raise ValueError(f"{netcdf_file}: falta el plazo prioritario {priority} o el intervalo de anclas no es positivo.")
    anchors = list(dict.fromkeys([source_times.index(priority), *(
        i for i, time in enumerate(source_times) if (time-source_times[0]).total_seconds() % interval == 0
    ), len(source_times)-1]))
    rank = partial(rank_analysis, netcdf_file=netcdf_file, axes=axes, indexes=indexes,
                   terrain=terrain, actor=actor, area=area, levels=levels)
    print(f"Corrientes: calculando la selección de semillas en {len(anchors)} anclas.", flush=True)
    with ProcessPoolExecutor(max_workers=settings["workers"], mp_context=multiprocessing.get_context("spawn")) as pool:
        ranked = list(pool.map(rank, ((i, source_times[i]) for i in anchors)))
    # Intercalar los candidatos de las anclas mantiene la misma siembra en todo el caso.
    candidates = (rows[i] for i in range(max(map(len, ranked))) for rows in ranked if i < len(rows))
    seeds = np.asarray([seed for _, seed in separated_seeds(candidates, settings)], dtype=float).reshape(-1, 3)
    print(f"Corrientes: banco persistente de {len(seeds)} semillas.", flush=True)
    preparing = directory.with_name("streamlines-preparing")
    preparing.mkdir()
    source_indexes = {time: i for i, time in enumerate(source_times)}
    with Dataset(netcdf_file) as source:
        for valid_time in valid_times:
            field = read_wind_field(source, source_indexes[valid_time], valid_time, axes, indexes, terrain, actor)
            lines = trace(field, seeds, settings["display_steps"], settings, export=True)
            write_streamlines(preparing / filenames[valid_time], lines, reference, valid_time)
            print(f"Corrientes: {valid_time:%Y-%m-%d %H:%M UTC}, {len(lines)} líneas seleccionadas.", flush=True)
    (preparing / manifest_name).write_text(preparation_record(list(preparing.glob("streamlines-*.nc"))), encoding="utf-8")
    if directory.is_dir():
        shutil.rmtree(directory)
    preparing.rename(directory)
