# AI Workflow Studio – project instructions

## Graphify
- Before analyzing code, query the local graph with `graphify query "symbol or question"`. Use focused follow-up queries and read only relevant source sections to verify details.
- From the repository root, run `graphify extract . --code-only` if missing or stale and after code changes. Reuse the manifest for incremental updates. Never use semantic extraction or paid APIs for indexing.
- Respect `.graphifyignore`. Exclude any additional files containing credentials before indexing. Keep graphify-out/ and caches local and untracked.

## Product intent
Build a local-first, provider-neutral graphical workflow studio. Preserve compatibility with Windows PowerShell, Python 3.12+, and Node.js 22.19+. The first vertical is video creation; reuse the graph engine for other domains.

## Design and engineering rules
- Frontend: React and React Flow. Backend: Python/FastAPI. Persistence: SQLite. Keep provider execution behind typed, small adapters.
- UI is Polish, with concise functional labels, observable states, actionable errors, and explicit approvals. Do not label simulated work as completed production.
- Run a topological DAG order, reject cycles, invalid references, and unknown nodes. Never execute arbitrary code or shell commands supplied by the UI or model output. Use validated arguments, `shell=False`, bounded timeouts, separate run folders and explicit permissions.
- Localhost by default; no wildcard CORS or unauthenticated public server. Do not transmit project data or invoke billable endpoints without explicit user opt-in. Never commit secrets, local paths identifying users or generated project assets.
- Dependency management: detect first, show source, exact version, license and download size; use a reviewed allowlist, verification where available, and ask before installation, execution, or large downloads. Do not disable TLS, change security policies, download scripts from arbitrary URLs, or bypass CLI permissions.
- Distinguish tool detected, authenticated, usable and actually tested. An optional integration may fail without preventing offline editing and simulation.
- Public repo: privacy-safe demo content only. Keep local artifacts in `studio-data/`; do not commit generated `dist/`, virtualenv or node_modules.
- Limit first versions to working end-to-end slices. Do not fake a provider, model or output. Record unresolved limitations in README.

## Validation
Run `python -m unittest discover -s backend/tests -v`, and `npm run build` in frontend. Tests must not depend on paid AI credentials. Exercise real FFmpeg if installed. Add tests for graph validation, permissions, persistence and adapter behavior. Review layout and test browser interactions where possible.
