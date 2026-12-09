"""Przechowywanie przeanalizowanych wiadomości w SQLite.

Każde wydarzenie ma temat (np. "NVIDIA"), ocenę sentymentu (-2..2), wagę
(1..3) i kategorię, więc z bazy da się policzyć, jak w danym okresie
wyglądały wiadomości o temacie (`topic_score`).

Założenia, które ograniczają rozmiar bazy:
- tagi i nazwy źródeł są zapisane raz, w słownikach,
- daty jako INTEGER (unix timestamp),
- unikalność artykułu po 8-bajtowym hashu URL-a,
- opis artykułu przycięty,
- artykuły już zapisane nie są ponownie wysyłane do modelu.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path

from models.article import Article, NewsAnalysis
from models.tags import TAGS

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "news.db"
MAX_DESCRIPTION_LEN = 300
DAY = 24 * 60 * 60

# Progi wyniku (skala -2..2) dla słownego werdyktu.
GOOD_THRESHOLD = 0.5
BAD_THRESHOLD = -0.5

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS sources (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS events (
    id               INTEGER PRIMARY KEY,
    topic            TEXT NOT NULL COLLATE NOCASE,  -- np. "NVIDIA"
    title            TEXT NOT NULL,
    summary          TEXT NOT NULL,
    relevant         INTEGER NOT NULL,              -- 0/1
    sentiment        INTEGER NOT NULL,              -- -2..2
    impact           INTEGER NOT NULL,              -- 1..3
    category         TEXT NOT NULL,
    sentiment_reason TEXT,
    facts            TEXT,                          -- JSON {"c": [...], "u": [...]} lub NULL
    created_at       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_topic ON events(topic, relevant);
CREATE TABLE IF NOT EXISTS articles (
    id           INTEGER PRIMARY KEY,
    url_hash     INTEGER NOT NULL UNIQUE,
    url          TEXT NOT NULL,
    title        TEXT NOT NULL,
    source_id    INTEGER REFERENCES sources(id),
    published_at INTEGER,
    description  TEXT,
    event_id     INTEGER NOT NULL REFERENCES events(id)
);
CREATE INDEX IF NOT EXISTS idx_articles_event ON articles(event_id);
CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at);
CREATE TABLE IF NOT EXISTS event_tags (
    tag_id   INTEGER NOT NULL REFERENCES tags(id),
    event_id INTEGER NOT NULL REFERENCES events(id),
    PRIMARY KEY (tag_id, event_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_event_tags_event ON event_tags(event_id);
"""


def url_hash(url: str) -> int:
    digest = hashlib.blake2b(url.strip().encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big", signed=True)


def _to_timestamp(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _shorten(text: str | None, limit: int = MAX_DESCRIPTION_LEN) -> str | None:
    if not text:
        return None
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def verdict(score: float | None) -> str:
    if score is None:
        return "brak danych"
    if score >= GOOD_THRESHOLD:
        return "dobrze"
    if score <= BAD_THRESHOLD:
        return "źle"
    return "neutralnie / mieszanie"


class NewsStore:
    def __init__(self, path: str | Path = DEFAULT_DB_PATH):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(_SCHEMA)
        self.conn.executemany(
            "INSERT OR IGNORE INTO tags(name) VALUES (?)", [(t,) for t in TAGS]
        )
        self.conn.commit()
        self._tag_ids = dict(self.conn.execute("SELECT name, id FROM tags"))

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> NewsStore:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # --- odczyt -----------------------------------------------------------

    def known_urls(self, urls: Iterable[str]) -> set[str]:
        """Zwraca te URL-e, które już są w bazie."""
        by_hash = {url_hash(u): u for u in urls if u}
        if not by_hash:
            return set()
        known: set[str] = set()
        hashes = list(by_hash)
        for i in range(0, len(hashes), 500):
            chunk = hashes[i : i + 500]
            marks = ",".join("?" * len(chunk))
            rows = self.conn.execute(
                f"SELECT url_hash FROM articles WHERE url_hash IN ({marks})", chunk
            )
            known.update(by_hash[h] for (h,) in rows)
        return known

    def event_tags(self, event_id: int) -> list[str]:
        return [
            name
            for (name,) in self.conn.execute(
                "SELECT t.name FROM event_tags et JOIN tags t ON t.id = et.tag_id "
                "WHERE et.event_id = ?",
                (event_id,),
            )
        ]

    def tag_counts(
        self, topic: str | None = None, days: int | None = None
    ) -> list[tuple[str, int]]:
        """Liczba trafnych wydarzeń na tag; opcjonalnie dla tematu i okresu."""
        where = ["e.relevant = 1"]
        params: list = []
        if topic is not None:
            where.append("e.topic = ?")
            params.append(topic)
        if days is not None:
            where.append("e.created_at >= ?")
            params.append(int(time.time()) - days * DAY)
        return self.conn.execute(
            "SELECT t.name, COUNT(*) AS n FROM event_tags et "
            "JOIN tags t ON t.id = et.tag_id "
            "JOIN events e ON e.id = et.event_id "
            f"WHERE {' AND '.join(where)} "
            "GROUP BY t.id ORDER BY n DESC",
            params,
        ).fetchall()

    def _window_score(self, topic: str, start: int, end: int) -> dict:
        """Wynik tematu w oknie [start, end) liczony po artykułach.

        Każdy artykuł dziedziczy ocenę swojego wydarzenia, a wydarzenie
        z większą liczbą artykułów waży więcej (szerzej opisywane).
        wynik = suma(sentyment * waga) / suma(waga), skala -2..2.
        """
        row = self.conn.execute(
            """
            SELECT SUM(e.sentiment * e.impact) * 1.0 / SUM(e.impact),
                   COUNT(*),
                   COUNT(DISTINCT e.id),
                   COUNT(DISTINCT CASE WHEN e.sentiment > 0 THEN e.id END),
                   COUNT(DISTINCT CASE WHEN e.sentiment < 0 THEN e.id END)
            FROM articles a
            JOIN events e ON e.id = a.event_id
            WHERE e.topic = ? AND e.relevant = 1
              AND COALESCE(a.published_at, e.created_at) >= ?
              AND COALESCE(a.published_at, e.created_at) < ?
            """,
            (topic, start, end),
        ).fetchone()
        score = round(row[0], 2) if row[0] is not None else None
        return {
            "score": score,
            "articles": row[1],
            "events": row[2],
            "positive_events": row[3],
            "negative_events": row[4],
        }

    def _top_events(
        self, topic: str, start: int, end: int, negative: bool, limit: int
    ) -> list[dict]:
        rows = self.conn.execute(
            f"""
            SELECT e.id, e.title, e.sentiment, e.impact, e.category,
                   e.sentiment_reason, COUNT(a.id) AS n
            FROM events e
            JOIN articles a ON a.event_id = e.id
            WHERE e.topic = ? AND e.relevant = 1
              AND e.sentiment {'<' if negative else '>'} 0
              AND COALESCE(a.published_at, e.created_at) >= ?
              AND COALESCE(a.published_at, e.created_at) < ?
            GROUP BY e.id
            ORDER BY e.sentiment * e.impact {'ASC' if negative else 'DESC'}, n DESC
            LIMIT ?
            """,
            (topic, start, end, limit),
        ).fetchall()
        return [
            {"title": r[1], "sentiment": r[2], "impact": r[3], "category": r[4],
             "reason": r[5], "articles": r[6], "tags": self.event_tags(r[0])}
            for r in rows
        ]

    def topic_score(
        self, topic: str, days: int = 14, now: int | None = None, top: int = 3
    ) -> dict:
        """Jak wyglądają wiadomości o temacie w ostatnich `days` dniach,
        w porównaniu z poprzednim okresem tej samej długości."""
        now = int(time.time()) if now is None else now
        start = now - days * DAY
        current = self._window_score(topic, start, now + 1)
        previous = self._window_score(topic, start - days * DAY, start)

        trend = None
        if current["score"] is not None and previous["score"] is not None:
            diff = current["score"] - previous["score"]
            trend = "poprawa" if diff > 0.25 else "pogorszenie" if diff < -0.25 else "bez zmian"

        return {
            "topic": topic,
            "days": days,
            **current,
            "verdict": verdict(current["score"]),
            "previous_score": previous["score"],
            "trend": trend,
            "top_negative": self._top_events(topic, start, now + 1, True, top),
            "top_positive": self._top_events(topic, start, now + 1, False, top),
        }

    def topic_report(self, topic: str, days: int = 14, now: int | None = None) -> dict:
        """Pełne dane do raportu: podsumowanie (`topic_score`), wydarzenia
        z artykułami i artykuły odrzucone jako niezwiązane z tematem.

        Wydarzenia są posortowane po sile: |ocena × waga|, od najsilniejszych.
        Zwraca zwykły słownik, więc nadaje się też jako JSON dla frontendu.
        """
        now = int(time.time()) if now is None else now
        start = now - days * DAY
        summary = self.topic_score(topic, days=days, now=now)

        rows = self.conn.execute(
            """
            SELECT e.id, e.title, e.summary, e.relevant, e.sentiment, e.impact,
                   e.category, e.sentiment_reason, e.facts,
                   a.title, a.url, s.name,
                   COALESCE(a.published_at, e.created_at) AS ts
            FROM articles a
            JOIN events e ON e.id = a.event_id
            LEFT JOIN sources s ON s.id = a.source_id
            WHERE e.topic = ?
              AND COALESCE(a.published_at, e.created_at) >= ?
              AND COALESCE(a.published_at, e.created_at) < ?
            ORDER BY ts DESC
            """,
            (topic, start, now + 1),
        ).fetchall()

        events: dict[int, dict] = {}
        irrelevant: list[dict] = []
        for (event_id, title, summary_text, relevant, sentiment, impact, category,
             reason, facts, a_title, a_url, a_source, ts) in rows:
            article = {"title": a_title, "url": a_url, "source": a_source,
                       "published_at": ts}
            if not relevant:
                irrelevant.append(article)
                continue
            if event_id not in events:
                facts_data = json.loads(facts) if facts else {}
                events[event_id] = {
                    "title": title,
                    "summary": summary_text,
                    "sentiment": sentiment,
                    "impact": impact,
                    "strength": sentiment * impact,
                    "category": category,
                    "reason": reason,
                    "tags": self.event_tags(event_id),
                    "confirmed_facts": facts_data.get("c", []),
                    "unclear_information": facts_data.get("u", []),
                    "articles": [],
                }
            events[event_id]["articles"].append(article)

        ordered = sorted(
            events.values(),
            key=lambda e: (abs(e["strength"]), len(e["articles"])),
            reverse=True,
        )
        neutral = summary["events"] - summary["positive_events"] - summary["negative_events"]
        return {
            **summary,
            "neutral_events": neutral,
            "period_start": start,
            "period_end": now,
            "event_list": ordered,
            "irrelevant_articles": irrelevant,
        }

    # --- zapis ------------------------------------------------------------

    def _source_id(self, name: str | None) -> int | None:
        if not name:
            return None
        self.conn.execute("INSERT OR IGNORE INTO sources(name) VALUES (?)", (name,))
        return self.conn.execute(
            "SELECT id FROM sources WHERE name = ?", (name,)
        ).fetchone()[0]

    def save_analysis(
        self,
        analysis: NewsAnalysis,
        topic: str,
        articles_by_id: Mapping[int, Article],
    ) -> int:
        """Zapisuje wydarzenia; zwraca liczbę nowo zapisanych artykułów.

        Dane artykułów pochodzą z `articles_by_id` (surowe dane z API),
        a nie z odpowiedzi modelu. Wydarzenia nietrafne (relevant=false)
        też są zapisywane, żeby ich artykuły nie wracały do modelu, ale
        `topic_score` je pomija.
        """
        saved = 0
        now = int(time.time())
        with self.conn:  # jedna transakcja
            for event in analysis.events:
                articles = [
                    articles_by_id[i]
                    for i in dict.fromkeys(event.article_ids)
                    if i in articles_by_id
                ]
                known = self.known_urls(a.url for a in articles)
                new_articles = [a for a in articles if a.url not in known]
                if not new_articles:
                    continue  # nic nowego - nie twórz pustego wydarzenia

                facts = None
                if event.confirmed_facts or event.unclear_information:
                    facts = json.dumps(
                        {"c": event.confirmed_facts, "u": event.unclear_information},
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                event_id = self.conn.execute(
                    "INSERT INTO events(topic, title, summary, relevant, sentiment, "
                    "impact, category, sentiment_reason, facts, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        topic,
                        event.title,
                        event.summary,
                        int(event.relevant),
                        event.sentiment if event.relevant else 0,
                        event.impact,
                        event.category,
                        event.sentiment_reason,
                        facts,
                        now,
                    ),
                ).lastrowid

                self.conn.executemany(
                    "INSERT OR IGNORE INTO event_tags(tag_id, event_id) VALUES (?, ?)",
                    [(self._tag_ids[t], event_id) for t in event.tags
                     if t in self._tag_ids],
                )

                for article in new_articles:
                    cur = self.conn.execute(
                        "INSERT OR IGNORE INTO articles(url_hash, url, title, "
                        "source_id, published_at, description, event_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            url_hash(article.url),
                            article.url,
                            article.title,
                            self._source_id(article.source),
                            _to_timestamp(article.published_at),
                            _shorten(article.description),
                            event_id,
                        ),
                    )
                    saved += cur.rowcount
        return saved
