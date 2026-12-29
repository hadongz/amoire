# amoire

[![PyPI](https://img.shields.io/pypi/v/amoire)](https://pypi.org/project/amoire/)
[![CI](https://github.com/hadongz/amoire/actions/workflows/release.yml/badge.svg?branch=master)](https://github.com/hadongz/amoire/actions/workflows/release.yml?query=branch%3Amaster)
[![CodeQL](https://github.com/hadongz/amoire/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/hadongz/amoire/actions/workflows/codeql.yml?query=branch%3Amaster)
[![MCP scan](https://github.com/hadongz/amoire/actions/workflows/mcp-scan.yml/badge.svg?branch=master)](https://github.com/hadongz/amoire/actions/workflows/mcp-scan.yml?query=branch%3Amaster)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
[![License: MIT](https://img.shields.io/pypi/l/amoire)](https://github.com/hadongz/amoire/blob/master/LICENSE)

A memory for AI agents that stays on your computer. It keeps what you said about their work, the lessons from it, and facts that stay true. Every agent app you connect reads and writes the same memory, and each project has its own part of it.

Agents forget what you told them last week, and a note they can read is easily ignored. So amoire does more than store notes:

- Before a job, the agent gets the few lessons that fit, with what happened when they were learned.
- Before a step that would be costly to redo, it sees similar earlier choices, whether you called them good or bad, and how the work went, and has to tell you what is different this time.
- Before it shows you work, it has to name the place in the work where each lesson was followed.
- After your verdict, it has to say which lessons helped, which misled and which it ignored. The next agent sees that beside the lesson.

You need no account and no API key. amoire sends nothing anywhere, but what an agent looks up goes to the model your app uses.

It works with any agent app that can start a local MCP server (stdio) and call its tools, whatever the model. The agent has to call those tools by itself: no app can be made to.

## Install

You need Python 3.9 or newer, on macOS or Linux.

```sh
sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)"
```

This installs amoire into `~/.amoire-app` and starts a setup wizard. The wizard finds Claude Code, OpenCode, GitHub Copilot CLI and Codex, and asks before each of these:

1. Add amoire's MCP server to the apps it found.
2. Add a Memory section to their global instructions, which makes amoire their main memory. OpenCode reads Claude Code's `CLAUDE.md` when it has no `AGENTS.md` of its own; then one section serves both. In Codex it goes into `AGENTS.md`, or into `AGENTS.override.md` when that one holds anything.
3. Turn off Claude Code's own auto memory.
4. Add a hook that gives the agent every lesson of the project, with its check, without a call to `recall`: in Claude Code once a session, and again after a compaction, an hour or a changed lesson, and to each subagent when it starts; in OpenCode on each prompt; in Copilot when a session starts, because it ignores what a hook on a prompt returns; in Codex as in Claude Code, but only after you have trusted the hook there: open `codex` and type `/hooks`. Up to three lessons that were skipped the last time they fitted, on work that then failed, come first, with what it cost, until they are followed again. If the lessons are longer than about 9,650 characters, those that fit the prompt go first, then those that rest on three or more pieces of work, then the newest, and the agent is told to call `recall` for the rest. In Claude Code and Codex a later prompt about something else then brings up to ten more that fit it. A lesson longer than 250 characters is saved with a short version, which the hook gives; `recall` has the whole.

Every file it edits gets a `.bak-<time>` copy beside it, and `amoire uninstall` puts them back. Open a new session in your app afterwards.

To run the wizard again, use `~/.amoire-app/bin/amoire setup`; it skips what is already done. Add `--home /tmp/test-home` to try it without touching your own configs.

### Without the wizard

```sh
python3 -m venv ~/.amoire-app
~/.amoire-app/bin/pip install amoire
```

Then add a local (stdio) MCP server to your app, with the command `/full/path/to/.amoire-app/bin/amoire` and the argument `server`.

Claude Code, for all projects:

```sh
claude mcp add amoire -s user -- ~/.amoire-app/bin/amoire server
```

OpenCode, in `~/.config/opencode/opencode.json`:

```json
"mcp": {
  "servers": {
    "amoire": {
      "type": "local",
      "command": ["/full/path/to/.amoire-app/bin/amoire", "server"]
    }
  }
}
```

GitHub Copilot, in `~/.copilot/mcp-config.json`:

```json
{
  "mcpServers": {
    "amoire": {
      "type": "stdio",
      "command": "/full/path/to/.amoire-app/bin/amoire",
      "args": ["server"],
      "tools": ["*"]
    }
  }
}
```

Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.amoire]
command = "/full/path/to/.amoire-app/bin/amoire"
args = ["server"]
```

For any other app, check three things:

- The app must start the server in the project's folder. Ask the agent to call `recall`: the first line should name your project. If it says `Project: none`, set the server's working folder (often `cwd`).
- Some apps may not pass on the instructions amoire sends. Then add this to the file your agent reads, such as `AGENTS.md`: "Call amoire's `recall` before starting a task, `feedback` when I comment on the work, and `remember` when I judge it."
- An app that runs in the cloud can't reach a memory on your computer.

The server takes two options. `--hide-said` leaves your literal words out of the replies, for example because the model there is another company's. Setup keeps it when you run it again, and gives it to the hook of that app too. `--client NAME` changes the app name that is noted on each record.

### From the source

```sh
git clone https://github.com/hadongz/amoire
cd amoire
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
claude mcp add amoire -s user -- "$PWD/.venv/bin/python" "$PWD/src/amoire/server.py"
```

The memory is then in `data/` inside that folder, not in `~/.amoire`. If you move the folder, change the path in your app too.

### Upgrade and uninstall

```sh
~/.amoire-app/bin/pip install --upgrade amoire
~/.amoire-app/bin/amoire uninstall
```

An upgrade leaves your memory alone. Restart the dashboard and open new sessions after it.

Uninstall puts back what setup changed, from the record setup keeps in `~/.amoire/setup.json`. That includes the auto memory setting of Claude Code. Edits you made to the instruction files after setup are kept. Then it asks whether to delete three more things: the facts and lessons you brought over from earlier sessions (your verdicts stay), the app, and the memory folder `~/.amoire`. It deletes the facts, lessons and memory folder only if you say so.

`--yes` takes the default answers, which delete the app and keep what is remembered. `--keep-app` keeps the app, and `--purge-memory` deletes all your memories. If a config file can't be read, for example because of a comment in it, uninstall says so and keeps the app and its record, so that you can run it again. If you remove amoire by hand instead, turn Claude Code's auto memory back on in `/memory`.

## Use

Just work. The agent is told when to call the three tools:

| Tool | When | What happens |
|---|---|---|
| `recall` | before a job you will judge | it gets the lessons, past verdicts and facts that fit, and a few steps to think through. Asked about a costly step, it gets up to three similar cases, those where you judged the choice itself first, with one place kept for a warning. The mark of the work never counts as a judgement of the choice |
| `feedback` | when you comment, before it fixes anything | it gets the general ideas behind your earlier feedback, each with a question to ask of the whole work |
| `remember` | when you judge the work | it saves your verdict, a fact, a lesson or an idea. "Good choice, bad result" is kept as both: the choice was good, the work was not. The agent may word the record, but your exact words are kept with it |

You can also say "remember that ..." or "what do you know about ...".

A project is recognised by the name of its git repository, so two repositories with the same name share a memory.

### The dashboard

`~/.amoire-app/bin/amoire map` opens it at http://127.0.0.1:4747. Add `--detach` to keep it running in the background after the terminal returns (it prints the pid; stop it with `kill PID`), `--no-open` to skip opening the browser, and `--restart` to stop a map already running on that port first (combine with `--detach` to replace a background map: `amoire map --restart --detach`). Leave it open: a new memory appears within seconds, with a ring on the map until you click it.

| Page | What it answers |
|---|---|
| Map | what is there, and what belongs together; the newest memories stand beside it |
| Memories | everything in one table: sort it, or keep one kind |
| Choices | what agents asked before a costly step, which way they went, and how the work ended. Whether the choice itself was good or bad is yours to say, with a click here or in your own words to an agent |
| Lessons | which lessons helped, which misled, and which fitted but were not followed |
| Scores | how good you found the work, and whether later rounds of one piece got better |
| Scan | choices that no verdict judged: link the verdict, or close the choice without one. Records with something wrong: a record you want left alone, keep as is |

The project and the search at the top hold on every page. A click on a row opens it beside the list. The side bar of the map can be put away with the button to the right of the search, and stays so in this browser. The address keeps the page and what is open. Judging a choice, linking or closing one, and keeping a record as is are all the page writes.

On the map every project is a cluster. Lessons are blue circles, verdicts orange squares, facts green triangles, and a red cross is work that went wrong: you scored it 5 or lower, or turned it down. Work you only asked to improve is not. General lessons, which other projects can recall when the job fits, are joined to the ring in the middle. Drag to turn the map and scroll to zoom. Click a memory to see what it is linked to, and press Esc to go back.

### The command line

| Command | What it does |
|---|---|
| `amoire list` | your memories, newest first. `--oldest` turns it around, `--all` takes every project |
| `amoire feedback "your words"` | the general ideas behind your feedback, and the closest past cases |
| `amoire stats` | scores and faults per piece of work, and which lessons were shown but not followed |
| `amoire sleep` | a report of look-alikes, cases that taught nothing yet, and memories that led to bad results. It changes nothing |
| `amoire ask "MATCH (l:Lesson) RETURN l.title"` | your own question to the graph, in Cypher, read only |
| `amoire --help` | everything else: search, general ideas, rules, tidying up |

`amoire` is `~/.amoire-app/bin/amoire`. From the source, use `.venv/bin/python src/amoire/memory.py` instead, and `src/amoire/app.py` for the dashboard.

## Bring over earlier sessions

Which part of an old session is worth keeping is a judgement, so an agent reads and you choose. Tell your agent:

```
Run `~/.amoire-app/bin/amoire migrate` and follow the steps it prints.
```

It reads one project at a time: your messages in Claude Code, OpenCode and Codex, each with the end of what the agent had said before, and Claude Code's memory files. Then it shows you a numbered list with your exact words and why each find is worth keeping, and you say which numbers to save. The command checks that each quote really stands in your message and that no session was skipped. The sessions are never changed.

- The model of your app sees the text of those sessions, also of the ones from other apps. Obvious passwords and keys are left out, but not every kind is recognised.
- A model may refuse some material, such as security work. Nothing is saved then; another model may do it.
- Claude Code deletes old sessions after a while, so do it soon.
- GitHub Copilot CLI's sessions can't be read yet.

Records from older versions may lack fields that are required now. `amoire repair` works the same way: the agent proposes, you choose. It fills only what is empty, and can't change your words, the scores or the outcomes. The command can't tell whether a proposed text is true, so read before you say yes.

## How it works

amoire has no model of its own. The agent does the thinking; amoire gives it the steps and keeps the results. The steps are in `skills/`, the same for everyone, and you can change them.

**Finding.** `recall` searches your past verdicts, then follows their links to the lessons they taught, because a lesson rarely uses the words of the job. The two best past events come in full and up to ten more as titles, for the agent to open. Once a session it also gets the project's other lessons, up to 30.

**Following.** Reading a lesson is not following it; papers find the same gap in agents ([2611.01718](https://arxiv.org/abs/2611.01718), [2606.13174](https://arxiv.org/abs/2606.13174)). So each lesson has a check, a yes/no question about the finished work. The agent is told to answer it before it shows you the work, and after your verdict it has to say what became of each lesson: it helped, misled, was not followed or did not fit. amoire can't tell whether a check was really done. A tool that had agents report their checks first was removed: they nearly always reported success, and invented jobs went as well without it.

**Judging.** Your verdict outranks the agent's word: a lesson the work missed did not help. If you give no score, the agent reads your reply and saves its own reading, marked as such. Results are shown beside a lesson but don't move it up or down. A score that is not in your words, or a help on work you found bad, is asked about before it is saved; "can't tell" is an answer too.

A verdict is never rewritten. If it says something wrong of a lesson, a correction counts instead: `amoire mark e002 l001 did_not_fit --said "..."`. For a score you never gave: `amoire mark e002 score not_said --why "..."`. When a fault comes back after its lesson was saved, the agent is told how often and asked to propose a check that can fail.

A phase of a larger work is written `film/animation`. Asking for `film` finds it, and as proof that a lesson works the film counts once, whatever its phases and rounds.

**Tidying.** When a new record is close to an older one, the agent has to say whether the older one is replaced, corrected or still true. Until then the new record waits as a draft in that session, and the reply says it is not saved yet. A replaced record is no longer shown, but nothing is deleted and nothing fades because it is old. Your own words give way only to something you said. An idea needs two cases or your word, and only you approve or reject a rule.

**Between projects.** Projects stay apart, except for lessons and ideas marked as general, which are written without the project's words. Another project sees at most two of those per `recall`, and only when they fit the job. How you tend to react to work is kept for all projects.

**Storage.** The memory is a graph in [Relate](https://pypi.org/project/relate-db/), a database that needs no server. Many programs can read at once; writers wait for each other. A save counts only after it is read back the same; anything that looks like a password or key is refused before it is written. After each save amoire also writes a plain copy to `projects`, and keeps one a day in `backup`. The log of choices, with what you said of them, is one file, `choices.jsonl`, and has its daily copies in `backup/choices`. A `schema.json` beside the graph names the format version, so an older amoire refuses to write to a newer memory. If the graph ever breaks for good, `amoire rebuild` makes it again from the copies.

**The folder `~/.amoire` (or `data/`) is your memory.** Back it up yourself, and don't share it. If you have a `settings.json`, include it: the copies can't be read right without it.

## Settings

All optional, in `settings.json` in the memory folder, by project name:

```json
{
  "my-project": {
    "copy": "~/code/my-project/memory.jsonl",
    "areas": ["design", "code", "all"],
    "part": "page",
    "enforce": "medium"
  }
}
```

- `copy`: one more copy after every save, so that the project's git backs it up.
- `areas`: the only areas allowed.
- `part`: what a piece of work is called there. It also becomes an option of the command (`--page`).
- `enforce`: how hard the lessons are enforced when an agent wants to finish. In Claude Code and OpenCode so far, and not yet proven to help. OpenCode doesn't show you NOT PASSED and NOT CHECKED yet; they stand in `choices.jsonl`.
  - `off`, as without the setting: the agent reads the lessons and checks itself.
  - `medium`: if files changed since your prompt, it is sent back once, to open the finished work and name the place that meets each check.
  - `high`: scripts you approved must pass (`amoire approve l003 checks/width.sh --said "yes"`). If one fails, the agent is sent back, at most 3 times; then it may stop, and you see NOT PASSED. Lessons without a script are checked as in `medium`. A script runs in the project's folder with your rights, gets the changed files on stdin, and ends with 0 if the work is right, 1 if not; anything else, or a crash in Python, counts as not checked. Once changed, it doesn't run until you approve it again; what it imports is not watched.

  If the check itself breaks, the agent may finish, and you see NOT CHECKED. Files that git ignores don't count as changed.

## Development

```sh
.venv/bin/python -m unittest tests.test_server
```

The tests use a temporary folder. `AMOIRE_DATA=/some/folder` does the same for the command, the server and the dashboard.

Five tools answer different questions about a change:

- `tests/bench.py`: does `recall` find the right record, and how long are the replies? It compares the code as it is now with the last commit, on a frozen copy of your memory. It calls no model and takes about 40 seconds for a version it has not seen. It can't tell whether an agent then does better work.
- `tests/trial.py`: does the memory make the work better? An agent does past jobs again, with and without amoire, and you judge the results without knowing which is which. Each job costs two agent runs. With 20 jobs, a fall from 50 to 20% of repeated complaints would show in 90 of 100 tries, one to 35% in only 30 (simulated).
- `tests/follow.py`: does an agent act on the lessons it is shown? An agent does invented jobs with two versions of amoire, and a program checks each lesson. `follow.py house` compares amoire with a plain notes file. It also costs agent runs, and says nothing about taste or about your real work.
- `tests/levels.py`: does a harder enforcement level prevent faults? The jobs of `follow.py`, once each at `off`, `medium` and `high`. It costs agent runs and stops at a spending limit.
- `tests/placebo.py`: do the words `recall` adds before a costly step help, or only the pause? The same invented jobs with the old words, the new ones, general questions of the same length, and three short questions about evidence. A program checks whether the riskiest part was made first. It costs agent runs, so nothing starts without `--go`, and it stops at $4 unless you say otherwise.

The top of each file explains the rest. Two smaller checks read your memory and change nothing: `tests/recall_check.py PROJECT` and `tests/skills_check.py`. `EVAL.md` collects the measured results, the commands that produced them, and what is still unproven.

The dashboard's source is in `ui/` (Svelte and Tailwind CSS). The built page, `web/index.html`, is committed, so only changing it needs Node: `cd ui && npm install`, then `npm run build` and `npm test`. `python3 ui/demo.py` shows it on an invented memory that keeps growing.

## Licence

[MIT](https://opensource.org/license/mit)
