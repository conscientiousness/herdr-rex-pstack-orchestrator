---
name: pstack-adapter
description: "Run original pstack workflows through configured workers in Rex, Herdr, or headless herdr-core. Loaded by installed pstack workflow skills to map their tools and roles to agent-workers."
---

# pstack-adapter

User and project instructions take precedence. This adapter overrides upstream tools, models, setup and Cursor paths. Preserve other bundled instructions. Report unsupported steps as unresolved.

## Enter a workflow

Read the target sibling `../<name>/SKILL.md` and active playbook once per context. If a sibling is missing, stop and report an incomplete [installation](references/compatibility.md#install). Never fetch another revision. Read principle leaves only when they change a decision. After compaction reread only leaves you cite. Resolve poteto-mode scripts and playbooks inside that skill.

Own planning, assignment, verification and required child skills such as no-comments with Comment Sicko. Stop Investigation and Forensics at cited answers, Prototype at a decision and throwaway artifact, Multi-phase plan at the plan.

Map Agent, Task and run_in_background to [agent-workers](../agent-workers/SKILL.md) `run --wait --compact`. Follow its PR-first, caller, worktree, wait and recovery rules. Skip upstream worker.md kickoff. Include exact authorized repos, hosts, absolute paths, scope, criteria and this restriction in every brief, overriding ordinary worker delegation permissions.

> **Do not delegate, use native subagents, or run a whole playbook. Complete this assignment yourself, and report any need for further delegation to the controller.**

## Tool mapping

- Give named workers absolute paths to [poteto-agent](references/agents/poteto-agent.md) plus `../poteto-mode/SKILL.md` or [comment-sicko](references/agents/comment-sicko.md). Apply [first-output rules](references/harness-tools.md#cursor-specific-mappings). These prompts do not select models.
- Use configured workers with upstream briefs for `generalPurpose` and `readonly: true`. Read-only research, experiments and audits may share a checkout and skip branches and PRs unless requested. Limit their writes to declared `.audit/` reports and task `result.json`.
- Resolve pstack and cursor-team-kit skills as siblings. Give absolute script paths. Use native file, search, shell, question and checklist tools. Consult only the relevant [workflow deltas](references/harness-tools.md).

## Resolve roles

Replace `setup-pstack` with agent-workers setup and `workers.toml`. With the active profile/config, query `agent-workers roles <role>` when known, otherwise `agent-workers roles --compact`. Ignore Cursor models, counts, effort and fallbacks. Match even ad-hoc tasks by role, then description. Record role, worker, profile/config and reason in briefs, privately for blinded Eval. Ask to configure missing required roles/workers once sandbox issues are excluded. Continue independent work. Record any eligible worker switch.

Single roles name one worker. Start a fresh worker for every panel entry (`interrogate reviewers`, `arena runners`), including duplicates. Disclose repeated models. Prefer diversity. Never skip reviews, second opinions or Arena judging for lack of vendor diversity. Resolve why, reflect and small architect sketches here. Route large or contested designs to Arena.

## Artifacts and cleanup

Use only `<main checkout>/.audit/<task-slug>/` for controller artifacts. Exclude `.audit/` in `.git/info/exclude` unless tracked by convention. Give affected workers its absolute path. After merge or user-confirmed completion follow agent-workers cleanup. Delete session artifacts unless paused, retained by user/project for research or audit, or needed by retained worktrees. Report retained paths and reasons.
