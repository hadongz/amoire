# Scores

Each section names the command that gives its numbers. The questions and saved runs lie in `data/`, which is not in the repository, so on your memory the numbers will differ.

"First version" is the first commit of amoire, asked the same questions on the same memory. It could not read six of the records, so they were left out for it.

## Following lessons

`.venv/bin/python tests/follow.py house none notes now --jobs 40` (model: Haiku; it costs agent runs)

Forty invented jobs, graded by a program against the finished files. Each job had 8 or 9 fitting lessons, 340 in all. The chart shows how many of them the agent broke.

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
    x-axis ["No memory", "Plain notes", "amoire"]
    y-axis "Percent broken" 0 --> 100
    bar [91, 6, 10]
```

Broken: 310 of 340 with no memory, 33 with amoire, 20 with a plain notes file. The notes file did four points better than amoire; at 40 jobs that gap is not proven (chance 9.2%). The jobs are small and test rules a program can check, such as line width, not taste or real work.

Here the agent called `recall` itself. The before-turn hook was not part of these runs, so what it adds is not measured. The runs were made before the last fixes to the hook and to setup, and before `recall` stopped repeating records within a session.

## Finding the right memory

`.venv/bin/python tests/bench.py 903384e` gives every number from here to "Size".

One past event at a time is hidden, and `recall` is asked for it by its title or by its description. Right: it shows a lesson that belongs to that event.

```mermaid
---
config:
  xyChart:
    height: 350
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Right lesson shown (%), higher is better"
    x-axis ["Same three lessons always", "Title: first version", "Title: now", "Description: first version", "Description: now"]
    y-axis "Percent of 130 events" 0 --> 100
    bar [48.5, 86.2, 86.9, 89.2, 86.9]
```

Then 32 real searches from earlier work, with every past case shown marked as useful or not.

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
    x-axis ["Useful: first version", "Useful: now", "No use: first version", "No use: now"]
    y-axis "Cases" 0 --> 140
    bar [123, 87, 101, 51]
```

amoire now shows fewer cases in full: half as many of no use, and also fewer useful ones. It adds others by title only, 79 useful and 97 of no use, for the agent to open, and the project's other lessons whole. Counting those, more of what is right on the point is within reach:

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
    title "Cases right on the point, of 96 that exist"
    x-axis ["First version", "Now, in full", "Now, and titles", "Now, and other lessons"]
    y-axis "Cases" 0 --> 100
    bar [65, 50, 79, 90]
```

Each "Now" bar includes the one above it. A title only helps if the agent opens it: in real Claude Code sessions agents opened one after 12 of 34 replies that listed titles. That was before a verdict's title came with the reason it ended so; whether agents open more since then is not measured yet. One agent made the marks, so they can favour how that agent wrote the links.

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

This is the weakest part: 4 of the 29 fitting lessons were shown, and as many that did not fit. The first version showed none from other projects.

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

Outdated records named when a new one is saved: 20 of 31 (higher is better). Saves stopped although nothing old was replaced: 14 of 39 (lower is better). The first version named none and stopped none.

## Size

```mermaid
---
config:
  xyChart:
    height: 398
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Letters the agent has to read, lower is better"
    x-axis ["Every session: first version", "Every session: now", "First reply: first version", "First reply: now", "Later reply: first version", "Later reply: now"]
    y-axis "Thousand letters" 0 --> 12
    bar [3.3, 8, 3.7, 10.6, 4.9, 4.3]
```

"Every session" is what an app loads before any reply: the instructions and the tool descriptions. A first reply is now almost three times as long, and more than half of it is the project's other lessons, whole. They stay because they work: in the invented jobs agents broke 12% of the lessons they were shown and 67% of those they were not.

Later replies in a session are shorter than in the first version, because a record that was sent in full comes back as a title. This was measured in sessions with many questions; the second reply of a session alone is 5% longer than in the first version.

One recall takes 45 to 60 ms, against about 40 ms in the first version.

## Tests

All 130 Python tests pass (`.venv/bin/python -m unittest tests.test_server`), and all 11 of the page (`npm test` in `ui/`).

## What is not scored here

Whether an agent does better work with amoire than without it on real tasks. That needs `tests/trial.py`, which has not been completed. No outside model or third-party benchmark has scored this version.
