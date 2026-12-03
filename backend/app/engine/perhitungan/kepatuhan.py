"""Pilih standar ruangan lalu gabungkan penilaian lux, LPD, dan CRI."""
from __future__ import annotations

from . import standards as std_mod
from ..model import DesignError, Notes


def calculate_compliance(design: dict, standards: dict, area: float, lamp_rows: list[dict],
                         lux: dict | None, lux_reason: str, notes: Notes) -> dict | None:
    """Bangun hasil kepatuhan dari standar yang dipilih dan hasil analisis desain.

    Menghasilkan `None` bila standar/jenis ruangan belum dipilih. Nilai standar yang
    kosong tetap diserahkan ke pemeriksa sebagai "tidak dapat dinilai", bukan ditebak.
    """
    standard_id = design.get("standard_id")
    room_type_id = (design.get("room") or {}).get("type_id")
    room_standard = None
    compliance = None
    if standard_id or room_type_id:
        if standard_id not in standards:
            raise DesignError(f"Standar '{standard_id}' tidak dikenal.")
        standard = standards[standard_id]
        if room_type_id not in standard["rooms"]:
            raise DesignError(f"Jenis ruangan '{room_type_id}' tidak ada di standar {standard['name']}.")
        room_standard = standard["rooms"][room_type_id]
    if room_standard is not None:
        total_nominal = (
            None if any(row["watt_nominal"] is None for row in lamp_rows)
            else sum(row["watt_nominal"] for row in lamp_rows)
        )
        items = {
            "lux": std_mod.check_lux(room_standard, lux["avg"] if lux else None, lux_reason),
            "lpd": std_mod.check_lpd(room_standard, total_nominal, area, len(lamp_rows)),
            "cri": std_mod.check_cri(
                room_standard, [{"id": row["catalog_id"], "cri": row["cri"]} for row in lamp_rows]
            ),
        }
        compliance = {
            "standard_id": standard_id, "standard_name": standard["name"],
            "room_id": room_type_id, "room_name": room_standard["name"],
            "source_urls": standard.get("source_urls", []), "source_note": standard.get("source_note", ""),
            "items": items, "overall": std_mod.overall(items),
            "u0_info": lux["u0"] if lux else None,
            "has_missing_values": any(
                value is None for key, value in room_standard.items()
                if key in ("lux_min", "lpd_max_w_m2", "cri_min")
            ),
        }
    else:
        notes.warn("Standar dan jenis ruangan belum dipilih; kepatuhan belum bisa dinilai.")
    return compliance
