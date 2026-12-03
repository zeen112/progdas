"""Gabungkan daya lampu, data tarif, dan lama pemakaian untuk menghitung biaya desain."""
from __future__ import annotations

from . import cost as cost_mod
from ..model import DesignError


def calculate_energy(design: dict, tariffs: dict, lamp_rows: list[dict]) -> tuple[dict | None, str]:
    """Hitung biaya bila data cukup, atau kembalikan alasan bila belum bisa dihitung.

    Tarif manual diprioritaskan; jika kosong, tarif dipilih dari katalog tarif. Hasil
    biaya dasar berasal dari `perhitungan.cost.energy_cost` dan dilengkapi metadata tarif.
    """
    energy = None
    cost_input = design.get("cost") or {}
    rate = cost_input.get("rp_per_kwh")
    tariff_label = None
    tariff_id = cost_input.get("tariff_id")
    if tariff_id and tariff_id in tariffs["tariffs"]:
        tariff_label = tariffs["tariffs"][tariff_id]["label"]
        if rate is None:
            rate = tariffs["tariffs"][tariff_id]["rp_per_kwh"]
    if rate is None:
        reason = "Golongan tarif atau tarif manual belum diisi."
    elif not lamp_rows:
        reason = "Belum ada lampu."
    elif any(row["watt"] is None for row in lamp_rows):
        reason = "Ada lampu yang dayanya kosong di katalog."
    else:
        try:
            rate = float(rate)
            hours = float(cost_input.get("hours_per_day", 0))
            days = float(cost_input.get("days_per_month", 30))
        except (TypeError, ValueError):
            raise DesignError("Tarif, jam per hari, dan hari per bulan harus berupa angka.") from None
        energy = cost_mod.energy_cost([row["watt"] for row in lamp_rows], hours, days, rate)
        energy["tariff_id"] = tariff_id
        energy["tariff_label"] = tariff_label
        energy["tariff_period"] = tariffs.get("period") if tariff_label else None
        energy["tariff_effective_from"] = tariffs.get("effective_from") if tariff_label else None
        energy["tariff_effective_to"] = tariffs.get("effective_to") if tariff_label else None
        reason = ""
    return energy, reason
