"""Raport z analizy tematu w formacie Markdown (na podstawie `NewsStore.topic_report`)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def _date(ts: int | None, with_time: bool = True) -> str:
    if ts is None:
        return "brak daty"
    fmt = "%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y"
    return datetime.fromtimestamp(ts).strftime(fmt)


def _num(value: float | None) -> str:
    return "brak danych" if value is None else f"{value:+.2f}"


def _signed(n: int) -> str:
    return "0" if n == 0 else f"{n:+d}"


def _link(title: str, url: str) -> str:
    # Nawiasy kwadratowe w tytule zepsułyby składnię linku.
    safe = title.replace("[", "(").replace("]", ")").replace("\n", " ")
    return f"[{safe}]({url})"


def _article_line(a: dict) -> str:
    return f"- {_date(a['published_at'])} · {a['source'] or 'nieznane źródło'} · {_link(a['title'], a['url'])}"


def render_markdown(report: dict) -> str:
    lines = [
        f"# {report['topic']}: raport z ostatnich {report['days']} dni",
        "",
        f"*Okres: {_date(report['period_start'], False)}–{_date(report['period_end'], False)}, "
        f"wygenerowano {_date(report['period_end'])}*",
        "",
        f"**Wynik: {_num(report['score'])}** (skala -2..2) → **{report['verdict']}**",
        "",
        f"- Poprzedni okres: {_num(report['previous_score'])}, trend: {report['trend'] or 'brak danych'}",
        f"- Artykuły: {report['articles']}, wydarzenia: {report['events']} "
        f"(pozytywne: {report['positive_events']}, neutralne: {report['neutral_events']}, "
        f"negatywne: {report['negative_events']})",
        "",
        "Siła wydarzenia = ocena (-2..2) × waga (1..3), czyli od -6 do +6. "
        "Wydarzenia są posortowane od najsilniejszych.",
        "",
        "## Wydarzenia",
        "",
    ]

    if not report["event_list"]:
        lines += ["Brak wydarzeń w tym okresie.", ""]

    for n, e in enumerate(report["event_list"], start=1):
        lines += [
            f"### {n}. [{_signed(e['strength'])}] {e['title']}",
            "",
            f"Ocena **{_signed(e['sentiment'])}** × waga **{e['impact']}** = **{_signed(e['strength'])}** · "
            f"{e['category']}" + (f" · tagi: {', '.join(e['tags'])}" if e["tags"] else ""),
            "",
            f"> {e['reason']}",
            "",
            e["summary"],
            "",
        ]
        if e["confirmed_facts"]:
            lines += ["**Potwierdzone fakty:**", ""]
            lines += [f"- {f}" for f in e["confirmed_facts"]] + [""]
        if e["unclear_information"]:
            lines += ["**Niejasne lub sprzeczne:**", ""]
            lines += [f"- {u}" for u in e["unclear_information"]] + [""]
        lines += [f"**Artykuły ({len(e['articles'])}):**", ""]
        lines += [_article_line(a) for a in e["articles"]] + [""]

    if report["irrelevant_articles"]:
        lines += [
            f"## Pominięte jako niezwiązane z tematem ({len(report['irrelevant_articles'])})",
            "",
        ]
        lines += [_article_line(a) for a in report["irrelevant_articles"]] + [""]

    return "\n".join(lines)


def save_markdown(report: dict, directory: Path = REPORTS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    day = datetime.fromtimestamp(report["period_end"]).strftime("%Y-%m-%d")
    safe_topic = "".join(c if c.isalnum() else "_" for c in report["topic"])
    path = directory / f"{safe_topic}_{day}.md"
    path.write_text(render_markdown(report), encoding="utf-8")
    return path
