# STATE – typowane porty i artefakty (2026-12-21, feature/video-workflow)
- Zrobione: porty (backend/ports.json, ports.py, frontend/src/ports.js), artefakty (artifacts.py), storyboard.py, media.py, GUI, testy, docs. Niezacommitowane.
- Krawędzie bez uchwytów zachowują stare reguły; regułę GUI = backend pilnuje test_gui_rules_match_backend.
- Pozostało: renderery nie czytają timeline.json (indywidualne czasy scen); obraz i audio z importu nie wchodzą do montażu; brak usuwania plików z studio-data/media.
- Niezweryfikowane: prawdziwy Whisper (napisy SRT tylko na atrapie), HyperFrames, lektor.
- Testy wymagają httpx (brak w .venv).
