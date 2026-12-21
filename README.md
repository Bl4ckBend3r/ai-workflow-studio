# AI Workflow Studio

Lokalna platforma do budowania i wykonywania przepływów pracy AI. Pierwszy moduł umożliwia planowanie wideo i renderowanie prostych plansz animowanych. Interfejs jest w języku polskim.

## Wersja rozwojowa 0.2.0

- Dashboard zawiera licznik projektów, wykonań i plików oraz generator propozycji. Codex lub Claude Code otrzymuje opis dopiero po potwierdzeniu kosztów. Generator przyjmuje rozgałęzienia, wyświetla kolejność, zależności, parametry, narzędzia, modele i przewidywane pliki. Wynik otwiera się w edytorze do akceptacji i ręcznej edycji. Bez odpowiedzi agenta nie ma propozycji.
- Projekty obsługują SQLite, import i eksport JSON. Edytor React Flow sprawdza cykle, połączenia i typy bloków. Symulacja nie wywołuje narzędzi.
- Historia przechowuje migawki, dziennik stanów, decyzje i wyniki pośrednie. Panel odświeża się co 1,5 s. Anulowanie zatrzymuje dalsze kroki i uruchamia zakończenie aktywnego procesu adaptera. Wznowienie korzysta z ostatnich zapisanych wyników lokalnych. Po restarcie przerwany proces ma status błędu, oczekujące decyzje pozostają w Historii, zgoda na zewnętrzne AI wygasa.
- Rezultaty pokazują także częściowe wyniki wykonań. Dostępne są TXT, WAV, PNG i MP4, pobranie pojedynczych plików, ZIP wszystkich wyników oraz ZIP wykonania z workflow.json i źródłami HyperFrames. Archiwum nie zawiera środowiska uruchomieniowego. Stare foldery MP4 z 0.1 bez zapisanych wykonań nie są indeksowane.
- Ustawienia pozwalają wybrać widok startowy w bieżącej przeglądarce.

## Uruchomienie na Windows (PowerShell)

Wymagania: Python 3.12+, Node.js 22.19+ z npm; FFmpeg i FFprobe w PATH do rzeczywistego renderu. Claude i Codex są opcjonalne, muszą być zainstalowane i zalogowane indywidualnie. Nie zmieniaj zasad zabezpieczeń systemu.

```powershell
git clone https://github.com/Bl4ckBend3r/ai-workflow-studio.git
cd ai-workflow-studio
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Otwórz http://127.0.0.1:8000. W produkcyjnym buildzie jeden proces obsługuje UI i API. Wciśnij Ctrl+C, aby zatrzymać serwer.

W development: uruchom backend jak wyżej (bez konieczności budowania frontendu), a w osobnym terminalu `cd frontend` i `npm.cmd run dev`. Używaj http://127.0.0.1:5173.

Jeżeli korzystasz z przenośnego Node.js lub FFmpeg, upewnij się, że wybrana wersja jest widoczna w PATH **przed** startem serwera. `Integracje` pokazują wykryte CLI.

## Film wieloscenowy

Przetestowano HyperFrames 0.10.51, Chrome, FFmpeg i FFprobe 9.1 na Windows. Umieść istniejące CLI w PATH, ustaw poniższą zmienną w sesji serwera przed startem i sprawdź wersje w sekcji Narzędzia i modele.

```powershell
$env:HYPERFRAMES_BROWSER_PATH = Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'
```

W kreatorze wpisz temat i osobną linię tekstu dla każdej sceny. Temat opisuje projekt. Treść obrazu pochodzi z linii scen. Wybierz 1–12 scen po minimum sekundzie, do 60 s łącznie, 720 lub 1080 pikseli na krótszym boku, 24/30/60 fps, styl, przejście i opcjonalną melodię lub sygnały. Kreator udostępnia też paralaksę 2.5D z trzema niezależnie poruszającymi się warstwami oraz animowaną bryłę w rzucie izometrycznym. Otwórz graf, sprawdź ustawienia renderu i zapisz. Uruchom i zatwierdź etap. W Rezultatach znajdziesz film i źródła. Domyślna przykładowa rolka w edytorze nadal używa pojedynczej planszy FFmpeg 1–30 s przy 30 fps.

W kreatorze możesz włączyć polskiego lub angielskiego lektora z głosów Windows. Lektor czyta każdą linię osobno. Przy zbyt krótkim czasie sceny wydłuż film lub skróć tekst. Lektor działa lokalnie przez System.Speech. Wymaga zainstalowanego głosu w wybranym języku. Z muzyką i efektami miksuje się w jednej ścieżce.

## Porty, storyboard i import mediów

Kolor portu oznacza typ danych: tekst, JSON, obraz, wideo, audio, napisy lub oś czasu. Edytor i serwer odrzucają niezgodne połączenia. Akceptacja, Warunek i Zapis rezultatu przekazują dalej każdy typ. Zapisane wcześniej projekty działają bez zmian.

Storyboard tworzy listę scen z osobnym czasem każdej sceny (0,5–60 s, do 60 scen i 600 s łącznie) oraz oś czasu. Sceny wpiszesz w ustawieniach bloku albo podasz tekstem, po jednej w linii, np. `Wstęp | 3`. Blok nie używa modelu AI.

Import mediów kopiuje plik do `studio-data/media` po sprawdzeniu rozszerzenia, rozmiaru, sygnatury i zawartości przez FFprobe. Obsługuje PNG, JPG, WEBP do 30 MB, WAV, MP3, M4A, OGG, FLAC do 200 MB oraz MP4, MOV, WEBM do 1 GB. Import wymaga FFprobe.

## Ograniczenia

- Renderery wideo nie korzystają jeszcze z osi czasu storyboardu. HyperFrames dzieli czas po równo. Zaimportowane obrazy i audio można przekazać i pobrać, a Montaż łączy tylko wideo. Kopie zaimportowanych plików nie są automatycznie usuwane. Eksport JSON nie zawiera mediów.

- Blok pliku wczytuje TXT UTF-8 do grafu. Montaż łączy teksty lub 2–8 bezpośrednio podłączonych klipów w kolejności połączeń do MP4 1280 × 720, 30 fps. Eksport tworzy TXT albo dokument HTML z podglądem. Warunek sprawdza zawartość tekstu, pomija zależne bloki przy braku dopasowania. PNG to plansza tekstowa, WAV to melodia syntetyczna. Brak importu PDF, generowania AI scen, natywnego 3D.
- Whisper wymaga CLI, lokalnego base.pt w ~/.cache/whisper i bezpośrednio podłączonego audio lub filmu z dźwiękiem. Nie potwierdzono transkrypcji ani działania z zalogowanym Claude Code lub Codex. Gemini, Comfy CLI, Remotion, Blender i mcp-video mają tylko wykrywanie, bez produkcyjnego wykonania.
- Diagnostyka odczytuje pamięć i GPU z Windows, nazwy z wybranych lokalnych katalogów skilli, wtyczek, modeli Whisper oraz globalnych konfiguracji MCP Claude i Codex. Nie sprawdza aktywacji ani autoryzacji. Kontrola wersji uruchamia lokalne CLI po zgodzie. Pobieranie obejmuje wyłącznie archiwum npm HyperFrames 0.10.51, sprawdza rozmiar, SHA-512 i deklarację licencji. Brak automatycznej instalacji zależności, aktualizacji i rollbacku. Testowano weryfikację z lokalnej kopii, bez pobierania.
- Jeden proces serwera. Historia jest ładowana do pamięci, bez paginacji i retencji. Dziennik dotyczy zmian statusów etapów, bez strumienia stdout. Przed ponowieniem sprawdź miejsce na dysku.

### Pozostały zakres specyfikacji 0.2.0

| Obszar | Brakująca funkcja lub weryfikacja |
| --- | --- |
| Rezultaty i edytor | Import materiałów audio, wideo i dokumentów. Powiązanie importowanych oryginałów z ZIP projektu. Porty z typami danych dla wszystkich bloków. |
| Produkcja filmowa | Sceny AI i modelowane 3D. Osobna ścieżka napisów do włączania w odtwarzaczu. Obsługa własnych ścieżek muzycznych i efektów. |
| Agenci i integracje | Próby z rzeczywistym kontem Claude Code i Codex oraz z lokalnym modelem Whisper. Adaptery wykonawcze Gemini, ComfyUI, Remotion, Blender i MCP Video. |
| Zależności | Instalacja pełnego łańcucha po zatwierdzeniu, sprawdzanie zgodności wersji pozostałych narzędzi i raportowanie wyniku instalacji. |
| Wykonanie | Dziennik komunikatów narzędzi i postęp w obrębie pojedynczego renderu. |

## Pierwszy workflow

1. Otwórz edytor i zmień przykładowy brief.
2. Kliknij blok i wybierz ustawienia. Bloki łączy się, przeciągając linię od prawego portu do lewego portu kolejnego bloku.
3. Wybierz typ animacji, format oraz czas w bloku wideo.
4. Zapisz workflow. Kliknij **Symuluj** — nie uruchamia zewnętrznych usług ani renderowania.
5. Kliknij **Uruchom**. Domyślny agent manualny przygotowuje prompt, nie generuje storyboardu. Jeśli wybierzesz prawdziwy model Claude/Codex, świadomie zezwól na wysłanie treści do niego.
6. Otwórz wyniki etapu i zatwierdź akceptację. Po zakończeniu pobierz MP4 w panelu wykonania, rozwijając blok animacji wideo.

Domyślna plansza testowa ma 5 sekund i 720 × 1280, niezależnie od przykładowego 15-sekundowego briefu. Renderer akceptuje 1–30 sekund i trzy formaty, 30 fps. To ograniczenie pierwszej wersji, nie automatyczna interpretacja storyboardu.

## Testy

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
cd frontend
npm.cmd run build
```

Ustaw `$env:TEST_HF="1"` przed testami, aby jawnie uruchomić także render HyperFrames z Chrome. Ustaw także `$env:TEST_WINDOWS_TTS="1"` na Windows z polskim głosem, aby sprawdzić lektora. Test FFmpeg jest pomijany, gdy nie ma FFmpeg/FFprobe. Testy nie wywołują usług AI.

## Dane i bezpieczeństwo

Nie wystawiaj serwera poza localhost. MVP nie ma logowania ani izolacji wielu użytkowników. Nie ufa nieznanym hostom i originom przy zapisie; wykonuje tylko predefiniowane adaptery. Wykonanie prawdziwych agentów wymaga jawnego opt-in, korzysta z istniejącej konfiguracji CLI i może zużyć limity lub spowodować opłaty. Agent Claude pracuje w trybie planowania bez narzędzi zbudowanych i MCP; Codex z sandboxem tylko do odczytu. Nie jest to gwarancja izolacji dowolnej konfiguracji użytkownika — nie podawaj tajemnic w promptach. Używaj zaufanych instalacji i konfiguracji CLI.

`studio-data/` zawiera lokalną bazę SQLite, treści i wyniki. Dane nie są szyfrowane. Archiwum powstaje z listy dozwolonych pól i plików, bez katalogów konfiguracyjnych i uwierzytelniających. Wykryte wzorce kluczy blokują ZIP. Filtr nie rozpozna wszystkich poufnych treści w tekście ani w mediach. Nie umieszczaj sekretów w grafie, importowanych tekstach ani odpowiedziach agentów. Sprawdź zawartość przed udostępnieniem. Zwykły eksport JSON zapisuje treść edytora.

Zobacz [architekturę i roadmapę](docs/ARCHITECTURE.md), [AGENTS.md](AGENTS.md) i [CLAUDE.md](CLAUDE.md).
