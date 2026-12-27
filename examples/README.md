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
