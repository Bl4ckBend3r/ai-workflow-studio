# STATE – Reel Production Engine 0.3

Gałąź `feature/video-workflow`. Nowy blok Produkcja rolki korzysta z typowanych portów, artefaktów i osi czasu storyboardu. Starsze grafy zachowują dotychczasowe silniki. Można przypisać obraz, wideo, tekst, lektora, muzykę, efekty, SRT i znaczniki słów do konkretnych scen.

HyperFrames renderuje pięć presetów z ruchem kamery i animacją tekstu. FFmpeg składa przejścia, miksuje audio i publikuje MP4. FFprobe mierzy narrację i sprawdza plik wynikowy. Dostępne są 360p, 720p i 1080p oraz 9:16, 16:9 i 1:1. Cache działa na poziomie wyrenderowanych scen. Narracja systemowa i montaż końcowy są przeliczane ponownie.

Walidacja na Windows obejmowała 49 testów, kompilację Vite, render HyperFrames 1080 × 1920 z obrazem, wideo, polskim lektorem, muzyką i SRT, kontrolę FFprobe, porównanie klatek oraz ponowne użycie jednej niezmienionej sceny. W przeglądarce wykonano podgląd 360 × 640 i pobrano MP4. Produkcja deterministyczna korzystała wyłącznie z narzędzi lokalnych.

Whisper z rzeczywistym modelem nadal jest niezweryfikowany. Napisy trafiają do obrazu i osobnego SRT. Dźwięk źródłowy klipu należy dodać jako osobną warstwę. Graf Graphify code-only i pliki testowe są lokalne.
