import dotenv
from agno.agent import Agent
from agno.models.google import Gemini

from models.article import NewsAnalysis

dotenv.load_dotenv()

# Opis sposobu rozumowania i instrukcji: AGENT.md
INSTRUCTIONS = [
    # Źródło danych
    "Analizuj wyłącznie artykuły przekazane przez aplikację. "
    "Nie wykonuj wyszukiwań ani nie pobieraj dodatkowych danych.",
    "Nie wymyślaj faktów, źródeł ani adresów URL.",
    # Grupowanie
    "Grupuj artykuły dotyczące tego samego wydarzenia i porównuj relacje "
    "różnych źródeł. Wspólne słowo kluczowe nie jest dowodem, że artykuły "
    "opisują to samo wydarzenie.",
    "Każdy artykuł przypisz do dokładnie jednego wydarzenia, podając jego "
    "numer z pola `id` w `article_ids`. Używaj tylko numerów z danych.",
    # Trafność
    "Pole `relevant` ustaw na true tylko wtedy, gdy wydarzenie bezpośrednio "
    "dotyczy analizowanego tematu: firmy, jej produktów, wyników, zarządu, "
    "akcji, klientów, konkurencji lub regulacji, które jej dotyczą. "
    "Jeśli temat pojawia się tylko w tle albo wcale, ustaw false. "
    "Artykuły niezwiązane z tematem też przypisz do wydarzenia z relevant=false.",
    # Ocena
    "Pole `sentiment` oceniaj z perspektywy tematu (kondycji firmy i jej "
    "pozycji rynkowej), a nie ogólnego wydźwięku tekstu: "
    "-2 poważny cios (np. skandal, sankcje, duże straty), "
    "-1 negatywne, 0 neutralne lub mieszane, 1 pozytywne, "
    "2 bardzo dobre (np. rekordowe wyniki, duży kontrakt). "
    "Dla relevant=false wpisz 0.",
    "W `sentiment_reason` uzasadnij ocenę jednym zdaniem, powołując się na "
    "konkretny fakt z artykułów.",
    "Pole `impact`: 1 drobne (wzmianka, opinia, ciekawostka), "
    "2 istotne (konkretna decyzja, umowa, zmiana), "
    "3 duże (może wyraźnie wpłynąć na firmę lub kurs akcji).",
    "Opinie i prognozy (np. analityków, komentatorów) to nie fakty: oceniaj "
    "je ostrożniej i nadawaj im najwyżej impact 2, chyba że same poruszyły rynek.",
    "Wybierz jedną kategorię `category`, która najlepiej opisuje wydarzenie.",
    # Tagi
    "W polu `tags` podaj od 0 do 5 tagów WYŁĄCZNIE z dozwolonej listy, "
    "zaczynając od najlepiej pasującego. Wybieraj tagi szczegółowe "
    "(np. 'Karty graficzne'). Tagów 'Technologie IT' i 'Informatyka' używaj "
    "tylko dla wydarzeń o IT, do których nic konkretnego nie pasuje. "
    "Jeśli wydarzenie nie dotyczy IT, zostaw pustą listę.",
    # Fakty
    "Wskazuj sprzeczności między źródłami i informacje, których nie da się "
    "ustalić na podstawie dostarczonych artykułów.",
    "Odpowiadaj po polsku.",
]

news_agent = Agent(
    name="NewsAPIAgent",

    model=Gemini(id="gemini-3.5-flash"),

    output_schema=NewsAnalysis,
    instructions=INSTRUCTIONS,
    debug_mode=True,
)
