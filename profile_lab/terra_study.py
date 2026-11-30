"""Resume the configured Terra development work while keeping confirmation locked."""

from dataclasses import dataclass
import fcntl
from pathlib import Path
from typing import Callable

from profile_lab.evaluation import terra_events as events
from profile_lab.evaluation import terra_sources as sources
from profile_lab.evaluation.terra_data import audit, frozen_format_controls, local_diagnostic
from profile_lab.evaluation.terra_metrics import downstream_metrics, event_date_sensitivity, event_metrics, joint_replay_metrics, selection_metrics
from profile_lab.reader import ReaderBlocked, utc_now
from src.study_io import load, save


@dataclass(frozen=True)
class Stage:
    name: str
    ready: bool
    done: bool
    live: bool
    action: Callable


def count_units(folder):
    return sum(1 for _ in folder.glob("*.json"))


def plan(private, root):
    stages = []
    old = private / "current_study" / "v4_transfer_registration.json"
    historic = len(load(old)["plans"]) if old.is_file() else 0
    stages.append(Stage("max_profile_baseline", historic > 0,
                        historic > 0 and count_units(root / "profile_baseline") == historic, True,
                        lambda: events.profile_baseline(private, root, 2)))

    for folder in (root, root / "event_transfer"):
        source = events.event_data(folder) / "model_visible.json"
        n = len(load(source)["groups"]) if source.is_file() else 0
        direct, review, joint = (count_units(folder / step) == n and n > 0
                                 for step in ("event_baseline", "event_review", "event_joint"))
        prefix = folder.name
        stages.extend((
            Stage(prefix + "/direct", n > 0, direct, True, lambda f=folder: events.event_baseline(private, f, 2)),
            Stage(prefix + "/review", direct, review, True, lambda f=folder: events.event_review(private, f, 2)),
        ))
        if folder == root:
            stages.append(Stage(prefix + "/joint", n > 0, joint, True, lambda f=folder: events.event_joint(private, f, 2)))
        has_packet = (folder / "event_blind_packet.json").is_file()
        stages.extend((
            Stage(prefix + "/blind_packet", review and (joint or folder != root), has_packet, False,
                  lambda f=folder: events.blind_events(f)),
            Stage(prefix + "/aggregate", has_packet and (folder / "event_blind_scores.json").is_file()
                  and (events.event_data(folder) / "independent_reference.json").is_file(),
                  (folder / "event_metrics.json").is_file(), False,
                  lambda f=folder: save(f / "event_metrics.json", event_metrics(private, f))),
            Stage(prefix + "/date_evidence_sensitivity", (folder / "event_metrics.json").is_file(),
                  (folder / "event_date_sensitivity.json").is_file(), False,
                  lambda f=folder: save(f / "event_date_sensitivity.json", event_date_sensitivity(f))),
        ))

    def replay_and_score():
        events.replay_joint(root)
        save(root / "event_joint_span_replay_metrics.json", joint_replay_metrics(root))

    stages.append(Stage("joint_span_replay", (root / "event_metrics.json").is_file(),
                        (root / "event_joint_span_replay_metrics.json").is_file(), False, replay_and_score))

    for folder in (root, root / "source_transfer"):
        prefix = folder.name
        # A signed roster defines completeness and blocks partial author deliveries.
        manifest = sources.panel_data(folder) / "SHA256SUMS"
        n = sum(1 for item in sources.panel_data(folder).glob("world_*/plan.json")) if manifest.is_file() else 0
        ready = n >= 4
        registered = (folder / "source_study_plan.json").is_file()
        screened = count_units(folder / "source_screening") == n and ready
        reported = count_units(folder / "source_downstream") == n and ready
        blind = (folder / "source_downstream_blind_packet.json").is_file()
        ablation = count_units(folder / "history_ablation") == n and ready
        stages.extend((
            Stage(prefix + "/register_sources", ready, registered, False, lambda f=folder: sources.register(f)),
            Stage(prefix + "/screen", registered, screened, True, lambda f=folder: sources.screen(private, f, 2)),
            Stage(prefix + "/screen_aggregate", screened and (folder / "source_independent_reference.json").is_file(),
                  (folder / "source_metrics.json").is_file(), False,
                  lambda f=folder: save(f / "source_metrics.json", selection_metrics(private, f))),
            Stage(prefix + "/report", screened, reported, True, lambda f=folder: sources.downstream(private, f, 2)),
            Stage(prefix + "/blind_reports", reported, blind, False, lambda f=folder: sources.blind_downstream(f)),
            Stage(prefix + "/report_aggregate", blind and (folder / "source_downstream_blind_scores.json").is_file(),
                  (folder / "source_downstream_metrics.json").is_file(), False,
                  lambda f=folder: save(f / "source_downstream_metrics.json", downstream_metrics(private, f))),
        ))
        if folder != root:
            stages.extend((
                Stage(prefix + "/history_ablation", registered, ablation, True,
                      lambda f=folder: sources.history_ablation(private, f, 1)),
                Stage(prefix + "/ablation_aggregate", ablation and (folder / "source_metrics.json").is_file(),
                      (folder / "source_ablation_metrics.json").is_file(), False,
                      lambda f=folder: save(f / "source_ablation_metrics.json", selection_metrics(private, f))),
            ))
    both = all((where / "source_independent_reference.json").is_file() for where in (root, root / "source_transfer"))
    stages.append(Stage("local_train_and_holdout", both, (root / "local_selection_diagnostic.json").is_file(), False,
                        lambda: save(root / "local_selection_diagnostic.json", local_diagnostic(root))))
    for mode in ("source_format_control", "source_format_control_v2"):
        folder = root / mode
        ready = (sources.panel_data(folder) / "SHA256SUMS").is_file()
        registered = (folder / "source_study_plan.json").is_file()
        checked = (folder / "source_independent_reference.json").is_file()
        screened = registered and count_units(folder / "source_screening") == 6
        stages.extend((
            Stage(mode + "/register", ready, registered, False, lambda f=folder: sources.register(f)),
            Stage(mode + "/frozen_light_models", checked and (root / "local_selection_diagnostic.json").is_file(),
                  (folder / "frozen_local_results.json").is_file(), False,
                  lambda f=folder: save(f / "frozen_local_results.json", frozen_format_controls(root, f.name.endswith("_v2")))),
            Stage(mode + "/reader_screen", registered, screened, True, lambda f=folder: sources.screen(private, f, 2)),
            Stage(mode + "/aggregate", checked and screened, (folder / "source_metrics.json").is_file(), False,
                  lambda f=folder: save(f / "source_metrics.json", selection_metrics(private, f))),
        ))
    return stages


def state(private):
    root = private / "terra_screen_v1"
    paused = (root / "USER_PAUSED").is_file()
    attempt = root / "last_advance.json"
    latest = load(attempt) if attempt.is_file() else {}
    steps = plan(private, root)
    return {"track": "GPT-6.1 Terra Low and Max", "formal_confirmation": "LOCKED", "research_complete": False,
            "lifecycle": "USER_PAUSED" if paused else "DEVELOPMENT_ACTIVE",
            "stages": {step.name: ("BATCH_COMPLETE" if step.done else "AVAILABLE" if step.ready else "WAITING_INPUT")
                       for step in steps}, "latest": latest}


def advance(private, live=False):
    root = private / "terra_screen_v1"
    root.mkdir(parents=True, exist_ok=True)
    attempted, blocked = [], {}
    with (root / "advance.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {**state(private), "another_advance_is_active": True}
        while not (root / "USER_PAUSED").exists():
            step = next((item for item in plan(private, root) if item.ready and not item.done
                         and (live or not item.live) and item.name not in attempted), None)
            if step is None:
                break
            attempted.append(step.name)
            try:
                result = step.action()
            except ReaderBlocked as error:
                blocked[step.name] = [str(error)]
                continue
            if step.live and isinstance(result, list):
                failures = {row["id"]: row["message"] for row in result if row.get("state") == "RESOURCE_BLOCKED"}
                if failures:
                    blocked[step.name] = failures
        if (root / "source_study_plan.json").exists():
            save(root / "data_audit.json", audit(root))
        save(root / "last_advance.json", {"attempted": attempted, "resource_blocked": blocked,
                                         "mode": "subscription" if live else "offline", "updated_at": utc_now()})
    return state(private)


def execute(private, action, *, live=False):
    private = Path(private)
    flag = private / "terra_screen_v1" / "USER_PAUSED"
    if action == "pause":
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.touch()
    elif action == "resume":
        flag.unlink(missing_ok=True)
        return advance(private, live=live)
    elif action == "advance":
        return advance(private, live=live)
    return state(private)
