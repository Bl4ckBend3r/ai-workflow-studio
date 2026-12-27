# Code Driven Reels Engine

Rolka powstaje z lokalnego kodu. LLM może napisać tylko scenariusz JSON (jedno zapytanie, cache). Lektor, synchronizacja, animacja, render i eksport działają bez API.

## Pipeline i bloki

Szablon „Nowa rolka Code Driven” (`frontend/src/codeReel.mjs`, plik `workflows/code-driven-reel-30s.json`):

| Etap | Blok | Kod |
|---|---|---|
| Topic | `topic` (brief) | wejście tekstowe |
| Script JSON · Scene Planner | `script` (storyboard) | `animation.script`, planer opcjonalny, import JSON w panelu |
| Local TTS · Word Alignment | `take` (voice) | `code_video.cached_speech`, `forced_alignment` (WhisperX) |
| Akceptacja głosu | `gate` | odsłuch człowieka, korekty czasów słów |
| Template Engine | `illustration` | `code_video.STYLES`, `compose()` |
| Animation Engine · Render | `edit2d` (reel) | HyperFrames (domyślnie) lub Remotion, FFmpeg montaż i napisy karaoke |
| Export | `mp4` | podgląd i pobieranie MP4 |

Stała długość: `voice.fit` przyspiesza lektora (najwyżej 1,25×) zamiast ucinać mowę, a zapas trafia do ostatniej sceny. `voice.fps` (24/30) ustala siatkę czasu nagrań.

## Style (Template Engine)

Dark Red Creator, Minimal Premium, Tech Neon, Educational Motion, Cinematic Storytelling oraz „Własny” (akcent i tło jak dotąd). Styl daje paletę, parę fontów (w tym odręczny), ornamenty tła i domyślne efekty. Każdą wartość można nadpisać w scenie. Napisy karaoke to istniejące napisy słowne z kolorem aktywnego słowa (`captionStyle`).

## GUI

Panel „Code Driven Reels · cała rolka” w bloku scenariusza: silnik, styl, font, intensywność, przejścia, import JSON. W scenie: animacja, styl, akcent, font, intensywność, efekty, licznik, ikona, postać PNG, przejście i podgląd. Tempo i lektor w bloku TTS, napisy w bloku renderu.

## Cache i tryb zero API

- Plan scenariusza: cache konfiguracji i promptu, licznik zapytań i tokenów w Historii.
- Lektor: cache linii dla Piper i Canora; brakujące linie w jednym wywołaniu.
- Sceny: odcisk parametrów, mediów i rendererów; ponowne uruchomienie renderuje tylko zmienione sceny.
- Zero API: „Własny tekst” lub import JSON, bez zgody na zewnętrzne AI. Canora i Piper działają na CPU, WhisperX ma tryb CPU.

Animacje: [ANIMATIONS.md](ANIMATIONS.md). Decyzje: [DECISIONS.md](DECISIONS.md).
