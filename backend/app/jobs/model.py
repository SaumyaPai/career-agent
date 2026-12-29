"""A job post as every source hands it over, before clean-up."""

from datetime import datetime

from pydantic import BaseModel, Field


class Posting(BaseModel):
    source: str
    external_id: str
    title: str
    company: str
    location: str | None = None
    remote: bool = False
    description: str = ""
    url: str | None = None
    posted_at: datetime | None = None
    employment_type: str | None = None
    salary: str | None = None


class Job(BaseModel):
    """A cleaned job, ready to store."""

    fingerprint: str
    title: str
    company: str
    location: str | None = None
    city: str | None = None
    remote: bool = False
    description: str = ""
    url: str | None = None
    posted_at: datetime | None = None
    employment_type: str | None = None
    salary: str | None = None
    min_years: float | None = None
    seniority: str | None = None
    sources: list[dict] = Field(default_factory=list)
