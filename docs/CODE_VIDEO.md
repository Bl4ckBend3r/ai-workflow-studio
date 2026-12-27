# Code-Based Video

W edytorze wybierz **Nowa rolka kodowa**. Graf używa bloków tematu, scenariusza, lektora, akceptacji, storyboardu, montażu i eksportu. Domyślna demonstracja ma sześć scen, 30 s, 1080 × 1920, 24 FPS, Piper Darkman i WhisperX.

## Planowanie i wykonanie

W bloku scenariusza można wybrać tekst ręczny albo lokalny planer. Planer zwraca JSON z sześcioma obiektami `narration`, `title`, opcjonalnie `steps` lub `bars`. Odpowiedź przechodzi walidację przed zapisem. Projekt ma budżet jednego zapytania. Wykonanie montażu oraz podgląd i ponowny render sceny korzystają z gotowego storyboardu.

Lektor jest akceptowany przed renderem. WhisperX dostarcza czasy słów, FFmpeg miksuje dźwięk i osadza napisy. HyperFrames korzysta z lokalnego zegara `seek`. Ten sam komponent można przekazać do adaptera Remotion. Animacje są napisane w kodzie aplikacji. Dane scen nie zawierają wykonywalnego HTML ani JS.

## Komponenty

| Komponent | Parametry |
|---|---|
| Typografia kinetyczna | Słowa narracji, nagłówek i kolor akcentu |
| Statystyki | 1–4 etykiety z wartościami 0–100% |
| Motion graphics | Nagłówek, maska i animowane wejście tekstu |
| Opowieść obrazem | Lokalny obraz z importu, ruch kadru i nagłówek |
| Diagram | 2–4 etykiety kolejnych etapów |

Każdy komponent ma pole **Tło**: granatowe albo ciemne z siatką, poświatą akcentu i dryfującą siecią punktów. Animacje: sprężyste wejścia, zaokrąglone karty z poświatą, impulsy na połączeniach diagramu, łamanie tekstu i powolny najazd kamery; wszystko zależy tylko od czasu, więc `seek` jest dokładny.

Tryb automatyczny wybiera kolejno obraz, statystyki, diagram, typografię krótkiej wypowiedzi lub motion graphics. W edytorze można zmienić komponent i obejrzeć podgląd w izolowanej ramce.

## Cache i liczniki

Cache planera obejmuje konfigurację i prompt. Cache lektora dotyczy Piper i uwzględnia tekst, konfigurację, wagi oraz wersję adaptera. Cache scen obejmuje parametry animacji, media i wersje rendererów. Historia pokazuje zapytania LLM, tokeny raportowane lub szacowane i trafienia w cache. Ponowne użycie istniejących scen nie wymaga ponownego planowania.
