"""Aplicación local de consulta, reproducción y descarga de videos."""

import json
import subprocess
import sys
from pathlib import Path

from flask import Blueprint, Flask, abort, jsonify, render_template, request, send_file, url_for
from werkzeug.exceptions import HTTPException

from catalog import (WEBSITE_ROOT, collection_directory, collection_file, parse_video_name,
                     read_catalog, read_website_config, read_yaml)

VIDEO_UNAVAILABLE = "Este video ya no está disponible. Actualiza la página para consultar los videos disponibles."


def create_app(config_path=None):
    """Configurar las rutas de interfaz, catálogo y entrega de archivos locales."""
    settings = read_website_config(config_path)
    prefix = settings["url_prefix"]
    app = Flask(__name__, template_folder=str(WEBSITE_ROOT / "frontend/templates"),
                static_folder=str(WEBSITE_ROOT / "frontend/static"), static_url_path=f"{prefix}/static")
    app.config["WEBSITE_SETTINGS"] = settings
    routes = Blueprint("website", __name__, url_prefix=prefix)

    @routes.get("/")
    def index():
        return render_template("index.html", settings=settings)

    @routes.get("/disenos/")
    def design_review():
        return render_template("design_review.html", settings=settings, design="review")

    @routes.get("/disenos/editorial")
    def editorial_design():
        design_settings = read_yaml(WEBSITE_ROOT / "config/designs.yaml")
        return render_template("design_viewer.html", settings=settings, design="editorial",
                               editorial_filters=design_settings["editorial_filters"],
                               editorial_animations=design_settings["editorial_animations"])

    @routes.get("/disenos/panoramico")
    def panoramic_design():
        return render_template("design_viewer.html", settings=settings, design="panoramic")

    @routes.get("/api/videos")
    def videos():
        try:
            entries = read_catalog(settings)
        except OSError as error:
            app.logger.error("No se pudieron leer las colecciones: %s", error)
            return jsonify(error="No se pudo consultar la carpeta de videos. Revisa el registro del servicio."), 500
        for entry in entries:
            arguments = {"collection": entry["collection"], "filename": entry["filename"]}
            entry["video_url"] = url_for("website.media", **arguments)
            entry["download_url"] = url_for("website.download", **arguments)
            entry["playback_url"] = url_for("website.playback", **arguments)
            entry["thumbnail_url"] = url_for("website.media", collection=entry["collection"],
                                             filename=Path(entry["filename"]).stem + ".jpg") if entry.pop("has_thumbnail") else None
        return jsonify(videos=entries, collections=settings["collections"])

    def media_path(collection, filename, suffixes):
        suffix = Path(filename).suffix
        if suffix not in suffixes or not parse_video_name(f"{Path(filename).stem}.mp4"):
            abort(404, description="Formato de archivo no disponible.")
        directory = collection_directory(settings["video_root"], collection)
        path = collection_file(directory, filename) if directory else None
        if path is None:
            abort(404, description=VIDEO_UNAVAILABLE if suffix == ".mp4" else "Miniatura no disponible.")
        return path

    @routes.get("/api/videos/<collection>/<filename>/playback")
    def playback(collection, filename):
        path = media_path(collection, filename, {".mp4"})
        try:
            probe = subprocess.run([
                str(Path(sys.executable).parent / "ffprobe"), "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height:format=duration", "-of", "json", str(path),
            ], capture_output=True, text=True, check=True)
        except subprocess.CalledProcessError as error:
            app.logger.warning("No se pudieron leer los datos de reproducción de %s/%s: %s",
                               collection, filename, error.stderr.strip())
            abort(422, description="No se pudieron leer los datos de reproducción del video.")
        data = json.loads(probe.stdout)
        stream = next(iter(data.get("streams", [])), {})
        duration = data.get("format", {}).get("duration")
        return jsonify(duration_seconds=float(duration) if duration is not None else None,
                       width=stream.get("width"), height=stream.get("height"))

    @routes.get("/media/<collection>/<filename>")
    def media(collection, filename):
        path = media_path(collection, filename, {".mp4", ".jpg"})
        return send_file(path, mimetype="video/mp4" if path.suffix == ".mp4" else "image/jpeg",
                         conditional=True, max_age=0)

    @routes.get("/download/<collection>/<filename>")
    def download(collection, filename):
        path = media_path(collection, filename, {".mp4"})
        return send_file(path, mimetype="video/mp4", as_attachment=True, download_name=filename,
                         conditional=True, max_age=0)

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(500)
    def general_error(error):
        # Flask registra la excepción original completa antes de entregar este mensaje.
        return jsonify(error="Ocurrió un error general. Revisa el registro del servicio para consultar el detalle original."), 500

    @app.after_request
    def response_headers(response):
        # Una recarga refleja el disco; los fragmentos de video mantienen su entrega condicional.
        response.headers["Cache-Control"] = "no-store" if "/api/" in request.path else "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.register_blueprint(routes)
    return app
