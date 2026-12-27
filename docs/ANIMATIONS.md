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

## Efekty (`effects`, `intensity` 0–2)

spring (sprężyna), blur (rozmycie ruchu), underline (odręczne podkreślenie i okrąg), zoom (dynamiczny zoom), parallax, shake (drganie kamery), glow, gradient (animowany), particles. `effects: null` bierze zestaw ze stylu.

Bezpieczne strefy: treść między y 140 a 730 (z 960), napisy niżej.
