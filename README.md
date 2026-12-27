# AI Workflow Studio

W 2D Animation Studio blok lektora pozwala wybrać WhisperX PL do wyrównania tekstu z nagraniem. Wymaga osobnego środowiska `studio-data/whisperx-pl` i lokalnego modelu `jonatasgrosman/wav2vec2-large-xlsr-53-polish`. Kontrolę języka wykonuje lokalny Whisper base na nagraniach połączonych w grupy do 28 s, bo pojedyncze klipy 2–4 s dawały losowe wyniki. Nagranie nadal odpada, gdy samo zostanie pewnie (≥ 0,8) rozpoznane jako inny język. Korekty czasu wymagają odsłuchu i nie dotyczą ciszy. Bez środowiska WhisperX dostępny jest dotychczasowy tryb Whisper.

Lokalna platforma do budowania i wykonywania przepływów pracy AI. Pierwszy moduł umożliwia planowanie wideo i renderowanie prostych plansz animowanych. Interfejs jest w języku polskim.

## Reel Production Engine 0.3

**Nowa rolka kodowa** tworzy gotowy graf z lokalnymi komponentami animacji. Wymaga HyperFrames, FFmpeg i skonfigurowanego lektora. [Wybór komponentów, cache i ograniczenia](docs/CODE_VIDEO.md).

W Kreatorze filmów wybierz **Utwórz rolkę 0.3** albo połącz wyjście **Oś czasu** bloku Storyboard z blokiem **Produkcja rolki**. Możesz przeprowadzić połączenie przez blok Akceptacja. Ustaw indywidualne czasy w Storyboardzie. Starsze grafy korzystają z dotychczasowych bloków wideo.

1. Zaimportuj lokalny obraz, klip, audio albo SRT i połącz odpowiedni port z Produkcją rolki. Znaczniki słów można wczytać przez port JSON w postaci `{"words":[{"word":"tekst","start":0.1,"end":0.8}]}` albo połączyć wyjście JSON bloku Transkrypcja.
2. W ustawieniach Produkcji rolki wybierz preset i dodaj warstwy. W każdej wskaż scenę i blok źródłowy. Początek oraz koniec są czasem lokalnym sceny, a przesunięcie określa miejsce w pliku źródłowym. Pusty koniec używa dostępnego czasu klipu lub sceny.
3. Wybierz 360p do szybkiego renderu, 720p albo 1080p na krótszym boku oraz proporcje. Dostępne są układy Cinematic, Kinetic Typography, Documentary, Data Storytelling i Product Promo. Przejścia zachowują planowaną długość osi czasu.
4. Włącz lektora Windows lub podłącz nagranie jako warstwę lektora. Synchronizacja może wydłużyć scenę według pomiaru FFprobe. Napisy korzystają z SRT albo tekstu sceny i czasu narracji. Znaczniki słów umożliwiają podświetlanie.
5. Uruchom wykonanie. W **Rezultatach** pobierzesz zweryfikowane MP4, końcową oś czasu JSON oraz dostępne SRT i WAV. Podgląd 360p tworzy odtwarzalny plik. Przycisk **Symuluj** nadal sprawdza graf bez renderowania.

HyperFrames rysuje sceny z lokalnych plików. FFmpeg składa przejścia i miksuje narrację, muzykę i efekty, z głośnością, narastaniem, zanikaniem i opcjonalnym ściszaniem muzyki pod głosem. Klipy wideo są wprowadzane jako obraz, a dźwięk jest osobną warstwą. Napisy są wypalane w MP4 i dostępne również jako osobny SRT. Tekst i ustawienia nie mogą wprowadzać skryptów do renderera.

Cache MP4 scen w `studio-data/cache/reel-v3/` uwzględnia parametry, skróty użytych plików i wersje narzędzi. Montaż końcowy, audio oraz narracja systemowa są przeliczane przy kolejnym uruchomieniu. Produkcja deterministyczna korzysta z lokalnych narzędzi. Do testu 1080 × 1920 ustaw `$env:TEST_REEL="1"` na Windows z polskim głosem i konfiguracją HyperFrames opisaną niżej.

## Funkcje wprowadzone w 0.2.0

- Dashboard zawiera licznik projektów, wykonań i plików oraz generator propozycji. Codex lub Claude Code otrzymuje opis dopiero po potwierdzeniu kosztów. Generator przyjmuje rozgałęzienia, wyświetla kolejność, zależności, parametry, narzędzia, modele i przewidywane pliki. Wynik otwiera się w edytorze do akceptacji i ręcznej edycji. Bez odpowiedzi agenta nie ma propozycji.
- Projekty obsługują SQLite, import i eksport JSON. Edytor React Flow sprawdza cykle, połączenia i typy bloków. Symulacja nie wywołuje narzędzi.
- Historia przechowuje migawki, dziennik stanów, decyzje i wyniki pośrednie. Panel odświeża się co 1,5 s. Anulowanie zatrzymuje dalsze kroki i uruchamia zakończenie aktywnego procesu adaptera. Wznowienie korzysta z ostatnich zapisanych wyników lokalnych. Po restarcie przerwany proces ma status błędu, oczekujące decyzje pozostają w Historii, zgoda na zewnętrzne AI wygasa.
- Rezultaty pokazują także częściowe wyniki wykonań. Dostępne są TXT, WAV, PNG i MP4, pobranie pojedynczych plików, ZIP wszystkich wyników oraz ZIP wykonania z workflow.json i źródłami HyperFrames. Archiwum nie zawiera środowiska uruchomieniowego. Stare foldery MP4 z 0.1 bez zapisanych wykonań nie są indeksowane.
- Ustawienia pozwalają wybrać widok startowy w bieżącej przeglądarce.

## Uruchomienie na Windows (PowerShell)

Jeśli masz już środowisko `.venv` i zależności frontendu, uruchom `.\start.ps1`. Skrypt wykryje lokalne narzędzia i poda wspólny adres GUI i API. Użyj `.\start.ps1 -Port 8010`, aby wybrać inny port, `-SkipBuild` z istniejącym buildem lub `-Check`, aby sprawdzić konfigurację bez startu. Jeśli port jest zajęty, skrypt zgłosi konflikt.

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

W development uruchom backend oraz `npm.cmd run dev` w katalogu frontend. Używaj http://127.0.0.1:5173. Dla backendu na niestandardowym porcie ustaw `$env:STUDIO_API_PORT` na ten sam numer przed startem Vite.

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

## Lokalny ComfyUI

Uruchom własny ComfyUI i przejdź do **Integracje**. Studio sprawdza połączenie, lokalne checkpointy i urządzenie serwera. Domyślny adres to `http://127.0.0.1:8188`. Ustaw `STUDIO_COMFYUI_URL` przed startem backendu, jeśli serwer nasłuchuje na innym porcie loopback.

Dodaj **Text-to-Image** z palety i wybierz checkpoint, prompty, ziarno, rozdzielczość, kroki, CFG i sampler. Studio pobiera listę samplerów serwera, a starsze workflow zachowują Euler i CFG 7. Podgląd i pobranie PNG są dostępne w wynikach. Aby wykorzystać obraz w rolce, połącz port **Obraz** z blokiem **Produkcja rolki** i przypisz źródło do warstwy obrazu wybranej sceny. Dziennik pokazuje stan kolejki i wykonania. Nowsze serwery przyjmują anulowanie konkretnego zadania, a starsze pozwalają usunąć własne zadanie oczekujące. [Dokumentacja API ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes)

Identyczne żądania korzystają z lokalnego cache. Po zastąpieniu pliku checkpointu użyj nowej nazwy modelu, aby odróżnić wyniki.

Panel **Narzędzia i modele** odczytuje z ComfyUI checkpointy, modele dyfuzji, VAE, enkodery i LoRA. Katalog wiąże pliki z profilami Studio i przykładami ComfyUI tylko na podstawie znanych nazw. Szacowany VRAM odnosi się do wskazanego profilu. Rekomendacje wykorzystują wolny VRAM zgłoszony przez serwer. Workflow wideo Wan można otworzyć w ComfyUI. Katalog udostępnia odnośniki do źródeł i licencji. [SDXL Base](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) · [SDXL Turbo](https://huggingface.co/stabilityai/sdxl-turbo) · [Przykłady Wan 2.1](https://comfyanonymous.github.io/ComfyUI_examples/wan/)

### Generator scen storyboardu

Połącz port **JSON** bloku **Storyboard** z blokiem **Generator scen**. Możesz też zaimportować JSON w wersji 1. Tablica `scenes` zawiera wpisy z polami `id`, `text`, `visualPrompt` i `duration` w sekundach. Studio nada brakujące ID według kolejności. Ustaw wspólny styl, checkpoint i ziarno bazowe. Aby zachować własny obraz lub klip, przypisz jego blok w scenie (pole `mediaSource` w JSON) i podłącz go do Generatora scen.

Generator wykonuje lokalne zadania ComfyUI kolejno i używa cache dla każdej sceny. Podłącz jego **Oś czasu** oraz używane porty **Obraz** i **Wideo** do **Produkcji rolki**. Warstwy obrazu i wideo ustawione w Produkcji rolki mają pierwszeństwo. Podglądy i błędy są widoczne w edytorze i Historii. Polecenie **Generuj wybrane sceny** tworzy osobny wynik storyboardu z nowymi wariantami zaznaczonych scen i zachowuje pozostałe pliki.

### Image-to-Video

Połącz jeden artefakt **Obraz** z importu lub generatora, wybierz model i wpisz prompt ruchu. Studio obsługuje natywne szablony Wan 2.2 TI2V 5B FP16 oraz LTX-Video 2B 0.9.5. Menedżer modeli pokazuje wymagane pliki. Studio sprawdza ich dostępność w loaderach, potrzebne węzły i wolny VRAM zgłoszony przez ComfyUI. [Wan 2.2 w ComfyUI](https://docs.comfy.org/tutorials/video/wan/wan2_2) · [LTX-Video w ComfyUI](https://docs.comfy.org/tutorials/video/ltxv) · [Licencja LTX 2B 0.9.5](https://huggingface.co/Lightricks/LTX-Video/blob/main/ltx-video-2b-v0.9.5.license.txt)

Na GPU z 16 GB zacznij od presetu **Oszczędny VRAM** (512 × 320, 16 FPS, około 2 s). Szacunki VRAM nie są pomiarami na RTX 4060 Ti. Można zmienić rozdzielczość, czas, FPS, kroki, CFG, ziarno i siłę obrazu w LTX. Czas wyniku zależy od liczby klatek obsługiwanej przez wybrany model. Obraz i WebM pozostają w lokalnych katalogach ComfyUI. Studio koduje MP4 bez audio, weryfikuje je przez FFprobe i udostępnia podgląd, pobieranie oraz typowany port **Wideo**. W Produkcji rolki wybierz blok jako źródło warstwy wideo. Cache korzysta z bajtów obrazu, grafu i endpointu. Po podmianie wag pod tą samą nazwą wyczyść cache Image-to-Video.

### Text-to-Video

Wybierz Wan 2.2 TI2V 5B lub LTX-Video 2B 0.9.5 i wpisz prompt. Możesz też podłączyć port **Tekst** lub **JSON** ze storyboardu. Jeśli storyboard ma kilka scen, podaj ID sceny. Blok korzysta z jej promptu wizualnego lub opisu i czasu. Własny prompt i czas mają pierwszeństwo. Zakres czasu klipu to 1–5 s przed dopasowaniem do liczby klatek modelu. Blok korzysta z danych storyboardu bez wywoływania agenta. [Szablon Wan](https://github.com/Comfy-Org/workflow_templates/blob/main/templates/video_wan2_2_5B_ti2v.json) · [Szablon LTX](https://github.com/Comfy-Org/workflow_templates/blob/main/templates/ltxv_text_to_video.json)

Preset **Oszczędny VRAM**, sprawdzanie lokalnych modeli, wspólna kolejka i podgląd działają tak samo jak w Image-to-Video. Port **Wideo** przekazuje MP4 do warstwy w **Produkcji rolki**. Po podmianie wag pod tą samą nazwą wyczyść cache Text-to-Video.

### Smart Reel

W **Kreatorze filmów** wybierz **Fast** (SDXL i animacja proceduralna), **Quality** (SDXL i wybrane klipy LTX) albo **Premium** (SDXL i wybrane klipy Wan). **Zaplanuj Smart Reel** po zatwierdzeniu wysyła temat do agenta w jednym żądaniu. **Użyj wpisanych scen** korzysta z lokalnego szkicu. W edytorze można zmienić storyboard, prompty i czasy scen przed akceptacją.

Generator najpierw przygotowuje obrazy SDXL we wspólnym stylu, następnie generuje maksymalnie dwa wybrane klipy. Wykonuje zadania GPU kolejno i sprawdza wolny VRAM przed inferencją. Wagi są zwalniane przy zmianie modelu lub niedoborze pamięci, jeśli kolejka ComfyUI jest pusta. Trafienia w cache nie uruchamiają GPU. Klipy nakładają się na obrazy scen bez zmiany ich czasu. Po błędzie klipu Reel automatycznie animuje obraz proceduralnie, a generator pokazuje powód.

W **Smart Reel** wybierz **Lokalny LLM**, podaj adres HTTP na pętli zwrotnej (np. `http://127.0.0.1:1234/v1` dla LM Studio lub `http://127.0.0.1:8080/v1` dla llama.cpp), wykryj modele i wybierz jeden. Serwer musi obsługiwać `/v1/models` i `/v1/chat/completions` z trybem JSON. Budżet kontekstu jest sprawdzany konserwatywnie na podstawie bajtów UTF-8 promptu i limitu odpowiedzi. Wielkość okna modelu ustawiasz w serwerze. Studio zapisuje poprawne plany w lokalnym cache i nie przełącza dostawcy po błędzie.

Opcjonalna zgoda pozwala zwolnić użyty model przed kolejnym zadaniem ComfyUI w ciągu 30 minut. Wymaga rozpoznania aktywnej instancji [LM Studio](https://lmstudio.ai/docs/developer/rest/unload) lub modelu w [routerze llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md). Serwer bez obsługi zwalniania pozostaje dostępny do planowania.

### Token & Resource Manager

W **Ustawieniach** ustaw budżet bieżącego workflow. Formularze planowania mają własne limity. Puste pole oznacza brak limitu, a zero blokuje nowe wywołania. Budżet obowiązuje osobno dla każdego planowania i wykonania. Wznowienie korzysta z pozostałego budżetu tego samego wykonania. Trafienie w cache nie zużywa zapytania.

**Historia** pokazuje zużycie według projektu, wykonania i dostawcy. Tokeny raportowane przez dostawcę są oznaczone jako dokładne. Przy braku licznika Studio szacuje jeden token na trzy bajty UTF-8. Brak odpowiedzi pozostawia liczbę tokenów wyjściowych nieznaną. Limit tokenów jest kontrolą przed wywołaniem, a nie twardym limitem naliczania przez CLI. Lokalny planer dodatkowo rezerwuje skonfigurowany limit odpowiedzi.

Czas GPU oznacza czas ścienny zadań ComfyUI, renderu Blender na GPU i kodowania NVENC. Czasy mogą pokrywać się z czasem renderu. Oszczędności cache obejmują pominięte operacje i szacowane tokeny planera. Wznowienie nie uruchamia ponownie zakończonych agentów. Nowe zewnętrzne wywołania wymagają oddzielnej zgody.

### Visual Engine 1.0

W **Storyboardzie** otwórz **Animacja sceny**, wybierz jeden z ośmiu szablonów i dostosuj tempo ruchu, kamerę, nakładkę, typografię, paletę oraz przejście. W infografice możesz podać etykiety i wartości procentowe. Podgląd odtwarza zapętloną próbkę szablonu bez mediów, korzystając z tej samej kompozycji co HyperFrames.

Smart Reel ustawia wybór automatyczny. Studio wykorzystuje sugestię z istniejącego planu lub wybiera szablon lokalnie z treści sceny. Ręczny wybór ma pierwszeństwo. Przejście jest przypisane do wejścia sceny i zachowuje czas osi. Sceny z opcją **Ustawienia rolki** korzystają z dotychczasowego presetu Reel.

### HyperFrames Engine 2.0

W storyboardzie otwórz **Animacja sceny** i wybierz **Renderer sceny**. Tryb automatyczny Smart Reel wybiera 2.0 lokalnie dla scen z danymi, rozbudowaną typografią, ruchem graficznym, prezentacją produktu lub wyjaśnieniem. Pozostałe sceny korzystają z klasycznej kompozycji. Starsze workflow zachowują dotychczasowy wybór. W razie błędu renderu 2.0 Studio ponawia scenę w trybie klasycznym i zapisuje tę informację na osi.

**Warstwy i klatki kluczowe** pozwalają ustawić własne czasy, easing i ruch tła, tekstu, nakładki, słupków i licznika. Czasy są procentami okna warstwy. W pionie bezpieczna strefa domyślnie ogranicza tekst i napisy. Podgląd w storyboardzie pokazuje animację bez mediów. W **Rezultatach** klipy scen 2.0 z właściwymi mediami są dostępne osobno od pełnego MP4. Render wykorzystuje wyłącznie lokalne szablony i zweryfikowane artefakty, a niezmienione sceny są pobierane z cache.

W ustawieniach warstw można zmienić maskę tła, gradient, cień tekstu i siłę paralaksy. W podglądzie wybierz 9:16, 16:9 lub 1:1. Układ wykresu dostosowuje się do kadru. Czas sceny jest zachowany z dokładnością do klatki. Włączona synchronizacja z narracją może wydłużyć scenę.

FFmpeg jest dostępny ręcznie i uruchamia się automatycznie, gdy HyperFrames lub Chrome jest niedostępny albo oba tryby HyperFrames odrzucą scenę. Uproszczony klip zachowuje lokalne tła, podstawowy tekst, napisy i oś czasu. Efekty HTML/CSS wymagają HyperFrames.

### Remotion (opcjonalnie)

W storyboardzie lub kreatorze Smart Reel wybierz **Remotion**. Kompozycja React korzysta z tych samych szablonów, zegara, warstw i animacji Visual Engine. Przejścia pozostają częścią montażu rolki. Edytor pokazuje szkic animacji bez mediów, a po renderowaniu klip sceny jest dostępny w **Rezultatach**. Błąd lub brak Remotion przełącza scenę na HyperFrames, a następnie na uproszczony FFmpeg.

Panel **Integracje** wskazuje brakujące pakiety i narzędzia. Opcjonalny runtime wymaga lokalnego Node.js, Chrome oraz zgodnych wersji 4.x `remotion`, `@remotion/bundler` i `@remotion/renderer`, a także `react` i `react-dom`. Ustaw `STUDIO_REMOTION_ROOT`, aby wskazać katalog zawierający istniejący `node_modules`. Domyślnie Studio sprawdza `frontend`, a następnie `studio-data/remotion-*` i `studio-data/remotion`. Studio nie instaluje pakietów ani przeglądarki. [Dokumentacja Remotion](https://www.remotion.dev/docs/ssr) i [warunki licencji](https://www.remotion.dev/docs/license).

### Edytor osi czasu

W bloku **Produkcja rolki** kliknij **Otwórz oś czasu**. Wybierz scenę i dodaj klip na właściwej ścieżce. Przeciągnij środek klipu, aby go przesunąć, lub przeciągnij krawędź, aby go przyciąć. Głowicą ustawisz miejsce podziału. Przyciski kolejności ustalają porządek klipów na ścieżce. W ustawieniach klipu możesz podać czasy, wskazać plik, wpisać napis lub wyciszyć warstwę. Znaczniki podają czas rolki oraz sceny.

Podgląd odtwarza dostępne źródła i napisy w czasie ustawionym głowicą. Efekty szablonu, przejścia i końcowy miks są widoczne w wyrenderowanym klipie. Edycja zapisuje istniejące warstwy Reel. Zmiana wizualna odświeża cache tylko zmienionej sceny.

### Edytor sceny

Panel **Edytor sceny** na osi czasu zapisuje zmiany w Storyboardzie. Ustaw prompt i przypisane media, czas, tekst dla głosu systemowego, szablon, renderer i przejście. Pliki narracji oraz napisy edytujesz na ich ścieżkach. W ustawieniach klipu możesz dodać przesunięcie, skalę, obrót, krycie i klatki kluczowe. Te efekty obsługują HyperFrames i Remotion. FFmpeg pozostaje uproszczonym rendererem.

**Renderuj scenę** tworzy MP4 tylko dla wybranej sceny. Może użyć plików z ukończonego wykonania lub zaimportowanych mediów w nowym projekcie. **Regeneruj media sceny** wymaga wcześniejszego wykonania Generatora scen i potwierdzenia uruchomienia lokalnego ComfyUI. Pozostałe pliki są zachowane. Cofanie, ponawianie i przywracanie do 30 wersji sceny działa w bieżącej sesji edytora. Zapis projektu zachowuje bieżącą wersję.

### Blender 3D (opcjonalnie)

Wybierz **Blender 3D** w Smart Reel lub ustawieniach sceny. Automatyczny szablon korzysta z sugestii Visual Engine. Możesz też wybrać typografię, obracany model produktu z teksturą z pierwszego obrazu, wykres słupkowy lub animowane pierścienie. Dostępne są głębokość, liczba obrotów, kamera, próbki Cycles i klatki kluczowe tytułu. Podgląd edytora pokazuje szkic 2D. **Renderuj scenę** daje właściwy klip 3D.

Studio wykrywa Blender w PATH, typowych katalogach instalacji i przenośnym katalogu Windows w studio-data. Ścieżkę można ustawić przez `STUDIO_BLENDER_PATH`. Stały skrypt przyjmuje dane JSON. Cycles wybiera dostępne GPU lub CPU. Urządzenie zapisuje się na osi wynikowej. FFmpeg składa animację z tłem i napisami. W razie braku Blendera lub błędu renderu działają dotychczasowe tryby awaryjne. Zweryfikowano Blender 4.5.3 z OptiX na wykresie.

### Kontrola jakości

Po renderze Smart Reel lub Produkcji rolki **Kontrola jakości** pokazuje problemy według scen i pozwala przejść do odpowiedniego czasu na osi. Raport JSON jest dostępny w **Rezultatach**. Błędy brakujących źródeł i niespójnych czasów pojawiają się również przy przerwanym wykonaniu.

FFmpeg mierzy czarne klatki, nieruchome fragmenty scen z wideo i szczyty audio blisko 0 dBFS. Statyczny fragment wideo może być zamierzony. Kontrola tekstu szacuje przepełnienie i wyjście poza bezpieczną strefę na podstawie ustawień i osi. W Edytorze sceny można dopasować napisy lub ściszyć miks tej sceny. **Renderuj scenę** pozwala sprawdzić poprawkę z istniejącymi źródłami bez ponownego generowania rolek.

### Editorial Motion Graphics Reel

**Nowa rolka Editorial** (lub import `workflows/editorial-motion-reel-30s.json`) to potok 2D z siedmioma blokami: Temat → Creative Director → Lektor PL · Word Alignment (WhisperX) → Akceptacja głosu → Asset Resolver · Scene Composer → Audio Mixer · montaż · Quality Gate → MP4. Creative Director wysyła jedno zapytanie do Claude CLI (zgoda w bloku i w wykonaniu, odpowiedź w cache) i dostaje plan JSON: narrację, kompozycję, paletę, kamerę, przejście, warstwy z animacjami i wyróżnione słowa. Bez zgody w bloku Creative Director używa scen wpisanych w bloku (szablon ma 6 gotowych), a kompozycje powstają z deterministycznych szablonów. W Akceptacji głosu przycisk **Podpowiedz czasy słów** wypełnia Od i Do dla słów bez znacznika przerwą między sąsiednimi słowami. Sprawdź je odsłuchem przed zatwierdzeniem.

Style: Editorial Animation, Kinetic Typography, Animated Collage, Parallax, Motion Graphics, Animated Infographics i 3D w perspektywie CSS (Three.js nie jest zainstalowany). Wybór stylu jest na poziomie projektu i sceny. Warstwy: bloki, koła, pierścienie, linie, karty, słowa, liczniki, słupki, kropki i ikony z wbudowanej biblioteki wektorowej. Animacje: wejścia i wyjścia, maski, skala, obrót, flip 3D, ruch kamery z paralaksą, animowane liczby i stagger. Czasy animacji ustala się po nagraniu narracji, a kotwice i wyróżnienia biorą wyłącznie zaobserwowane czasy słów. Nagłówek, pas wyróżnień, pole grafiki i napisy mają osobne strefy, więc tekst się nie nakłada.

Rolka trwa dokładnie 30 s (720 klatek, 24 FPS, 1080 × 1920, H.264 + AAC). Za długą narrację syntezator raz przyspiesza (do 1,25×) bez ucinania. Gdy to nie wystarcza, krok kończy się prośbą o skrócenie tekstu. Muzyka i efekty (szum przejść, akcenty na wyróżnionych słowach) powstają lokalnie w FFmpeg, chyba że workflow ma własną muzykę. Mikser wycisza muzykę pod lektorem. Quality Gate blokuje eksport bez kompozycji, materiałów, narracji, muzyki, pełnej synchronizacji słów lub 720 klatek. Po renderze FFprobe sprawdza wynik i usuwa niezgodny plik. Raport trafia do `quality-report.json` (`editorial`).

Lektor szablonu to **Canora Polish** (głos Jakub, opis niżej). **XTTS v2** (głos studyjny Claribel Dervla) pozostaje do wyboru. XTTS jest uczony na polskim i z wbudowanymi głosami poprawnie wymawia polskie znaki: w teście Whisper 19–20 z 22 słów, wobec 15 dla Piper i 1–3 dla Chatterbox. Chatterbox rozkłada znaki tokenizerem NFKD i źle je czyta. Syntetyczny wzorzec głosu z Piper psuje wymowę także w XTTS, dlatego adapter używa wbudowanych głosów. Środowisko instaluje się osobno w `studio-data/xtts-v2` (coqui-tts 0.29, torch 2.6 CUDA, wagi `coqui/XTTS-v2` na wersji `6c2b0d7` z sumami SHA-256 w `verified.json`). Licencja Coqui Public Model License pozwala tylko na użytek niekomercyjny modelu i nagrań. Instalację blokuje globalny `C:\ProgramData\pip\pip.ini` z indeksem NVIDIA, więc pip uruchamia się z `PIP_CONFIG_FILE=NUL`. Chatterbox zachowuje opcję **Akcent: Polski wzorzec** (wzorzec z Piper Darkman, CFG 0,3).

Lektor **Canora Polish** (głosy Jakub i Zofia) to polski model Kokoro-82M od empiriolabsai na licencji Apache 2.0, także do użytku komercyjnego. Działa na CPU przez ONNX Runtime (ok. 12 s na rolkę) w `studio-data/canora-pl`: przypięta rewizja `63cffee`, sumy SHA-256 w `verified.json`, `onnxruntime` 1.22.1 oraz program espeak-ng 1.52.0 rozpakowany z oficjalnego MSI (`msiexec /a`, bez instalacji w systemie). W teście Whisper ma 18–19 z 22 słów z polskimi znakami. Gdy narracja jest za długa, rolka przyspiesza najwyżej dwa razy, do 1,25×, bo silniki przyspieszają mniej, niż wynika z tempa.

## Ograniczenia

- Renderery wideo nie korzystają jeszcze z osi czasu storyboardu. HyperFrames dzieli czas po równo. Zaimportowane obrazy i audio można przekazać i pobrać, a Montaż łączy tylko wideo. Kopie zaimportowanych plików nie są automatycznie usuwane. Eksport JSON nie zawiera mediów.

- Blok pliku wczytuje TXT UTF-8 do grafu. Montaż łączy teksty lub 2–8 bezpośrednio podłączonych klipów w kolejności połączeń do MP4 1280 × 720, 30 fps. Eksport tworzy TXT albo dokument HTML z podglądem. Warunek sprawdza zawartość tekstu, pomija zależne bloki przy braku dopasowania. PNG to plansza tekstowa, WAV to melodia syntetyczna. Brak importu PDF, generowania AI scen, natywnego 3D.
- Whisper wymaga CLI, lokalnego base.pt w ~/.cache/whisper i bezpośrednio podłączonego audio lub filmu z dźwiękiem. Nie potwierdzono transkrypcji ani działania z zalogowanym Claude Code lub Codex. Gemini, Remotion, Blender i mcp-video mają tylko wykrywanie, bez produkcyjnego wykonania.
- Diagnostyka odczytuje pamięć i GPU z Windows, nazwy z wybranych lokalnych katalogów skilli, wtyczek, modeli Whisper oraz globalnych konfiguracji MCP Claude i Codex. Nie sprawdza aktywacji ani autoryzacji. Kontrola wersji uruchamia lokalne CLI po zgodzie. Pobieranie obejmuje wyłącznie archiwum npm HyperFrames 0.10.51, sprawdza rozmiar, SHA-512 i deklarację licencji. Brak automatycznej instalacji zależności, aktualizacji i rollbacku. Testowano weryfikację z lokalnej kopii, bez pobierania.
- Jeden proces serwera. Historia jest ładowana do pamięci, bez paginacji i retencji. Dziennik dotyczy zmian statusów etapów, bez strumienia stdout. Przed ponowieniem sprawdź miejsce na dysku.

### Pozostałe ograniczenia

| Obszar | Brakująca funkcja lub weryfikacja |
| --- | --- |
| Rezultaty i edytor | Import dokumentów PDF. Przenoszenie projektu z ponownym powiązaniem załączników. |
| Produkcja filmowa | Sceny AI i modelowane 3D. Przełączalna ścieżka napisów wewnątrz MP4. Cache narracji systemowej. |
| Agenci i integracje | Próby z rzeczywistym kontem Claude Code i Codex oraz z lokalnymi modelami Whisper i ComfyUI. Adaptery wykonawcze Gemini, Remotion, Blender i MCP Video. |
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
