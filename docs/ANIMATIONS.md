# Animacje Code Driven Reels

Kod: `backend/code_video.py` (`COMMON`, `COMPONENTS`). Płótno 540 × 960 skalowane ×2. Każda klatka zależy tylko od czasu sceny `p`, więc `seek()` jest dokładny w HyperFrames i Remotion. Dane sceny to JSON bez kodu.

## Komponenty (`kind`)

| Komponent | Parametry |
|---|---|
| kinetic · typografia kinetyczna | narracja; co trzecie słowo w akcencie i foncie odręcznym |
| reveal · odsłanianie tekstu | maska i świecący pasek prowadzący |
| statistics · statystyki | 1–4 wartości % |
| counter · licznik | `number`, `unit`, pierścień postępu |
| chart · wykres kolumnowy | 2–4 wartości %, linia trendu |
| diagram | 2–4 etapy z impulsami |
| motion · motion graphics | karta, pierścienie, tekst |
| mockup · makieta aplikacji | telefon, pozycje z `steps`, gest dotknięcia |
| svg · animowana ikona | `icon`: bolt, check, heart, idea, rocket, clock, star, chart |
| character · postać | PNG/WebP z przezroczystym tłem, biały obrys, paralaksa; tylko HyperFrames |
| image · opowieść obrazem | lokalny obraz z ruchem kadru |

## Bloki HyperFrames (`kind: "block"`, pole `block`)

Gotowe prymitywy z rejestru HyperFrames (Apache-2.0), skopiowane do `backend/hf_blocks/` razem z GSAP 3.14.2 z instalacji HyperFrames CLI, więc działają offline. Blok rysuje się w DOM nad tłem stylu z canvasu; scena przewija jego oś GSAP (`seek`), czas bloku = czas sceny. Tylko renderer HyperFrames.

| `block` | Dane | Uwagi |
|---|---|---|
| `headline-slam` | `title` | tytuł z uderzeniem, łamany na wiersze |
| `per-word-rise` | tekst sceny (16 słów) | słowa wznoszą się kaskadą |
| `marker-highlight` | `title` | najdłuższe słowo dostaje okrąg (Dark Red) lub zakreślenie |
| `count-up` | `number`, `unit` | licznik; poświata, gdy efekt `glow` |
| `chart-story` | `bars` (≥2), `unit` | wykres kolumnowy, ostatnia wartość wyróżniona |
| `constellation-hub` | `title`, `steps` (≥2) | hub z węzłami i rysowanymi łącznikami |

Kolor akcentu i font idą przez zmienne CSS (`--brand`, `--accent`, `--fg`, `--font-display`). Przy kopiowaniu usuwane są atrybuty `data-start`/`data-duration` wewnętrznych klipów: HyperFrames ukrywałby je po ich własnym czasie (3 s). Nowy blok: `npx hyperframes add <nazwa>` w katalogu tymczasowym, skopiuj HTML do `hf_blocks/`, usuń `<script src=…gsap…>`, dopisz nazwę do `BLOCK_NAMES` i mapowanie w `block_vars`.

## Efekty (`effects`, `intensity` 0–2)

spring (sprężyna), blur (rozmycie ruchu), underline (odręczne podkreślenie i okrąg), zoom (dynamiczny zoom), parallax, shake (drganie kamery), glow, gradient (animowany), particles. `effects: null` bierze zestaw ze stylu.

Bezpieczne strefy: treść między y 140 a 730 (z 960), napisy niżej.
