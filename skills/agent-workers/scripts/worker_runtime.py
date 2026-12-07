import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Harness:
    label: str
    process_names: tuple[str, ...]
    effort_args: tuple[str, ...] = ("--effort", "{effort}")
    model_flag: str = "--model"
    provider_flag: str | None = None
    add_task_dir: bool = True
    controller_session_env: str | None = None
    worker_unset_env: tuple[str, ...] = ()
    legacy_session_aliases: tuple[str, ...] = ()
    legacy_session_source: str | None = None
    screen_blocker: str | None = None
    native_no_daemon: bool = False
    native_adapter: str | None = None
    rex_paste_delay: float = 0
    rex_idle_settle_seconds: float = 0
    startup_blocked_grace_seconds: float = 0


HARNESSES = {
    "pi": Harness("Pi", ("pi",), effort_args=("--thinking", "{effort}"),
                  provider_flag="--provider", add_task_dir=False,
                  worker_unset_env=("PI_SESSION_ID",), legacy_session_source="herdr:pi"),
    "codex": Harness("Codex", ("codex",), effort_args=("-c", 'model_reasoning_effort="{effort}"'),
                     model_flag="-m", controller_session_env="CODEX_THREAD_ID",
                     native_no_daemon=True, rex_paste_delay=0.3, rex_idle_settle_seconds=0.75),
    "claude": Harness("Claude Code", ("claude", "claude-code"),
                      controller_session_env="CLAUDE_CODE_SESSION_ID", worker_unset_env=("CLAUDECODE",)),
    "agy": Harness("Antigravity", ("agy", "antigravity"),
                   controller_session_env="ANTIGRAVITY_CONVERSATION_ID",
                   legacy_session_aliases=("antigravity-cli",), screen_blocker="esc to dismiss",
                   rex_paste_delay=0.3, rex_idle_settle_seconds=0.75,
                   startup_blocked_grace_seconds=3.0),
    "freehand": Harness("Freehand", ("freehand",), provider_flag="--provider", add_task_dir=False,
                        native_adapter="freehand_worker.py"),
}

CONTROLLER_SESSION_ENV = {key: spec.controller_session_env for key, spec in HARNESSES.items()
                          if spec.controller_session_env}
ALL_HARNESS_PROCESS_NAMES = {name for spec in HARNESSES.values() for name in spec.process_names}
WORKER_UNSET_ENV = set(CONTROLLER_SESSION_ENV.values()) | {
    key for spec in HARNESSES.values() for key in spec.worker_unset_env
}


def worker_command(harness, program, argv):
    adapter = HARNESSES[harness].native_adapter
    prefix = [sys.executable, str(Path(__file__).resolve().with_name(adapter))] if adapter else []
    return [*prefix, program, *argv]


def freehand_extra_args_valid(args):
    # Agent-workers owns the prompt, output format, and fresh-session policy.
    tokens = iter(args)
    for token in tokens:
        flag, equals, value = token.partition("=")
        if flag not in ("--api-base", "--api-key-env"):
            return False
        value = value if equals else next(tokens, "")
        if not value.strip() or value.startswith("-"):
            return False
    return True


def worker_environment(*, include_xdg=False):
    keys = ("PATH",)
    if include_xdg:
        keys += ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR")
    return {key: os.environ[key] for key in keys if key in os.environ}
