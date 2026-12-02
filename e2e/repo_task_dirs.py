#!/usr/bin/env python3
"""Verify that repo-local task directories remove Claude Code's per-task prompt.

Run from the main checkout of this repository inside Rex, from a Claude Code
controller. The script makes real model calls with a Claude Code worker.

1. Store layout (no workers): a non-git cwd keeps the global store; a fresh repo
   gets `/.worktrees/` appended to its exclude file exactly once, on its own
   line; a dangling store link does not break `list`.
2. Baseline: the pinned pre-change `agent-workers` (--baseline, default 60bb7ae)
   starts a Claude worker in a linked worktree with a fresh, untrusted state
   root. Claude stops at "Adding a new directory" and the brief stays unsent.
3. Candidate: the working-tree `agent-workers` runs the same worker twice, once
   in the main checkout and once in the linked worktree. Both deliver without a
   prompt, and their task directories live under `.worktrees/.tasks/`.

Private screens and diagnostics stay under --output. Public evidence is written
to --evidence and contains no local paths.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / 'skills/agent-workers/scripts'
HORCH = SCRIPTS / 'agent-workers.py'
PROBE_FILE = 'skills/agent-workers/scripts/worker_runtime.py'
PROMPT_TEXT = 'Adding a new directory'
BASELINE_REVISION = '60bb7ae'  # last main commit before repo-local task directories (#82)


def sh(argv, *, cwd=None, env=None, timeout=120):
    return subprocess.run([str(a) for a in argv], cwd=cwd, env=env, text=True,
                          capture_output=True, timeout=timeout)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--caller-block', required=True, help='confirmed Rex block of this controller')
    parser.add_argument('--caller-text', required=True, help='unique visible controller text')
    parser.add_argument('--model', default='claude-sonnet-5-5')
    parser.add_argument('--effort', default='low')
    parser.add_argument('--output', required=True, type=Path, help='private artifact parent outside the repo')
    parser.add_argument('--evidence', type=Path, default=REPO / 'e2e/evidence/repo-task-dirs.json')
    parser.add_argument('--baseline', default=BASELINE_REVISION,
                        help='pre-change git revision used for the baseline check')
    args = parser.parse_args()
    if Path.cwd().resolve() != REPO:
        parser.error('run from the main checkout root (the controller cwd)')
    output = args.output.expanduser().resolve()
    if output == REPO or REPO in output.parents:
        parser.error('--output must be outside the repo')
    claude_json = Path.home() / '.claude.json'
    claude_projects = json.loads(claude_json.read_text()).get('projects', {}) if claude_json.is_file() else {}
    trusted = [Path(k) for k, v in claude_projects.items() if v.get('hasTrustDialogAccepted')]
    if any(t == output or t in output.parents for t in trusted):
        parser.error('--output must not be under a folder Claude Code already trusts')
    output.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='horch-repo-tasks-', dir=output))
    config = root / 'workers.toml'
    config.write_text(f'max_active_workers = 2\n[workers.probe]\nharness = "claude"\n'
                      f'model = {json.dumps(args.model)}\neffort = {json.dumps(args.effort)}\n')
    base_proc = sh(['git', 'rev-parse', '--verify', f'{args.baseline}^{{commit}}'], cwd=REPO)
    if base_proc.returncode != 0:
        parser.error(f'unknown --baseline revision: {args.baseline}')
    base = base_proc.stdout.strip()
    baseline_scripts = root / 'baseline'
    baseline_scripts.mkdir()
    archive = subprocess.run(['git', 'archive', base, 'skills/agent-workers/scripts'], cwd=REPO,
                             capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(baseline_scripts)], input=archive, check=True)
    baseline_horch = baseline_scripts / 'skills/agent-workers/scripts/agent-workers.py'
    fixture = REPO / '.worktrees' / f'e2e-repo-tasks-{secrets.token_hex(3)}'
    assertions, tasks, observations = [], [], []
    began = time.monotonic()
    hashes = {p.name: sha(p) for p in (HORCH, Path(__file__))}
    status_before = sh(['git', 'status', '--porcelain'], cwd=REPO).stdout
    problem = None

    def check(name, ok):
        assertions.append({'name': name, 'ok': bool(ok)})
        print(f'{"PASS" if ok else "FAIL"}: {name}', flush=True)
        if not ok:
            raise RuntimeError(name)

    def horch(script, state, *argv, timeout=200):
        env = {**os.environ, 'XDG_STATE_HOME': str(state)}
        proc = sh([sys.executable, script, *argv], cwd=REPO, env=env, timeout=timeout)
        (root / 'commands.log').open('a').write(f'$ {argv}\n{proc.stdout}\n{proc.stderr}\n')
        if proc.returncode:
            raise RuntimeError(f'agent-workers {argv[0]} failed: {proc.stderr.strip()[-300:]}')
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def start(script, state, cwd, brief):
        row = horch(script, state, 'run', 'probe', '--config', config, '--cwd', cwd, '--brief', brief,
                    '--caller-block', args.caller_block, '--caller-text', args.caller_text)[0]
        tasks.append((script, state, row))
        return row

    def screen(row, name):
        text = sh(['rex', 'capture', '-b', row['pane_id'], '--trim']).stdout
        (root / f'{name}-screen.txt').write_text(text)
        return text

    try:
        # Phase 1: store layout without workers.
        sys.path.insert(0, str(SCRIPTS))
        import horch as module
        os.environ['XDG_STATE_HOME'] = str(root / 'state-layout')
        plain = root / 'plain'
        plain.mkdir()
        task_id, directory = module.reserve_task_dir(plain)
        check('non-git cwd keeps the global task store', directory == module.tasks_root() / task_id)
        repo = root / 'fresh-repo'
        sh(['git', 'init', '-q', repo])
        exclude = repo / '.git/info/exclude'
        exclude.write_text('# no trailing newline')
        task_id, directory = module.reserve_task_dir(repo)
        module.make_task_dir(task_id, directory)
        module.reserve_task_dir(repo)
        lines = exclude.read_text().splitlines()
        check('fresh repo gets one exclude line on its own line',
              lines == ['# no trailing newline', '/.worktrees/'])
        check('repo task directory is ignored',
              sh(['git', 'check-ignore', '-q', directory], cwd=repo).returncode == 0
              and sh(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=repo).stdout == '')
        link = module.tasks_root() / task_id
        check('store entry links to the repo task directory',
              link.is_symlink() and link.resolve() == directory.resolve())
        (directory / 'task.json').write_text('{}')
        sh(['rm', '-rf', repo])
        listed = horch(HORCH, root / 'state-layout', 'list')
        check('list tolerates a dangling store link', listed == [])

        # Phase 2: baseline in a linked worktree with an untrusted state root.
        check('fixture worktree created',
              sh(['git', 'worktree', 'add', '--detach', fixture, 'HEAD'], cwd=REPO).returncode == 0)
        brief = root / 'brief.md'
        brief.write_text(
            f'Read {PROBE_FILE} relative to your working directory. Write one line to answer.txt in your '
            'task directory: the file\'s line count, one space, then the first 12 hex characters of its '
            'SHA-256. Verify both with a shell command. Do not change any other file. Do not delegate. '
            'Write result.json last and finish.\n')
        baseline_state = root / 'state-baseline'
        row = start(baseline_horch, baseline_state, fixture, brief)
        text = screen(row, 'baseline')
        state = json.loads((Path(row['task_dir']) / 'state.json').read_text())
        observations.append({'phase': 'baseline', 'state': state['state'], 'submission': state['submission'],
                             'prompt_seen': PROMPT_TEXT in text})
        check('baseline Claude worker stops at the per-task directory prompt',
              PROMPT_TEXT in text and state['state'] == 'start_failed' and state['submission'] == 'not_sent')
        horch(baseline_horch, baseline_state, 'close', row['task_id'])

        # Phase 3: candidate in the main checkout and in the linked worktree.
        candidate_state = root / 'state-candidate'
        for name, cwd in (('main-checkout', REPO), ('linked-worktree', fixture)):
            row = start(HORCH, candidate_state, cwd, brief)
            real = Path(row['task_dir'])
            check(f'{name}: task directory lives in the main checkout',
                  real.parent == REPO / '.worktrees/.tasks')
            check(f'{name}: store entry links to it',
                  (candidate_state / 'agent-workers/tasks' / row['task_id']).resolve() == real)
            check(f'{name}: worker started without a prompt', row['state'] == 'running')
            waited = horch(HORCH, candidate_state, 'wait', row['task_id'], '--config', config,
                           '--max-seconds', '420', timeout=450)[-1]
            text = screen(row, name)
            observations.append({'phase': name, 'state': waited['state'], 'prompt_seen': PROMPT_TEXT in text})
            check(f'{name}: no directory prompt on screen', PROMPT_TEXT not in text)
            check(f'{name}: worker delivered', waited['state'] == 'done')
            task = json.loads((real / 'task.json').read_text())
            result = json.loads((real / 'result.json').read_text())
            check(f'{name}: result identity is valid',
                  module.validate_result(result, task) == 'valid' and result['status'] == 'completed')
            probe = cwd / PROBE_FILE
            expected = f'{len(probe.read_text().splitlines())} {sha(probe)[:12]}'
            check(f'{name}: worker answer matches the checked file',
                  (real / 'answer.txt').read_text().strip() == expected)
            check(f'{name}: task directory is ignored by git',
                  sh(['git', 'check-ignore', '-q', real], cwd=REPO).returncode == 0)
            horch(HORCH, candidate_state, 'close', row['task_id'])
        check('main checkout status unchanged', sh(['git', 'status', '--porcelain'], cwd=REPO).stdout == status_before)
        check('fixture worktree unchanged',
              sh(['git', 'status', '--porcelain', '--ignored'], cwd=fixture).stdout == '')
    except (Exception, KeyboardInterrupt) as exc:
        problem = type(exc).__name__
        (root / 'failure.txt').write_text(str(exc))
    finally:
        cleanup = True
        for script, state, row in tasks:
            try:
                if not json.loads((Path(row['task_dir']) / 'state.json').read_text())['closed']:
                    horch(script, state, 'close', row['task_id'])
                cleanup &= json.loads((Path(row['task_dir']) / 'state.json').read_text())['closed'] is True
                cleanup &= 'not found' in sh(['rex', 'capture', '-b', row['pane_id']]).stderr
            except Exception:
                cleanup = False
        if fixture.exists():
            clean = sh(['git', 'status', '--porcelain', '--ignored'], cwd=fixture).stdout == ''
            cleanup &= clean and sh(['git', 'worktree', 'remove', fixture], cwd=REPO).returncode == 0
        assertions.append({'name': 'owned blocks closed and fixture worktree removed', 'ok': cleanup})
        assertions.append({'name': 'source stayed unchanged',
                           'ok': all(hashes[p.name] == sha(p) for p in (HORCH, Path(__file__)))})
        evidence = {
            'schema': 'horch/repo-task-dirs-e2e/v1',
            'verdict': 'pass' if not problem and all(a['ok'] for a in assertions) else 'fail',
            'seconds': round(time.monotonic() - began),
            'baseline_revision': base,
            'source_hashes': hashes,
            'claude_code': sh(['claude', '--version']).stdout.strip(),
            'worker': {'harness': 'claude', 'model': args.model, 'effort': args.effort},
            'phases': observations, 'assertions': assertions, 'problem_category': problem,
        }
        (root / 'evidence.json').write_text(json.dumps(evidence, indent=2) + '\n')
        args.evidence.write_text(json.dumps(evidence, indent=2) + '\n')
        print(f'Private artifacts: {root}\nEvidence: {args.evidence}\nVerdict: {evidence["verdict"]}', flush=True)
    return 0 if evidence['verdict'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
