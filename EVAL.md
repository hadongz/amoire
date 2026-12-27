# Scores

How amoire does as it is now. Each section names the command that gives its numbers. The questions and saved runs lie in `data/`, which is not in the repository, so on your memory the numbers will differ.

## Following lessons

`.venv/bin/python tests/follow.py house none notes setup --jobs 50` (model: Haiku; it costs agent runs)

Fifty invented jobs, graded by a program against the finished files. Each job had 8 or 9 fitting lessons among 29, 425 fitting ones in all. The chart shows how many of them the agent broke: without a memory, with the same lessons in a plain notes file, and with amoire as setup installs it in Claude Code.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Fitting lessons broken (%), lower is better"
    x-axis ["No memory", "Plain notes file", "amoire"]
    y-axis "Percent broken" 0 --> 100
    bar [91, 6, 4]
```

Broken: 310 of 340 with no memory (40 of the jobs), 24 of 425 with a notes file, 16 of 425 with amoire. The lead over the notes file can be luck: the 95% range goes from 5 points fewer broken to 1 more, and chance alone gives this in 27% of cases. Fifty jobs show a gap of about 4 points in 8 of 10 tries, so smaller ones can be missed.

What this does not show:
- The jobs are small, of one prompt each, and test rules a program can check, such as line width, not taste or real work.
- All 29 lessons fit in what a hook may give in Claude Code, 10,000 characters. More were not tested.
- The short versions of long lessons and the lessons for subagents were added after this run.
- In OpenCode and Copilot the lessons come from the hook and again from `recall`. That was not run there.

## Finding the right memory

`.venv/bin/python tests/bench.py` gives every number from here to "Size", in the column `now`.

One past event at a time is hidden, and `recall` is asked for it by its title or by its description. Right: it shows a lesson that belongs to that event.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Right lesson shown (%), higher is better"
    x-axis ["Same three lessons always", "Asked by title", "Asked by description"]
    y-axis "Percent of 130 events" 0 --> 100
    bar [48.5, 86.9, 86.9]
```

Then 32 real searches from earlier work, with every past case shown marked as useful or not. The best two cases come in full, up to ten more by title only.

```mermaid
---
config:
  xyChart:
    height: 302
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Past cases shown in 32 real searches"
    x-axis ["Useful, in full", "No use, in full", "Useful, by title", "No use, by title"]
    y-axis "Cases" 0 --> 120
    bar [87, 51, 79, 97]
```

Of the 96 cases that are right on the point, this many are within reach:

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Cases right on the point, of 96 that exist"
    x-axis ["In full", "And titles", "And other lessons"]
    y-axis "Cases" 0 --> 100
    bar [50, 79, 90]
```

Each bar includes the one above it. A title only helps if the agent opens it, and so far few do: 29 of the 211 titles listed in real sessions were opened. A verdict's title now says why it ended so; whether agents open more since then is not measured yet. One agent made the marks, so they can favour how that agent wrote the links.

Lessons can also come from another project, when they fit the job.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Lessons from other projects, over 27 jobs"
    x-axis ["Fit the job", "Fit and shown", "Shown but don't fit"]
    y-axis "Lessons" 0 --> 30
    bar [29, 4, 4]
```

This is the weakest part: 4 of the 29 fitting lessons were shown, and as many that did not fit.

## Saving

```mermaid
---
config:
  xyChart:
    height: 206
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "What happens at a save (%)"
    x-axis ["Outdated named", "Stopped for nothing"]
    y-axis "Percent" 0 --> 100
    bar [65, 36]
```

Outdated records named when a new one is saved: 20 of 31 (higher is better). Saves stopped although nothing old was replaced: 14 of 39 (lower is better). These saves are from before long lessons needed a short version; `remember` now also stops a lesson over 250 letters that comes without one.

## Size

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Letters the agent has to read, lower is better"
    x-axis ["Every session", "First reply", "Later reply"]
    y-axis "Thousand letters" 0 --> 12
    bar [8.2, 10.6, 4.3]
```

"Every session" is what an app loads before any reply: the instructions and the tool descriptions. In Claude Code the hook adds the project's lessons, at most 10,000 characters.

More than half of a first reply is the project's lessons. Where the hook has given them already, `recall` leaves them out: in the invented jobs above a first reply was then 3,800 letters. Later replies are shorter because a record that was sent in full comes back as a title.

One recall takes 45 to 60 ms.

## Tests

All 134 Python tests pass (`.venv/bin/python -m unittest tests.test_server`), and all 11 of the page (`npm test` in `ui/`).

## What is not scored here

Whether an agent does better work with amoire than without it on real tasks. That needs `tests/trial.py`, which has not been completed. No outside model or third-party benchmark has scored this version.
