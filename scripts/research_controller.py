"""Resume research stages from a local manifest and verified subprocess receipts.

A manifest may append new stage IDs to an existing study. Attempted definitions
stay frozen. The dispatcher supplies an attempt-specific SPI_STUDY_RECEIPT path.
Workers publish the result atomically and list the evidence they actually wrote
or inspected. A receipt may activate a registered deferred stage.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = "research/trace_v9/stages.json"
DEFAULT_STATE = "artifacts/local/v9/study_controller.json"
KINDS = {"offline", "diagnosis", "expert", "model", "formal", "acceptance"}
OUTCOMES = {
    "BATCH_COMPLETE", "CANDIDATE_FAILED", "DIAGNOSIS_REQUIRED",
    "EXPERT_REVIEW_REQUIRED", "FORMAL_TEST_LOCKED", "RESOURCE_BLOCKED",
    "USER_PAUSED", "SCIENTIFIC_LIMIT_REACHED", "PROJECT_COMPLETE",
}
RETRYABLE = {"RESOURCE_BLOCKED", "DIAGNOSIS_REQUIRED", "FORMAL_TEST_LOCKED", "USER_PAUSED"}
MAX_SUBMISSIONS = 200
MAX_MODEL_SECONDS = 7200
ID_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}\Z")


class ControllerError(ValueError):
    pass


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(tmp, path)
            dir_fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            tmp.unlink(missing_ok=True)


def file_sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inside(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ControllerError("Expected a project-relative file path")
    path = (root / name).resolve()
    if root not in path.parents:
        raise ControllerError(f"Path escapes the project: {name}")
    return path


def string_list(value):
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def dependencies(stage):
    return {**dict.fromkeys(stage.get("after", []), ["BATCH_COMPLETE"]), **stage.get("on", {})}


def uses_model(stage):
    return stage["kind"] == "model" or (stage["kind"] == "formal" and "submission_limit" in stage)


def timeout(stage):
    ceiling = MAX_MODEL_SECONDS if uses_model(stage) else 86400
    seconds = stage.get("timeout_seconds", 900)
    if type(seconds) is not int or not 1 <= seconds <= ceiling:
        raise ControllerError(f"Invalid timeout for {stage['id']}")
    return seconds


def load_manifest(root, path):
    payload = read_json(path)
    if not isinstance(payload, dict) or payload.get("schema") != 1 or not isinstance(payload.get("stages"), list):
        raise ControllerError("Invalid stage manifest schema")
    stages, receipts = {}, set()
    for stage in payload["stages"]:
        if not isinstance(stage, dict):
            raise ControllerError("Invalid stage definition")
        key = stage.get("id")
        if not isinstance(key, str) or not ID_PATTERN.fullmatch(key) or key in stages:
            raise ControllerError(f"Invalid or duplicate stage ID: {key}")
        argv, kind = stage.get("argv"), stage.get("kind")
        if not isinstance(kind, str) or kind not in KINDS or not string_list(argv) or not argv:
            raise ControllerError(f"Invalid command or kind for {key}")
        receipt = inside(root, stage.get("receipt"))
        if receipt.suffix != ".json" or receipt in receipts:
            raise ControllerError(f"Invalid or duplicate receipt path for {key}")
        receipts.add(receipt)
        if not string_list(stage.get("after", [])) or not string_list(stage.get("requires_files", [])):
            raise ControllerError(f"Invalid dependencies for {key}")
        for item in stage.get("requires_files", []):
            inside(root, item)
        terms = stage.get("on", {})
        if not isinstance(terms, dict) or any(
            not string_list(values) or not values or not set(values) <= OUTCOMES for values in terms.values()
        ):
            raise ControllerError(f"Invalid routing outcomes for {key}")
        if type(stage.get("deferred", False)) is not bool or type(stage.get("on_idle", False)) is not bool:
            raise ControllerError(f"Invalid scheduling flags for {key}")
        if stage.get("on_idle") and (kind != "diagnosis" or stage.get("deferred")):
            raise ControllerError(f"Idle stage {key} must be an available diagnosis")
        if uses_model(stage):
            limit = stage.get("submission_limit")
            if type(limit) is not int or not 1 <= limit <= MAX_SUBMISSIONS:
                raise ControllerError(f"Register between 1 and {MAX_SUBMISSIONS} submissions for {key}")
        timeout(stage)
        stages[key] = stage
    unchecked, checked = set(stages), set()
    while unchecked:
        ready = {key for key in unchecked if dependencies(stages[key]).keys() <= checked}
        if not ready:
            raise ControllerError(f"Unknown or cyclic stage dependencies: {', '.join(sorted(unchecked))}")
        checked.update(ready)
        unchecked.difference_update(ready)
    for field, kind in (("acceptance_stage", "acceptance"), ("independent_review_stage", "expert")):
        if field in payload and stages.get(payload[field], {}).get("kind") != kind:
            raise ControllerError(f"Invalid {field}")
    gate = payload.get("formal_gate")
    if gate is not None:
        if not isinstance(gate, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(gate.get("sha256"))):
            raise ControllerError("Formal gate requires an exact SHA-256")
        inside(root, gate.get("path"))
    return payload, stages


@contextmanager
def exclusive(lock_path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ControllerError("The study controller or its last child is still running") from None
        yield handle.fileno()


def lock_is_held(lock_path):
    try:
        with lock_path.open("rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True
    return False


class Study:
    def __init__(self, root, manifest_path, state_path, reader=None, allow_model=False):
        self.root = root
        self.manifest_path = manifest_path
        self.manifest, self.stages = load_manifest(root, manifest_path)
        self.path = state_path
        self.lock = state_path.with_suffix(".lock")
        self.pause = state_path.with_suffix(".paused.json")
        self.reader = reader
        self.allow_model = allow_model
        self.state = self.read_state()

    def read_state(self):
        if not self.path.exists():
            return {"schema": 1, "stages": {}, "activated": [], "resource_reviews": []}
        state = read_json(self.path)
        if not isinstance(state, dict) or state.get("schema") != 1:
            raise ControllerError("Invalid controller state schema")
        self.validate_registrations(state, self.stages)
        return state

    @staticmethod
    def validate_registrations(state, stages):
        for key, record in state["stages"].items():
            if key not in stages or record["registration_sha256"] != record_sha(stages[key]):
                raise ControllerError(f"Keep attempted stage {key} unchanged and use a new ID for revisions")
        if set(state["activated"]) - stages.keys():
            raise ControllerError("Previously activated stages must remain registered")

    def refresh_registrations(self):
        manifest, stages = load_manifest(self.root, self.manifest_path)
        self.validate_registrations(self.state, stages)
        self.manifest, self.stages = manifest, stages

    def save(self):
        self.state["updated_at"] = stamp()
        write_json(self.path, self.state)

    def last(self, key):
        attempts = self.state["stages"].get(key, {}).get("attempts", [])
        return attempts[-1] if attempts else {}

    def outcome(self, key):
        last = self.last(key)
        return last.get("outcome") if last.get("status") == "FINISHED" else None

    def formal_gate(self):
        gate = self.manifest.get("formal_gate")
        if not gate:
            return {}
        path = inside(self.root, gate["path"])
        if not path.is_file() or file_sha(path) != gate["sha256"]:
            return {}
        try:
            payload = read_json(path)
        except (OSError, ValueError):
            return {}
        if not isinstance(payload, dict) or payload.get("decision") != "FORMAL_READY":
            return {}
        exact = payload.get("registration_sha256", {})
        if not isinstance(exact, dict):
            return {}
        return {
            key: value for key, value in exact.items()
            if key in self.stages and self.stages[key]["kind"] == "formal" and value == record_sha(self.stages[key])
        }

    def availability(self, stage, states, gate, remaining):
        key = stage["id"]
        last = self.last(key)
        if last and last["status"] != "RETRY_REGISTERED":
            return last.get("outcome", "RUNNING"), last.get("detail", "")
        if stage.get("deferred") and key not in self.state["activated"]:
            return "DORMANT", ""
        for dep, permitted in dependencies(stage).items():
            dep_status = states[dep][0]
            result = self.outcome(dep)
            if dep_status == "SKIPPED" or (result is not None and result not in permitted):
                return "SKIPPED", f"{dep} ended with {dep_status}"
        for dep, permitted in dependencies(stage).items():
            if self.outcome(dep) not in permitted:
                return "WAITING", f"Waiting for {dep}"
        if stage["kind"] == "formal" and gate.get(key) != record_sha(stage):
            return "FORMAL_TEST_LOCKED", "No frozen exact launch authorization for this stage"
        missing = [name for name in stage.get("requires_files", []) if not inside(self.root, name).is_file()]
        if missing:
            state = "EXPERT_REVIEW_REQUIRED" if stage["kind"] == "expert" else "RESOURCE_BLOCKED"
            return state, "Missing " + ", ".join(missing)
        if uses_model(stage):
            reason = self.model_block(remaining)
            if reason:
                return "RESOURCE_BLOCKED", reason
        return "READY", ""

    def model_block(self, remaining):
        if not self.allow_model:
            return "Model dispatch is inactive for this invocation"
        if self.reader is None or not self.reader.is_file() or not os.access(self.reader, os.X_OK):
            return "The registered reader executable is missing or not executable"
        if not remaining:
            return "A prior model attempt lacks an exact submission receipt; reconcile it before further model dispatch"
        return ""

    def states(self):
        gate, states = self.formal_gate(), {}
        model_accounted = all(
            not self.last(key).get("submission_count_unknown")
            or "reconciled_model_submissions" in self.last(key) for key in self.stages
        )
        while len(states) < len(self.stages):
            for key, stage in self.stages.items():
                if key not in states and dependencies(stage).keys() <= states.keys():
                    states[key] = self.availability(stage, states, gate, model_accounted)
        return states

    def view(self):
        states = self.states()
        satisfied_reviews = {
            dependency: key
            for key, stage in self.stages.items()
            if stage["kind"] == "expert" and self.outcome(key) == "BATCH_COMPLETE"
            for dependency, permitted in dependencies(stage).items()
            if "EXPERT_REVIEW_REQUIRED" in permitted and self.outcome(dependency) == "EXPERT_REVIEW_REQUIRED"
        }
        values = {status for key, (status, _) in states.items() if key not in satisfied_reviews}
        blockers = {"RESOURCE_BLOCKED", "EXPERT_REVIEW_REQUIRED", "WAITING", "FORMAL_TEST_LOCKED"}
        status, detail = "DIAGNOSIS_REQUIRED", "No eligible stage remains. Review the evidence and register a new scoped stage."
        if self.pause.exists() or "USER_PAUSED" in values:
            status, detail = "USER_PAUSED", "Resume explicitly to dispatch another stage"
        elif "RUNNING" in values:
            if lock_is_held(self.lock):
                status, detail = "RUNNING", ""
            else:
                detail = "An interrupted stage needs resume to reconcile its receipt"
        elif "READY" in values:
            detail = "Registered stages are eligible for dispatch"
        elif "PROJECT_COMPLETE" in values and not values & blockers:
            status, detail = "PROJECT_COMPLETE", ""
        elif "SCIENTIFIC_LIMIT_REACHED" in values and not values & {"RESOURCE_BLOCKED", "EXPERT_REVIEW_REQUIRED"}:
            status, detail = "SCIENTIFIC_LIMIT_REACHED", ""
        elif "RESOURCE_BLOCKED" in values:
            status, detail = "RESOURCE_BLOCKED", "Resource-blocked stages remain available for reconciliation or input"
        elif "EXPERT_REVIEW_REQUIRED" in values:
            status, detail = "EXPERT_REVIEW_REQUIRED", "An independent review is still required"
        formal_stages = self.formal_gate()
        formal_status = "FORMAL_TEST_LOCKED"
        if formal_stages:
            formal_status = "FORMAL_TEST_UNLOCKED"
            if all(self.outcome(key) == "BATCH_COMPLETE" for key in formal_stages):
                formal_status = "FORMAL_TEST_COMPLETE"
            elif any(states[key][0] == "RUNNING" for key in formal_stages):
                formal_status = "FORMAL_TEST_RUNNING"
        return {
            "status": status, "detail": detail,
            "formal_status": formal_status,
            "project_complete": status == "PROJECT_COMPLETE",
            "stages": {
                key: {
                    "status": state, "detail": detail,
                    "attempts": self.state["stages"].get(key, {}).get("attempts", []),
                    **({"resolved_by": satisfied_reviews[key]} if key in satisfied_reviews else {}),
                }
                for key, (state, detail) in states.items()
            },
            "resource_reviews": self.state["resource_reviews"],
        }

    def attempt_path(self, stage, number):
        base = inside(self.root, stage["receipt"])
        return base.with_name(f"{base.stem}.attempt-{number}.json")

    def validate_receipt(self, stage, attempt):
        path = inside(self.root, attempt["receipt"])
        raw = path.read_bytes()
        packet = json.loads(raw)
        if not isinstance(packet, dict) or packet.get("stage") != stage["id"] or type(packet.get("attempt")) is not int:
            raise ControllerError("Receipt has the wrong stage or missing attempt number")
        outcome = packet.get("outcome")
        if packet["attempt"] != attempt["attempt"] or not isinstance(outcome, str) or outcome not in OUTCOMES:
            raise ControllerError("Receipt has the wrong attempt or unrecognized outcome")
        evidence = packet.get("evidence")
        detail = packet.get("detail", "")
        if not string_list(evidence) or not isinstance(detail, (str, dict)):
            raise ControllerError("Receipt must list evidence paths and use text or a JSON object for detail")
        if not evidence and outcome not in {"RESOURCE_BLOCKED", "EXPERT_REVIEW_REQUIRED", "FORMAL_TEST_LOCKED"}:
            raise ControllerError("The outcome needs at least one evidence file")
        if any(inside(self.root, name) in {path, self.path, self.pause, self.lock} for name in evidence):
            raise ControllerError("The study checkpoint is not stage evidence")
        activated = packet.get("activate", [])
        if not string_list(activated) or any(not self.stages.get(key, {}).get("deferred") for key in activated):
            raise ControllerError("Receipts may only activate previously registered deferred stages")
        if outcome == "PROJECT_COMPLETE" and self.manifest.get("acceptance_stage") != stage["id"]:
            raise ControllerError("Only the designated study acceptance stage may report project completion")
        if outcome == "USER_PAUSED" and not self.pause.exists():
            raise ControllerError("A paused receipt requires an explicit user pause marker")
        if outcome == "SCIENTIFIC_LIMIT_REACHED":
            review = self.manifest.get("independent_review_stage")
            if self.manifest.get("acceptance_stage") != stage["id"] or self.outcome(review) != "BATCH_COMPLETE":
                raise ControllerError("A scientific limit needs the designated independent review and study acceptance")
        fields = {
            "outcome": outcome, "detail": detail, "receipt_sha256": hashlib.sha256(raw).hexdigest(),
            "evidence_sha256": {name: file_sha(inside(self.root, name)) for name in evidence},
        }
        if uses_model(stage):
            reported = packet.get("model_submissions")
            if type(reported) is not int or not 0 <= reported <= stage["submission_limit"]:
                raise ControllerError("Model receipt must report the actual submissions within its registered limit")
            fields["model_submissions"] = reported
        return fields, activated

    def charge_model_window(self, attempt, submissions):
        window = self.state.get("model_window")
        if window and attempt.get("model_window_started") == window["started"]:
            window["submissions"] += submissions

    def finish(self, stage, attempt, process_error=None):
        try:
            fields, activated = self.validate_receipt(stage, attempt)
            attempt.update(fields)
            self.state["activated"] = sorted(set(self.state["activated"]) | set(activated))
            if uses_model(stage):
                self.charge_model_window(attempt, fields["model_submissions"])
        except (OSError, ValueError) as exc:
            outcome = "RESOURCE_BLOCKED" if uses_model(stage) else "DIAGNOSIS_REQUIRED"
            detail = f"{process_error}. " if process_error else ""
            attempt.update(outcome=outcome, detail=detail + f"No valid receipt: {exc}")
            if uses_model(stage):
                attempt["submission_count_unknown"] = True
        attempt.update(status="FINISHED", finished_at=stamp())
        if process_error:
            attempt["process_error"] = process_error
        self.save()

    def reconcile(self):
        for key, record in self.state["stages"].items():
            for attempt in record["attempts"]:
                if "receipt_sha256" not in attempt:
                    continue
                receipt = inside(self.root, attempt["receipt"])
                if not receipt.is_file() or file_sha(receipt) != attempt["receipt_sha256"]:
                    raise ControllerError(f"Sealed receipt changed or disappeared: {attempt['receipt']}")
            last = self.last(key)
            if last.get("status") == "RUNNING":
                self.finish(self.stages[key], last, process_error="Restored interrupted dispatch")

    def resource_window(self, stage):
        window = self.state.get("model_window")
        now = time.time()
        limit = stage["submission_limit"]
        if (window and window["submissions"] + limit <= MAX_SUBMISSIONS
                and now - window["started"] + timeout(stage) <= MAX_MODEL_SECONDS):
            return window
        self.state["resource_reviews"].append({
            "at": stamp(), "next_stage": stage["id"], "previous_submissions": window["submissions"] if window else 0,
            "previous_wall_seconds": round(now - window["started"], 3) if window else 0,
            "next_registered_max": limit, "reader": str(self.reader),
            "decision": "The next eligible registered model stage may run within a new review window",
        })
        window = {"started": now, "submissions": 0}
        self.state["model_window"] = window
        return window

    def run_stage(self, stage, lock_fd):
        key = stage["id"]
        attempts = self.state["stages"].setdefault(
            key, {"registration_sha256": record_sha(stage), "attempts": []},
        )["attempts"]
        number = len(attempts) + 1
        receipt = self.attempt_path(stage, number)
        log = receipt.with_suffix(".log")
        receipt.parent.mkdir(parents=True, exist_ok=True)
        if receipt.exists() or log.exists():
            raise ControllerError(f"Refusing to overwrite existing attempt files for {key}/{number}")
        attempt = {
            "attempt": number, "status": "RUNNING", "started_at": stamp(),
            "receipt": str(receipt.relative_to(self.root)), "log": str(log.relative_to(self.root)),
        }
        env = dict(os.environ, SPI_STUDY_RECEIPT=str(receipt), SPI_STUDY_ATTEMPT=str(number),
                   SPI_STUDY_STAGE=key, SPI_STUDY_STATE=str(self.path), SPI_STUDY_PAUSE_FILE=str(self.pause))
        for name in ("SPI_STUDY_READER_CLI", "SPI_STUDY_MODEL_SECONDS", "SPI_STUDY_MAX_MODEL_SUBMISSIONS"):
            env.pop(name, None)
        seconds = timeout(stage)
        if uses_model(stage):
            window = self.resource_window(stage)
            seconds = min(seconds, max(1, int(MAX_MODEL_SECONDS - (time.time() - window["started"]))))
            env.update(SPI_STUDY_READER_CLI=str(self.reader), SPI_STUDY_MODEL_SECONDS=str(seconds),
                       SPI_STUDY_MAX_MODEL_SUBMISSIONS=str(stage["submission_limit"]))
            attempt["model_window_started"] = window["started"]
        substitutions = {"{root}": str(self.root), "{receipt}": str(receipt), "{python}": sys.executable}
        argv = []
        for arg in stage["argv"]:
            for placeholder, value in substitutions.items():
                arg = arg.replace(placeholder, value)
            argv.append(arg)
        attempts.append(attempt)
        self.save()
        error = None
        try:
            with log.open("xb") as handle:
                with subprocess.Popen(argv, cwd=self.root, env=env, stdout=handle, stderr=subprocess.STDOUT,
                                      pass_fds=(lock_fd,), start_new_session=True) as process:
                    try:
                        code = process.wait(timeout=seconds)
                        if code:
                            error = f"Stage exited with code {code}"
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        process.wait()
                        error = f"Stage reached its {seconds}-second time limit"
        except OSError as exc:
            error = f"Stage could not start: {exc}"
        self.finish(stage, attempt, error)
        return attempt

    def run(self, lock_fd, resume=False):
        self.reconcile()
        if resume:
            for key in self.stages:
                if self.outcome(key) == "USER_PAUSED":
                    self.retry(key)
            self.pause.unlink(missing_ok=True)
        while not self.pause.exists():
            self.refresh_registrations()
            states = self.states()
            ready = [stage for key, stage in self.stages.items() if states[key][0] == "READY"]
            regular = [stage for stage in ready if not stage.get("on_idle")]
            if not ready:
                break
            eligible = regular or ready
            stage = min(eligible, key=lambda item: item["kind"] != "diagnosis")
            attempt = self.run_stage(stage, lock_fd)
            print(json.dumps({"stage": stage["id"], "attempt": attempt["attempt"], "status": attempt["outcome"]}),
                  file=sys.stderr, flush=True)
        self.state["last_settled_at"] = stamp()
        self.save()
        return self.view()

    def retry(self, key, prior_model_submissions=None):
        if not self.stages.get(key) or self.outcome(key) not in RETRYABLE:
            raise ControllerError("The stage has no failed attempt eligible for retry")
        previous = self.last(key)
        stage = self.stages[key]
        if previous.get("submission_count_unknown"):
            if prior_model_submissions is None or not 0 <= prior_model_submissions <= stage["submission_limit"]:
                raise ControllerError("Reconcile the prior model submissions before registering a retry")
            previous["reconciled_model_submissions"] = prior_model_submissions
            self.charge_model_window(previous, prior_model_submissions)
        previous["status"] = "RETRY_REGISTERED"
        previous["retry_registered_at"] = stamp()
        self.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "status", "pause", "resume", "retry"))
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--reader-cli", type=Path)
    model = parser.add_mutually_exclusive_group()
    model.add_argument("--offline", action="store_true")
    model.add_argument("--allow-model", action="store_true")
    parser.add_argument("--stage", help="Stage ID for retry")
    parser.add_argument("--prior-model-submissions", type=int, help="Reconciled actual submissions for an interrupted attempt")
    args = parser.parse_args()
    try:
        reader = args.reader_cli.resolve() if args.reader_cli else None
        study = Study(ROOT, inside(ROOT, args.manifest), inside(ROOT, args.state), reader, args.allow_model)
        if args.action == "pause":
            write_json(study.pause, {"requested_at": stamp()})
            result = study.view()
        elif args.action == "status":
            result = study.view()
        else:
            with exclusive(study.lock) as lock_fd:
                study.state = study.read_state()
                if args.action == "retry":
                    study.reconcile()
                    study.retry(args.stage, args.prior_model_submissions)
                    result = study.view()
                else:
                    result = study.run(lock_fd, resume=args.action == "resume")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Research controller: {exc}\n")


if __name__ == "__main__":
    main()
