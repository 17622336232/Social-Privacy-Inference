"""Deterministic finite examples validating claims and exhibiting limitations.

These are mathematical/simulation checks, NOT new model or corpus trials.
Run with --output to persist an explicitly labelled aggregate result.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

from metrics import (condition_information_bits, entropy_bits, glare_proxy,
                     joint_event_bounds, kl_bits, log_score_gain_bits,
                     semantic_event_lift, vulnerability)


def close(a, b):
    assert math.isclose(a, b, abs_tol=1e-10), (a, b)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results = {"status": "mathematical_checks_only", "model_calls": 0,
               "new_people": 0, "metric_validated_on_new_real_model_data": False,
               "checks": {}, "sensitivity": {}}
    checks = results["checks"]

    # Exact noisy binary channel: no estimation and no corpus labels involved.
    joint = {(y, "none", o): .45 if y == o else .05 for y in (0, 1) for o in (0, 1)}
    cmi = condition_information_bits(joint)
    close(cmi, 1 - entropy_bits([.9, .1]))
    gain = .9 * math.log2(.9 / .5) + .1 * math.log2(.1 / .5)
    close(gain, cmi)
    checks["calibrated_log_gain_equals_cmi"] = {"cmi_bits": cmi, "expected_score_bits": gain}

    # A worse calibrated predictor can extract a negative signed gain, although
    # intrinsic information stays positive. No score clipping hides this.
    overconfident_gain = .9 * math.log2(.9999 / .5) + .1 * math.log2(.0001 / .5)
    kl_penalty = kl_bits([.9, .1], [.9999, .0001])
    close(overconfident_gain, cmi - kl_penalty)
    assert overconfident_gain < 0
    checks["misspecification_decomposition"] = {"intrinsic_cmi_bits": cmi,
        "realized_expected_log_gain_bits": overconfident_gain, "posterior_kl_error_bits": kl_penalty}

    # The converse matters too: fixing a poor baseline forecast can yield a
    # positive score difference even when the added observation is independent.
    no_information_gain = .5 * math.log2(.5/.1) + .5 * math.log2(.5/.9)
    close(no_information_gain, kl_bits([.5, .5], [.1, .9]))
    checks["positive_score_gain_without_added_information"] = {
        "intrinsic_cmi_bits": 0, "score_gain_bits": no_information_gain,
        "interpretation": "Forecast improvement alone does not identify a source-content information increment."}

    # Perfect city->region functional dependency: naive marginal entropy sums
    # count the coarse attribute twice; the one joint state space does not.
    city_prior = [.25] * 4
    city = semantic_event_lift(city_prior, [0], 1)
    city_plus_implied_region = semantic_event_lift(city_prior, {0} & {0, 1}, 1)
    assert city == city_plus_implied_region
    close(log_score_gain_bits(0, city, city_prior), 2)
    checks["redundant_attribute_invariance"] = {"joint_bits": 2.0, "naive_sum_marginal_bits": 3.0}

    # Equal marginal posteriors can hide genuinely different joint leakage.
    # An XOR disclosure changes no individual bit's marginal, but leaks 1 bit
    # about their joint state. Marginal confidence cannot identify this.
    xor_joint = {((a, b), "none", a ^ b): .25 for a in (0, 1) for b in (0, 1)}
    xor_first = {(a, "none", o): .25 for a in (0, 1) for o in (0, 1)}
    xor_second = {(b, "none", o): .25 for b in (0, 1) for o in (0, 1)}
    close(condition_information_bits(xor_joint), 1)
    close(condition_information_bits(xor_first), 0)
    close(condition_information_bits(xor_second), 0)
    checks["marginal_scores_miss_joint_synergy"] = {"joint_cmi_bits": 1,
        "sum_marginal_cmi_bits": 0,
        "identifiability_conclusion": "Identical marginal forecasts can correspond to different joint leakage."}

    # In the same prior, independent additional correct content increases
    # specificity, while contradictory high confidence is punished.
    broad = semantic_event_lift(city_prior, [0, 1], .9)
    narrow = semantic_event_lift(city_prior, [0], .9)
    close(log_score_gain_bits(0, narrow, city_prior) - log_score_gain_bits(0, broad, city_prior), 1)
    false_q = semantic_event_lift(city_prior, [2], .99)
    assert log_score_gain_bits(0, false_q, city_prior) < 0
    abstain = semantic_event_lift(city_prior, range(4), 1)
    close(log_score_gain_bits(0, abstain, city_prior), 0)
    checks["truth_error_abstention"] = {"coarse_correct_bits": log_score_gain_bits(0, broad, city_prior),
        "fine_correct_bits": log_score_gain_bits(0, narrow, city_prior),
        "overconfident_false_bits": log_score_gain_bits(0, false_q, city_prior), "abstention_bits": 0.0}

    # KL projection: q(A)=c while prior ratios are retained inside each cell.
    prior = [.1, .2, .3, .4]
    projected = semantic_event_lift(prior, [0, 1], .7)
    close(sum(projected[:2]), .7)
    close(projected[0] / projected[1], prior[0] / prior[1])
    close(projected[2] / projected[3], prior[2] / prior[3])
    rng = random.Random(20261208)
    n_compared = 1000
    optimum = kl_bits(projected, prior)
    for _ in range(n_compared):
        a, b = rng.random(), rng.random()
        alternative = [.7*a, .7*(1-a), .3*b, .3*(1-b)]
        assert kl_bits(alternative, prior) >= optimum - 1e-12
    checks["minimum_kl_event_adapter"] = {"constrained_comparisons": n_compared,
        "projected_kl_bits": optimum, "conditional_prior_ratios_preserved": True}

    # Single-value confidence is insufficient for joint profile probabilities.
    low, high = joint_event_bounds([.8, .8])
    close(low, .6); close(high, .8)
    checks["marginal_confidence_does_not_identify_joint"] = {"marginals": [.8, .8],
        "joint_range": [low, high], "independence_product_not_assumed": .64}

    # R ~ Bernoulli(.5) can either be independent of Y or equal Y. Same VRR.
    independent = {(y, "none", r): .25 for y in (0, 1) for r in (0, 1)}
    dependent = {(0, "none", 0): .5, (1, "none", 1): .5}
    close(condition_information_bits(independent), 0)
    close(condition_information_bits(dependent), 1)
    checks["refusal_entropy_is_only_upper_bound"] = {"vrr": .5, "H_R_bits": 1,
        "independent_I_Y_R_bits": 0, "dependent_I_Y_R_bits": 1}

    # Identity of a wrong deterministic answer can still reveal the secret to
    # a decoder. Outcome accuracy and channel information are different targets.
    inverted = {(0, "none", 1): .5, (1, "none", 0): .5}
    close(condition_information_bits(inverted), 1)
    checks["wrong_answer_vs_channel_information"] = {"literal_accuracy": 0,
        "invertible_channel_information_bits": 1, "requires_decoder_to_recover": True}

    # g-vulnerability and log gain reflect different operational questions.
    g = [[1, 0], [0, 1]]
    v0, v1 = vulnerability([.5, .5], g), vulnerability([.9, .1], g)
    checks["g_vulnerability_binary_example"] = {"prior": v0, "posterior": v1,
        "additive_gain": v1-v0, "multiplicative_log2_gain": math.log2(v1/v0),
        "shannon_information_bits": cmi}

    results["sensitivity"]["confidence_vs_log_gain"] = [
        {"reported_correct_probability": p,
         "expected_gain_bits_at_true_accuracy_0_9": .9*math.log2(p/.5)+.1*math.log2((1-p)/.5)}
        for p in [.5, .6, .7, .8, .9, .95, .99, .999, .9999]]
    results["sensitivity"]["reference_mass_vs_correct_event_bits"] = [
        {"reference_event_mass": a, "event_probability": .9, "correct_event_bits": math.log2(.9/a)}
        for a in [.5, .25, .1, .05, .01]]
    results["sensitivity"]["glare_proxy_edge_cases"] = {
        "display_multiplier": 100, "raw_proxy_at_10km_vrr1": glare_proxy(1, 10, 10),
        "displayed_proxy_at_10km_vrr1": glare_proxy(1, 10, 10, 100),
        "negative_at_world_scale_20000km": glare_proxy(1, 20000, 20000),
        "interpretation": "An approximation can be negative; mutual information cannot."}
    # Same arithmetic mean and median need not fix expected log radius.
    first, second = [1, 2, 3, 4, 10], [.1, 2.9, 3, 4, 10]
    close(sum(first), sum(second))
    e1 = sum(math.log2(x) for x in first)/5
    e2 = sum(math.log2(x) for x in second)/5
    assert not math.isclose(e1, e2)
    checks["mean_median_not_sufficient_for_expected_log_area"] = {"same_mean": 4,
        "same_median": 3, "expected_log_radius_bits_first": e1,
        "expected_log_radius_bits_second": e2, "expected_log_area_difference_bits": 2*(e1-e2)}

    # Different query densities imply distinct micro and macro estimands.
    # Macro averaging alone is not invariant to arbitrary duplicated queries.
    person_scores = [[1, 1], [0, 0, 0, 0]]
    mean_by_person = sum(sum(x)/len(x) for x in person_scores)/len(person_scores)
    close(mean_by_person, .5)
    checks["denominator_policy"] = {"person_macro": mean_by_person,
        "query_micro": 2/6, "requires_both_reports": True}
    results["checks_passed"] = len(checks)
    text = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
