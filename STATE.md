# STATE – Reel Production Engine 0.3

Gałąź `feature/video-workflow`. Nowy blok Produkcja rolki korzysta z typowanych portów, artefaktów i osi czasu storyboardu. Starsze grafy zachowują dotychczasowe silniki. Można przypisać obraz, wideo, tekst, lektora, muzykę, efekty, SRT i znaczniki słów do konkretnych scen.

HyperFrames renderuje pięć presetów z ruchem kamery i animacją tekstu. FFmpeg składa przejścia, miksuje audio i publikuje MP4. FFprobe mierzy narrację i sprawdza plik wynikowy. Dostępne są 360p, 720p i 1080p oraz 9:16, 16:9 i 1:1. Cache działa na poziomie wyrenderowanych scen. Narracja systemowa i montaż końcowy są przeliczane ponownie.

Walidacja na Windows obejmowała 49 testów, kompilację Vite, render HyperFrames 1080 × 1920 z obrazem, wideo, polskim lektorem, muzyką i SRT, kontrolę FFprobe, porównanie klatek oraz ponowne użycie jednej niezmienionej sceny. W przeglądarce wykonano podgląd 360 × 640 i pobrano MP4. Produkcja deterministyczna korzystała wyłącznie z narzędzi lokalnych.

Whisper z rzeczywistym modelem nadal jest niezweryfikowany. Napisy trafiają do obrazu i osobnego SRT. Dźwięk źródłowy klipu należy dodać jako osobną warstwę. Graf Graphify code-only i pliki testowe są lokalne.

Akceleracja GPU. **Narzędzia i modele** sprawdzają CUDA, wolny VRAM, FP16 i rzeczywiste kodowanie NVENC. Whisper obsługuje Auto, CPU i GPU. Zapisane bloki bez wyboru używają CPU, a Auto może ponowić na CPU. Reel opcjonalnie koduje końcowy MP4 przez NVENC z rezerwą libx264. Test sprzętowy NVENC na RTX 4060 Ti przeszedł.

ComfyUI. Przywrócono Text-to-Image w palecie i edytorze. CFG i sampler są dostępne w formularzu, a lista samplerów pochodzi z lokalnego serwera. Podgląd i pobieranie korzystają z artefaktów PNG. Testy z atrapą API obejmują cache, anulowanie i przekazanie obrazu do sceny Reel.

Walidacja na żywo Text-to-Image. ComfyUI 0.49.0, SDXL Base 1.0, RTX 4060 Ti 16 GB. PNG 1024 × 1024, 25 kroków, Euler, CFG 7. ComfyUI wykonało zadanie w 18,855 s, Studio zarejestrowało wynik po 19,64 s. Z 74 odczytów `nvidia-smi` szczyt zajętości VRAM całej karty wyniósł 10 972 MiB przy bazie 1 737 MiB. Podgląd w GUI działał, SHA-256 pobranego PNG zgadzał się z artefaktem, a identyczne żądanie użyło cache w około 0,34 s. HyperFrames wyrenderował obraz w pionowym Reel. FFprobe potwierdził MP4 H.264 360 × 640, 24 FPS i 1,5 s. Zgodność obrazu sprawdzono na wyodrębnionej klatce.

Menedżer modeli. Panel Narzędzia i modele pokazuje pliki ComfyUI, katalog modeli, wolny VRAM oraz szacunki potrzebnej pamięci. Selektor Text-to-Image wyróżnia polecane checkpointy. Workflow Wan 2.1 pozostają w ComfyUI.

Generator scen. Lokalny ComfyUI uzupełnia brakujące obrazy i zachowuje przypisane media. Blok zapisuje storyboard i oś czasu dla Reel, pokazuje postęp scen i generuje wybrane warianty w osobnym wykonaniu. Testy korzystają z zamockowanego API. Lokalny serwer ComfyUI był niedostępny.

Image-to-Video. Szablony Wan 2.2 5B i LTX-Video 2B, konfigurowalny preset VRAM, wspólna kolejka ComfyUI oraz cache. MP4 zweryfikowane przez FFprobe trafia do wyników i portu Reel. Przetestowano z zamockowanym API i lokalnym FFmpeg. Rzeczywista inferencja niezweryfikowana z powodu niedostępnego ComfyUI.

Text-to-Video. Wan 2.2 5B i LTX-Video 2B przyjmują prompt bezpośrednio, z portu Tekst albo ze sceny storyboardu. Blok współdzieli kolejkę, kontrolę VRAM i publikację MP4 z Image-to-Video. Testy obejmują zamockowane ComfyUI i rzeczywiste FFmpeg. Lokalna inferencja pozostaje niezweryfikowana.
