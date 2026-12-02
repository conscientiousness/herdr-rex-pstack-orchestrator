#!/usr/bin/env python3
"""Verify the agent-workers storage rename: fallback, refusal, move, and reuse.

Run from the main checkout of this repository inside Rex, from a Claude Code
controller. The script makes real model calls with a Claude Code worker and
uses fresh XDG config and state roots under --output.

1. The pinned pre-rename `agent-workers` (--baseline, default 8a339af) leaves
   two closed records: a delivered repo task (store link) and a start_failed
   global task from a non-git cwd.
2. The working-tree `agent-workers` reads the old config and store without
   creating `agent-workers` directories, and starts a real task there.
   `migrate-storage` refuses while that task is open and moves nothing.
3. After delivery, `migrate-storage` moves both directories, leaves links at
   the old paths, and a rerun reports `already_migrated`. `list`, `stats`, and
   profile resolution match their pre-migration output, stored old absolute
   paths still resolve, and the baseline code still lists every task.
4. A new real task delivers with its index in the `agent-workers` store.
5. Separate roots holding both names make `migrate-storage` fail with
   `migrate_conflict` and change nothing.

Private logs and screens stay under --output. Public evidence is written to
--evidence and contains no local paths.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / 'skills/agent-workers/scripts'
HORCH = SCRIPTS / 'agent-workers.py'
OLD, NEW = 'herdr-orchestrator', 'agent-workers'
PROBE_FILE = 'skills/agent-workers/scripts/worker_runtime.py'
BASELINE_REVISION = '8a339af'  # last main commit before storage rename (#83)


def sh(argv, *, cwd=None, env=None, timeout=120):
    return subprocess.run([str(a) for a in argv], cwd=cwd, env=env, text=True,
                          capture_output=True, timeout=timeout)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree(path):
    """Names, link targets, and file hashes below path, for change detection."""
    rows = []
    for p in sorted(Path(path).rglob('*')):
        rel = str(p.relative_to(path))
        rows.append((rel, os.readlink(p) if p.is_symlink() else sha(p) if p.is_file() else 'dir'))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--caller-block', required=True, help='confirmed Rex block of this controller')
    parser.add_argument('--caller-text', required=True, help='unique visible controller text')
    parser.add_argument('--model', default='claude-sonnet-5-5')
    parser.add_argument('--effort', default='low')
    parser.add_argument('--output', required=True, type=Path, help='private artifact parent outside the repo')
    parser.add_argument('--evidence', type=Path, default=REPO / 'e2e/evidence/storage-migration.json')
    parser.add_argument('--baseline', default=BASELINE_REVISION,
                        help='pre-rename git revision used for the baseline check')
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
    root = Path(tempfile.mkdtemp(prefix='horch-storage-', dir=output))
    config_home, state_home = root / 'config', root / 'state'
    worker = (f'[workers.probe]\nharness = "claude"\nmodel = {json.dumps(args.model)}\n'
              f'effort = {json.dumps(args.effort)}\n')
    (config_home / OLD).mkdir(parents=True)
    (config_home / OLD / 'workers.toml').write_text('max_active_workers = 2\n' + worker)
    (config_home / OLD / 'workers.alt.toml').write_text('max_active_workers = 1\n' + worker)
    base_proc = sh(['git', 'rev-parse', '--verify', f'{args.baseline}^{{commit}}'], cwd=REPO)
    if base_proc.returncode != 0:
        parser.error(f'unknown --baseline revision: {args.baseline}')
    base = base_proc.stdout.strip()
    archive = subprocess.run(['git', 'archive', base, 'skills/agent-workers/scripts'], cwd=REPO,
                             capture_output=True, check=True).stdout
    (root / 'baseline').mkdir()
    subprocess.run(['tar', '-x', '-C', str(root / 'baseline')], input=archive, check=True)
    baseline = root / 'baseline/skills/agent-workers/scripts/agent-workers.py'
    plain = root / 'plain'
    plain.mkdir()
    brief = root / 'brief.md'
    brief.write_text(
        f'Read {PROBE_FILE} relative to your working directory. Write one line to answer.txt in your '
        'task directory: the file\'s line count, one space, then the first 12 hex characters of its '
        'SHA-256. Verify both with a shell command. Do not change any other file. Do not delegate. '
        'Write result.json last and finish.\n')
    probe = REPO / PROBE_FILE
    expected_answer = f'{len(probe.read_text().splitlines())} {sha(probe)[:12]}'
    assertions, phases, tasks = [], [], []
    began = time.monotonic()
    hashes = {p.name: sha(p) for p in (HORCH, Path(__file__))}
    status_before = sh(['git', 'status', '--porcelain'], cwd=REPO).stdout
    problem = None

    def check(name, ok):
        assertions.append({'name': name, 'ok': bool(ok)})
        print(f'{"PASS" if ok else "FAIL"}: {name}', flush=True)
        if not ok:
            raise RuntimeError(name)

    def cli(script, *argv, homes=(config_home, state_home), ok=True, timeout=200):
        env = {**os.environ, 'XDG_CONFIG_HOME': str(homes[0]), 'XDG_STATE_HOME': str(homes[1])}
        env.pop('AGENT_WORKERS_CONFIG', None)
        env.pop('AGENT_WORKERS_PROFILE', None)
        proc = sh([sys.executable, script, *argv], cwd=REPO, env=env, timeout=timeout)
        with (root / 'commands.log').open('a') as log:
            log.write(f'$ {script.parent.parent.parent.parent.name} {argv}\n{proc.stdout}\n{proc.stderr}\n')
        if ok and proc.returncode:
            raise RuntimeError(f'agent-workers {argv[0]} failed: {proc.stdout.strip()[-300:]}')
        return proc.returncode, [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def start(script, cwd):
        row = cli(script, 'run', 'probe', '--cwd', cwd, '--brief', brief,
                  '--caller-block', args.caller_block, '--caller-text', args.caller_text)[1][0]
        tasks.append((script, row))
        return row

    def deliver(script, row, name):
        waited = cli(script, 'wait', row['task_id'], '--max-seconds', '420', timeout=450)[1][-1]
        real = Path(row['task_dir'])
        task = json.loads((real / 'task.json').read_text())
        result = json.loads((real / 'result.json').read_text())
        sys.path.insert(0, str(SCRIPTS))
        import horch as module
        check(f'{name}: worker delivered a valid, checked result',
              waited['state'] == 'done' and waited.get('closed') is True
              and module.validate_result(result, task) == 'valid'
              and (real / 'answer.txt').read_text().strip() == expected_answer)
        phases.append({'phase': name, 'state': waited['state']})

    def same_config(obj):
        # Only the config directory name is expected to change.
        return json.dumps(obj, sort_keys=True).replace(str(config_home / NEW), str(config_home / OLD))

    def store_view(script=HORCH):
        listed = cli(script, 'list')[1]
        stats = cli(script, 'stats', '--no-samples')[1]
        return same_config([[(r['task_id'], r.get('state'), r.get('closed')) for r in listed], stats])

    try:
        # Phase 1: pre-rename code leaves records in the old namespace.
        row = start(baseline, REPO)
        deliver(baseline, row, 'pre-rename repo task')
        failed = start(baseline, plain)
        phases.append({'phase': 'pre-rename non-git task', 'state': failed['state']})
        check('pre-rename non-git task stops before submission',
              failed['state'] == 'start_failed' and Path(failed['task_dir']).parent == state_home / OLD / 'tasks')
        cli(baseline, 'close', failed['task_id'])
        old_records = {r['task_id']: Path(r['task_dir']) for _, r in tasks}

        # Phase 2: new code falls back to the old namespace.
        listed = cli(HORCH, 'list')[1]
        check('fallback lists both pre-rename tasks', {r['task_id'] for r in listed} == set(old_records))
        row = start(HORCH, REPO)
        check('fallback indexes the new task in the old store',
              (state_home / OLD / 'tasks' / row['task_id']).is_symlink()
              and not os.path.lexists(state_home / NEW) and not os.path.lexists(config_home / NEW))
        before = tree(state_home), tree(config_home)
        code, lines = cli(HORCH, 'migrate-storage', ok=False)
        check('migrate-storage refuses while a task is open',
              code == 1 and lines and lines[0].get('error') == 'tasks_open' and row['task_id'] in lines[0]['message']
              and (tree(state_home), tree(config_home)) == before)
        deliver(HORCH, row, 'fallback task')

        # Phase 3: migrate.
        view_before = store_view()
        profile_before = same_config(cli(HORCH, 'roles', '--profile', 'alt')[1])
        moved = cli(HORCH, 'migrate-storage')[1]
        check('migrate-storage moves config and state',
              sorted((m['kind'], m['status']) for m in moved) == [('config', 'moved'), ('state', 'moved')])
        check('old paths are links to the new directories',
              all((home / OLD).is_symlink() and (home / OLD).resolve() == home / NEW and (home / NEW).is_dir()
                  and not (home / NEW).is_symlink() for home in (config_home, state_home)))
        again = cli(HORCH, 'migrate-storage')[1]
        check('rerun reports already_migrated',
              sorted((m['kind'], m['status']) for m in again) == [('config', 'already_migrated'),
                                                                  ('state', 'already_migrated')])
        check('list and stats are unchanged after migration', store_view() == view_before)
        check('profile resolution is unchanged after migration',
              same_config(cli(HORCH, 'roles', '--profile', 'alt')[1]) == profile_before)
        check('stored pre-rename absolute paths still resolve',
              all((path / 'task.json').is_file() for path in old_records.values()))
        check('pre-rename code still lists every task through the links',
              {r['task_id'] for r in cli(baseline, 'list')[1]} == {r['task_id'] for _, r in tasks})

        # Phase 4: a new task after migration.
        row = start(HORCH, REPO)
        check('post-migration task is indexed in the agent-workers store',
              (state_home / NEW / 'tasks' / row['task_id']).is_symlink()
              and Path(row['task_dir']).parent == REPO / '.worktrees/.tasks')
        deliver(HORCH, row, 'post-migration task')

        # Phase 5: conflict.
        conflict = root / 'conflict'
        for home in ('config', 'state'):
            for name in (OLD, NEW):
                (conflict / home / name).mkdir(parents=True)
                (conflict / home / name / 'marker').write_text(name)
        snapshot = tree(conflict)
        code, lines = cli(HORCH, 'migrate-storage', homes=(conflict / 'config', conflict / 'state'), ok=False)
        check('both names present fails with migrate_conflict and changes nothing',
              code == 1 and lines and lines[0].get('error') == 'migrate_conflict' and tree(conflict) == snapshot)
        check('main checkout status unchanged', sh(['git', 'status', '--porcelain'], cwd=REPO).stdout == status_before)
    except (Exception, KeyboardInterrupt) as exc:
        problem = type(exc).__name__
        (root / 'failure.txt').write_text(str(exc))
    finally:
        cleanup = True
        for script, row in tasks:
            try:
                state = json.loads((Path(row['task_dir']) / 'state.json').read_text())
                if not state['closed']:
                    sh(['rex', 'capture', '-b', row['pane_id'], '--trim'])
                    cli(script, 'close', row['task_id'])
                cleanup &= json.loads((Path(row['task_dir']) / 'state.json').read_text())['closed'] is True
                cleanup &= 'not found' in sh(['rex', 'capture', '-b', row['pane_id']]).stderr
            except Exception:
                cleanup = False
        assertions.append({'name': 'owned blocks closed', 'ok': cleanup})
        assertions.append({'name': 'source stayed unchanged',
                           'ok': all(hashes[p.name] == sha(p) for p in (HORCH, Path(__file__)))})
        evidence = {
            'schema': 'horch/storage-migration-e2e/v1',
            'verdict': 'pass' if not problem and all(a['ok'] for a in assertions) else 'fail',
            'seconds': round(time.monotonic() - began),
            'baseline_revision': base,
            'source_hashes': hashes,
            'claude_code': sh(['claude', '--version']).stdout.strip(),
            'worker': {'harness': 'claude', 'model': args.model, 'effort': args.effort},
            'phases': phases, 'assertions': assertions, 'problem_category': problem,
        }
        (root / 'evidence.json').write_text(json.dumps(evidence, indent=2) + '\n')
        args.evidence.write_text(json.dumps(evidence, indent=2) + '\n')
        print(f'Private artifacts: {root}\nEvidence: {args.evidence}\nVerdict: {evidence["verdict"]}', flush=True)
    return 0 if evidence['verdict'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
