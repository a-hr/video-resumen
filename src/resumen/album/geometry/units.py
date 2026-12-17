"""Conversiones entre milímetros, puntos y pulgadas."""

from __future__ import annotations

MM_PER_INCH = 25.4
PT_PER_INCH = 72
PT_PER_MM = PT_PER_INCH / MM_PER_INCH  # puntos PDF por mm
PT_MM = MM_PER_INCH / PT_PER_INCH  # 1 punto tipográfico en mm
