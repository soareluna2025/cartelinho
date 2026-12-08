"""MLS competition phase classification from the source round field only."""
from __future__ import annotations

import re
import unicodedata
from typing import Any


def classify_competition_round(value: Any) -> str:
    """Return regular_season, playoff, cup, or unknown without date heuristics."""
    if value is None:
        return "unknown"
    text = unicodedata.normalize("NFKC", str(value)).strip().casefold()
    text = re.sub(r"\s+", " ", text)
    if not text:
        return "unknown"
    if re.fullmatch(r"(?:mls\s+)?regular\s+season(?:\s*[-–]\s*\d+)?", text):
        return "regular_season"
    if any(token in text for token in ("playoff", "play-off", "postseason", "post-season")):
        return "playoff"
    if "cup" in text or "champions league" in text:
        return "cup"
    return "unknown"
