"""`framing.py` y `framing.ts` hacen la misma cuenta: los dos se comprueban con los mismos casos."""

import json
from pathlib import Path

import pytest

from resumen.album.geometry.framing import frame_quad

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "framing_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES)
def test_matches_the_shared_cases(case):
    turns = {k: v for k, v in case["crop"].items() if k not in ("cx", "cy")}
    got = frame_quad(case["slot_aspect"], *case["size"], case["crop"]["cx"], case["crop"]["cy"], **turns)
    for corner, expected in zip(got, case["quad"], strict=True):
        assert corner == pytest.approx(expected, abs=1e-9)
