"""Prepara, abre y renderiza animaciones meteorológicas con Met.3D."""

from __future__ import annotations

import copy
import re
import tempfile
import uuid
from pathlib import Path

from visualize.met3D.configuration import load_yaml_configuration, require_value
from visualize.met3D.products import prepare_product_objects, select_product_data, prepare_scene_geometry
from visualize.met3D.netcdf import prepare_visualization_data
from visualize.met3D.native import prepare_scene_appearance
from visualize.met3D.scene import write_animation_configuration
from visualize.met3D.render import animation_error_log, open_animation, render_animation, render_frame


def prepare_animation(
    project_root: Path, animation_file: Path, netcdf_file: Path,
    for_render: bool = False, reuse_netcdf: bool = False,
    forecast_hour: float | None = None,
) -> dict:
    """Prepara una escena aislada y conserva los NoData del NetCDF estandarizado."""

    preparation = {
        "source": netcdf_file.resolve(), "animation_file": animation_file.resolve(),
        "stage": "lectura de configuración",
        "error_file": project_root / "outputs" / "met3d" / f"{animation_file.stem}_{netcdf_file.stem}.error.log",
    }

    with animation_error_log(preparation):
        # Leer las decisiones del producto sin mezclar el YAML original con valores derivados.
        source_animation = load_yaml_configuration(animation_file, "de animación Met.3D")
        animation = copy.deepcopy(source_animation)
        product_name = str(require_value(animation, ("name",), "de animación Met.3D"))
        preparation["animation"] = animation
        scene_file = project_root / str(require_value(animation, ("scene",), f"de animación {product_name}"))
        scene = load_yaml_configuration(scene_file, "de escena Met.3D")
        scene["appearance"] = prepare_scene_appearance(scene)
        product = prepare_product_objects(project_root, animation, scene, reuse_netcdf)

        # Resolver tiempos, niveles y geometría; no recorrer los valores de los campos.
        preparation["stage"] = "selección de datos, tiempos y niveles"
        metadata, data_timeline = select_product_data(animation, scene, product, netcdf_file)
        preparation["metadata"] = metadata
        model_identifier = f"{metadata['center']}-{metadata['model']}"
        identifiers = (model_identifier, product_name)
        if any(not re.fullmatch(r"[a-zA-Z0-9_-]+", value) for value in identifiers):
            raise RuntimeError("Los nombres de modelo y producto Met.3D sólo admiten letras, números, guion y guion bajo.")
        output_directory = project_root / "outputs" / "met3d" / product_name / model_identifier
        video_file = output_directory / f"{product_name}_{model_identifier}_{metadata['forecast_date']:%Y%m%d_%HZ}.mp4"
        preparation["error_file"] = video_file.with_suffix(".error.log")
        object_bounding_boxes = prepare_scene_geometry(scene, product, product_name)
        timeline = copy.deepcopy(data_timeline)
        requested_time = None
        if forecast_hour is not None:
            trajectory = animation["camera"].get("trajectory")
            if trajectory and trajectory.get("enabled"):
                raise RuntimeError("La captura por plazo requiere una cámara fija; la órbita se verifica mediante --render.")
            matches = [time for time in timeline["valid_times"]
                       if (time - metadata["forecast_date"]).total_seconds() == forecast_hour * 3600]
            if len(matches) != 1:
                raise RuntimeError(f"{metadata['center']}-{metadata['model']}, corrida {metadata['forecast_date']}: el plazo +{forecast_hour:g} h no está en la selección nativa.")
            requested_time = matches[0]
            preparation["requested_time"] = requested_time
            preparation["error_file"] = video_file.with_name(video_file.stem + f"_frame_{requested_time:%Y%m%d_%H%MZ}.error.log")
            # El batch nativo avanza desde el primer plazo; se conserva la historia del rastro.
            timeline["valid_times"] = [time for time in timeline["valid_times"] if time <= requested_time]
            timeline["range_seconds"] = int((requested_time - timeline["valid_times"][0]).total_seconds())

        # Aislar modelos, corridas, productos y ejecuciones sin borrar escenas anteriores.
        preparation["stage"] = "preparación de configuraciones nativas de Met.3D"
        product_directory = (project_root / "met3D" / ".runtime" / model_identifier
                             / metadata["forecast_date"].strftime("%Y%m%d_%HZ") / product_name)
        product_directory.mkdir(parents=True, exist_ok=True)
        runtime_directory = Path(tempfile.mkdtemp(prefix="scene-", dir=product_directory))
        visualization_file = product_directory / "above_surface.nc" if animation.get("data_preparation") is not None else netcdf_file
        native_files = write_animation_configuration(
            project_root, runtime_directory, visualization_file, animation, scene, product,
            metadata, timeline, object_bounding_boxes, for_render or forecast_hour is not None,
        )

        # Generar o reutilizar los datos sólo después de validar las configuraciones nativas.
        preparation["stage"] = "preparación de datos de visualización"
        if animation.get("data_preparation") is not None:
            if reuse_netcdf:
                prepare_visualization_data(netcdf_file, visualization_file, product["preparation_variables"],
                                           data_timeline["valid_times"], product["surface_pressure_name"], True)
            else:
                next_file = product_directory / f"preparing-{uuid.uuid4().hex}.nc"
                prepare_visualization_data(netcdf_file, next_file, product["preparation_variables"],
                                           data_timeline["valid_times"], product["surface_pressure_name"])
                next_file.replace(visualization_file)

        preparation.update({
            "animation": animation, "metadata": metadata, "timeline": timeline,
            "runtime_directory": runtime_directory, "visualization_file": visualization_file,
            "video_file": video_file, "requested_time": requested_time,
            **native_files,
        })
        return preparation
