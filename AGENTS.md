# amoire
A memory for AI agents that has to change what they do, not only be readable. `README.md` says how it works.

- `memory.py`: the graph, all rules about records, and the command. `server.py`: the same over MCP. `app.py` + `web/`: the map. `gate.py` + `opencode-plugin.ts`: the optional stop for Remotion.
- Decisions, measurements and open points are in the memory itself, not in files: call amoire's `recall` with `full: true`, or `python3 memory.py brief`.

Rules
- `data/` holds the user's own words. Never commit it, never send it to an outside service.
- Nothing about a user's projects in code, tests, docs or commit messages. What differs per project goes in `data/settings.json`.
- Evidence before code: a feature needs a real case that it would have changed.
- Never test on the real memory: tests set `memory.STORE` and the other paths to a temporary folder.
- Label numbers: measured, calculated, from a paper, or guess.
