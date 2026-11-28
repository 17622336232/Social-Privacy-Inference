"""Inspect the existing Codex login via public CLI methods. Never extract a credential."""
import argparse
import json
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.study_io import save


def inspect():
    out = {"model_requests": 0, "api_budget_usd": 0, "provider": "existing Codex login",
           "requested_model": "gpt-6.1-terra", "models": [], "quota": None, "errors": []}
    if not shutil.which("codex"):
        out["errors"].append("Codex CLI unavailable")
        return out
    login = subprocess.run(["codex", "login", "status"], capture_output=True, text=True, timeout=10)
    out["chatgpt_login_reported"] = "using ChatGPT" in (login.stdout + login.stderr)
    if not out["chatgpt_login_reported"]:
        out["errors"].append("no existing ChatGPT login confirmed")
        return out
    with tempfile.TemporaryDirectory(prefix="research-login-") as tmp:
        cmd = ["codex", "--no-daemon", "app-server", "-c", "sqlite_home="+json.dumps(tmp),
               "-c", "log_dir="+json.dumps(tmp), "--listen", "stdio://"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        incoming = queue.Queue()
        def pump():
            for line in proc.stdout:
                try:
                    incoming.put(json.loads(line))
                except ValueError:
                    continue
            incoming.put(None)
        threading.Thread(target=pump, daemon=True).start()

        def request(method, params, call_id):
            payload = {"method": method, "params": params, "id": call_id}
            proc.stdin.write(json.dumps(payload)+"\n")
            proc.stdin.flush()
            until = time.monotonic()+23
            while time.monotonic() < until:
                message = incoming.get(timeout=max(.01, until-time.monotonic()))
                if message is None:
                    raise RuntimeError("CLI closed its output")
                if message.get("id") == call_id:
                    if "error" in message:
                        err = message["error"]
                        raise RuntimeError(f"{method} failed ({err.get('code')}) "+str(err.get("message","")).split("https://")[0][:240])
                    return message["result"]
            raise TimeoutError(method)
        try:
            request("initialize", {"clientInfo":{"name":"study_preflight","version":"1.0"}}, 1)
            proc.stdin.write('{"method":"initialized","params":{}}\n')
            proc.stdin.flush()
            for method, params, idx in [("model/list",{"limit":100},2), ("account/rateLimits/read",{},3)]:
                try:
                    result = request(method,params,idx)
                    if idx == 2:
                        out["models"] = [{"model":m["model"],"efforts":[v["reasoningEffort"] for v in m.get("supportedReasoningEfforts",[])]} for m in result.get("data",[])]
                    else:
                        q = result.get("rateLimits") or {}
                        out["quota"] = {k:q.get(k) for k in ("primary","secondary","planType")}
                        out["credit_balance_present"] = bool((q.get("credits") or {}).get("hasCredits"))
                except (TimeoutError, RuntimeError, queue.Empty) as e:
                    out["errors"].append(f"{method}: {str(e) or 'timeout'}")
        except (BrokenPipeError, RuntimeError, queue.Empty) as e:
            out["errors"].append(str(e) or "timeout during initialization")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            errs=proc.stderr.read().lower()
            out["runtime_error_classes"]=[name for name, pattern in {"sqlite_unavailable":"unable to open database file","network":"error sending request","permission":"permission denied","read_only":"read-only file system","credentials":"unauthorized","connect":"connection refused"}.items() if pattern in errs]
    return out


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/model_inventory.json")
    args=parser.parse_args()
    record=inspect()
    save(args.output,record)
    print(json.dumps(record,ensure_ascii=False))
