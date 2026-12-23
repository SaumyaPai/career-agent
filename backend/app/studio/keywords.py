"""Keyword matching that forgives case, plurals and -ing forms ("A/B test" = "A/B testing")."""

import re
from functools import lru_cache

from app.tracks.presets import load_presets

# Short forms that mean the same as a longer phrase. Either side matches the other.
ALIASES: dict[str, list[str]] = {
    "llm": ["large language model"],
    "ml": ["machine learning"],
    "ai": ["artificial intelligence"],
    "nlp": ["natural language processing"],
    "prd": ["product requirements document", "product requirement document"],
    "a/b testing": ["ab testing", "split testing"],
    "okr": ["objectives and key results"],
    "kpi": ["key performance indicator"],
    "gtm": ["go-to-market", "go to market"],
    "ux": ["user experience"],
    "ui": ["user interface"],
    "crm": ["customer relationship management"],
    "saas": ["software as a service"],
    "power bi": ["powerbi"],
    "javascript": ["js"],
    "typescript": ["ts"],
}

# Tools and skills commonly asked for in job posts, on top of every preset's keywords.
EXTRA_TERMS = """
jira confluence figma sql python excel tableau power bi looker amplitude mixpanel
google analytics ga4 salesforce hubspot aws gcp azure docker kubernetes react node.js java
javascript typescript golang c++ git rest apis graphql snowflake bigquery dbt airflow spark
pandas scikit-learn tensorflow pytorch langchain openai prompt engineering rag evals
fine-tuning nlp computer vision product roadmap roadmap prd user research usability testing
a/b testing experimentation okr kpi metrics stakeholder management go-to-market pricing
retention activation acquisition funnel growth seo crm b2b b2c saas agile scrum backlog
wireframes prototyping data analysis dashboards cross-functional customer interviews
competitive analysis market research product strategy product discovery analytics automation
api machine learning deep learning statistics financial modelling llm generative ai
""".split("\n")

MULTIWORD = [
    "power bi", "google analytics", "rest apis", "prompt engineering", "computer vision",
    "product roadmap", "user research", "usability testing", "a/b testing",
    "stakeholder management", "data analysis", "customer interviews", "competitive analysis",
    "market research", "product strategy", "product discovery", "machine learning",
    "deep learning", "financial modelling", "generative ai",
]  # fmt: skip


# How to show terms from EXTRA_TERMS (others are shown as written).
CASING = {
    t.lower(): t
    for t in """Jira Confluence Figma SQL Python Excel Tableau Looker Amplitude Mixpanel GA4
    Salesforce HubSpot AWS GCP Azure Docker Kubernetes React Node.js Java JavaScript TypeScript
    Golang C++ Git GraphQL Snowflake BigQuery dbt Airflow Spark Pandas scikit-learn TensorFlow
    PyTorch LangChain OpenAI RAG NLP PRD OKR KPI SEO CRM B2B B2C SaaS API LLM""".split()
} | {
    "power bi": "Power BI", "google analytics": "Google Analytics", "rest apis": "REST APIs",
    "a/b testing": "A/B testing", "generative ai": "generative AI",
}  # fmt: skip


def _stem(token: str) -> str:
    if len(token) > 5 and token.endswith("ing"):
        token = token[:-3]
        if len(token) > 2 and token[-1] == token[-2] and token[-1] not in "ls":
            token = token[:-1]  # "running" -> "run"
    elif len(token) > 4 and token.endswith("ies"):
        token = token[:-3] + "y"
    elif len(token) > 4 and token.endswith(("ches", "shes", "sses", "xes")):
        token = token[:-2]
    elif len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        token = token[:-1]
    elif len(token) > 4 and token.endswith("ed"):
        token = token[:-2]
    return token


def stems(text: str) -> list[str]:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"(?<=\w)-(?=\w)", " ", text)  # cross-functional -> cross functional
    tokens = re.findall(r"[a-z0-9][a-z0-9+#./]*[a-z0-9+#]|[a-z0-9]", text)
    return [_stem(t.strip(".")) for t in tokens]


def _variants(keyword: str) -> list[list[str]]:
    key = keyword.lower().strip()
    forms = [key, *ALIASES.get(key, [])]
    for short, longs in ALIASES.items():
        if key in longs:
            forms.append(short)
    out: list[list[str]] = []
    for f in forms:
        s = stems(f)
        if s and s not in out:
            out.append(s)
    return out


def count(keyword: str, text_stems: list[str]) -> int:
    """How many times the keyword (or an alias) appears, as a whole phrase."""
    best = 0
    for v in _variants(keyword):
        n, size = 0, len(v)
        for i in range(len(text_stems) - size + 1):
            if text_stems[i : i + size] == v:
                n += 1
        best = max(best, n)
    return best


@lru_cache
def lexicon() -> tuple[str, ...]:
    terms: dict[str, None] = {}
    for preset in load_presets().values():
        for k in preset.keywords:
            terms[k] = None
    singles: list[str] = []
    for line in EXTRA_TERMS:
        rest = f" {line.strip()} "
        for phrase in MULTIWORD:
            if f" {phrase} " in rest:
                terms[phrase] = None
                rest = rest.replace(f" {phrase} ", " ")
        singles += rest.split()
    for word in singles:
        terms[word] = None
    return tuple(CASING.get(t.lower(), t) if t in terms else t for t in terms)


def job_keywords(
    job_description: str, extra: list[str] | None = None, limit: int = 25
) -> list[str]:
    """Keywords a pasted job asks for: known terms found in it, most mentioned first."""
    text = stems(job_description)
    seen: dict[str, tuple[int, int]] = {}
    candidates = list(dict.fromkeys([*(extra or []), *lexicon()]))
    covered: set[tuple[str, ...]] = set()
    for order, term in enumerate(candidates):
        key = tuple(stems(term))
        if key in covered:
            continue
        n = count(term, text)
        if n:
            covered.add(key)
            seen[term] = (n, order)
    ranked = sorted(seen.items(), key=lambda kv: (-kv[1][0], kv[1][1]))
    return [term for term, _ in ranked[:limit]]


def coverage(keywords: list[str], text: str) -> tuple[list[dict], list[str]]:
    """(found with counts, missing), in the order given."""
    text_stems = stems(text)
    found, missing = [], []
    for k in dict.fromkeys(keywords):
        n = count(k, text_stems)
        if n:
            found.append({"keyword": k, "count": n})
        else:
            missing.append(k)
    return found, missing
