"""Konversi masukan mentah API menjadi data desain yang tervalidasi."""
from __future__ import annotations

from ...config import load_config
from ..perhitungan import cost as cost_mod
from ..perhitungan.geometry import point_in_polygon, validate_polygon
from ..model import DesignError, LampSpec, Params, PlacedLamp

_PARAM_KEYS = {
    "llf", "cu", "reflection_k", "grid_m", "dim_min_power_f",
    "default_beam_deg", "default_power_factor", "max_drop_percent",
}


def parse_params(raw: dict | None) -> Params:
    """Baca parameter hitung, tolak nama yang tidak dikenal, dan validasi rentangnya.

    Nilai yang tidak diisi memakai bawaan dari config.json; nilai yang dikirim desain menimpanya.
    """
    raw = raw or {}
    unknown = set(raw) - _PARAM_KEYS
    if unknown:
        raise DesignError(f"Parameter tidak dikenal: {', '.join(sorted(unknown))}.")
    try:
        params = Params(**{**load_config()["params"], **{key: float(value) for key, value in raw.items()}})
    except (TypeError, ValueError):
        raise DesignError("Semua parameter perhitungan harus berupa angka.") from None
    params.validate()
    return params


def parse_room(room: dict) -> tuple[list[tuple[float, float]], float, float]:
    """Validasi bentuk denah dan ketinggian; kembalikan poligon, plafon, dan bidang kerja."""
    if not isinstance(room, dict) or "polygon_m" not in room:
        raise DesignError("Data ruangan tidak lengkap: polygon_m wajib diisi.")
    polygon = validate_polygon(room["polygon_m"])
    try:
        ceiling = float(room.get("ceiling_height_m"))
        plane = float(room.get("work_plane_height_m", 0.75))
    except (TypeError, ValueError):
        raise DesignError("Tinggi plafon dan tinggi bidang kerja harus berupa angka (meter).") from None
    if plane < 0:
        raise DesignError("Tinggi bidang kerja tidak boleh negatif.")
    if ceiling <= plane:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    return polygon, ceiling, plane


def parse_lamps(raw_lamps: list, catalog: dict[str, LampSpec], polygon) -> list[PlacedLamp]:
    """Cocokkan lampu dengan katalog dan validasi posisi serta tingkat dimming."""
    placed = []
    for index, item in enumerate(raw_lamps or [], start=1):
        catalog_id = item.get("catalog_id")
        if catalog_id not in catalog:
            raise DesignError(f"Lampu {index}: '{catalog_id}' tidak ada di katalog.")
        try:
            x, y = float(item["x_m"]), float(item["y_m"])
        except (KeyError, TypeError, ValueError):
            raise DesignError(f"Lampu {index}: posisi x_m dan y_m harus berupa angka (meter).") from None
        if not point_in_polygon(x, y, polygon):
            raise DesignError(
                f"Lampu {index} ({catalog_id}) di posisi ({x:g}; {y:g}) m berada di luar denah dan ditolak."
            )
        try:
            level = float(item.get("dim_level", 1.0))
        except (TypeError, ValueError):
            raise DesignError(f"Lampu {index}: dim_level harus berupa angka.") from None
        cost_mod.validate_level(level)
        placed.append(PlacedLamp(catalog[catalog_id], x, y, level))
    return placed
