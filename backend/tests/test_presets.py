"""T1.7: every preset track file is valid and complete."""

import json

import pytest

from app.tracks.presets import PRESET_DIR, TrackPreset, load_presets

FILES = sorted(PRESET_DIR.glob("*.json"))


def test_expected_presets_exist() -> None:
    assert {
        "ai-pm",
        "growth-pm",
        "product-manager",
        "sde",
        "business-analyst",
        "data-analyst",
        "data-scientist",
        "product-designer",
        "consultant",
    } <= set(load_presets())


@pytest.mark.parametrize("path", FILES, ids=[p.stem for p in FILES])
def test_t1_7_preset_matches_schema(path) -> None:
    preset = TrackPreset.model_validate(json.loads(path.read_text()))
    assert preset.slug == path.stem
    assert len(preset.title_synonyms) >= 3
    assert len(preset.keywords) >= 8
    assert all(k.strip() for k in preset.keywords + preset.title_synonyms)
    assert preset.fit_rubric and preset.interview_topics and preset.learning_topics
    assert preset.min_years <= preset.max_years
    assert len({k.lower() for k in preset.keywords}) == len(preset.keywords), "duplicate keyword"
