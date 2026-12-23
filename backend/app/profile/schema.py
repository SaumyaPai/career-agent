"""The profile built from a resume."""

from pydantic import BaseModel, Field, field_validator


def _clean_list(values: list[str]) -> list[str]:
    seen, out = set(), []
    for v in values:
        v = " ".join(str(v).split())
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out


def _blank(v: object) -> object:
    """AI replies often use null for a missing name; keep the item instead of failing."""
    return "" if v is None else v


def _text_or_none(v: object) -> object:
    return str(v) if isinstance(v, int | float) and not isinstance(v, bool) else v


def _list(v: object) -> object:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return v


class _Item(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def tolerate(cls, v: object, info) -> object:
        name = info.field_name
        if name in ("title", "company", "name", "degree", "institution"):
            return _blank(v)
        if name in ("bullets", "tech"):
            return [b for b in _list(v) if isinstance(b, str)]
        return _text_or_none(v)


class ExperienceItem(_Item):
    title: str
    company: str
    location: str | None = None
    start: str | None = None
    end: str | None = None
    bullets: list[str] = Field(default_factory=list)


class ProjectItem(_Item):
    name: str
    tech: list[str] = Field(default_factory=list)
    date: str | None = None
    bullets: list[str] = Field(default_factory=list)


class EducationItem(_Item):
    degree: str
    institution: str
    field: str | None = None
    start: str | None = None
    end: str | None = None
    score: str | None = None


class Profile(BaseModel):
    full_name: str | None = None
    headline: str | None = Field(default=None, max_length=200)
    years_experience: float | None = Field(default=None, ge=0, le=50)
    skills: list[str] = Field(default_factory=list, max_length=80)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)

    @field_validator("skills", "certifications")
    @classmethod
    def dedupe(cls, v: list[str]) -> list[str]:
        return _clean_list(v)
