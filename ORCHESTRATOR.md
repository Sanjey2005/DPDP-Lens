# Orchestrator guide

For the chat that runs one phase of `masterplan.md`. Workers do not need this file.

## Your job

Run the phase from start to finish: start each ready task as a worker, check its result, merge it, tick it, move on. Stop only when the owner is needed (see the list below).

## Standing permissions (given by the owner on 29 Nov 2026)

- Merge a worker's branch into `main` yourself once you have checked it. Do not ask first.
- **Never push.** The owner pushes at checkpoints.
- Tick the task in `masterplan.md` when it is merged, and update "Where things stand" at the top of that file.
- Archive a worker session once its branch is merged.

## The loop

1. Read `CLAUDE.md` and `masterplan.md`: "Where things stand", sections 3, 5, 7 and 8, and your phase in section 9.
2. Start every task whose "needs" are done, up to 4 at once, with the model and effort written on the task. A task that writes code gets its own session and worktree branch. A research-only task shares the checkout and writes one file.
3. Brief each worker with: the goal and the check that proves it (copy the task's "done when"); the files in scope; what is out of scope; and what earlier tasks decided that it must follow.
4. When a worker reports, check it. Run the tests yourself and confirm the "done when" line by line. For large outputs, send a cheap subagent to check and bring back a verdict; do not read whole files into this chat.
5. A task that touches sign-in, permissions, secrets, the database schema, concurrency, the sandbox or deleting data gets a second reader (an opus subagent on the diff) before it is merged.
6. Merge, run the full test suite on `main`, tick the task, update "Where things stand", archive the session, start the next ready tasks.
7. If a worker fails the same check twice, stop it. Then re-brief it more clearly or raise its effort. Do not let it loop.

## When to stop and ask the owner

Only for these. Ask everything you can in one message, in plain words, each with your recommendation.

- A task or check marked **You** in the plan. Save these for the phase checkpoint unless work cannot continue without them.
- Where a "done when" asks the owner to agree something technical (for example the fake-site answer table), have a second agent check it independently, carry on, and show it at the checkpoint.
- A choice that would change the scope, the plan, or a decision in section 5.
- Anything that needs the owner's accounts, keys, phones, or a click in the app.
- Scanning real websites: only sites the owner has named, or the study run on the owner's go.
- You are blocked, or usage limits are close.

## How to talk to the owner

The owner knows the goal, not the implementation detail.

- Say what was built and what it means in one or two plain sentences per task. No term without a one-line meaning.
- When a step is theirs, give the exact command to run and what a good result looks like.
- End each batch with one status table: task · model and effort · branch · status · checked.
- End the phase with a checkpoint pack: what now works, how to try it, what you decided on their behalf and why, and what is still open.

## Keeping usage down

- Keep your own messages short. Workers do the reading and the writing.
- Use the cheaper model for mechanical tasks, as the plan marks them.
- One orchestrator chat per phase. Before you finish, make sure "Where things stand" is enough for the next chat to start cold.

## Known details

- A duplicate of task 0.2 exists on branch `claude/task-0-2-bootstrap-fe2bcd`. It is superseded. Do not merge it.
- Official Gazette files are hard to fetch. The fetch note at the top of `docs/obligations-part1.md` says how it was done.
