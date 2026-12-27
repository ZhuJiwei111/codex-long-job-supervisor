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

## When to use it

| Workload | What Codex can wait for |
| --- | --- |
| Builds and downloads | Command completion or failure, or a low disk space alert |
| Data processing | A stage change published by the pipeline or a stale heartbeat |
| Model training | Sustained low GPU activity in the target process tree on supported Linux hosts |
| Parallel evaluations | The next pending event across several registered jobs with `wait_any` |

## How it works

The [skill](plugins/long-job-supervisor/skills/supervise-long-jobs/SKILL.md) starts a detached worker on the execution host or attaches a read-only observer to an existing process. The worker saves events there so a client can reconnect later.

```text
Codex ── CLI ──▶ Worker ──▶ Command
  │                │
  │                ▼
  └── MCP wait ◀── Event store
```

1. **Run.** The worker records process identities, captures output for commands it launches and writes the exit result atomically. For remote jobs, follow the [SSH setup](plugins/long-job-supervisor/skills/supervise-long-jobs/references/remote-access.md).
2. **Wait.** The MCP server handles `wait_event` or `wait_any` without repeated model calls. Configure [monitors and stage snapshots](plugins/long-job-supervisor/skills/supervise-long-jobs/references/observation-contracts.md) for alerts or intermediate events.
3. **Resume.** After a disconnect, use `list_jobs` and `inspect_job` to find pending events. Check the current state and outputs, then call `ack_event` for each handled event. Interrupting a wait leaves the command running.

## Operational limits

- The execution host must stay up. The plugin cannot reopen a closed chat or retry failed commands. An alert leaves the decision to you.
- Supervise a command that waits for all intended work. A launcher that exits early reports only its own result. Observing an existing process cannot recover its exit code. Verify outputs separately.
- Use trusted commands and hosts. Workers inherit the launcher's permissions. Keep credentials out of arguments and output. Protect project connection files and logs in `~/.local/state/long-job-supervisor`. To move the state directory, set `PLJS_STATE_ROOT` consistently for the CLI and MCP server.

## Test from a checkout

```sh
python3 -m unittest discover -s plugins/long-job-supervisor/tests
```
