import json

from models.article import Article, NewsAnalysis
from agents.news_agent import news_agent
from storage.news_store import NewsStore
from reporting.markdown import save_markdown
from tools.news_api import search_newsapi
from tools.news_api import search_eventregistry

# Ile artykułów pobrać z każdego API na jeden potrzebny artykuł.
# Część odpada (duplikaty, artykuły już zapisane w bazie), więc
# pobieramy z zapasem, a dopiero potem przycinamy do `limit`.
FETCH_MULTIPLIER = 3


def fetch_articles(
    keyword: str, limit: int, language: str, store: NewsStore | None
) -> list[dict]:
    fetch_size = limit * FETCH_MULTIPLIER

    articles = json.loads(
        search_newsapi(query=keyword, language=language, page_size=fetch_size)
    ) + json.loads(search_eventregistry(query=keyword, page_size=fetch_size))

    unique_articles = []
    seen_urls = set()

    for article in articles:
        url = (article.get("url") or "").strip()
        if not url or url in seen_urls or not article.get("title"):
            continue
        seen_urls.add(url)
        article["url"] = url
        unique_articles.append(article)

    # Nie analizuj ponownie (i nie zapisuj drugi raz) artykułów z bazy.
    if store is not None:
        known = store.known_urls(a["url"] for a in unique_articles)
        unique_articles = [a for a in unique_articles if a["url"] not in known]

    # Najnowsze najpierw (oba API sortują osobno).
    unique_articles.sort(key=lambda a: a.get("published_at") or "", reverse=True)
    return unique_articles[:limit]


def get_news(
    keyword: str,
    limit: int = 20,
    language: str = "en",
    store: NewsStore | None = None,
) -> NewsAnalysis:
    raw_articles = fetch_articles(keyword, limit, language, store)
    print(f"Pobrano {len(raw_articles)} nowych artykułów dla tematu {keyword!r}.")

    if not raw_articles:
        return NewsAnalysis(events=[])

    # Artykuły dostają numery; model zwraca tylko numery, a pełne dane
    # (URL, tytuł, źródło, data, opis) bierzemy stąd, nie z modelu.
    articles_by_id = {
        i: Article(
            title=a["title"],
            source=a.get("source"),
            published_at=a.get("published_at"),
            url=a["url"],
            description=a.get("description"),
        )
        for i, a in enumerate(raw_articles, start=1)
    }
    model_input = [
        {
            "id": i,
            "source": a.get("source"),
            "published_at": a.get("published_at"),
            "language": a.get("language"),
            "title": a["title"],
            "description": a.get("description"),
        }
        for i, a in enumerate(raw_articles, start=1)
    ]

    prompt = f"""
    Temat analizy: {keyword}

    Dane zostały pobrane przez aplikację z NewsAPI i Event Registry.
    Analizuj wyłącznie poniższe artykuły. Nie wykonuj dodatkowych wyszukiwań.
    Oceń każde wydarzenie z perspektywy tematu: {keyword}.

    {json.dumps(model_input, ensure_ascii=False)}
    """

    response = news_agent.run(prompt)
    analysis = response.content

    if not isinstance(analysis, NewsAnalysis):
        raise RuntimeError(f"Agent nie zwrócił poprawnego NewsAnalysis: {analysis!r}")

    assigned = {i for e in analysis.events for i in e.article_ids}
    unknown = assigned - articles_by_id.keys()
    missing = articles_by_id.keys() - assigned
    if unknown:
        print(f"Uwaga: model podał nieistniejące numery artykułów: {sorted(unknown)}")
    if missing:
        print(f"Uwaga: model pominął artykuły nr {sorted(missing)} (nie zostaną zapisane).")

    if store is not None:
        saved = store.save_analysis(analysis, topic=keyword, articles_by_id=articles_by_id)
        relevant = sum(e.relevant for e in analysis.events)
        print(
            f"Zapisano {len(analysis.events)} wydarzeń "
            f"({relevant} trafnych), {saved} nowych artykułów."
        )

    return analysis


def print_score(score: dict) -> None:
    def fmt(value):
        return "brak" if value is None else f"{value:+.2f}"

    print(f"\n=== {score['topic']}: ostatnie {score['days']} dni ===")
    print(f"Wynik: {fmt(score['score'])} (skala -2..2) -> {score['verdict']}")
    print(f"Poprzedni okres: {fmt(score['previous_score'])}, trend: {score['trend'] or 'brak danych'}")
    print(
        f"Artykuły: {score['articles']}, wydarzenia: {score['events']} "
        f"(pozytywne: {score['positive_events']}, negatywne: {score['negative_events']})"
    )
    for label, key in (("Najbardziej negatywne", "top_negative"),
                       ("Najbardziej pozytywne", "top_positive")):
        if score[key]:
            print(f"{label}:")
            for e in score[key]:
                print(f"  [{e['sentiment']:+d}, waga {e['impact']}, {e['category']}] "
                      f"{e['title']} - {e['reason']}")


if __name__ == "__main__":
    TOPIC = "NVIDIA"
    with NewsStore() as store:
        get_news(TOPIC, limit=20, language="en", store=store)
        report = store.topic_report(TOPIC, days=14)
        print_score(report)
        print(f"\nRaport zapisany: {save_markdown(report)}")
        print("\nTagi (temat, 14 dni):", store.tag_counts(topic=TOPIC, days=14))
