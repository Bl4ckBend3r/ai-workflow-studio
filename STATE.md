# STATE – Reel Production Engine 0.3

Bloki HyperFrames (kind `block`, 6 prymitywów, [ANIMATIONS.md](docs/ANIMATIONS.md)) w szablonie Code Driven; render HF sprawdzony per blok, pełna rolka niewyrenderowana. Code Driven Reels · „Nowa rolka Code Driven” ([REELS_ENGINE.md](docs/REELS_ENGINE.md)): 5 stylów, 11 komponentów, 9 efektów, 30 FPS i stała długość (`voice.fit`), cache Canora. Demo `studio-data/runs/789f218503fe44e684547a8104c58f42/edit2d/video.mp4`: Dark Red, 1080×1920, 30 FPS, 900 klatek, 30,000 s, H.264+AAC, 0 wywołań LLM, lektor 6/6 z cache, QC 0 uwag. Zmiana `code_video.py` unieważnia cache scen.

Code-Based Video · „Nowa rolka kodowa”. [Architektura i komponenty](docs/CODE_VIDEO.md). Tryb ręczny lub pojedynczy lokalny plan JSON. HyperFrames, zgodność z interfejsem Remotion, cache planu, Piper i scen. Podgląd, import obrazu oraz wybór pięciu komponentów w edytorze. Historia pokazuje zapytania LLM, tokeny i trafienia cache.

Demonstracja `studio-data/code-demo/runs/8d3a851193ce41a38a5295e32484066c/edit2d/video.mp4` · sześć scen HyperFrames, zatwierdzony Darkman z cache (6/6), WhisperX 39/39, FFmpeg H.264 + AAC, 30 s, 1080 × 1920, 720 klatek. Bez zapytań LLM i bez uwag QC. Ponowny render sceny 1 trafił w cache. 29 testów Python, 1 JS i build przeszły. Opcjonalny planer i Remotion dla nowych komponentów bez próby na żywo. Przegląd: statystyki akceptują „45%” i „17,5”; odcisk scen kodowych łączy illustration.py i code_video.py. Do demonstracji wybrano lokalną ilustrację pszczoły i przykładowy przebieg dwóch etapów 50/100%, nie dane z pomiaru.

Lektor Canora Polish (`backend/canora.py`, env `studio-data/canora-pl`, Apache 2.0) jest lektorem szablonu (Jakub); XTTS do wyboru. Editorial Motion Graphics Reel · `backend/editorial.py`, szablon `frontend/src/editorialReel.mjs`, `workflows/editorial-motion-reel-30s.json`. XTTS v2: `backend/xtts.py`, env `studio-data/xtts-v2`. Próba OK (XTTS): `studio-data/runs/dbc336d2e23446788a6ef9487a6cca8b/montage/video.mp4` · 720 klatek, 1080×1920, H.264+AAC, 30 s, −15,9 LUFS, Quality Gate passed. Akceptacja wysłana przez API na polecenie użytkownika. Snyk niezalogowany. Testy portów w test_artifacts padają też na HEAD.
Workery lektorów (Canora, XTTS, Chatterbox) czytają stdin jako UTF-8: `-I` ignoruje PYTHONUTF8, a „Ł” psuło espeak-ng. Komponenty kodowe mają `theme: navy|dark` (ciemne tło z siatką).

WhisperX PL · zainstalowano izolowany moduł wyrównywania 3.3.4 w `studio-data/whisperx-pl`. Zweryfikowano 1 316 390 704 B pobranych plików. Użyto lokalnych pakietów PyTorch 2.6.0 CUDA 12.6 i Transformers 5.2.0 zgodnych z posiadanym tokenizerem. Sceny 3–5 Darkmana · pokrycie 4/7, 5/6, 4/7 → 7/7, 6/6, 7/7 na CUDA i CPU. Z cache potwierdzono poprawkę dekodowania UTF-8, krótkiego „z” (0,669–0,710 s) i ograniczenie ostatniej ramki CTC do rzeczywistej długości WAV. Bez ręcznych czasów. 

Darkman i WhisperX są domyślne w nowym szablonie 2D. Montaż `studio-data/polish-check/reel-validation/final/video.mp4` wykorzystał sześć istniejących klipów, zatwierdzone nagrania i wcześniejsze czasy Whisper dla scen 1, 2 i 6. Sprawdzono 39/39 znaczników i 39 zdarzeń karaoke. FFprobe · 1080 × 1920, 720 klatek, H.264 i AAC po 30 s. 23 testy Python, 1 JS i build przeszły. Bez ponownej syntezy i renderowania animacji.

Opcjonalny adapter WhisperX PL · wybór w bloku lektora, cache po nagraniu i tekście, język sprawdzany przez Whisper base, ręczne korekty nierozstrzygniętych słów z kontrolą ciszy i granic. Domyślne rozpoznawanie Whisper zachowane. 22 testy celowane i build przeszły. Instalacja oraz próba na scenach 3–5 oczekują na zgodę. Plan obejmuje [WhisperX 3.3.4](https://pypi.org/project/whisperx/3.3.4/) BSD-2-Clause i zależności wyrównywania 54 290 388 B, [wav2vec2 PL](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-polish/tree/6b1cea36bd8bc5f65ec8081667cd9c0207d51970) Apache-2.0 1 262 100 316 B oraz lokalne kopie PyTorch 2.6.0 CUDA 12.6. Bez zmian nagrań i animacji.

Darkman · diagnoza i walidacja bez renderu. eSpeak PL rozróżnia „pszczołę” (pʃtʃˈɔwɛ) i „pszczoła” (pʃtʃˈɔwa). Na tym samym nagraniu Whisper z kontekstem scenariusza uzyskał 5/5, a w transkrypcji ciągłej również rozpoznał „pszczołę”. Wskazuje to na błąd rozpoznania. Pierwszej kwestii nie regenerowano. Ponowne dopasowanie wymaga niezależnie rozpoznanych słów, nakładających się przedziałów oraz prawidłowych czasów i pewności. Zachowano pierwotną transkrypcję. Analiza końcówki odrzuca znaczniki zerowe.

Weryfikacja sześciu scen na Darkmanie · 5/5, 6/6, 4/7, 5/6, 4/7, 8/8. Powtórzono tylko sceny 3–5 w spokojnym stylu, bez rozciągania. Nadal brak pełnego dopasowania, m.in. „z pręcików”, „pszczoła”, „znamię”. Transkrypcja ciągła łączy „z pręcików” w „spręcików”, więc brakuje samodzielnego czasu dla „z”. Walidacja zablokowała eksport i zmianę presetu domyślnego. Zachowano animacje i cache. 19 testów celowanych przeszło.

Kontrola PL · 24/39 to wynik negatywny. Whisper base CUDA wykrył polski w 6/6 poprzednich nagrań przed wymuszeniem języka (0,735–1,000). Chatterbox Multilingual V3, `t3_mtl23ls_v3.safetensors`, głos `conds.pt`, token `[pl]` 717. Sprawdzono SHA-256. Dwie identyczne kwestie · calm 7/11, natural 5/11. Rozbieżności sugerują problemy z wymową lub rozpoznawaniem. Wzorzec głosu wymaga zgody i weryfikacji języka.

Zatwierdzono pobranie [Piper Darkman medium](https://huggingface.co/rhasspy/piper-voices/tree/main/pl/pl_PL/darkman/medium) MIT, dane CC0, 63 228 117 B. Zweryfikowano SHA-256 i identyfikator Git konfiguracji. Próbki `studio-data/polish-check/darkman/narration` · pierwsza 4/5 („pszczoła” zamiast „pszczołę”), druga 6/6, zatwierdzona przez użytkownika. Domyślnego głosu nie zmieniono.

Odsłuch i akceptacja wymagane przez GUI i API. Weryfikacja języka, dokładnego dopasowania słów, dodatkowych wypowiedzi, niepewnych znaczników i granic czasowych przed renderem. Rozbieżności zapisywane jako podejrzenie, bez wymyślonych czasów. 18 testów Python, 1 JS i build przeszły. Bez nowego renderu i zmian animacji.

2D Animation Studio · nowe projekty używają zatwierdzonego Chatterbox PL „Ekspresyjny”, naturalnego tempa i żółtego karaoke. Zachowano wybór Windows w istniejących projektach. Sześć scen zapylania, ruch wiązany z rozpoznanym słowem, przy braku znacznika stosowana jest animacja względna. Cache uwzględnia czas akcji. Próbka `studio-data/animation-30/runs/b1e1a4f3871b4478986183ec8e0041c3/edit2d/video.mp4` · 1080 × 1920, 720 klatek, 30 s H.264 i AAC. HyperFrames i Remotion, bez planera. Po oględzinach zmieniono pierwsze przenikanie na cięcie do zbliżenia, bez ponownego renderu.

QC techniczne bez uwag. W 24/39 słów potwierdzono znaczniki bez nakładania. Cztery z sześciu akcji zsynchronizowano ze słowami. Dwa odczyty Whisper wskazują problemy m.in. z „nektar”, „słupka” i „zapylanie”. Wymowa wymaga odsłuchu. 15 testów Python, 1 JS i build przeszły.

2D Animation Studio · Chatterbox PL. Presety ekspresji, pauz i wymowy w pamięci przeglądarki. Obcinanie tylko nadmiarowej ciszy po frazach z zapasem 180 ms, bez rozciągania. Trzy próbki z identycznym tekstem, ziarnem 42 i pauzą 250 ms w `studio-data/chatterbox-v3/prosody/<styl>/narration/scene-00.wav`. Whisper CUDA · calm 3,99 s (9/9), natural 4,38 s (8/9), expressive 4,69 s (7/9). To pokrycie czasowe, nie ocena wymowy. Rozbieżności obejmują „pyłek”, „zapylanie” i dodatkowe „TM”. Odsłuch potrzebny do oceny wymowy.

Porównanie z tekstem przed akceptacją głosu. Ponowne rozpoznanie końcówki z kontekstem i cache. W poprzednim nagraniu odzyskano „zapylanie” 3,74–4,22 s. Brak sygnału na końcu odróżniany od nierozstrzygniętego rozpoznania. Brak potwierdzonego czasu oznacza brak podświetlenia. Zweryfikowano kolejność i granice znaczników. 17 testów Python, 1 JS i build przeszły. Bez nowego renderu i zmian animacji.

2D Animation Studio · opcjonalny Chatterbox Multilingual V3 PL w `studio-data/chatterbox-v3`. Windows pozostaje domyślny. Chatterbox 0.1.7 MIT, [źródło ab55923](https://github.com/resemble-ai/chatterbox/tree/ab55923c27757c90cfcc407baa57dc25a7d25217), [model MIT](https://huggingface.co/ResembleAI/chatterbox/tree/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18). Zweryfikowano 3 208 951 924 B modeli (SHA-256 LFS i identyfikatory Git) oraz pakiety CUDA 12.6 PyTorch 2.6.0 i torchaudio. Izolowane środowisko Python 3.12. Zależności Windows obejmują soundfile 0.13.1 i setuptools 80.9.0 dla Perth. Tryby ekspresji, pauzy i opcjonalny wzorzec WAV 3–30 s wymagający zgody. Bez rozciągania i zastępczego głosu. Wzorzec nie był testowany na żywo.

Trzy próbki w `auditions/narration` · 2,08 / 3,72 / 4,77 s, 62,2 s generowania i 3,51 GB zarezerwowanego VRAM na RTX 4060 Ti. Whisper base CUDA z czasami słów. Tekst zachowuje polską pisownię. Ostatnie słowo trzeciej próbki pominięte przez Whisper pozostaje białe. Podgląd `preview/video.mp4` 4,25 s wykorzystuje istniejący klip Remotion i nową narrację. Sprawdzono cztery klatki, w tym pauzę bez podświetlenia. Montaż i podgląd używają tych samych zdarzeń ASS, z cache czasów zatwierdzonych nagrań. Zmiana kolorów nie zmienia klucza ilustracji. 21 testów Python, 1 JS, build przeszły. Pominięto opcjonalny NVENC. Bez pełnego renderu i bez zmiany domyślnego głosu.

2D Animation Studio · „Nowa animacja 2D” w edytorze. Osobny graf z tematem, scenariuszem ręcznym lub pojedynczym planem lokalnym, odsłuchem, akceptacją, storyboardem, montażem i MP4. Domyślnie Windows. Można wybrać lokalny TTS, Piper, MMS albo zaimportować narrację z czasami cięć. Bez rozciągania i generowania wideo. Sześć stylów, animowane postacie, wykresy i tekst, edycja ujęć oraz regeneracja ruchu przez zmianę wariantu sceny. Brak obu silników przerywa produkcję.

Próba `studio-data/animation-test/runs/e83acd49c75e4294a67dfe1be4c05be5/edit2d/video.mp4` · trzy sceny zapylania, zatwierdzone nagrania Windows, HyperFrames i Remotion. Po inspekcji klatek poprawiono w szablonie położenie pszczoły i ciągłość koloru kwiatu. Złożono istniejące klipy po poprawce zaokrąglania, bez ponownego renderowania scen. FFprobe 1080 × 1920, 360 klatek, H.264 i AAC po 15 s, QC bez uwag. 8 testów Python, 6 JS i build przeszły. Na żywo sprawdzono Flat Design przez backend. Darkman i MMS niedostępne. GUI, lokalny planer i pozostałe style bez próby na żywo. Biblioteka ilustracji obejmuje zapylanie, trasę, typografię i wykresy.

Cinematic Director 1.0. Smart Reel planuje ujęcia z istniejącego storyboardu. Opcjonalne `direction` zawiera profil i 1–8 ujęć z wagą czasu, kadrem, ruchem, punktem zainteresowania, silnikiem, przejściem oraz odniesieniami do lokalnego tła i pierwszego planu. Edytor scen pozwala zmieniać te ustawienia. Narracja, napisy i QC pozostają na osi sceny. Cache uwzględnia parametry ujęcia i zawartość źródeł. Bez dodatkowych wywołań LLM. Stare projekty bez `direction` zachowują dotychczasowe renderowanie.

Porównanie na istniejących obrazach SDXL i nagraniach lektora z jesiennej rolki. `studio-data/auto30/runs/director-sample/reel/video.mp4` zawiera pięć ujęć w dwóch scenach, HyperFrames i Remotion, 720 × 1280, 240 klatek przy 24 FPS, H.264 i AAC po 10 s. QC bez uwag. W ocenie klatek czytelne napisy i spójna kolorystyka, ale makro było zbyt miękkie. Po próbce zmniejszono skalę osobnego zdjęcia makro z 2,1 do 1,12. Bez drugiego renderu. 19 testów Python, 4 JS i build przeszły. Blender i nowe źródła wideo bez próby na żywo. Spójność postaci zależy od wspólnego materiału referencyjnego.

Scene Composition Engine 2.0. Visual Engine rozpoznaje etapy obiegu wody, kiełkowanie i dane wykresu. Sceny korzystają z lokalnych warstw krajobrazu, ruchu kamery, animacji obiektów i opcjonalnego obserwatora. W edytorze można wybrać proces, światło, pierwszy plan i postać. HyperFrames i Remotion korzystają z tego samego zegara kompozycji. Blender dostał wariant krajobrazu z bryłami wody i chmur. Wersji 3D nie renderowano.

Jedna sekwencja `studio-data/water-cycle/runs/cycle/reel/video.mp4`, 720 × 1280, 24 FPS, 240 klatek, 10 s obrazu i dźwięku. Cztery ujęcia z polskim lektorem i napisami. HyperFrames i Remotion miały różne podstawy czasu (1/12288 i 1/90000). Poprawiono montaż mieszanych klipów przez normalizację znaczników czasu i złożono te same cztery klipy bez ponownego renderowania scen. QC bez uwag. Po ocenie klatek poprawiono w szablonie położenie strzałek parowania, rozbryzgi deszczu i ujście rzeki. Próbka zachowuje pierwotne ujęcia. 16 testów celowanych i build przeszły.

Lektor PL. Smart Reel używa naturalnego czasu WAV, a starsze fitSpeech wydłuża scenę tylko przy zbyt długiej wypowiedzi. Usunięto wymuszone atempo do wypełnienia ujęcia. Próbki 10 s to fragmenty WAV, krótsze nagrania dopełnia cisza. Słownik wymowy skrótów można nadpisać. Podział napisów preferuje pauzy składniowe i chroni „się” oraz przyimki. Próba Gosi na trzech zdaniach dała 2,403/2,519/5,016 s mowy i 2,667/2,792/5,042 s scen przy 24 FPS. Granice napisów zgodne z WAV do 1 ms. Naturalność wymaga odsłuchu.

Modele lokalne. Piper 2023.11.14-2 (MIT) z Gosia medium, CPU, 63 228 115 B wag i konfiguracji, już dostępny. Darkman medium, CPU, 63 228 117 B. Karty Piper podają CC0 dla zbiorów treningowych. MMS-TTS Polish (CC BY-NC 4.0, niekomercyjny) 145 236 141 B z tokenizerem, PyTorch, Transformers VITS i safetensors, CUDA z rezerwą CPU. Sprawdzono import VITS oraz RTX 4060 Ti w lokalnym środowisku ComfyUI. Ścieżki modeli `studio-data/piper-pl` i `studio-data/mms-tts-pol`. Źródła [Gosia](https://huggingface.co/rhasspy/piper-voices/raw/main/pl/pl_PL/gosia/medium/MODEL_CARD), [Darkman](https://huggingface.co/rhasspy/piper-voices/raw/main/pl/pl_PL/darkman/medium/MODEL_CARD), [MMS Polish](https://huggingface.co/facebook/mms-tts-pol).

Smart Reel 2.0. Domyślna produkcja hybrydowa i tryb każdej sceny są niezależne od Fast, Quality i Premium. Zachowano pojedyncze planowanie lokalne oraz cache. Nowe sceny mogą wykorzystywać rysowane obiekty 2D i tablicę w HyperFrames, siatki Blender, klipy T2V ComfyUI, animacje Remotion, komiks z obrazem albo lokalny film z montażem FFmpeg. Własne i licencjonowane pliki importuje się bez pobierania z serwisów stockowych. Opis licencji jest deklaracją użytkownika. Przy braku odpowiedniego motywu 2D i tablica wykorzystują tekst. 3D wymaga obsługiwanego obiektu, danych lub obrazu produktu. W przypadku krótkiego klipu FFmpeg może zatrzymać ostatnią klatkę.

Piper w starszej próbce wydłużał ok. 22,8 s nagrań do 28,4 s przez atempo 0,8. Nowy tryb używa długości nagrań, pauz oraz zaokrąglenia do klatek. Czas filmu jest celem planowania. Do wyboru są styl mowy Piper i lokalne API TTS zgodne z OpenAI, wyłącznie 127.0.0.1. Alternatywny serwer sprawdzono na symulowanym HTTP. Dodano dopasowanie kadru na cięciu i podświetlanie słów według znaczników mowy.

Podgląd `studio-data/mode-preview/runs/preview/reel/video.mp4` obejmował tablicę, 2D i Motion Design bez obrazów AI. Piper, HyperFrames i Remotion, 119 klatek, 4,958 s, trzy ujęcia 1,583/1,458/1,917 s. Po obejrzeniu klatek zastąpiono strzałki między słowami animacją przepływu wody w krótkim podglądzie `studio-data/mode-preview/runs/preview/river/video.mp4`. QC bez uwag. Pozostałe tryby bez nowego renderu. 22 testy Python, 3 JS i build przeszły.

Smart Reel · montaż redakcyjny. Domyślna produkcja wybiera lokalny Piper Gosia dla polskiego, z opcją Windows. Głos, próbka, tempo, pauzy i słownik wymowy w kreatorze. Piper 2023.11.14-2 i Gosia medium w ignorowanym `studio-data/piper-pl`. Zweryfikowano rozmiary, SHA-256 modelu i identyfikator konfiguracji. W kopii roboczej konfiguracji pominięto pięć wieloznakowych fonemów nieobsługiwanych przez Windows Piper. Próbki Pauliny i Gosi sprawdzono lokalnym Whisper. Obie zawierały błędy transkrypcji terminów, więc napisy zachowują oryginalną pisownię. Naturalności nie oceniono odsłuchem.

Zachowano jesienny storyboard i sześć obrazów SDXL. Po krótkich podglądach poprawiono ziarnistość materiału liścia 3D. Jeden końcowy render `studio-data/auto30/autumn-edit/final/video.mp4`, bez dodatkowych wywołań LLM. HyperFrames i Blender, 30 s, 720 × 1280, 720 klatek, H.264/AAC, −16 LUFS, szczyt −3,9 dBFS. Długości ujęć wyznaczono według nagrań, 12 fragmentów SRT z granicami dopasowanymi przez Whisper. Animowane napisy nakładane po przejściach. Próbka głosu z API zwróciła WAV 22050 Hz. 10 testów Python, 2 JS i build przeszły.

Technicznie QC bez uwag. Ocena klatek osobno. Makro klonu, zmiana pigmentu na modelu 3D, żółte brzozy i czerwony liść z rosą ilustrują wyjaśnienie. Ujęcie lasu z zamgloną ścieżką słabiej pokazuje oszczędzanie wody, a iglaste drzewa w finale osłabiają ciągłość. Model liścia jest ilustracją, nie symulacją biologiczną.

Automatyczny Smart Reel. Kreator filmów → Utwórz rolkę MP4. Domyślna ścieżka lokalna planuje, normalizuje JSON i uruchamia cztery bloki, bez ręcznego zatwierdzania scen. Bielik otrzymuje schemat ze stałą liczbą scen. Aktywne duplikaty grafu współdzielą wykonanie. Obrazy są dekodowane i sprawdzane pod kątem pustych lub powtarzanych kadrów. Dwie dodatkowe próby z innym seedem. Ręczne projekty zachowują akceptację.

Test GUI „Dlaczego liście jesienią zmieniają kolor?”. Pierwsze wywołanie Bielika odrzucono z powodu formatu scen. Po poprawce jedno wywołanie (1263/350 tokenów) dało sześć ujęć. Bez zewnętrznych usług i ręcznych zmian storyboardu. W trakcie testów poprawiono nazwę grafu, anulowano zdublowane wykonanie i wznowiono po konflikcie kolejki ComfyUI. Ostateczne kliknięcie użyło planu i pięciu obrazów z cache. Zabezpieczenie przed duplikatami sprawdzono testem jednostkowym.

Wynik lokalny `studio-data/auto30/runs/527926b0926d4ac7b0e632b57193da5f/reel3/video.mp4`. 30 s, 720 × 1280, 720 klatek, H.264/AAC. Zweryfikowano wszystkie ujęcia, synchronizację SRT do 2 ms i identyczność pobranego pliku. QC bez ostrzeżeń. 17 testów Python, 2 testy JS i build przeszły.

Smart Reel. Kreator domyślnie proponuje 30 s, 9:16, Fast, lokalnego Bielika i polski głos. Temat, czas, język i styl trafiają do jednego planu JSON. Przed akceptacją można edytować wypowiedzi, ujęcia i usunąć wykresy. Domyślny montaż używa SDXL, ruchu kamery, przejść, grafiki i wykresów Blender, gdy plan zawiera dane liczbowe. Import muzyki i efektu używa istniejących portów audio. FFprobe mierzy głos, a FFmpeg dopasowuje tempo bez ucinania wypowiedzi. Zbyt długi tekst wymaga skrócenia.

Końcowy plik lokalny `studio-data/education30/final/video.mp4` powstał po poprawce tylko sceny 2, z pięciu zachowanych klipów i tej samej ścieżki głosu. FFprobe potwierdził 30 s obrazu i dźwięku, 720 × 1280, 720 klatek, H.264/AAC. Wszystkie sześć wypowiedzi ma korelację z WAV ≥0,99998 przy zerowym przesunięciu. Granice napisów zgodne z nagraniami do 2 ms. QC bez ostrzeżeń. Na klatkach końcowych wykres i napisy są rozdzielone.

Zarządzany Bielik uruchamia się na 127.0.0.1:8080 wyłącznie przy braku planu w cache. Studio zamyka tylko własny proces. Filtr klipów I2V sprawdza dekodowanie, liczbę klatek, puste lub powtarzane klatki i odchylenie od obrazu źródłowego. Odrzucił obie wadliwe próbki LTX i Wan z poprzedniego porównania. To heurystyka dla subtelnego ruchu, może odrzucić poprawny klip z dużą zmianą kadru.

Próbka o wodzie na Ziemi. Jedno wywołanie Bielika (1382 tokeny wejściowe, 979 wyjściowych). Plan wymagał skrócenia narracji, usunięcia powtórzonych wykresów i dopracowania opisów ujęć. Sześć obrazów SDXL, polski lektor, animacja HyperFrames i wykres Blender. Obejrzano ujęcia od kropli przez ocean, rzekę, instalację odsalania i lodowiec po szklankę wody. Po wykryciu kolizji napisów z wykresem podniesiono słupki i legendę oraz włączono odszumianie. 19 testów Python, test JS i build przeszły. Import audio sprawdzono na poziomie konfiguracji, próbka zawiera wyłącznie głos.

Porównanie Smart Reel na RTX 4060 Ti 16 GB. Jeden zapisany plan Bielika o niebieskim niebie, trzy sceny po 5 s i wspólny opis ruchu w pierwszej. Trzy obrazy SDXL i polski lektor przygotowane raz. Quality i Premium trafiły w cache wszystkich obrazów i dwóch scen. Poniżej czasy etapów w kolejności wykonania, bez wspólnej syntezy głosu. Szczyt VRAM całej karty podczas generowania mediów, próbkowanie co 250 ms. Przed renderowaniem zwolniono wagi ComfyUI.

| Preset | Media | Render z QC | VRAM | Pierwsza scena |
|---|---:|---:|---:|---|
| Fast | 38,11 s | 72,31 s | 10 554 MiB | Ostry obraz i spokojny ruch kamery |
| Quality | 19,73 s | 28,08 s | 15 662 MiB | LTX rozmył obraz i zgubił postać |
| Premium | 25,02 s | 30,17 s | 15 865 MiB | Wan wytworzył kolorowe bloki już w źródłowym klipie |

W tej próbce Fast najlepiej zachował kompozycję. Oba klipy I2V trwały 2,0625 s, po czym nastąpił wyraźny powrót do obrazu SDXL. Średnia bezwzględna różnica jasności kolejnych klatek w pierwszych 2 s (90 × 160, skala 0–255) wyniosła odpowiednio 0,62, 2,27 i 5,45. FFprobe potwierdził 720 × 1280, 360 klatek, 24 FPS i 15 s obrazu oraz dźwięku. Identyczny dekodowany głos we wszystkich próbkach, korelacja z WAV ≥0,99998 przy zerowym przesunięciu. Granice SRT zgodne z głosem do 2 ms.

QC zgłosił zero ostrzeżeń i błędów mimo artefaktów oraz nakładania się tytułu na napisy. Poprawiono wykrywanie pełnego tytułu w dłuższej wypowiedzi przy smartCaptions. Dwa testy kompozycji przeszły. Próbki zachowano sprzed poprawki, bez kolejnego renderu.

Integracje. Backend 0.3.0 na porcie 8000 zwracał starszy format bez `ready`. Panel obsługuje oba formaty, rozróżnia stany i zwija ścieżki. TestClient wykrył gotowe Blender i Remotion 4.0.550 oraz lokalne llama.cpp b13689 i Bielika z poprzednim testem, obecnie offline. Nowa diagnostyka wymaga restartu backendu. 16 testów Python, test JS i build przeszły.

Gałąź `feature/video-workflow`. Nowy blok Produkcja rolki korzysta z typowanych portów, artefaktów i osi czasu storyboardu. Starsze grafy zachowują dotychczasowe silniki. Można przypisać obraz, wideo, tekst, lektora, muzykę, efekty, SRT i znaczniki słów do konkretnych scen.

HyperFrames renderuje pięć presetów z ruchem kamery i animacją tekstu. FFmpeg składa przejścia, miksuje audio i publikuje MP4. FFprobe mierzy narrację i sprawdza plik wynikowy. Dostępne są 360p, 720p i 1080p oraz 9:16, 16:9 i 1:1. Cache działa na poziomie wyrenderowanych scen. Narracja systemowa i montaż końcowy są przeliczane ponownie.

Walidacja na Windows obejmowała 49 testów, kompilację Vite, render HyperFrames 1080 × 1920 z obrazem, wideo, polskim lektorem, muzyką i SRT, kontrolę FFprobe, porównanie klatek oraz ponowne użycie jednej niezmienionej sceny. W przeglądarce wykonano podgląd 360 × 640 i pobrano MP4. Produkcja deterministyczna korzystała wyłącznie z narzędzi lokalnych.

Whisper z rzeczywistym modelem nadal jest niezweryfikowany. Napisy trafiają do obrazu i osobnego SRT. Dźwięk źródłowy klipu należy dodać jako osobną warstwę. Graf Graphify code-only i pliki testowe są lokalne.

Akceleracja GPU. **Narzędzia i modele** sprawdzają CUDA, wolny VRAM, FP16 i rzeczywiste kodowanie NVENC. Whisper obsługuje Auto, CPU i GPU. Zapisane bloki bez wyboru używają CPU, a Auto może ponowić na CPU. Reel opcjonalnie koduje końcowy MP4 przez NVENC z rezerwą libx264. Test sprzętowy NVENC na RTX 4060 Ti przeszedł.

ComfyUI. Przywrócono Text-to-Image w palecie i edytorze. CFG i sampler są dostępne w formularzu, a lista samplerów pochodzi z lokalnego serwera. Podgląd i pobieranie korzystają z artefaktów PNG. Testy z atrapą API obejmują cache, anulowanie i przekazanie obrazu do sceny Reel.

Walidacja na żywo Text-to-Image. ComfyUI 0.49.0, SDXL Base 1.0, RTX 4060 Ti 16 GB. PNG 1024 × 1024, 25 kroków, Euler, CFG 7. ComfyUI wykonało zadanie w 18,855 s, Studio zarejestrowało wynik po 19,64 s. Z 74 odczytów `nvidia-smi` szczyt zajętości VRAM całej karty wyniósł 10 972 MiB przy bazie 1 737 MiB. Podgląd w GUI działał, SHA-256 pobranego PNG zgadzał się z artefaktem, a identyczne żądanie użyło cache w około 0,34 s. HyperFrames wyrenderował obraz w pionowym Reel. FFprobe potwierdził MP4 H.264 360 × 640, 24 FPS i 1,5 s. Zgodność obrazu sprawdzono na wyodrębnionej klatce.

Menedżer modeli. Panel Narzędzia i modele pokazuje pliki ComfyUI, katalog modeli, wolny VRAM oraz szacunki potrzebnej pamięci. Selektor Text-to-Image wyróżnia polecane checkpointy. Workflow Wan 2.1 pozostają w ComfyUI.

Generator scen. Lokalny ComfyUI uzupełnia brakujące obrazy i zachowuje przypisane media. Blok zapisuje storyboard i oś czasu dla Reel, pokazuje postęp scen i generuje wybrane warianty w osobnym wykonaniu. Testy korzystają z zamockowanego API. Lokalny serwer ComfyUI był niedostępny.

Image-to-Video. Szablony Wan 2.2 5B i LTX-Video 2B, konfigurowalny preset VRAM, wspólna kolejka ComfyUI oraz cache. MP4 zweryfikowane przez FFprobe trafia do wyników i portu Reel. W testach regresji użyto zamockowanego API i lokalnego FFmpeg.

Text-to-Video. Wan 2.2 5B i LTX-Video 2B przyjmują prompt bezpośrednio, z portu Tekst albo ze sceny storyboardu. Blok współdzieli kolejkę, kontrolę VRAM i publikację MP4 z Image-to-Video. W testach regresji użyto zamockowanego ComfyUI i rzeczywistego FFmpeg.

Walidacja na żywo Image-to-Video i Text-to-Video. ComfyUI 0.49.0, RTX 4060 Ti 16 GB. Preset oszczędny 512 × 320, 16 FPS, 10 kroków i cel 1 s. Czasy ComfyUI pochodzą z historii zadań, czasy Studio obejmują publikację MP4, a `nvidia-smi` mierzy zajętość całej karty.

| Model i tryb | ComfyUI | Studio | VRAM baza → szczyt |
|---|---:|---:|---:|
| LTX 2B I2V | 12,47 s | 13,83 s | 8 328 → 15 616 MiB |
| LTX 2B T2V | 10,93 s | 12,31 s | 1 649 → 15 674 MiB |
| Wan 2.2 5B I2V | 18,78 s | 20,17 s | 1 710 → 15 848 MiB |
| Wan 2.2 5B T2V | 16,29 s | 17,72 s | 1 581 → 15 666 MiB |

Wszystkie źródłowe MP4 to H.264, 512 × 320, 16 FPS i 17 klatek. Przeglądarka zdekodowała podglądy, a SHA-256 pobranych plików zgadzało się z artefaktami. Powtórki zwróciły identyczne bajty z cache bez nowych zadań ComfyUI. Reel wyrenderował cztery klipy H.264 360 × 640, 24 FPS i 1 s. Klatki Reel porównano ze źródłowymi. Pierwszą próbę LTX T2V zatrzymała kontrola wolnego VRAM po I2V (około 1,4 GiB). Wagi zwolniono przez `/free` przy pustej kolejce przed powtórką LTX T2V i przed obiema próbami Wan.

Zatwierdzony transfer modeli wyniósł 34 273 537 229 B (34,27 GB), w tym 16 128 570 524 B dla LTX i 18 144 966 705 B dla Wan. Przed pobraniem dysk instalacji miał około 396 GB wolnego. Zweryfikowano rozmiary i SHA-256 wszystkich plików z oficjalnych, przypiętych rewizji.

| Folder ComfyUI | Plik | Rozmiar (B) |
|---|---|---:|
| `checkpoints` | [ltx-video-2b-v0.9.5.safetensors](https://huggingface.co/Lightricks/LTX-Video/resolve/8984fa25007f376c1a299016d0957a37a2f797bb/ltx-video-2b-v0.9.5.safetensors) | 6 340 729 500 |
| `text_encoders` | [t5xxl_fp16.safetensors](https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/6af2a98e3f615bdfa612fbd85da93d1ed5f69ef5/t5xxl_fp16.safetensors) | 9 787 841 024 |
| `diffusion_models` | [wan2.2_ti2v_5B_fp16.safetensors](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/5df3a4a3ed0628002308022198249dbbbd045d09/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors) | 9 999 658 848 |
| `vae` | [wan2.2_vae.safetensors](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/5df3a4a3ed0628002308022198249dbbbd045d09/split_files/vae/wan2.2_vae.safetensors) | 1 409 400 960 |
| `text_encoders` | [umt5_xxl_fp8_e4m3fn_scaled.safetensors](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/ddc3310a3aea914622253a6ef0f14b114ef62f3d/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors) | 6 735 906 897 |

Smart Reel. Fast używa SDXL i ruchu proceduralnego, Quality dodaje wybrane klipy LTX, a Premium klipy Wan. Planer domyślnie wykonuje jedno wywołanie LLM po zgodzie. Wspólny styl, deterministyczne ziarna i cache zachowują obrazy między presetami. Zadania GPU wykonują się kolejno z kontrolą VRAM. Studio zwalnia zatrzymane wagi przy zmianie modelu lub niedoborze pamięci, jeśli kolejka ComfyUI jest pusta. Błąd klipu zachowuje obraz z animacją proceduralną i czas sceny.

Na RTX 4060 Ti wyrenderowano trzy rolki z tym samym storyboardem (4 + 6 + 5 s). FFprobe potwierdził 15,000 s, H.264, 360 × 640, 24 FPS i 360 klatek dla każdego presetu. Fast wygenerował trzy obrazy SDXL. Quality i Premium użyły identycznych obrazów z cache i po jednym rzeczywistym klipie LTX lub Wan. Planowanie i ścieżkę awaryjną zweryfikowano testami z atrapami. Render korzystał z przygotowanego storyboardu bez zewnętrznego LLM.

Visual Engine 1.0. Osiem szablonów animacji scen z konfigurowalnym easingiem, kamerą, nakładkami, typografią, paletą i przejściem. Smart Reel używa sugestii z dotychczasowego planu lub lokalnych reguł. Ręczne ustawienia w storyboardzie mają pierwszeństwo. Podgląd korzysta z kompozycji HyperFrames. Dotychczasowe presety Reel działają dla scen dziedziczących ustawienia rolki.

HyperFrames i FFmpeg wyrenderowały osiem próbek w jednym MP4 H.264, 360 × 640, 24 FPS, 192 klatki i dokładnie 8 s. Obejrzano klatkę każdego szablonu oraz potwierdzono zmiany obrazu między dwiema chwilami każdej sceny. W przeglądarce sprawdzono działanie animowanego podglądu. Pełny zestaw regresji zakończył się wynikiem 93 zaliczone i 5 pominiętych testów opcjonalnych.

HyperFrames Engine 2.0. Storyboard i Smart Reel wybierają kompozycję lokalnie według rodzaju sceny lub ustawienia ręcznego. Ustawienia warstw obejmują klatki kluczowe, easing, licznik, wykres, odsłanianie tekstu i bezpieczną strefę pionową. Zachowano klasyczne kompozycje i dodano ich użycie awaryjne. Podgląd animacji działa w edytorze, a wyrenderowane klipy scen 2.0 trafiają do Rezultatów.

Rzeczywisty render dwóch scen (1,50 s i 1,25 s) z obrazem i klipem w tle, wykresem, licznikiem i typografią. FFprobe potwierdził MP4 H.264, 360 × 640, 24 FPS i 66 klatek. Sprawdzono klatki oraz podgląd w przeglądarce. Ponowny render odczytał obie sceny z cache i dał identyczny MP4. Build frontendu przeszedł, a backend zaliczył 98 testów i pominął 5 opcjonalnych.

HyperFrames 2.0 obsługuje maski tła, gradienty, cienie i konfigurowalną paralaksę obrazu oraz wideo. Podgląd udostępnia trzy proporcje. FFmpeg działa także jako renderer awaryjny bez Chrome i HyperFrames, zachowując tła, podstawowy tekst, napisy i oś czasu.

Obejrzano klatki rzeczywistych renderów 9:16 i 16:9 oraz klatkę awaryjnego FFmpeg. We wszystkich renderach FFprobe potwierdził 36 i 30 klatek scen (1,50 s i 1,25 s), 24 FPS i 2,75 s łącznie. Przy obu proporcjach HyperFrames ponowne wykonanie pobrało obie sceny z cache. Build frontendu przeszedł. Backend zaliczył 100 testów i pominął 5 opcjonalnych.

W HyperFrames 2.0 wykres ze storyboardu i nakładka szablonu mogą działać w tej samej scenie z niezależnym ruchem. Zaliczone 10 testów celowanych. Dwie klatki próbki potwierdziły osobne fazy animacji. FFprobe potwierdził 36 klatek w 1,50 s, a ponowne wykonanie użyło cache.

Opcjonalny renderer Remotion reużywa osi i szablonów Visual Engine. Jest dostępny w storyboardzie i Smart Reel, ma własny klucz cache i raportuje brakujące pakiety w Integracjach. Zaliczone 12 testów celowanych oraz build frontendu. Lokalnie brakuje pakietów Remotion, więc próbka uruchomiła fallback HyperFrames 2.0. FFprobe potwierdził 36 klatek w 1,50 s i ponowne użycie cache. Natywny render Remotion pozostaje niezweryfikowany.

Natywny render zweryfikowano po tymczasowej instalacji Remotion i CLI 4.0.550 w ignorowanym `studio-data`, z istniejącym Chrome. Bez fallbacku. FFprobe potwierdził H.264, 640 × 360, 24 FPS, 36 klatek i 1,50 s. Na dwóch klatkach sprawdzono zmianę tła z obrazu na wideo oraz animację licznika i wykresu. Ponowne wykonanie pobrało scenę z cache. Kod renderera nie wymagał poprawek.

Timeline Editor 1.0 w Produkcji rolki. Edycja sześciu ścieżek korzysta z istniejących warstw Reel. Klipy można przeciągać, przycinać, dzielić, porządkować i wyciszać. Podgląd synchronizuje dostępne źródła z głowicą, a pełne efekty i miks są dostępne po renderze.

Próbka HyperFrames z obrazem, wideo, grafiką, napisami i dźwiękiem zachowała 66 klatek w 2,75 s (H.264/AAC, 360 × 640, 24 FPS). Zweryfikowano zmianę czasu SRT i użycie cache drugiej sceny po edycji pierwszej.

Scene Editor 1.0 synchronizuje storyboard, klipy i historię sesji. Obsługuje podgląd, transformacje i klatki kluczowe warstw, lokalną regenerację oraz render jednej sceny. Próbka HyperFrames zachowała 30 klatek w 1,25 s. Sprawdzono ruch na klatkach, czas napisu i trafienie w cache. Regenerację sprawdzono na mocku ComfyUI.

Quality Control Engine 1.0 dodaje raporty scen, nawigację oraz lokalne poprawki napisów i głośności. Jedna próbka FFmpeg/FFprobe potwierdziła alarmy czarnych i zamrożonych klatek, szczytów audio i napisów. Ruchomy fragment nie zgłosił zamrożenia. Położenie tekstu jest szacowane. Brak plików i błędy osi sprawdzono testami celowanymi.

Blender Engine 1.0. Smart Reel i Edytor scen obsługują typografię, model produktu, wykresy i abstrakcję 3D. Render Cycles używa GPU lub CPU, a FFmpeg składa tła i napisy. Blender 4.5.3 LTS w studio-data wyrenderował wykres na OptiX. FFprobe potwierdził 12 klatek w 0,5 s, a ponowienie użyło cache. Pozostałe szablony sprawdzono w testach konfiguracji.

Smart Reel obsługuje lokalne API OpenAI na pętli zwrotnej, wybór modelu, polską narrację, budżet kontekstu, limit odpowiedzi i cache zweryfikowanych planów. Opcjonalne zwalnianie modelu przed kolejnym zadaniem ComfyUI obsługuje LM Studio i router llama.cpp. Testy z mockami HTTP, bez rzeczywistej inferencji.

Token & Resource Manager 1.0 zapisuje wywołania i metryki w SQLite. Historia grupuje zużycie według workflow, wykonania i dostawcy. Budżety planowania i wykonania są osobne. CLI podlega kontroli przed wywołaniem. Czas GPU jest czasem ściennym zadań, oszczędzone tokeny są szacowane. Testy z mockami potwierdziły cache i wznowienie bez ponowienia agenta.

Smart Reel Fast „Dlaczego niebo jest niebieskie?”. Jedno wywołanie Claude, 7508 tokenów wejściowych i 701 wyjściowych z budżetu 12 000. Zweryfikowano JSON, trzy obrazy SDXL, HyperFrames, polskiego lektora, SRT, kontrolę jakości i pobranie identycznego MP4. FFprobe potwierdził 15 s, 360 klatek, 720 × 1280, H.264/AAC. Porównanie fal potwierdziło synchronizację głosu ze scenami i napisami.

Próbka miała powtórzone tytuły i dwa ostrzeżenia o pozycji napisów. Poprawiono liczenie tokenów cache Claude, odczyt SRT z CRLF i domyślne napisy nowych rolek Smart Reel. Cztery testy celowane i build przeszły. Próbki nie renderowano ponownie.

Weryfikacja Local LLM. Porty 127.0.0.1:1234 i :8080 odrzuciły połączenia. W sprawdzonych lokalizacjach brak LM Studio, llama.cpp i modeli GGUF. RTX 4060 Ti zgłosiła 7754 MiB wolnej pamięci przed testem. Cztery testy z mockami HTTP przeszły. Inferencja i ocena polskiego scenariusza oczekują na zatwierdzenie pobrania. Bez renderu i zewnętrznych wywołań LLM.

Bielik 11B v3.2 Instruct Q4_K_M i llama.cpp b13689 z CUDA 12.4 zainstalowano lokalnie w ignorowanym `studio-data/bielik-cuda-b13689`. Zweryfikowano SHA-256 trzech pobrań (7 507 935 030 B). Model i rozpakowany runtime zajmują 8 169 325 629 B. Lokalny `start-bielik.ps1` uruchamia serwer offline na 127.0.0.1:8080, z 26 warstwami GPU i kontekstem 4096. Adapter wykrył model `bielik`.

Próba storyboardu przez router (22 warstwy GPU) i ponowienie przez serwer pojedynczego modelu (26) przekroczyły limit 180 s. Bez odpowiedzi JSON, oceny narracji i pomiaru tokenów/s. W drugiej próbie VRAM całej karty wyniósł 8514 MiB przed startem, maksymalnie 12 430 MiB i 8461 MiB po zamknięciu. Po błędzie routera zakończono jego osierocony proces. Bez renderów i zewnętrznych wywołań LLM.

Bielik CUDA. Po zwolnieniu wag bezczynnego ComfyUI VRAM spadł z 8565 do 1898 MiB. Lokalny `start-bielik.ps1` używa teraz `-ngl 99 -c 4096 -np 1 --reasoning off`. Log potwierdził 51/51 warstw na GPU, model 6341 MiB, KV 800 MiB. Benchmark 64 tokenów trwał 2,38 s (1922 tokeny/s promptu, 35,37 generacji). Skrócony prompt Smart Reel dał poprawny JSON trzech scen i polskiej narracji w 8,39 s (1247 wejściowych, 269 wyjściowych, 1765 i 35,62 tokenu/s). VRAM 9348 MiB po generacji i 2031 MiB po zamknięciu. Poprzednie próby zatrzymywały się przed ewaluacją promptu. Zmieniono jednocześnie offload i tryb rozumowania, więc pojedynczej przyczyny nie ustalono. Limit 180 s bez zmian.

Integracje wykryły przenośne Blender 4.5.3 LTS i Remotion 4.0.550. Poprawiono zawijanie ścieżek, dodano opcjonalne zwalnianie bezczynnego ComfyUI przy braku planu w cache. Build i 21 testów celowanych przeszły. Bez renderowania.
