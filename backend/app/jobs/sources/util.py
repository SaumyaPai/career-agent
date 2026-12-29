from datetime import UTC, datetime


def parse_time(value: object) -> datetime | None:
    """ISO strings, or milliseconds since 1970 (Lever)."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value / 1000, tz=UTC)
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except (ValueError, OSError, OverflowError):
        return None


def salary_text(low: object, high: object, currency: str | None = "INR") -> str | None:
    def fmt(v: object) -> str | None:
        try:
            n = float(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        if n <= 0:
            return None
        if currency in (None, "INR") and n >= 100000:
            return f"₹{n / 100000:.1f}L".replace(".0L", "L")
        return f"{currency or ''} {n:,.0f}".strip()

    lo, hi = fmt(low), fmt(high)
    if lo and hi and lo != hi:
        return f"{lo}–{hi}"
    return lo or hi
