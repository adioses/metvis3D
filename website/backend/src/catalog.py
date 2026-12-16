"""Lectura de las animaciones disponibles en las colecciones de videos."""

import os
import re
from calendar import monthrange
from pathlib import Path

import yaml

WEBSITE_ROOT = Path(__file__).resolve().parents[2]
COLLECTIONS = ("recent", "historical")
IDENTIFIER = r"[a-z0-9]+(?:[-_][a-z0-9]+)*"
VIDEO_NAME = re.compile(
    rf"(?P<reference>(?P<year>\d{{4}})(?P<month>0[1-9]|1[0-2])(?P<day>\d{{2}})_"
    rf"(?P<cycle>[01]\d|2[0-3])Z)__(?P<animation>{IDENTIFIER})__"
    rf"(?P<scene>{IDENTIFIER})__(?P<source>{IDENTIFIER})__(?P<software>{IDENTIFIER})\.mp4",
    re.ASCII,
)


def read_yaml(path):
    """Leer la configuración e identificar el archivo si falla la lectura."""
    try:
        with path.open(encoding="utf-8") as stream:
            return yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"No se pudo leer {path}: {error}") from error


def website_path(value):
    """Resolver las rutas relativas desde website/."""
    return (WEBSITE_ROOT / value).resolve()


def read_website_config(config_path=None):
    default_config_path = website_path("config/website.yaml")
    config_path = website_path(config_path or os.environ.get(
        "METVIS3D_WEBSITE_CONFIG", default_config_path
    ))
    settings = read_yaml(config_path)
    # Las configuraciones externas anteriores usaban los filtros del proyecto.
    if config_path != default_config_path and "editorial_filters" not in settings:
        settings["editorial_filters"] = read_yaml(default_config_path)["editorial_filters"]
    settings["video_root"] = website_path(settings["video_root"])
    settings["catalog"] = website_path(settings["catalog"])
    settings["historical_events"] = website_path(settings.get("historical_events", "config/historical_events.yaml"))
    return settings


def parse_video_name(filename):
    """Extraer la identidad meteorológica de los nombres admitidos por el catálogo."""
    match = VIDEO_NAME.fullmatch(filename)
    if not match or "-" not in match["source"]:
        return None
    year, month, day = (int(match[field]) for field in ("year", "month", "day"))
    if not year or not 1 <= day <= monthrange(year, month)[1]:
        return None
    date = f"{year:04d}-{month:02d}-{day:02d}"
    cycle = match["cycle"]
    return {
        **{field: match[field] for field in ("reference", "animation", "scene", "source", "software")},
        "date": date, "cycle": cycle, "reference_utc": f"{date}T{cycle}:00:00Z",
    }


def collection_directory(video_root, collection):
    """Limitar la lectura a las dos colecciones bajo la raíz configurada."""
    if collection not in COLLECTIONS:
        return None
    directory = (video_root / collection).resolve()
    if directory != video_root and directory.is_relative_to(video_root):
        return directory
    return None


def collection_file(directory, filename):
    """Resolver un archivo directo de la colección y excluir enlaces hacia fuera."""
    if Path(filename).name != filename:
        return None
    path = (directory / filename).resolve()
    if path.parent == directory and path.is_file():
        return path
    return None


def read_catalog(settings):
    """Listar los MP4 que corresponden a las animaciones del catálogo."""
    animations = read_yaml(settings["catalog"])["animations"]
    historical_events = {
        str(date): name for date, name in (read_yaml(settings["historical_events"]) or {}).items()
    }
    labels = settings.get("video_labels", {})
    video_root = settings["video_root"]
    if not video_root.is_dir():
        raise OSError(f"La raíz de videos no es un directorio accesible: {video_root}")

    videos = []
    for collection in COLLECTIONS:
        directory = collection_directory(video_root, collection)
        if directory is None or not directory.exists():
            continue
        for path in directory.iterdir():
            fields = parse_video_name(path.name)
            if fields is None or fields["animation"] not in animations or not collection_file(directory, path.name):
                continue
            entry = {
                "id": f"{collection}/{path.name}", "filename": path.name, "collection": collection,
                **fields, "has_thumbnail": collection_file(directory, path.with_suffix(".jpg").name) is not None,
            }
            if collection == "historical":
                entry["event_name"] = historical_events.get(fields["date"])
            animation = fields["animation"]
            entry["animation_info"] = {"title": animation, **animations[animation]}
            for field in ("scene", "source", "software"):
                identifier = fields[field]
                entry[f"{field}_info"] = {"title": identifier, **labels.get(field, {}).get(identifier, {})}
            entry["reference_label"] = "Corrida" if entry["source_info"].get("kind") == "forecast" else "Fecha de referencia"
            videos.append(entry)

    videos.sort(key=lambda video: (video["reference"], video["filename"]), reverse=True)
    return videos
