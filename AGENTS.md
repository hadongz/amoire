# amoire
A memory for AI agents that has to change what they do, not only be readable. `README.md` says how it works.

- The code is in `src/amoire/`. `settings.py`: paths, allowed words, limits. `records.py`: the rules about records. `worth.py`: how strong a verdict was, what a lesson was worth. `store.py`: the graph, its copies and the lock, the only file that knows Relate. `lookup.py`: finding records. `report.py`: everything that prints.
- On top of those: `memory.py`, the command; `server.py`, the MCP protocol, with `tools.py` (what the apps are told), `tools_read.py` (recall, feedback), `tools_save.py` (remember), `choicelog.py` (which verdict judged which choice, across sessions), `reply.py` (how a record reads in a reply, and what is hidden from an app) and `skills/` (steps sent along with a reply); `migrate.py`, which brings over the sessions of other apps for an agent to judge (steps: `skills/migrate.md`), with `sessions.py`, the only file that knows how those apps keep them; `repair.py`, which finds the empty fields of older records for an agent to fill (steps: `skills/repair.md`); `proposals.py`, the numbered list both of them show and save from; `installer.py`, setup and uninstall, with `appconfig.py`, the only file that edits the config and instruction files of the apps; `app.py`, the dashboard with the map, and `scan.py`, what its Scan tab finds; its page `web/index.html` is built from `ui/` (Svelte; `layout.js` places, `camera.js` turns and zooms, `paint.js` draws, `galaxy.js` is the dust behind the marks): change it there, then `npm run build`.
- Imports go one way: settings, then records and worth, store, lookup, report, then the programs. Read paths as `settings.NAME` when they are used, never `from settings import NAME`: the tests replace them. A new file must also be named in `pyproject.toml`.
- Python: `uvx ruff format` (settings in `pyproject.toml`), a type on every signature. The page: Prettier with its Svelte plugin (settings in `ui/package.json`).
- Decisions, measurements and open points are in the memory itself, not in files: call amoire's `recall` with `full: true`, or `python3 src/amoire/memory.py brief`.

Rules
- `data/` holds the user's own words. Never commit it, never send it to an outside service.
- Nothing about a user's projects in code, tests, docs or commit messages. What differs per project goes in `data/settings.json`.
- Evidence before code: a feature needs a real case that it would have changed.
- Never test on the real memory: set `AMOIRE_DATA` to a temporary folder before the first import, as the tests do.
- A change to what `recall` or `remember` replies: write down first which number of `tests/bench.py` it should move, run it afterwards, and say what it won and lost against the last commit, the longer replies too.
- Whether agents do better work with a change is for `tests/trial.py`: past jobs again, with and without. Whether they act on a lesson they are shown is for `tests/follow.py`, on invented jobs. Both cost agent runs, so ask the user first.
- Every app gets the same: nothing may need a feature that only some apps have. MCP tools are the common ground.
- `skills/` stays general: no project, no record, no quote. What a memory taught may shape a step, but is not told there.
- Label numbers: measured, calculated, from a paper, or guess.
