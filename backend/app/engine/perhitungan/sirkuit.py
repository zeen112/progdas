"""Siapkan data beban tiap sirkuit dan jalankan simulasi listriknya."""
from __future__ import annotations

from .circuit import analyze_circuit, cable_table, reactive_from_pf
from ..model import DesignError, Notes, Params


def calculate_circuits(design: dict, lamp_rows: list[dict], catalog: dict, params: Params,
                       notes: Notes) -> list[dict]:
    """Validasi pengelompokan lampu, hitung daya reaktif, dan analisis tiap sirkuit.

    Lampu tidak boleh dipakai di lebih dari satu sirkuit. Hasil model berasal dari
    `perhitungan.circuit.analyze_circuit`; asumsi kabel dan faktor daya dicatat di Notes.
    """
    circuits_out = []
    used: dict[int, str] = {}
    # Berkas lama menyimpan satu jenis rangkaian untuk seluruh desain; dipakai bila sirkuit tidak punya sendiri.
    default_wiring = design.get("wiring_type", "parallel")
    for circuit_index, circuit in enumerate(design.get("circuits") or [], start=1):
        circuit_id = str(circuit.get("id") or f"S{circuit_index}")
        indexes = circuit.get("lamp_indices") or []
        if not indexes:
            raise DesignError(f"Sirkuit {circuit_id}: pilih minimal satu lampu.")
        for index in indexes:
            if not isinstance(index, int) or index < 0 or index >= len(lamp_rows):
                raise DesignError(f"Sirkuit {circuit_id}: nomor lampu {index} tidak ada.")
            if index in used:
                raise DesignError(f"Lampu {index + 1} dipakai di dua sirkuit ({used[index]} dan {circuit_id}).")
            used[index] = circuit_id
        rows = [lamp_rows[index] for index in indexes]
        if any(row["watt"] is None for row in rows):
            raise DesignError(f"Sirkuit {circuit_id}: ada lampu yang dayanya kosong di katalog.")
        power = sum(row["watt"] for row in rows)
        reactive = 0.0
        for row in rows:
            power_factor = catalog[row["catalog_id"]].power_factor
            if power_factor is None:
                power_factor = params.default_power_factor
                notes.add_assumption(
                    "pf", "Faktor daya bawaan", f"{params.default_power_factor:g}",
                    "Dipakai untuk lampu yang faktor dayanya kosong di katalog.",
                )
            reactive += reactive_from_pf(row["watt"], power_factor)
        try:
            length = float(circuit.get("length_m"))
            section = float(circuit.get("cross_section_mm2"))
        except (TypeError, ValueError):
            raise DesignError(f"Sirkuit {circuit_id}: panjang kabel dan penampang harus berupa angka.") from None
        result = analyze_circuit(
            power, reactive, length, section,
            r_ohm_per_km=circuit.get("r_ohm_per_km"),
            x_ohm_per_km=circuit.get("x_ohm_per_km"),
            max_drop_percent=params.max_drop_percent,
        )
        wiring = circuit.get("wiring_type", default_wiring)
        if wiring not in ("parallel", "series"):
            raise DesignError(f"Sirkuit {circuit_id}: jenis rangkaian harus seri atau paralel.")
        result.update({"id": circuit_id, "name": circuit.get("name"), "lamp_indices": indexes, "wiring_type": wiring})
        circuits_out.append(result)
    series_ids = [result["id"] for result in circuits_out if result["wiring_type"] == "series"]
    if series_ids or (not circuits_out and default_wiring == "series"):
        who = f"Sirkuit {', '.join(series_ids)}: " if series_ids else ""
        notes.warn(
            f"{who}Rangkaian seri dipilih sebagai skema konsep. Lampu LED umumnya perlu sambungan paralel; "
            "hasil arus dan drop tegangan di sini tetap memakai model beban paralel."
        )
    if circuits_out:
        r_table, x_default = cable_table()
        notes.add_assumption(
            "drop_limit", "Batas drop tegangan", f"{params.max_drop_percent:g}%",
            "Belum dicocokkan dengan PUIL 2011; verifikasi sebelum dipakai di luar demo.",
        )
        notes.add_assumption(
            "cable", "Data kabel tembaga",
            "R: " + "; ".join(f"{key:g} mm² = {value:g} Ω/km" for key, value in r_table.items())
            + f"; X = {x_default:g} Ω/km",
            "R dari IEC 60228 (20 °C) dari ingatan penulis PRD dan belum diverifikasi; X adalah asumsi. "
            "R dan X dikali 6 untuk model satu fase di pandapower.",
        )
        for result in circuits_out:
            if result["exceeds_limit"]:
                notes.warn(
                    f"Sirkuit {result['id']}: drop tegangan {result['drop_percent']:.2f}% "
                    f"melebihi batas {result['max_drop_percent']:g}%."
                )
    return circuits_out
