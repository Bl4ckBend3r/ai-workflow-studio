# Architecture and roadmap

Aktualny przepływ generowania kodowych animacji opisuje [Code-Based Video](CODE_VIDEO.md). Tryb Code Driven Reels: [REELS_ENGINE.md](REELS_ENGINE.md), [ANIMATIONS.md](ANIMATIONS.md), [DECISIONS.md](DECISIONS.md).

## Historical 0.1.0 implementation

```
React Flow editor  <->  FastAPI (127.0.0.1)
                          |-- SQLite workflow repository
                          |-- DAG validation / scheduler
                          |-- explicit approval gate
                          |-- provider adapters (manual, Claude, Codex)
                          |-- FFmpeg deterministic title card
                          `-- local artifact directory
```

`Workflow`: `{name,nodes,edges}`. Node identity is a bounded string; `data.kind` identifies the executable behavior. Edges define dependencies and upstream text flows to downstream nodes. Graphs must be acyclic. Graph execution is serial in topological order in the MVP. Independent branches are not yet run concurrently. Preview mode never invokes subprocesses. Run state is session-local; persisted workflows are separate. UI/file rendering is statically served by the backend after a frontend build, or Vite proxies `/api` during development.

## Roadmap

1. **Foundation**: graph editor, JSON schema, validators, persistence, execution status, manual gate, real local test card. Implemented in MVP.
2. **Durable execution**: store runs/events, structured typed ports and artifacts, retry, timeout/cancel controls, pause/resume after restart, recoverable failure, log redaction.
3. **Tool catalog**: vetted dependency manifests with exact source URLs/versions/checksums/licenses, platform checks, preview install plan and user approval, downloads, verified extraction and isolated runtimes. No arbitrary commands from models. Report current vs required versions, disk size and status; support rollback.
4. **Provider layer**: rigorous capability boundaries; CLI adapters for Claude/Codex, local LLM via compatible endpoints, optional Gemini and other API/MCP adapters. Separate session/auth, cost policy, explicit network consent and non-interactive approval handling. Support only documented integrations; web chat account subscriptions are not interchangeable with API access.
5. **Video production**: brief and style-selection wizard, editable storyboard, scene templates, deterministic versioned outputs, Remotion/HyperFrames adapters with preview, ComfyUI local inference for 2D and photorealistic video, subtitle/TTS/music adapters, FFmpeg assembly and ffprobe QA. Model download requires license/size approval. No claims of native 3D or photorealism until tested.
6. **Packaged Windows app**: desktop shell (Tauri candidate), signed builds, scoped per-user data, secure secret storage, optional plugin registry and public contribution process.
7. **Additional modules**: data analysis, reports, presentations and coding workflows, without changing core graph/execution interfaces.

## Open decisions
- Exact plugin manifest format and verification policy.
- Real-time execution events (SSE vs WebSocket), persistent log model, cancellation semantics.
- Local inference engine selection and capabilities by GPU/OS. Use measured compatibility and avoid auto-install until confirmed.
- Packaging choice and license for the repository (owner decision). No license file is added yet.

## Threat model
MVP is for a trusted local user on a single machine. Public deployment is unsupported. Treat prompt text, imported graphs, agent replies and model manifests as untrusted; do not evaluate them as code. Default to local/offline operation, approved sources, smallest permissions, and deterministic adapters. Provider CLI availability is not proof of auth or security isolation. External AI calls can incur plan usage and transfer submitted prompt data.

## 0.2 persistence
Single worker. SQLite snapshots after each transition restore runs without external consent.
Only registered execution files are downloadable. Project archives include allowlisted graph fields and text sources.
Secret detection is heuristic. Keep sensitive content out of prompts and media.

## Film
HyperFrames 0.10.51 runs a fixed HTML timeline with escaped scene titles, one worker and required Chrome sandbox.
Set HYPERFRAMES_BROWSER_PATH to a local Chrome executable. Set TEST_HF=1 to run the optional two-scene test.
FFmpeg mixes optional generated PCM audio. FFprobe records output streams.

## Execution controls
The UI polls snapshots. Cancel suppresses subsequent steps after an in-flight call returns.
Retries reuse local completed steps. External agents require a new run. Conditions skip dependent branches on mismatch.
File input embeds UTF-8 text. Media transcription accepts a direct video or audio predecessor.

## 0.2 proposals and dependency catalog
POST /api/propose requires explicit consent. The agent returns sequential data only. The server constructs graph IDs,
edges and settings, enforces an approval before media, then revalidates the DAG. No model-supplied executable paths.
Adapter reports describe detection and missing requirements separately from authentication. Read-only inventory never
returns MCP arguments or environment values. POST /api/package accepts only consent. The pinned tarball is verified
before atomic staging. No extraction, package scripts or automatic installation.

Approval snapshots contain the preceding text and immediate successor labels, prompts and engines.
Restart clears external consent. A decision requires a JSON boolean. Imported graphs are validated before editing.

## Typed ports and artifacts
backend/ports.json is the single port table for backend and GUI. ports.py and ports.js apply the same rules, and a test
compares them. Types: text, json, image, video, audio, subtitles, timeline. JSON, timeline and subtitles also connect to
text ports. Approval, condition and output accept any type and forward it. Edges store sourceHandle and targetHandle;
edges without them are resolved to the pre-typed behaviour, so saved workflows stay valid.
A step result lists artifacts: id, type, format, metadata, node and a path relative to the data directory. Pass-through
blocks forward references, not copies. Paths outside runs/ and media/ are refused.
Storyboard deterministically writes storyboard.json (scenes) and timeline.json (start, end, duration). No model is used.

## Reel Production Engine 0.3

The `reel` block consumes the storyboard timeline and connected media artifacts. A placement identifies a scene, role and connected source block. Its start and end are relative to the scene and its offset is relative to the source file. The compiler checks the storyboard clock, trims cues and rounds scene lengths up to whole frames. FFprobe measures speech and media lengths. Automatic synchronization can extend a scene to fit speech.

The engine stages media using FFmpeg with an allowlisted demuxer and generated file names. HyperFrames renders fixed templates in a sandboxed Chrome process. Scene text and captions are HTML-escaped. The cache key covers scene visuals and timings, source hashes, output size and frame rate, preset and tool versions. Cache entries are verified and published atomically. FFmpeg assembles cached video, adds transitions without reducing the total duration, mixes audio and writes the MP4. FFprobe verifies the final dimensions, codecs, frame rate and duration.

The run publishes the video, measured timeline, rendered subtitle cues and mixed audio through the existing artifact API. The scene cache is local to `studio-data/cache/reel-v3/`. The final assembly and voice synthesis run again on retry. Legacy workflows continue through their original adapters.
POST /api/media accepts a raw application/octet-stream body with an X-Filename header. It checks the extension allowlist,
size, signature and FFprobe result with a fixed demuxer, then stores the file under a generated name in media/.

## Editorial Motion Graphics Reel

`backend/editorial.py` (+ `editorial.json`, shared with the GUI) extends the 2D Animation Studio instead of adding blocks. `Studio.style="editorial"` and `Studio.director` route the script step through `main.studio_plan` → `external_plan("claude")`, which is one cached request validated by `editorial.Plan`. `Illustration.design` carries the composition, and `illustration.compose` dispatches to `editorial.compose`. In `reel.render`, `editorial.synchronize` (word-anchored timing after alignment), `soundtrack` (music and effects layers for `reel_audio.mix_audio`), `gate` (before rendering) and `verify` (FFprobe after rendering) run only when every scene is editorial. `animation.recordings` retimes overlong narration once. Scene cache keys include the editorial module and catalog fingerprints.

