"""Draft a custom job track from 2-3 pasted job descriptions (test T1.8).

Job descriptions are public text, so any configured AI provider may read them. Titles and
keywords the AI returns are kept only if they appear in the pasted text.
"""

import json
import re

from pydantic import BaseModel, Field, ValidationError

from app.ai.llm import LLMError, LLMRouter
from app.tracks.presets import TrackFields

SYSTEM = """You turn job descriptions into a job-search profile. Reply with one JSON object.
Rules:
- title_synonyms: job titles for this role that appear in the descriptions.
- keywords: skills, tools and terms that appear in the descriptions (copy their wording).
- fit_rubric: 4-5 short criteria a recruiter would judge candidates on.
- learning_topics, post_pillars, interview_topics: 3-5 short items each."""


class CustomTrackRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    job_descriptions: list[str] = Field(min_length=2, max_length=3)


class CustomTrackError(ValueError):
    pass


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", s.lower())


def draft_custom_track(req: CustomTrackRequest, llm: LLMRouter) -> TrackFields:
    for jd in req.job_descriptions:
        if len(jd.strip()) < 200:
            raise CustomTrackError("Each job description needs at least 200 characters.")
    if not llm.available:
        raise CustomTrackError("AI isn't set up yet, so custom tracks can't be drafted.")

    joined = "\n\n---\n\n".join(jd[:8000] for jd in req.job_descriptions)
    user = (
        f"Role name: {req.name}\nReturn JSON with keys: name, title_synonyms, keywords, "
        "fit_rubric, learning_topics, post_pillars, interview_topics.\n\n"
        f"Job descriptions:\n<<<\n{joined}\n>>>"
    )
    try:
        data = llm.complete_json(SYSTEM, user, personal_data=False)
    except LLMError as exc:
        raise CustomTrackError("The AI couldn't draft this track. Try again in a minute.") from exc

    text_norm = _norm(joined)
    data["name"] = req.name
    titles = [t for t in data.get("title_synonyms", []) if _norm(t) and _norm(t) in text_norm]
    data["title_synonyms"] = list(dict.fromkeys([req.name, *titles]))
    data["keywords"] = list(
        dict.fromkeys(k for k in data.get("keywords", []) if _norm(k) and _norm(k) in text_norm)
    )
    try:
        return TrackFields.model_validate(data)
    except ValidationError as exc:
        raise CustomTrackError(
            "Couldn't find enough skills in these descriptions. Try pasting fuller ones."
        ) from exc


def as_json(fields: TrackFields) -> str:
    return json.dumps(fields.model_dump())
