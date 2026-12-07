"""Gabungkan daya lampu, data tarif, dan lama pemakaian untuk menghitung biaya desain."""
from __future__ import annotations

from . import cost as cost_mod
from ..model import DesignError


def calculate_energy(design: dict, tariffs: dict, lamp_rows: list[dict]) -> tuple[dict | None, str]:
    """Hitung biaya bila data cukup, atau kembalikan alasan bila belum bisa dihitung.

    Tarif manual diprioritaskan; jika kosong, tarif dipilih dari katalog tarif. Hasil
    biaya dasar berasal dari `perhitungan.cost.energy_cost` dan dilengkapi metadata tarif.
    """
    cost_input = design.get("cost") or {}
    rate = cost_input.get("rp_per_kwh")
    tariff_id = cost_input.get("tariff_id")
    tariff = tariffs["tariffs"].get(tariff_id)
    if tariff:
        if rate is None:
            rate = tariff["rp_per_kwh"]
    if rate is None:
        return None, "Golongan tarif atau tarif manual belum diisi."
    if not lamp_rows:
        return None, "Belum ada lampu."
    if any(row["watt"] is None for row in lamp_rows):
        return None, "Ada lampu yang dayanya kosong di katalog."

    try:
        rate = float(rate)
        hours = float(cost_input.get("hours_per_day", 0))
        days = float(cost_input.get("days_per_month", 30))
    except (TypeError, ValueError):
        raise DesignError("Tarif, jam per hari, dan hari per bulan harus berupa angka.") from None

    # Hitung konsumsi energi dan biaya dari daya lampu serta lama pemakaian.
    energy = cost_mod.energy_cost([row["watt"] for row in lamp_rows], hours, days, rate)
    # Sertakan tarif dan masa berlakunya agar sumber biaya bisa ditampilkan di hasil.
    energy.update({
        "tariff_id": tariff_id,
        "tariff_label": tariff["label"] if tariff else None,
        "tariff_period": tariffs.get("period") if tariff else None,
        "tariff_effective_from": tariffs.get("effective_from") if tariff else None,
        "tariff_effective_to": tariffs.get("effective_to") if tariff else None,
    })
    # String kosong menandakan perhitungan berhasil tanpa alasan penghambat.
    return energy, ""
