from typing import Literal

from pydantic import BaseModel, Field, field_validator

from models.tags import TAGS

# Literal z listy tagów -> w schemacie dla Gemini staje się "enum",
# więc model nie może zwrócić tagu spoza listy.
Tag = Literal[tuple(TAGS)]  # type: ignore[valid-type]

MAX_TAGS_PER_EVENT = 5

CATEGORIES = (
    "Wyniki finansowe",
    "Produkt i technologia",
    "Regulacje i prawo",
    "Zarząd i ład korporacyjny",
    "Rynek i akcje",
    "Partnerstwa i kontrakty",
    "Konkurencja",
    "Inne",
)
Category = Literal[CATEGORIES]  # type: ignore[valid-type]


class Article(BaseModel):
    """Artykuł w postaci, w jakiej przychodzi z API (nie z modelu)."""

    title: str
    source: str | None = None
    published_at: str | None = None
    url: str
    description: str | None = None


class NewsEvent(BaseModel):
    """Wydarzenie zwracane przez model. Model nie przepisuje artykułów -
    podaje tylko ich numery (`article_ids`) z danych wejściowych."""

    title: str
    summary: str
    relevant: bool = Field(
        description="Czy wydarzenie bezpośrednio dotyczy analizowanego tematu.",
    )
    sentiment: int = Field(
        description=(
            "Ocena wydarzenia z perspektywy tematu (np. kondycji firmy): "
            "-2 poważny cios, -1 negatywne, 0 neutralne lub mieszane, "
            "1 pozytywne, 2 bardzo dobre. Dla relevant=false wpisz 0."
        ),
    )
    sentiment_reason: str = Field(
        description="Jedno zdanie uzasadnienia oceny, oparte na faktach z artykułów.",
    )
    impact: int = Field(
        description=(
            "Waga wydarzenia dla tematu: 1 drobne, 2 istotne, 3 duże "
            "(może wyraźnie wpłynąć na firmę lub kurs akcji)."
        ),
    )
    category: Category
    tags: list[Tag] = Field(
        default_factory=list,
        description=(
            f"Od 0 do {MAX_TAGS_PER_EVENT} tagów z dozwolonej listy, "
            "od najlepiej pasującego. Pusta lista, gdy żaden nie pasuje."
        ),
    )
    article_ids: list[int] = Field(
        description="Numery (pole `id`) artykułów z danych wejściowych.",
    )
    confirmed_facts: list[str] = Field(default_factory=list)
    unclear_information: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, tags: list[str]) -> list[str]:
        # Usuń duplikaty (zachowując kolejność) i przytnij do limitu.
        return list(dict.fromkeys(tags))[:MAX_TAGS_PER_EVENT]

    @field_validator("sentiment")
    @classmethod
    def _clamp_sentiment(cls, value: int) -> int:
        return max(-2, min(2, value))

    @field_validator("impact")
    @classmethod
    def _clamp_impact(cls, value: int) -> int:
        return max(1, min(3, value))


class NewsAnalysis(BaseModel):
    events: list[NewsEvent]
