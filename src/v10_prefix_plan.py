"""Retain legal evidence prefixes when predicted completion costs may be too high."""

from src.v10_completion_plan import choose_completion


def choose_prefix(observation, answer):
    choice, checked = choose_completion(observation, answer)
    if checked.get("reason") != "predicted_routes_exceed_remaining_budget":
        return choice, checked
    prefix, partial = choose_completion(observation, answer, ignore_cost=True)
    if partial["source"] != "forecast":
        return choice, checked
    return prefix, partial | {
        "source": "forecast_prefix",
        "reason": checked["reason"],
        "default_fallback_choice": choice,
    }
