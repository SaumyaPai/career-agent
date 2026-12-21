"""Job track presets, one JSON file per role in app/tracks/presets/."""

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

PRESET_DIR = Path(__file__).parent / "presets"


class TrackFields(BaseModel):
    """The role-specific parts of a track, shared by presets, custom drafts and saved tracks."""

    name: str = Field(min_length=1, max_length=80)
    title_synonyms: list[str] = Field(min_length=1, max_length=20)
    keywords: list[str] = Field(min_length=1, max_length=60)
    fit_rubric: list[str] = Field(default_factory=list, max_length=10)
    learning_topics: list[str] = Field(default_factory=list, max_length=15)
    post_pillars: list[str] = Field(default_factory=list, max_length=10)
    interview_topics: list[str] = Field(default_factory=list, max_length=15)


class TrackPreset(TrackFields):
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    description: str
    min_years: int = Field(default=0, ge=0)
    max_years: int = Field(default=2, ge=0)


@lru_cache
def load_presets() -> dict[str, TrackPreset]:
    presets = {}
    for path in sorted(PRESET_DIR.glob("*.json")):
        preset = TrackPreset.model_validate(json.loads(path.read_text(encoding="utf-8")))
        presets[preset.slug] = preset
    return presets
