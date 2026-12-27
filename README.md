# Long Job Supervisor for Codex

[简体中文](README.zh-CN.md) · [Examples](examples/README.md) · [MIT](LICENSE)

Run a long command locally or over SSH and let Codex wait for a result, stage change or health alert. A detached Python worker samples the job and saves events on the execution host. The model can stay idle between events.

## Install

Use a recent Codex CLI with `codex plugin` and Python 3.9+ available as `python3` on the client's PATH. No pip packages are required.

```sh
codex plugin marketplace add ZhuJiwei111/codex-long-job-supervisor
codex plugin add long-job-supervisor@long-job-tools
```

Start a new Codex session. Try this in a trusted project:

> Use $supervise-long-jobs to run a smoke test in the current directory. Have Python sleep for five seconds and print 42. Wait for the completion event, verify the log and acknowledge the event.

To use a local checkout instead, replace the repository name in the first command with its absolute path. If your interpreter has a different name, set the MCP command in [the local manifest](plugins/long-job-supervisor/.mcp.json) to its absolute path before installing.

## How it works

1. The [skill](plugins/long-job-supervisor/skills/supervise-long-jobs/SKILL.md) launches a command through the CLI or attaches a read-only observer to a known process.
2. The worker records identities, captures output for launched commands and writes the terminal result atomically. Optional [monitors](plugins/long-job-supervisor/skills/supervise-long-jobs/references/observation-contracts.md) cover disk space, heartbeat files and Linux NVIDIA process activity.
3. MCP blocks in `wait_event` or `wait_any`. After reconnecting, use `list_jobs` and `inspect_job` to find unacknowledged events. Acknowledge each handled event with `ack_event`. Interrupting a wait leaves the command running.

The execution host must stay up. Closing Codex delays handling until a client reconnects. The plugin cannot reopen a chat, automatically retry commands or verify scientific results. A launcher that exits early only reports its own result. Observing an existing process cannot recover its exit code.

## Before running real work

- Use only commands and hosts you trust. The worker inherits the launcher's permissions. Keep secrets out of arguments and output. Protect logs in `~/.local/state/long-job-supervisor` or set `PLJS_STATE_ROOT` consistently for the CLI and server.
- For remote jobs, follow the [SSH setup](plugins/long-job-supervisor/skills/supervise-long-jobs/references/remote-access.md). Keep project connection files private.
- The [quota-aware batch example](examples/README.md#quota-aware-batch) is optional. It previews capacity by default. Running a batch uses your Codex allowance.

## Test from a checkout

```sh
python3 -m unittest discover -s plugins/long-job-supervisor/tests
python3 -m unittest discover -s examples
```
