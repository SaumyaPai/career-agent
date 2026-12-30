"""Phase 3 rules, no database: sources (T3.1), clean-up (T3.2), merging (T3.3),
searches per track (T3.4), fit (T3.6, T3.7), LinkedIn links (T3.8), a failing source (T3.9)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx2 as httpx
import pytest

from app.ai.llm import LLMError, LLMRouter
from app.jobs.linkedin import track_links
from app.jobs.model import Posting
from app.jobs.normalize import (
    fingerprint,
    is_remote,
    merge,
    min_years,
    normalise,
    normalise_city,
    remote_from_india,
    seniority,
)
from app.jobs.pipeline import Task, build_tasks, run_tasks
from app.jobs.queries import all_queries, track_queries
from app.jobs.scoring import ai_fit, rule_fit, title_match
from app.jobs.sources import (
    fetch_adzuna,
    fetch_greenhouse,
    map_adzuna,
    map_ashby,
    map_greenhouse,
    map_jsearch,
    map_lever,
)
from tests.fakes import FakeProvider

FIX = Path(__file__).parent / "fixtures" / "jobs"
PRESETS = Path(__file__).parent.parent / "app" / "tracks" / "presets"
NOW = datetime(2026, 12, 26, 12, tzinfo=UTC)


def load(name: str):
    return json.loads((FIX / f"{name}.json").read_text())


def track(slug: str, **prefs) -> dict:
    t = json.loads((PRESETS / f"{slug}.json").read_text())
    t.update(
        id=slug,
        cities=["Bangalore", "Mumbai", "Hyderabad"],
        remote_ok=True,
        industries=["SaaS"],
        max_years=2,
        active=True,
    )
    t.update(prefs)
    return t


def posting(**kw) -> Posting:
    base = dict(
        source="test",
        external_id="1",
        title="Associate Product Manager",
        company="Northwind Labs",
        location="Bengaluru, Karnataka",
        description="Own LLM features. 0-2 years. SQL, A/B testing, PRD. B2B SaaS.",
        url="https://example.com/job/1",
        posted_at=NOW - timedelta(days=1),
    )
    return Posting(**{**base, **kw})


# ---- T3.1: every source's response becomes postings ------------------------------------


def test_adzuna_mapping() -> None:
    jobs = map_adzuna(load("adzuna"))
    assert [j.title for j in jobs] == ["<strong>Associate Product Manager</strong> - AI",
                                        "Senior Product Manager"]  # fmt: skip
    first, second = jobs
    assert first.company == "Northwind Labs Pvt Ltd"
    assert first.location == "Bengaluru, Karnataka"
    assert first.posted_at == datetime(2026, 12, 24, 9, 30, tzinfo=UTC)
    assert first.salary and "12" in first.salary and "18" in first.salary
    assert second.salary is None  # Adzuna's guessed salaries are left out


def test_jsearch_mapping() -> None:
    a, b = map_jsearch(load("jsearch"))
    assert (a.source, a.external_id, a.company) == ("jsearch", "js-1", "Northwind Labs")
    assert "Bangalore" in a.location and not a.remote
    assert b.remote and b.salary


def test_greenhouse_lever_ashby_mapping() -> None:
    gh = map_greenhouse(load("greenhouse"), "HackerRank")
    lv = map_lever(load("lever"), "MindTickle")
    ab = map_ashby(load("ashby"), "Atlan")
    for jobs, source in ((gh, "greenhouse"), (lv, "lever"), (ab, "ashby")):
        assert len(jobs) == 3
        for j in jobs:
            assert j.source == source and j.title and j.url.startswith("https://")
            assert j.description and j.posted_at is not None
    assert all(j.company == "MindTickle" for j in lv)
    assert normalise(lv[0]).city == "Pune"
    assert {normalise(j).city for j in ab} >= {"India"}


def test_fetch_uses_the_right_request() -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "adzuna" in request.url.host:
            return httpx.Response(200, json=load("adzuna"))
        return httpx.Response(200, json=load("greenhouse"))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert len(fetch_adzuna(client, "id1", "key1", "Product Manager", "Bangalore", 14)) == 2
    assert len(fetch_greenhouse(client, "hackerrank", "HackerRank")) == 3
    q = parse_qs(seen[0].url.query.decode())
    assert q["what"] == ["Product Manager"] and q["max_days_old"] == ["14"]
    assert q["app_id"] == ["id1"]
    assert seen[1].url.path == "/v1/boards/hackerrank/jobs"


# ---- T3.2: clean-up --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "city"),
    [
        ("Bengaluru, Karnataka", "Bangalore"),
        ("Bangalore, KA", "Bangalore"),
        ("BLR", "Bangalore"),
        ("Gurugram, Haryana", "Delhi NCR"),
        ("Bombay", "Mumbai"),
        ("Secunderabad", "Hyderabad"),
        ("India", "India"),
        ("Remote", None),
    ],
)
def test_city_names(raw: str, city: str | None) -> None:
    assert normalise_city(raw) == city


def test_remote_years_and_level() -> None:
    assert is_remote("Remote - India", "") and not is_remote("Pune", "")
    assert remote_from_india("Remote - India", None)
    assert not remote_from_india("Remote - US", None)
    assert min_years("Needs 3+ years of experience") == 3
    assert min_years("2-4 years in product") == 2
    assert min_years("We have 10 years of history") is None
    assert seniority("Senior Product Manager", None) == "senior"
    assert seniority("Associate Product Manager", None) == "entry"
    assert seniority("Product Manager II", None) == "mid"
    assert seniority("Head of Product", None) == "lead"
    assert seniority("Product Intern", None) == "intern"


def test_normalise_cleans_title_and_html() -> None:
    job = normalise(map_adzuna(load("adzuna"))[0])
    assert job.title == "Associate Product Manager - AI"
    assert job.city == "Bangalore" and job.seniority == "entry"


# ---- T3.3: one job, many sources -------------------------------------------------------


def test_same_job_from_two_sources_is_merged() -> None:
    adz = normalise(map_adzuna(load("adzuna"))[0])
    js = normalise(map_jsearch(load("jsearch"))[0])
    assert adz.fingerprint == js.fingerprint  # "Pvt Ltd" and Bengaluru/Bangalore ignored
    merged = merge([adz, js])
    assert len(merged) == 1
    job = merged[0]
    assert {s["source"] for s in job.sources} == {"adzuna", "jsearch"}
    assert len(job.description) == max(len(adz.description), len(js.description))
    assert job.posted_at == min(adz.posted_at, js.posted_at)


def test_different_city_is_a_different_job() -> None:
    a = normalise(posting())
    b = normalise(posting(location="Mumbai"))
    assert a.fingerprint != b.fingerprint
    assert fingerprint("Acme", "PM", "Pune", False) == fingerprint("ACME Inc.", "pm", "Pune", False)


# ---- T3.4: searches use only that track ------------------------------------------------


def test_track_queries_use_only_its_titles_and_cities() -> None:
    sde = track("sde", cities=["Pune"], remote_ok=False)
    qs = track_queries(sde)
    assert {q.title for q in qs} <= set(sde["title_synonyms"])
    assert {q.city for q in qs} == {"Pune"}
    assert len(qs) == 3
    pm = track("ai-pm")
    both = all_queries([pm, sde, track("growth-pm", active=False)])
    titles = {q.title for q in both}
    assert "Growth Product Manager" not in titles  # inactive track skipped
    assert None in {q.city for q in track_queries(pm)}  # remote search for remote_ok


# ---- T3.6 / T3.7: fit --------------------------------------------------------------------


def test_title_match() -> None:
    assert title_match("Associate Product Manager - AI", ["AI Product Manager"]) == 1
    assert title_match("SDE II", ["Software Engineer"]) == 1
    assert title_match("Product Designer", ["AI Product Manager"]) < 0.6


def test_sde_job_fits_the_sde_track_better() -> None:
    job = normalise(
        posting(
            title="Software Engineer",
            description="Build REST APIs in Python and Java. Data structures, algorithms. "
            "0-2 years. B2B SaaS.",
        )
    )
    text = "Python Java SQL REST APIs data structures algorithms"
    sde, pm = rule_fit(job, track("sde"), text, NOW), rule_fit(job, track("ai-pm"), text, NOW)
    assert sde.score > pm.score + 25
    assert sde.title_match == 1 and pm.title_match < 0.6


def test_entry_level_beats_eight_years() -> None:
    t = track("ai-pm")
    text = "SQL A/B testing PRD roadmap LLM metrics"
    entry = normalise(posting(description="0-1 years. SQL, A/B testing, PRD, LLM. B2B SaaS."))
    senior = normalise(
        posting(title="Product Manager", description="8+ years. SQL, A/B testing, PRD, LLM.")
    )
    e, s = rule_fit(entry, t, text, NOW), rule_fit(senior, t, text, NOW)
    assert e.score > s.score + 20 and s.score <= 45
    assert any("8+ years" in g for g in s.gaps)
    assert any("Bangalore" in r for r in e.reasons)


def test_city_order_and_remote() -> None:
    t = track("ai-pm")
    fits = {
        city: rule_fit(normalise(posting(location=city)), t, "", NOW)
        for city in ("Bangalore", "Hyderabad", "Remote - India", "London")
    }
    assert fits["Bangalore"].score > fits["Hyderabad"].score
    assert fits["Remote - India"].place_ok
    assert not fits["London"].place_ok


def test_ai_fit_uses_no_personal_data_and_survives_bad_replies() -> None:
    job = normalise(posting())
    provider = FakeProvider(
        reply={"score": 81, "reasons": ["LLM work"], "gaps": ["No evals"]},
        personal_data_ok=False,
    )
    fit = ai_fit(job, track("ai-pm"), "Analyst, 1 year, SQL", LLMRouter([provider]))
    assert fit and fit.score == 81 and fit.reasons == ["LLM work"]
    sent = provider.calls[0][1]
    assert "Analyst, 1 year" in sent and "@" not in sent
    assert ai_fit(job, track("ai-pm"), "x", LLMRouter([FakeProvider(reply={"x": 1})])) is None
    broken = FakeProvider(reply=LLMError("rate limited"))
    assert ai_fit(job, track("ai-pm"), "x", LLMRouter([broken])) is None


# ---- T3.8: LinkedIn links ----------------------------------------------------------------


def test_linkedin_links() -> None:
    links = track_links(track("ai-pm"))
    assert [link["label"].split(" · ")[1] for link in links] == [
        "Bangalore", "Mumbai", "Hyderabad", "Remote"]  # fmt: skip
    q = parse_qs(urlparse(links[0]["url"]).query)
    assert q["keywords"] == ["AI Product Manager"]
    assert q["f_TPR"] == ["r604800"]  # past week
    assert "Bengaluru" in q["location"][0]
    assert parse_qs(urlparse(links[-1]["url"]).query)["f_WT"] == ["2"]


# ---- T3.9: one source failing doesn't stop the others -------------------------------------


def test_failing_source_is_logged_and_others_kept() -> None:
    def broken() -> list[Posting]:
        raise httpx.ReadTimeout("slow")

    def limited() -> list[Posting]:
        request = httpx.Request("GET", "https://api.adzuna.com/x?app_key=SECRET")
        raise httpx.HTTPStatusError(
            "429", request=request, response=httpx.Response(429, request=request)
        )

    tasks = [
        Task("lever", "Slow Co", broken),
        Task("adzuna", "PM · Bangalore", limited),
        Task("greenhouse", "Good Co", lambda: [posting()]),
    ]
    postings, stats = run_tasks(tasks)
    assert len(postings) == 1
    assert stats["lever"]["errors"] == ["Slow Co: timed out"]
    assert stats["adzuna"]["errors"] == ["PM · Bangalore: rate limited (429)"]
    assert "SECRET" not in json.dumps(stats)
    assert stats["greenhouse"] == {"calls": 1, "jobs": 1, "errors": []}


def test_build_tasks_skips_sources_without_keys() -> None:
    class S:
        adzuna_app_id = adzuna_app_key = jsearch_api_key = None

    client = httpx.Client()
    wl = [
        {"company": "A", "ats": "greenhouse", "slug": "a", "active": True},
        {"company": "B", "ats": "lever", "slug": "b", "active": False},
    ]
    tasks = build_tasks(S(), client, [track("ai-pm")], wl, jsearch_limit=3)
    assert [(t.source, t.label) for t in tasks] == [("greenhouse", "A")]
    S.adzuna_app_id, S.adzuna_app_key, S.jsearch_api_key = "i", "k", "j"
    sources = [t.source for t in build_tasks(S(), client, [track("ai-pm")], wl, 0)]
    assert "adzuna" in sources and "jsearch" not in sources  # JSearch budget used up
    both = [track("ai-pm", id="a"), track("ai-pm", id="b"), track("sde", id="c")]
    shared = build_tasks(S(), client, both, wl + wl, jsearch_limit=5)
    labels = [(t.source, t.label) for t in shared]
    assert len(labels) == len(set(labels))  # T4.8: the same search or company asked once
    assert sum(1 for s, _ in labels if s == "jsearch") == 2
