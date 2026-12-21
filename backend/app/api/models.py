"""Request bodies for the API."""

from pydantic import BaseModel, Field, field_validator, model_validator

from app.tracks.presets import TrackFields

MAX_ACTIVE_TRACKS = 3


def _clean(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v.strip() for v in values if v and v.strip()))


class TrackPrefs(BaseModel):
    cities: list[str] = Field(default_factory=list, max_length=5)
    remote_ok: bool = True
    industries: list[str] = Field(default_factory=list, max_length=10)
    min_years: int = Field(default=0, ge=0, le=40)
    max_years: int = Field(default=2, ge=0, le=40)
    priority: int = Field(default=1, ge=1, le=3)
    active: bool = True

    _clean_lists = field_validator("cities", "industries")(classmethod(lambda cls, v: _clean(v)))

    @model_validator(mode="after")
    def years_in_order(self) -> "TrackPrefs":
        if self.min_years > self.max_years:
            raise ValueError("min_years must not be more than max_years")
        return self


class TrackCreate(TrackPrefs):
    """Either a preset slug or custom fields (from a custom draft the user reviewed)."""

    preset_slug: str | None = None
    fields: TrackFields | None = None

    @model_validator(mode="after")
    def one_source(self) -> "TrackCreate":
        if (self.preset_slug is None) == (self.fields is None):
            raise ValueError("Give either preset_slug or fields, not both")
        return self


class TrackUpdate(BaseModel):
    cities: list[str] | None = Field(default=None, max_length=5)
    remote_ok: bool | None = None
    industries: list[str] | None = Field(default=None, max_length=10)
    min_years: int | None = Field(default=None, ge=0, le=40)
    max_years: int | None = Field(default=None, ge=0, le=40)
    priority: int | None = Field(default=None, ge=1, le=3)
    active: bool | None = None
    fields: TrackFields | None = None
