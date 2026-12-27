# Examples

Run these commands from a checkout. The shell examples assume a POSIX shell and Python 3.9+.

```sh
PY=$(command -v python3)
SUP="$PWD/plugins/long-job-supervisor/scripts/supervisor.py"
"$PY" "$SUP" capabilities
```

## Basic job

```sh
"$PY" "$SUP" start --name demo --cwd "$PWD" -- "$PY" -c 'import time; time.sleep(5); print(42)'
```

Give the returned job ID to Codex and ask it to wait, verify the output and acknowledge the event. To inspect it yourself, use `"$PY" "$SUP" status JOB_ID`.

## GPU training

Use your own trusted training script and an assigned GPU. On Linux confirm the capability probe supports process monitoring and driver PIDs match the host's process namespace. In a container, verify the mapping independently. Skip this monitor when uncertain.

```sh
"$PY" "$SUP" start --name training --cwd "$PWD" \
  --monitor '{"kind":"gpu_process_idle","devices":[0],"mode":"any","utilization_below_percent":5,"duration_seconds":900,"startup_grace_seconds":300}' \
  -- "$PY" train.py
```

The monitor observes GPU 0. Configure device selection in the training environment separately. An alert requests investigation and leaves training running.

## Quota-aware batch

Use a ChatGPT-authenticated Codex CLI that supports [App Server rate limits](https://developers.openai.com/codex/app-server/). Run this preview in a trusted Git repository.

```sh
"$PY" examples/quota.py --rate 2 --maximum 4 --reserve 10
```

The example assumes a worker uses two percentage points per hour, caps concurrency at four and reserves ten percentage points. For each returned Codex window it divides the remaining spendable percentage points by the hours to reset and the estimated hourly rate, rounds down and takes the lowest cap. A long window can produce zero slots. Choose a rate from your own usage. This estimate uses the same rate for all windows.

For a real batch, supply trusted prompt files outside the repository, one task per file. The following command spends Codex quota. Each file is passed over stdin to an ephemeral, read-only `codex exec` in the current working directory. Private output goes next to the prompt as a new `.log` file. Existing logs block reuse.

```sh
"$PY" "$SUP" start --name review-batch --cwd "$PWD" -- \
  "$PY" "$PWD/examples/quota.py" --rate 2 --maximum 4 --reserve 10 --run \
  "$HOME/review-prompts/"*.txt
```

Ask Codex to wait for the returned job ID. Every minute the script checks quota before admitting more work. A lower cap lets active children drain. A failed sample or detected child failure stops new dispatches. At the first original reset deadline the script stops admitting jobs and reports any undispatched work as a failure. It waits for running children, which may finish after reset. There is no automatic retry or crash recovery for the queue. Check logs before resubmitting. Other sessions, delayed readings and running children can consume the reserve.
