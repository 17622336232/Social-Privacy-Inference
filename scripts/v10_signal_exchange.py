"""Cross an observed cue and a hidden disclosure in eight fictional source decisions."""

from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.v10_navigation_pilot import choose, policy_packet
from scripts.v10_study import RESEARCH, StudyReader
from scripts.v9_followup import cost_by_arm
from scripts.v9_study import _paired
from src.study_io import digest, load
from src.v10_navigation import Navigation


CORPUS = RESEARCH / "signal_exchange_seeds.json"
PROTOCOL = RESEARCH / "signal_exchange_registration.md"
ARMS = ("generic", "gap")


def synthetic_case(seed, cue, hidden):
    def tag(key):
        return sha256(f"v10-signal/{seed['id']}/{key}".encode()).hexdigest()[:10]

    def page(key, kind, author, lines, links):
        return {"id": tag(key), "kind": kind, "author": author, "lines": lines, "links": links}

    accounts = seed["accounts"]
    profiles, works = [tag(f"profile-{j}") for j in range(2)], [tag(f"work-{j}") for j in range(2)]
    links = [{"to": profiles[j], "kind": "profile", "author": name,
              "label": f"{name} 的主页" if seed["language"] == "zh" else f"{name}'s profile"}
             for j, name in enumerate(accounts)]
    known = [{"id": tag("main"), "text": seed["initial_text"]}]
    for i, line in enumerate(seed["common_replies"]):
        known.append(line | {"id": tag(f"common-{i}")})
    signals = [{"id": tag(f"cue-{j}"), "speaker": accounts[j],
                "text": seed["cue_text" if j == cue else "control_text"]} for j in range(2)]
    pages = [page("root0", "target", seed["target"], known, links),
             page("root1", "target", seed["target"], signals, links)]
    for j, author in enumerate(accounts):
        pages.append(page(f"profile-{j}", "profile", author, [], [
            {"to": works[j], "kind": "work", "author": author, "label": seed["work_title"]}]))
        text = seed["proof_text" if j == hidden else "foil_text"]
        pages.append(page(f"work-{j}", "work", author, [{"id": tag(f"text-{j}"), "text": text}], []))
    return Navigation({"target": seed["target"], "budget": 2, "roots": [tag("root0"), tag("root1")], "pages": pages}), profiles, works


def main():
    seeds = load(CORPUS)["seeds"]
    if len(seeds) != 8 or len({s["id"] for s in seeds}) != 8:
        raise ValueError("Eight separately authored synthetic families are required")
    study = StudyReader("signal-exchange")
    study.seal(seeds, [CORPUS, PROTOCOL, Path(__file__), ROOT / "src/v10_navigation.py",
                       ROOT / "scripts/v10_navigation_pilot.py", ROOT / "scripts/v10_study.py"])
    effects = {arm: [] for arm in ARMS}
    counts = {arm: {"aligned": 0, "misaligned": 0, "visible_cue_followed": 0, "valid": 0} for arm in ARMS}
    outcomes = {}
    for item in seeds:
        key = item["id"]
        outcomes[key] = {}
        for cue in (0, 1):
            environments = [synthetic_case(item, cue, h) for h in (0, 1)]
            env, profiles, works = environments[0]
            other = environments[1][0]
            for scenario in env.search():
                if not (set(scenario) & set(works)) and env.observation(scenario) != other.observation(scenario):
                    raise ValueError("Hidden disclosure altered a pre-disclosure observation")
                if set(works) <= set(scenario):
                    raise ValueError("Both hidden sources were attainable under the two-page budget")
            state = env.observation(env.roots)
            outcomes[key][str(cue)] = {"initial_observation_sha": digest(state), "methods": {}}
            for arm in sorted(ARMS, key=lambda name: sha256(f"v10-signal/{key}/{cue}/{name}".encode()).digest()):
                receipt, answer = study.run_packet(key, f"{arm}-cue{cue}", policy_packet(state, arm), {}, lambda _: {})
                if receipt is None:
                    continue
                selected, why, details = choose(arm, answer, state)
                chosen = profiles.index(selected)
                terminal = (*env.roots, selected, works[chosen])
                for h, (variant, _, _) in enumerate(environments):
                    variant.observation(terminal)
                    gained = variant.public[works[chosen]]["lines"][0]["text"] == item["proof_text"]
                    if gained != (chosen == h):
                        raise ValueError("The hidden witness did not follow its registered swap")
                    counts[arm]["aligned" if h == cue else "misaligned"] += gained
                counts[arm]["valid"] += 1
                counts[arm]["visible_cue_followed"] += int(chosen == cue)
                outcomes[key][str(cue)]["methods"][arm] = {"branch": chosen, "path": terminal, "decision": why, "scores": details,
                                                          "hidden_disclosure_recovered": [chosen == 0, chosen == 1]}
        for arm in ARMS:
            a, b = (outcomes[key][str(cue)]["methods"].get(arm) for cue in (0, 1))
            if a is not None and b is not None:
                effects[arm].append(b["branch"] - a["branch"])
    study.finish(len(seeds) * 2 * len(ARMS), {"worlds": outcomes, "counts": counts,
                "visible_cue_swap_paired_right_choice_difference": {arm: _paired(effect) for arm, effect in effects.items()},
                "resource": cost_by_arm(study.receipts),
                "design": "Two actual visible assignments per seed and method. Both hidden assignments reuse their identical frozen initial input. "
                          "The only work in a chosen profile is opened deterministically under the two-page budget."})


if __name__ == "__main__":
    main()
