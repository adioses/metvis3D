"""Prepara el sombreado por bandas sobre la malla de topografía de Met.3D."""

from pathlib import Path


def prepare_surface_resources(resources: Path, surface_colours: Path) -> Path:
    """Usa una copia local del shader de relieve con las paletas de la escena."""
    shader_path = Path("src/glsl/surface_topography.fx.glsl")
    installed_shader = resources / shader_path
    if not installed_shader.is_file():
        raise RuntimeError(f"Falta el shader de topografía de Met.3D: {installed_shader}.")
    shader = installed_shader.read_text(encoding="utf-8")
    # Mantener la geometría, la iluminación y el mapa del actor nativo. La copia sólo
    # añade el muestreo y color de las capas identificadas por su transferencia.
    replacements = {
        "    smooth vec2   indices;": "    smooth vec2   indices;\n    smooth vec2   surfaceIndices;",
        "    Output.indices = vec2(i, j);": (
            "    Output.indices = vec2(i, j);\n"
            "    Output.surfaceIndices = vec2(i + numGlobalLonShifts * numLons, j);"
        ),
        "    Output.indices = vec2(0, 0);": "    Output.indices = vec2(0, 0);\n    Output.surfaceIndices = vec2(0);",
        "    float p_hPa = imageLoad(surfaceTopography, imageCoords).r * toHPaFactor;": (
            "    float surfacePressure = imageLoad(surfaceTopography, imageCoords).r;\n"
            "    float p_hPa = surfacePressure * toHPaFactor;"
        ),
        "    if (p_hPa == M_MISSING_VALUE)": "    if (surfacePressure == M_MISSING_VALUE)",
        "shader FSmain(in VStoFS Input, out vec4 fragColour)": (
            surface_colours.read_text(encoding="utf-8") + "\n"
            "shader FSmain(in VStoFS Input, out vec4 fragColour)"
        ),
        "    // Blend basemap texture with variable shading if enabled.": (
            "    vec4 surfaceLine = vec4(0.0);\n"
            "    // Blend basemap texture with variable shading if enabled."
        ),
        "        vec4 shadingColour = sampleTransferFunction(scalar_);": (
            "        vec4 shadingColour;\n"
            "        int palette = surfacePalette();\n"
            "        if (palette > 0)\n"
            "        {\n"
            "            bool usable;\n"
            "            vec2 valueRange;\n"
            "            float scalar = surfaceScalar(Input.surfaceIndices, usable, valueRange);\n"
            "            float gradient = length(vec2(dFdx(scalar), dFdy(scalar)));\n"
            "            float nodataEdge = fwidth(usable ? 0.0 : 1.0);\n"
            "            colourSurfaceBands(palette, scalar, usable, valueRange, gradient, nodataEdge, shadingColour, surfaceLine);\n"
            "        }\n"
            "        else\n"
            "            shadingColour = sampleTransferFunction(scalar_);"
        ),
        "    // OIT\n": "    fragColour.rgb = mix(fragColour.rgb, surfaceLine.rgb, surfaceLine.a);\n\n    // OIT\n",
    }
    for original, replacement in replacements.items():
        if shader.count(original) != 1:
            raise RuntimeError(f"El shader {installed_shader} no coincide con el formato de topografía "
                               f"compatible. Falta un bloque único: {original.strip()}.")
        shader = shader.replace(original, replacement, 1)

    local_resources = surface_colours.parent / "met3d_resources"
    for directory, edited in ((Path(), "src"), (Path("src"), "glsl"), (shader_path.parent, shader_path.name)):
        destination = local_resources / directory
        destination.mkdir()
        for source in (resources / directory).iterdir():
            if source.name != edited:
                (destination / source.name).symlink_to(source.resolve(), target_is_directory=source.is_dir())
    (local_resources / shader_path).write_text(shader, encoding="utf-8")
    return local_resources
