"""Pintu kompatibilitas untuk analisis lengkap satu desain pencahayaan."""
from __future__ import annotations

from .fitur.input_desain import parse_lamps, parse_params, parse_room
from .perhitungan.biaya_energi import calculate_energy
from .perhitungan.kepatuhan import calculate_compliance
from .perhitungan.geometry import polygon_area
from .perhitungan.pencahayaan import build_lamp_rows, calculate_lighting
from .perhitungan.sirkuit import calculate_circuits
from .model import DesignError, Notes

DISCLAIMER = "Estimasi desain, bukan sertifikasi"

_WIRING_TEXT = {
    "parallel": "Lampu terhubung paralel: tiap lampu mendapat tegangan sumber yang sama dan dapat bekerja sendiri.",
    "series": "Lampu terhubung seri: arus melewati lampu satu per satu; jika satu lampu putus, rangkaian dapat padam semua.",
}


def _wiring_summary(default: str, circuits: list[dict]) -> tuple[str, str]:
    """Jenis rangkaian keseluruhan ("parallel", "series", atau "mixed") dan kalimat penjelasnya."""
    kinds = {c["wiring_type"] for c in circuits} or {default}
    if len(kinds) == 1:
        kind = kinds.pop()
        return kind, _WIRING_TEXT[kind]
    per_circuit = ", ".join(f"{c['id']} {'seri' if c['wiring_type'] == 'series' else 'paralel'}" for c in circuits)
    return "mixed", f"Susunan lampu berbeda per sirkuit: {per_circuit}. Paralel: tiap lampu mendapat tegangan yang sama; seri: arus melewati lampu satu per satu."


def analyze_design(design: dict, catalog: dict, standards: dict, tariffs: dict,
                   *, include_grid: bool = True) -> dict:
    """Validasi desain, jalankan tiap fitur hitung, lalu bentuk hasil API/PDF.

    Fungsi ini hanya mengatur urutan kerja: parsing, lampu/lux, kepatuhan, energi,
    dan sirkuit. Detail hitung berada di modul `perhitungan`. `include_grid=False`
    menghindari pembuatan matriks heatmap saat pemanggil hanya memerlukan validasi.
    """
    notes = Notes()
    params = parse_params(design.get("params"))
    polygon, ceiling, plane = parse_room(design.get("room"))
    area = polygon_area(polygon)
    height = ceiling - plane
    lamps = parse_lamps(design.get("lamps"), catalog, polygon)
    wiring_default = design.get("wiring_type", "parallel")
    if wiring_default not in ("parallel", "series"):
        raise DesignError("Jenis rangkaian harus seri atau paralel.")

    notes.add_assumption(
        "llf", "Faktor kehilangan cahaya (LLF)", f"{params.llf:g}",
        "Asumsi bawaan; ubah sesuai kondisi perawatan.",
    )
    notes.add_assumption(
        "cu", "Koefisien pemanfaatan (CU)", f"{params.cu:g}",
        "Asumsi; hanya dipakai pada metode lumen dan saran otomatis. Ganti sesuai tabel produsen.",
    )
    notes.add_assumption("k", "Faktor pantulan sederhana (k)", f"{params.reflection_k:g}",
                         "Asumsi; 0 berarti cahaya langsung saja.")
    notes.add_assumption("f", "Daya minimum driver saat diredupkan (f)", f"{params.dim_min_power_f:g}",
                         "Asumsi; P = P nominal × (f + (1 − f) × level).")
    notes.add_assumption("grid", "Jarak titik heatmap", f"{params.grid_m:g} m",
                         "Titik tengah sel di dalam denah, pada bidang kerja.")

    lamp_rows, missing_lumen = build_lamp_rows(lamps, params, notes)
    heatmap, lux, lux_reason = calculate_lighting(
        polygon, lamp_rows, missing_lumen, height, params, include_grid, notes
    )
    compliance = calculate_compliance(
        design, standards, area, lamp_rows, lux, lux_reason, notes
    )
    energy, energy_reason = calculate_energy(design, tariffs, lamp_rows)
    circuits = calculate_circuits(design, lamp_rows, catalog, params, notes)
    wiring_type, wiring_description = _wiring_summary(wiring_default, circuits)

    return {
        "name": design.get("name"),
        "disclaimer": DISCLAIMER,
        "room": {
            "area_m2": area, "ceiling_height_m": ceiling, "work_plane_height_m": plane, "h_m": height,
            "polygon_m": [list(point) for point in polygon], "type_id": (design.get("room") or {}).get("type_id"),
        },
        "params": {
            "llf": params.llf, "cu": params.cu, "reflection_k": params.reflection_k, "grid_m": params.grid_m,
            "dim_min_power_f": params.dim_min_power_f, "default_beam_deg": params.default_beam_deg,
            "default_power_factor": params.default_power_factor, "max_drop_percent": params.max_drop_percent,
        },
        "lamps": lamp_rows,
        "wiring_type": wiring_type,
        "wiring_description": wiring_description,
        "heatmap": heatmap,
        "lux": lux,
        "lux_reason": lux_reason,
        "compliance": compliance,
        "energy": energy,
        "energy_reason": energy_reason,
        "circuits": circuits,
        "assumptions": [
            {"key": assumption.key, "label": assumption.label, "value": assumption.value, "note": assumption.note}
            for assumption in notes.assumptions
        ],
        "warnings": notes.warnings,
    }


__all__ = ["analyze_design", "parse_params", "parse_room", "parse_lamps"]
