"""Facade kompatibilitas untuk estimasi jumlah lampu dan saran tata letak."""
from .perhitungan.metode_lumen import grid_layout, lumen_method
from .perhitungan.saran_otomatis import suggest, suggest_multiple

__all__ = ["lumen_method", "grid_layout", "suggest", "suggest_multiple"]
