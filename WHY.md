# WHY.md — dlaczego Se-X ma sens za 5–10 lat

To nie jest manifest marketingowy. To krótki audyt tego, co w Se-X jest trwałe, co jest wymienne, i czego nie wolno zepsuć wygodą.

## 1. Soul Factor (to, co przetrwa)

**Rdzeń:** lokalny vault Markdown z provenance jako źródło prawdy (`vault/*.md`, `schema: se-x/v1`) oraz dyscyplina *vault before network*.

Dlaczego to jest trwałe:
- modele będą się zmieniać (lokalne/chmurowe/nowe), ale czytelne pliki z kontekstem zostaną użyteczne;
- wartość ma nie „odpowiedź modelu”, tylko zachowany ślad: źródło, data, zapytanie, tagi, treść;
- vault da się czytać bez Se-X, bez MCP i bez konkretnego LLM.

**Niezależność od modelu:** wysoka.

**Ryzyko:** dryf kontraktu (`frontmatter`, status-prefixy) albo wygoda „tylko wyszukaj w sieci” mogą osłabić recall-first i zamienić vault w śmietnik.

Jednym zdaniem: trwały core Se-X to prywatna, plikowa pamięć badawcza z provenance, którą każdy przyszły model może czytać, ale której żaden nie zastąpi.

## 2. Co jest naprawdę unikalne (a co tylko chwilowe)

### Trwałe (warto chronić)

- **Recall-before-network jako zasada operacyjna.** Najpierw pamięć, potem sieć. Łatwo skopiować funkcję, trudno utrzymać dyscyplinę.
- **Provenance-first Markdown.** Zapisane źródło ma kontekst (`source`, `query`, `saved_at`, `tags`, treść) i sens po latach.
- **Prywatny kształt lokalny.** Loopback-only, zero bazy danych dla MCP, SSRF guard domyślnie włączony, osobne repo vaultu.

### Chwilowe przewagi (wymienne)

- Konkretny zestaw narzędzi MCP + integracja z SearXNG (transport/adapter może się zmienić).
- Opcjonalny pipeline indeksu ArcticDB (wartość leży w clean-kontrakcie danych, nie w silniku).

### Komodity (nie mylić z moat)

Docker Compose, TUI, Markdown jako format, fetch/ekstrakcja HTML — użyteczne, ale kopiowalne.

**Werdykt:** moat Se-X nie jest w SearXNG ani w MCP. Jest w trwałym, prywatnym vaultcie z provenance i w dyscyplinie recall-first.

## 3. Jak to chronić (future-proofing)

1. **Vault Spec v1 jako kontrakt.** Wersjonować frontmatter/schema/statusy/dedup/reguły `_index.md` i migracje `v1 -> v2`. (2026 Q2)
2. **Mocniejsze provenance.** Ślad pozyskania: czas, źródło, query/kontekst, status ekstrakcji, hash/etag tam gdzie ma sens. (2026 Q3)
3. **Przenośność.** Export/import/backup i adaptery (MCP/CLI/local API) nad tym samym vaultem. (2026 Q4)
4. **Sprawdzalna prywatność.** Model zagrożeń, testy SSRF/egress, tryb offline/replay na vaultcie. (2027 Q1)

### Anty-wzorce (czego nie robić)

- Nie przenosić źródła prawdy do bazy/modelu.
- Nie rozmywać „recall before network” dla wygody.
- Nie gonić hype (auto-agent bez kontroli jakości i provenance).
- Nie osłabiać loopback/SSRF guard poza świadomym dev-only.

## 4. Stress test

- **Lepsze modele / AGI:** core zyskuje — dobre modele potrzebują wiarygodnego lokalnego kontekstu. Adaptery MCP/SearXNG są wymienne.
- **Regulacje/prywatność:** core zyskuje — lokalny vault + loopback + brak DB dają prostą historię compliance.
- **Konkurent sklonuje feature set:** funkcje kopiowalne; trudniej skopiować historię vaultu użytkownika, provenance i dyscyplinę.

**Odporność:** wysoka dla vault+provenance+privacy; średnia/niska dla warstwy narzędziowej (MCP/SearXNG/TUI/backend indeksu).

## 5. Sygnały zdrowia (kiedy wrócić do tego dokumentu)

Wracaj do tego audytu, gdy zmienia się protokół MCP, wyszukiwarka, `schema: se-x/v1`, domyślny indeks, albo pojawia się presja na cloud.

Mierniki zdrowia:
- % odpowiedzi researchowych zaczynających się od recall/vault;
- liczba duplikatów i śmieci w vault;
- % zapisów z kompletnym provenance (source/query/tags/date);
- czy da się odtworzyć wiedzę bez sieci i bez konkretnego modelu.
