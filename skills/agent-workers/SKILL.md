---
name: agent-workers
description: "Delegate tasks to Pi, Codex, Claude Code, or Antigravity CLI (agy) workers through agent-workers and wait for their file results. Use for Rex or Herdr delegation, headless herdr-core, multi-model tasks, worker setup, or worker efficiency review."
---

# agent-workers

## Required rules

- Plan and verify here. Delegate substantial work to fresh workers through this CLI. Never use native subagents as controller. Workers may use them unless the brief forbids it.
- Never type in worker panes. Trust, permissions and sign-in belong to the user. `agy` workers [auto-approve tool requests by default](references/setup.md#agy-tool-permissions).
- Include PR-first in every brief. For repo changes use a feature branch and open or update a PR. Direct pushes, merging into main/shared branches and auto-merge need explicit user approval.

## Run agent-workers

Python 3.11+. JSON lines, exit 1 on error. See `<command> --help`. Use `detect` for discovery, `check` for live delivery and `list --active` for open tasks.

```bash
python3 <skill-dir>/scripts/agent-workers.py run <worker> --brief <file> --cwd <dir> \
  --caller-text '<16+ unique visible chars>' --wait --compact
```

- Prefer `--compact` on `run` and `wait`. It shortens healthy launches and successful native deliveries. Omit for full metadata.
- Use the same `--profile` or `--config` throughout. Never fall back if missing. In sandboxed Codex/agy retry `sandbox_or_socket_blocked`, config, backend, permission or socket errors outside the sandbox before diagnosing [setup](references/setup.md).
- Inside Rex/Herdr pass `--caller-text` with unique, untruncated text visible in this conversation. Omit elsewhere. Disambiguate with `--caller-block` or `--caller-pane`. Never infer from focus. See [caller context](references/setup.md#caller-context).

## Delegate and verify

1. Query `roles <role>` when known, otherwise `roles --compact`. Prefer roles to descriptions. Each concurrent writer gets a separate `<main checkout>/.worktrees/<name>`. For agy with [`trust_managed_worktrees: true`](references/setup.md#agy-worktree-trust) (default), use `worktree-add <name> -b <branch> [--start-point <rev>]` and pass its `cwd`. Respect opt-outs. Read-only workers may share if writing only declared reports and task-local `result.json`.
2. Give the goal, criteria, absolute paths, ownership, verification commands, outputs, PR and commit limits in a file or `--brief -` (stdin). The CLI appends worker rules and result schema.
3. Launch up to `max_active_workers` concurrently. Handle non-running launches under [Problems](#problems) immediately. Report core warnings and viewer errors promptly while monitoring.
4. Maintain a wait for every running worker, including across turns. Terminals never wake you. Prefer background `run --wait` per worker or immediately start background `wait <ids> --all`. Separate Rex and Herdr waits. `--all` returns early for problems, long-running notices or unclosed deliveries. Re-arm remaining IDs. Use `--continue-on-long-running` to stream notices and keep waiting when timeouts wake you. Wait unbounded where possible. In blocking shells use `--max-seconds 300`, shell timeout above 300s, never 1s. Report `long_running` once and keep waiting.
5. Only on `state: done`, read `result_path` and `files`. Check `result_status` (completed, failed, blocked), summary and question. Verify behavior and verdicts independently with targeted evidence and diffs. If delivered but still open, read `message` and retry `close <id>`. Closing unfinished work cancels it and leaves review gates open. Start follow-ups fresh.
6. After closure and integration remove only this session's idle worktrees with empty `git status --porcelain --ignored`. Use `git worktree remove` without force then `git branch -d`. Keep and report uncertain, dirty or active trees and refused deletions.

## Problems

- Check state, submission and `inspect <id> --lines 5`. Confirm actual prompts. Use `wait <id> --recheck` for possible resumption or uncertain receipt. Only submit an idle open Rex/core task with `not_sent`, once via `submit <id>`, then wait. For legacy Herdr see [recovery](references/lifecycle.md#problem-recovery).
- Never resend sent/unknown, replace with uncertain receipt or side effects, bypass denials, or restart for elapsed time alone. For replayable unsent startup failures, crashes, missing/invalid results, worker faults or informational banners needing no approval, retry fresh once. Reuse for transient faults, switch eligible workers for persistent faults. For confirmed quota exhaustion try remaining eligible workers individually, reconfirming each time.
- Before replacement use `close <id>` to confirm `closed: true`, reconcile writer changes and preserve verified work, role, scope, restrictions and permissions. Record both IDs, switch and reason. Wait afresh and count only verified delivery.
- Answer routine questions from delivered blocked results using the brief and repo conventions in a fresh task.
- Escalate missing user input/authority or repeated blockers with ID, state, submission and reason. Keep independent work and other waits active. Before directing users to a core window rerun `verify-viewer <id>` and require `viewer_verified: true`.

Read only relevant sections of [lifecycle](references/lifecycle.md), [setup](references/setup.md) or [stats](references/stats.md). Use `stats --no-samples` before proposing config edits.
