"""Ubah lampu terpasang menjadi data hitung lalu hitung lux dan heatmap ruangan."""
from __future__ import annotations

import math

from . import cost as cost_mod
from ..model import Notes, Params, PlacedLamp
from .photometry import compute_heatmap


def build_lamp_rows(lamps: list[PlacedLamp], params: Params, notes: Notes) -> tuple[list[dict], list[str]]:
    """Hitung daya/lumen efektif tiap lampu dan catat data katalog yang hilang.

    Returns:
        Baris lampu siap pakai dan daftar ID lampu yang tidak memiliki data lumen.
    """
    rows = []
    missing_lumen = []
    for index, lamp in enumerate(lamps):
        spec = lamp.spec
        effective = cost_mod.effective_level(spec, lamp.dim_level)
        power = cost_mod.lamp_power(spec.watt, effective, params.dim_min_power_f) if spec.watt is not None else None
        lumen = cost_mod.lamp_lumen(spec.lumen, effective) if spec.lumen is not None else None
        assumed_beam = spec.beam_deg is None
        if assumed_beam:
            notes.add_assumption(
                "beam", "Sudut sebar bawaan", f"{params.default_beam_deg:g}°",
                "Dipakai untuk lampu yang sudut sebarnya kosong di katalog; hasilnya berstatus asumsi.",
            )
        if spec.lumen is None:
            missing_lumen.append(spec.id)
        if lamp.dim_level < 1.0 and effective == 1.0:
            notes.warn(f"Lampu {index + 1} ({spec.id}) tidak bisa diredupkan atau datanya kosong, jadi tetap di level 100%.")
        rows.append({
            "index": index, "catalog_id": spec.id, "name": spec.name, "x_m": lamp.x, "y_m": lamp.y,
            "dim_level_requested": lamp.dim_level, "dim_level": effective, "dimmable": spec.dimmable,
            "watt_nominal": spec.watt, "watt": power, "lumen_nominal": spec.lumen, "lumen": lumen,
            "beam_deg": spec.beam_deg if spec.beam_deg is not None else params.default_beam_deg,
            "assumed_beam": assumed_beam, "cri": spec.cri,
        })
    return rows, missing_lumen


def calculate_lighting(polygon, lamp_rows: list[dict], missing_lumen: list[str], height: float,
                       params: Params, include_grid: bool, notes: Notes) -> tuple[dict | None, dict | None, str]:
    """Hitung statistik lux serta grid heatmap jika lumen semua lampu tersedia.

    Grid keluaran dapat dimatikan untuk pemanggil yang hanya perlu validasi desain.
    Jika data lumen kurang, hasil lux kosong dan alasan dicatat tanpa mengarang nilai.
    """
    heatmap = None
    lux = None
    if not lamp_rows:
        reason = "Belum ada lampu."
    elif missing_lumen:
        reason = (
            f"Lumen lampu kosong di katalog ({', '.join(sorted(set(missing_lumen)))}); "
            "lux tidak dihitung dan tidak ditebak."
        )
        notes.warn(reason)
    else:
        sources = [(row["x_m"], row["y_m"], row["lumen"], row["beam_deg"]) for row in lamp_rows]
        result = compute_heatmap(polygon, sources, height, params.llf, params.reflection_k, params.grid_m)
        lux = result["stats"]
        reason = ""
        if include_grid:
            heatmap = {
                "xs": [round(float(value), 6) for value in result["xs"]],
                "ys": [round(float(value), 6) for value in result["ys"]],
                "values": [
                    [None if math.isnan(value) else round(float(value), 3) for value in row]
                    for row in result["lux"]
                ],
                "cell_m": params.grid_m,
                "min": lux["min"], "max": lux["max"],
            }
    return heatmap, lux, reason
