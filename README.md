# AI Workflow Studio

Lokalna platforma do budowania i wykonywania przepływów pracy AI. Pierwszy moduł umożliwia planowanie wideo i renderowanie prostych plansz animowanych. Interfejs jest w języku polskim.

## Status: MVP 0.1.0

- Graficzny edytor (React + React Flow): dodawanie, przesuwanie i łączenie bloków; ustawienia każdego bloku.
- Zapisywanie, ponowne otwieranie i import/eksport JSON; SQLite działa lokalnie.
- Walidacja grafu (DAG), symulacja bez wykonywania narzędzi, rzeczywiste wykonanie z bramką akceptacji.
- Wykrywanie CLI w PATH oraz przygotowanie promptu manualnego; opcjonalne wywołania Claude Code/Codex do planowania tekstowego.
- FFmpeg: lokalny render krótkiej planszy z animacją wjazdu, pojawiania się lub statycznym tekstem, podgląd MP4 i metadane FFprobe.

Nie jest to jeszcze pełny edytor montażowy ani generator scen AI. HyperFrames, Remotion, ComfyUI, Gemini, TTS oraz instalator zależności będą dodawane w kolejnych etapach. `MCP` jest planowanym typem adaptera. Wykrycie programu nie weryfikuje jego licencji, autoryzacji lub działania.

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

Test FFmpeg jest pomijany, gdy nie ma FFmpeg/FFprobe. Testy nie wywołują usług AI.

## Dane i bezpieczeństwo

Nie wystawiaj serwera poza localhost. MVP nie ma logowania ani izolacji wielu użytkowników. Nie ufa nieznanym hostom i originom przy zapisie; wykonuje tylko predefiniowane adaptery. Wykonanie prawdziwych agentów wymaga jawnego opt-in, korzysta z istniejącej konfiguracji CLI i może zużyć limity lub spowodować opłaty. Agent Claude pracuje w trybie planowania bez narzędzi zbudowanych i MCP; Codex z sandboxem tylko do odczytu. Nie jest to gwarancja izolacji dowolnej konfiguracji użytkownika — nie podawaj tajemnic w promptach. Pełny system uprawnień, weryfikacja dostawców i kontrola pobierania będą częścią kolejnego etapu. Nie instalujemy zależności w tle ani nie uruchamiamy poleceń skopiowanych z promptu.

`studio-data/` (ignorowany przez Git) zawiera SQLite i artefakty. Statusy aktywnych/ukończonych wykonań są w pamięci, więc po restarcie nie ma do nich dostępu z panelu. Pliki MP4 pozostają na dysku. Nie dodawaj `.env`, kluczy, tokenów ani katalogów danych do publicznego repozytorium.

Zobacz [architekturę i roadmapę](docs/ARCHITECTURE.md), [AGENTS.md](AGENTS.md) i [CLAUDE.md](CLAUDE.md).
