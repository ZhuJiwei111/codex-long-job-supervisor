"""Finite, read-only Codex batch. Preview by default. Run from a trusted Git repo."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import time
from threading import Timer


def read_limits():
    requests = [
        {"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "quota_preview", "version": "1.0.0"}}},
        {"method": "initialized"},
        {"id": 2, "method": "account/rateLimits/read"},
    ]
    # Keep stdin open while the server handles the request.
    with subprocess.Popen(["codex", "app-server"], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as server:
        timeout = Timer(25, server.kill)
        timeout.start()
        try:
            for request in requests:
                print(json.dumps(request), file=server.stdin, flush=True)
                if "id" not in request:
                    continue
                for line in server.stdout:
                    reply = json.loads(line)
                    if reply.get("id") == request["id"]:
                        if "error" in reply:
                            raise RuntimeError("Codex request failed: " + request["method"])
                        break
                else:
                    raise RuntimeError("App Server disconnected")
            result = reply["result"]
            limits = (result.get("rateLimitsByLimitId") or {}).get("codex") or result["rateLimits"]
            if limits.get("limitId") != "codex":
                raise ValueError("No Codex quota bucket")
            return {"allowed": result.get("ordinaryUsageAllowed", True)
                    and not limits.get("spendControlReached") and not limits.get("rateLimitReachedType"),
                    "windows": [limits[k] for k in ("primary", "secondary") if limits.get(k)]}
        finally:
            timeout.cancel()
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()


def capacity(data, now, maximum, reserve, rate):
    if not data["windows"]:
        raise ValueError("Missing quota windows")
    count = maximum if data["allowed"] else 0
    for window in data["windows"]:
        used = window["usedPercent"]
        hours = (window["resetsAt"] - now) / 3600
        if not 0 <= used <= 100 or hours <= 0:
            raise ValueError("Invalid or stale quota")
        count = min(count, math.floor((100 - used - reserve) / (rate * hours)))
    return max(0, count)


def run(args, sample, launch, clock=time.time, sleep=time.sleep):
    pending = list(args.prompts)
    active = []
    deadline = None
    try:
        while True:
            for child in active[:]:
                if child.poll() is not None:
                    active.remove(child)
                    if child.returncode:
                        raise RuntimeError("Child failed; inspect its log")
            if not pending and args.run:
                return
            if deadline is not None and clock() >= deadline:
                break
            data = sample()
            now = clock()
            count = capacity(data, now, args.maximum, args.reserve, args.rate)
            if deadline is None:
                deadline = min(w["resetsAt"] for w in data["windows"])
            print(f"slots={count} active={len(active)} queued={len(pending)} stop={deadline}", flush=True)
            if not args.run:
                return
            while pending and len(active) < count and clock() < deadline:
                active.append(launch(pending[0]))
                pending.pop(0)
            if pending:
                sleep(min(60, max(0, deadline - clock())))
        raise RuntimeError(f"Reset reached with {len(pending)} undispatched prompts")
    finally:
        failures = [p for p in active if p.wait() != 0]
        if failures:
            raise RuntimeError("One or more children failed")


def launch(prompt):
    with prompt.open("rb") as source, Path(str(prompt) + ".log").open("xb") as log:
        return subprocess.Popen(["codex", "exec", "--ephemeral", "--sandbox", "read-only", "-"],
                                stdin=source, stdout=log, stderr=subprocess.STDOUT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rate", type=float, required=True, help="percentage points per worker-hour")
    parser.add_argument("--maximum", type=int, default=2)
    parser.add_argument("--reserve", type=float, default=10)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("prompts", nargs="*", type=Path)
    args = parser.parse_args()
    if not (0 < args.rate < math.inf and 0 <= args.reserve < 100 and args.maximum >= 1):
        parser.error("Invalid rate, reserve or maximum")
    if args.run and not args.prompts:
        parser.error("Supply prompt files")
    run(args, read_limits, launch)
