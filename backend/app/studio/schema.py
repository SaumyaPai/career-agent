"""An editable resume: what the studio scores, rewrites and exports."""

import re

from pydantic import BaseModel, Field, field_validator

from app.profile.anonymise import EMAIL_RE, PHONE_RE, URL_RE
from app.profile.schema import EducationItem, ExperienceItem, ProjectItem, _clean_list

MAX_ITEMS = 15
MAX_BULLETS = 10
MAX_BULLET_CHARS = 400


def _check_bullets(items: list) -> list:
    for item in items:
        item.bullets = [b.strip() for b in item.bullets if b and b.strip()][:MAX_BULLETS]
        item.bullets = [b[:MAX_BULLET_CHARS] for b in item.bullets]
    return items


class Contact(BaseModel):
    full_name: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=80)
    links: list[str] = Field(default_factory=list, max_length=5)


class ResumeContent(BaseModel):
    contact: Contact = Field(default_factory=Contact)
    summary: str | None = Field(default=None, max_length=800)
    experience: list[ExperienceItem] = Field(default_factory=list, max_length=MAX_ITEMS)
    projects: list[ProjectItem] = Field(default_factory=list, max_length=MAX_ITEMS)
    education: list[EducationItem] = Field(default_factory=list, max_length=MAX_ITEMS)
    skills: list[str] = Field(default_factory=list, max_length=80)
    certifications: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("skills", "certifications")
    @classmethod
    def dedupe(cls, v: list[str]) -> list[str]:
        return _clean_list(v)

    @field_validator("experience", "projects")
    @classmethod
    def tidy_bullets(cls, v: list) -> list:
        return _check_bullets(v)

    def all_bullets(self) -> list[str]:
        return [b for item in [*self.experience, *self.projects] for b in item.bullets]

    def plain_text(self) -> str:
        """Everything a recruiter or ATS would read, as one string."""
        parts: list[str] = [self.summary or ""]
        for x in self.experience:
            parts += [x.title, x.company, *x.bullets]
        for p in self.projects:
            parts += [p.name, ", ".join(p.tech), *p.bullets]
        for e in self.education:
            parts += [e.degree, e.field or "", e.institution]
        parts += self.skills + self.certifications
        return "\n".join(p for p in parts if p)


def contact_from_text(
    raw_text: str, full_name: str | None, file_links: list[str] | None = None
) -> Contact:
    """Contact details from the uploaded resume's text (kept in our database only)."""
    head = "\n".join(raw_text.split("\n")[:8])
    email = EMAIL_RE.search(head) or EMAIL_RE.search(raw_text)
    phone = PHONE_RE.search(head)
    links = []
    for m in URL_RE.finditer(EMAIL_RE.sub(" ", head)):
        link = m.group(0).rstrip(".,;|)")
        if "@" not in link and link not in links:
            links.append(link)
    for link in file_links or []:
        if link.lower() not in {x.lower() for x in links}:
            links.append(link)
    links.sort(key=lambda x: "linkedin.com" not in x.lower())
    return Contact(
        full_name=full_name,
        email=email.group(0) if email else None,
        phone=re.sub(r"\s+", " ", phone.group(0)).strip() if phone else None,
        links=links[:5],
    )


def content_from_profile(
    profile: dict, raw_text: str | None, file_links: list[str] | None = None
) -> ResumeContent:
    return ResumeContent(
        contact=contact_from_text(raw_text or "", profile.get("full_name"), file_links),
        summary=profile.get("headline"),
        experience=profile.get("experience") or [],
        projects=profile.get("projects") or [],
        education=profile.get("education") or [],
        skills=profile.get("skills") or [],
        certifications=profile.get("certifications") or [],
    )
