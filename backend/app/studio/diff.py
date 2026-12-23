"""What changed between a resume version and the one it was copied from (test T2.7)."""

import difflib

from app.studio.schema import ResumeContent


def _key(*parts: str | None) -> str:
    return " | ".join(" ".join((p or "").lower().split()) for p in parts)


def _fmt(value):
    return ", ".join(value) if isinstance(value, list) else value


def _change(section: str, kind: str, label: str, before=None, after=None) -> dict:
    return {"section": section, "kind": kind, "label": label, "before": before, "after": after}


def _bullets(section: str, label: str, old: list[str], new: list[str]) -> list[dict]:
    out = []
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        a, b = old[i1:i2], new[j1:j2]
        for k in range(max(len(a), len(b))):
            before = a[k] if k < len(a) else None
            after = b[k] if k < len(b) else None
            kind = "changed" if before and after else "added" if after else "removed"
            out.append(_change(section, kind, f"{label}: bullet", before, after))
    return out


def _items(section: str, old: list, new: list, key, label, fields: list[str]) -> list[dict]:
    out = []
    old_by = {key(x): x for x in old}
    new_keys = {key(x) for x in new}
    for x in new:
        k = key(x)
        if k not in old_by:
            after = "\n".join(x.bullets) if hasattr(x, "bullets") else None
            out.append(_change(section, "added", label(x), after=after))
            continue
        prev = old_by[k]
        for f in fields:
            a, b = getattr(prev, f), getattr(x, f)
            if a != b:
                out.append(_change(section, "changed", f"{label(x)}: {f}", _fmt(a), _fmt(b)))
        if hasattr(x, "bullets"):
            out += _bullets(section, label(x), prev.bullets, x.bullets)
    for x in old:
        if key(x) not in new_keys:
            out.append(_change(section, "removed", label(x)))
    return out


def _list(section: str, old: list[str], new: list[str]) -> list[dict]:
    old_l, new_l = {s.lower() for s in old}, {s.lower() for s in new}
    out = [_change(section, "added", s) for s in new if s.lower() not in old_l]
    out += [_change(section, "removed", s) for s in old if s.lower() not in new_l]
    return out


def diff(old: ResumeContent, new: ResumeContent) -> list[dict]:
    changes: list[dict] = []
    for f in ("full_name", "email", "phone", "location"):
        a, b = getattr(old.contact, f), getattr(new.contact, f)
        if a != b:
            changes.append(_change("contact", "changed", f.replace("_", " "), a, b))
    changes += _list("contact", old.contact.links, new.contact.links)
    if (old.summary or "") != (new.summary or ""):
        changes.append(_change("summary", "changed", "Summary", old.summary, new.summary))
    changes += _items(
        "experience",
        old.experience,
        new.experience,
        key=lambda x: _key(x.title, x.company),
        label=lambda x: f"{x.title} · {x.company}",
        fields=["location", "start", "end"],
    )
    changes += _items(
        "projects",
        old.projects,
        new.projects,
        key=lambda x: _key(x.name),
        label=lambda x: x.name,
        fields=["tech", "date"],
    )
    changes += _items(
        "education",
        old.education,
        new.education,
        key=lambda x: _key(x.degree, x.institution),
        label=lambda x: f"{x.degree} · {x.institution}",
        fields=["field", "start", "end", "score"],
    )
    changes += _list("skills", old.skills, new.skills)
    changes += _list("certifications", old.certifications, new.certifications)
    return changes
