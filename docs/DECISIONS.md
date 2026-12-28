# Decyzje

- **2026-12 Code Driven Reels w istniejącym silniku.** Etapy to istniejące bloki (`brief`, `storyboard`, `voice`, `approval`, `reel`, `output`), bez nowej architektury. TTS i dopasowanie słów są w jednym bloku, bo wynik dopasowania trafia do bramki odsłuchu.
- **Style w Pythonie.** `STYLES` w `code_video.py` jest jedynym źródłem; GUI ma tylko nazwy i domyślny akcent.
- **Napisy karaoke.** Używają istniejących napisów słownych (WhisperX), nie drugiej implementacji w płótnie.
- **Postać.** Wymaga własnego PNG z przezroczystym tłem. Szablon jej nie dołącza; demo użyło pszczoły wyciętej z ilustracji aplikacji.
- **Regeneracja sceny.** Przez cache scen: ponowne uruchomienie renderuje tylko zmienione sceny. Nowy lektor wymaga ponownego odsłuchu.
- **Remotion** pozostaje opcjonalny; postać działa tylko w HyperFrames.
- **Skills.** Impeccable i UI UX Pro Max nie są zainstalowane; style zaprojektowano bez nich (kontrast, hierarchia, strefy bezpieczne).
- **Bloki HyperFrames vendorowane, nie pobierane w locie.** Rejestr wymaga sieci przy `add`, a render ma działać offline. 6 prymitywów i GSAP leżą w `backend/hf_blocks/`, wpisane do odcisku cache scen. Wstrzykiwane z ciągu JS (nie `<template>`), bo HyperFrames montuje szablony sam.
