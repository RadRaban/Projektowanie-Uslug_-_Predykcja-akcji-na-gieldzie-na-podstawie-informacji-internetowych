# Agent analizy wiadomości: jak rozumuje i jakie dostaje instrukcje

Agent (`agents/news_agent.py`, model Gemini) dostaje artykuły o jednym temacie
(np. `NVIDIA`) i zwraca listę wydarzeń z oceną, czy są dla tematu dobre, czy złe.
Na tej podstawie baza (`storage/news_store.py`) liczy, jak temat wypada w danym okresie.

## Przepływ

1. **Pobranie** (`main.py`, `tools/news_api.py`): NewsAPI i Event Registry, po `limit × 3`
   artykułów z każdego. Event Registry szuka słowa kluczowego tylko w tytule
   (`keywordLoc="title"`), żeby ograniczyć artykuły niezwiązane z tematem.
2. **Odsianie**: usunięcie duplikatów URL-i i artykułów, które już są w bazie,
   sortowanie od najnowszych, przycięcie do `limit` (domyślnie 20).
3. **Analiza przez model**: każdy artykuł dostaje numer `id`. Model widzi tylko
   `id`, źródło, datę, język, tytuł i opis.
4. **Zapis**: model zwraca numery artykułów (`article_ids`), a tytuł, URL, źródło,
   datę i opis program bierze z danych API. Model nie może więc zmienić danych artykułu.

## Co model robi z artykułami (kolejność rozumowania)

1. **Grupuje** artykuły opisujące to samo wydarzenie i porównuje relacje źródeł.
   Samo wspólne słowo kluczowe nie wystarcza. Każdy artykuł trafia do dokładnie
   jednego wydarzenia.
2. **Sprawdza trafność** (`relevant`): czy wydarzenie bezpośrednio dotyczy tematu
   (firmy, produktów, wyników, zarządu, akcji, klientów, konkurencji, regulacji).
   Temat tylko w tle → `false`. Takie wydarzenia są zapisywane (żeby artykuły nie
   wracały do modelu), ale nie liczą się do oceny.
3. **Ocenia** wydarzenie z perspektywy tematu, a nie ogólnego tonu tekstu:
   - `sentiment`: -2 poważny cios, -1 negatywne, 0 neutralne/mieszane,
     1 pozytywne, 2 bardzo dobre,
   - `sentiment_reason`: jedno zdanie uzasadnienia oparte na fakcie z artykułów,
   - `impact` (waga): 1 drobne, 2 istotne, 3 duże (może poruszyć firmę lub kurs).
     Opinie i prognozy analityków to nie fakty, więc najwyżej waga 2.
4. **Klasyfikuje**: jedna `category` (Wyniki finansowe, Produkt i technologia,
   Regulacje i prawo, Zarząd i ład korporacyjny, Rynek i akcje, Partnerstwa
   i kontrakty, Konkurencja, Inne) oraz 0–5 tagów IT z listy `models/tags.py`.
   Ogólne tagi (`Technologie IT`, `Informatyka`) tylko gdy nic konkretnego nie pasuje,
   pusta lista dla wydarzeń spoza IT.
5. **Spisuje fakty**: `confirmed_facts` oraz `unclear_information` (sprzeczności
   między źródłami, rzeczy, których nie da się ustalić).

Model nie może wyszukiwać, dopisywać faktów ani wymyślać źródeł. Odpowiada po polsku.
Pełne brzmienie instrukcji: lista `INSTRUCTIONS` w `agents/news_agent.py`;
opisy pól: `models/article.py`.

## Jak liczona jest ocena tematu (`NewsStore.topic_score`)

- Brane są trafne wydarzenia tematu z artykułami opublikowanymi w ostatnich `days`
  dniach (domyślnie 14; data publikacji artykułu, a gdy jej brak, data zapisu).
- Każdy artykuł dziedziczy ocenę swojego wydarzenia, więc szeroko opisywane
  wydarzenia ważą więcej.
- **Wynik = suma(sentyment × waga) / suma(wag)**, skala od -2 do 2.
- Werdykt: ≥ 0,5 „dobrze”, ≤ -0,5 „źle”, pomiędzy „neutralnie / mieszanie”.
- Trend: porównanie z poprzednim okresem tej samej długości
  (różnica > 0,25 „poprawa”, < -0,25 „pogorszenie”).
- Zwracane są też najbardziej negatywne i pozytywne wydarzenia z uzasadnieniem.

Przykład:

```
=== NVIDIA: ostatnie 14 dni ===
Wynik: -1.25 (skala -2..2) -> źle
Poprzedni okres: +2.00, trend: pogorszenie
```

## Znane ograniczenia

- Ta sama historia pobrana w dwóch uruchomieniach tworzy dwa wydarzenia. Ocena
  liczy się po artykułach, a każdy artykuł jest w bazie tylko raz, więc wynik
  nie jest dublowany, ale lista wydarzeń może mieć powtórzenia.
- Ocena zależy od modelu; ten sam artykuł może dostać nieco inną ocenę przy
  innym uruchomieniu.
- Artykuły, których model nie przypisał do żadnego wydarzenia, nie są zapisywane
  (program wypisuje ostrzeżenie) i wrócą przy następnym pobraniu.
