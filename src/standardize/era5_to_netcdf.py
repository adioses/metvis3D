"""Adapta el conversor GRIB2 a una ventana de reanálisis ERA5."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

from standardize.grib2_to_netcdf import Grib2ToNetCDF


logger = logging.getLogger(__name__)


class ERA5toNetCDF(Grib2ToNetCDF):
    """Escribe un NetCDF desde los GRIB2 de ERA5 agrupados por tiempo válido."""

    def __init__(self, grib_files: Sequence[str | Path], *, start_time: datetime, **options) -> None:
        """Usa el inicio solicitado como origen del eje temporal del NetCDF."""
        super().__init__(grib_files, **options)
        self.start_time = start_time

    def _get_domain_times(self) -> pd.DataFrame:
        """Conserva los tiempos válidos y fija el origen sólo para el escritor NetCDF."""
        return super()._get_domain_times().assign(forecast_date=self.start_time)

    def _get_variable_inventory(self) -> None:
        """Incluye todos los tiempos para comprobar la cobertura de cada variable."""
        inventory = []
        args = ["-names", "ncep", "-lev", "-lev0", "-varX", "-ctl_inv"]
        for grib_file in self.grib_files:
            output = self._run_wgrib2_command(grib_file, args)
            for row in self._parse_wgrib2_var_output(output):
                row["grib_file"] = str(grib_file)
                inventory.append(row)
        self.inventory = pd.DataFrame(inventory)

    def _apply_remappings(self, variables: pd.DataFrame) -> pd.DataFrame:
        """Aplica las reglas del centro y de ERA5 a las firmas presentes."""
        with self.configuration_yml.open(encoding="utf-8") as configuration_file:
            configuration = yaml.safe_load(configuration_file)

        remappings = configuration["remappings"]
        era5_rules = {**remappings[self.center], **remappings.get("era5", {})}
        signatures = set(variables["parameter_signature"])
        self.remappings = {
            signature: rule for signature, rule in era5_rules.items()
            if signature in signatures
        }
        for signature, rule in self.remappings.items():
            matches = variables["parameter_signature"].eq(signature)
            old_name = variables.loc[matches, "short_name"].iloc[0]
            variables.loc[matches, ["short_name", "units", "long_name"]] = [
                rule["name"], rule["units"], rule["long_name"]
            ]
            variables.loc[matches, "var_name"] = variables.loc[matches, "var_name"].str.replace(
                old_name, rule["name"], regex=False
            )

        local = configuration["local_definitions_reserved"]
        unmapped = [
            signature for signature in sorted(signatures - self.remappings.keys())
            if self._is_local_parameter(local["disciplines"], local["category_range"], local["parameter_range"], signature)
        ]
        if unmapped and self.center != "ncep":
            logger.warning("Se usará la definición NCEP para estos parámetros locales: %s", unmapped)
        return variables

    def _build_netcdf_variables(self) -> pd.DataFrame:
        """Exige un mensaje de cada variable presente por tiempo y nivel nativo."""
        variables = super()._build_netcdf_variables()
        for variable in variables.itertuples(index=False):
            messages = self.inventory.loc[
                self.inventory["parameter_signature"].eq(variable.parameter_signature)
                & self.inventory["varname_key"].eq(variable.varname_key)
            ]
            levels_by_file = {
                grib_file: Counter(rows["pressure_level"] if variable.is_isobaric else [None] * len(rows))
                for grib_file, rows in messages.groupby("grib_file")
            }
            expected_levels = self.pressure_levels if variable.is_isobaric else (None,)
            for grib_file, valid_time in self.grib_file_valid_times.items():
                counts = levels_by_file.get(grib_file, {})
                for level in expected_levels:
                    count = counts.get(level, 0)
                    if count != 1:
                        field = f"{variable.var_name} a {level:g} hPa" if variable.is_isobaric else variable.var_name
                        detail = f"falta {field}" if count == 0 else f"hay {count} mensajes de {field}"
                        raise RuntimeError(
                            f"ERA5 {self.start_time:%Y-%m-%d %HZ}: {detail} "
                            f"para {valid_time:%Y-%m-%d %H:%M} UTC en {grib_file}."
                        )
        return variables
