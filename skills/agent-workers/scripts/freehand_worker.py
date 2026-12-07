"""Bridge one Freehand headless run to the terminal worker status protocol."""

import json
import subprocess
import sys


def report(state):
    print(f"\x1b]7501;state={state}:app=freehand\x07", end="", flush=True)


def display(message):
    # Model output must not be able to emit terminal status or control sequences.
    print("".join(c for c in message if c.isprintable() or c in "\n\t"), flush=True)


def run(command, prompt):
    schema = None
    working = False
    result = None
    try:
        with subprocess.Popen([*command, "-p", "-", "--json"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              encoding="utf-8", errors="replace") as process:
            try:
                with process.stdin as stdin:
                    stdin.write(prompt)
            except BrokenPipeError:
                pass  # Freehand can reject its arguments before reading the prompt.
            for line in process.stdout:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                kind = event.get("type")
                if kind == "session":
                    schema = event.get("schema")
                    display(f"Freehand session: {event.get('id', '')}")
                elif kind == "model_call" and schema == 1 and not working:
                    report("working")
                    working = True
                elif kind == "tool_start":
                    display(f"Freehand tool: {event.get('name', '')}")
                elif kind == "result":
                    result = event
            exit_code = process.wait()
    except OSError as exc:
        display(f"Could not run Freehand: {exc}")
        return False
    if result and isinstance(result.get("summary"), str):
        display(result["summary"])
    if exit_code == 0 and working and result and result.get("status") == "done":
        return True
    display(f"Freehand did not complete the headless turn (exit {exit_code}); inspect the output above.")
    return False


def main(command):
    print("Freehand worker: waiting for a task.", flush=True)
    report("idle")
    for line in sys.stdin:
        if line.strip():
            report("done" if run(command, line) else "error")
            break
    # Retain native final status and diagnostics until agent-workers closes the terminal.
    for _ in sys.stdin:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
