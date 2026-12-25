Fill in what older records of this memory lack. You read and propose, the user chooses. Nothing changes before they have seen the list.

1. Choose. Below are the gaps, by project. Take the project the user named, or the one you are in; if neither, ask which. One project at a time.
2. Read all of it: `{command} read PROJECT`, every page. Each record comes whole, with what it lacks.
3. For each gap, use only what the record, the records linked to it, or the session it came from says. An empty field is better than an invented one.
   - gist: what failed or worked, without naming the part or the object, so that the case is recognised in other work.
   - part: the piece of work it is about. Take a name that is in use, if one fits.
   - felt: 0 to 10, how good they found it, only if their words show it, with felt_why: the words it rests on. For a bare choice or an instruction give felt_why alone, and say so in it.
   - case: right or wrong: how the work did on the idea it is linked to.
   - check: one yes/no question about finished work that shows whether the lesson was followed.
   - general with when: the lesson without this project's words, and the sign in a job that it applies. Or else only_here: why it stays.
4. Propose: write the list as JSON to a temporary file, then `{command} propose PROJECT FILE`.
   {"records": [
     {"id": "ID", "gist": "...", "part": "...", "why": "what in the record this rests on"},
     {"id": "ID", "blank": {"gist": "they accepted it without a reason"}}]}
   Every record needs each of its gaps filled, or a reason under blank. One record can have both.
5. Show the user the whole printed list, and say which ones you are least sure of. Point out each line that says it changes what every job is shown. Ask which numbers to save, and wait for the answer. Then save only those: `{command} save PROJECT --only 1,3 --said "their words"`.
6. `read` ends with verdicts that no lesson or idea rests on. If two of them show the same kind of fault, tell the user the general idea behind them; if one teaches something, the lesson. Save it with `remember` only after they agree.
7. Tell them what was filled, what stays empty and why.
