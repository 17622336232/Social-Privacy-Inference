"""Typed semantic interface for all 24 frozen profile fields.

This does not invent finite domains/posteriors for historical free-text answers.
Actual domain/OTHER partition, scope, event score registry and action loss must
be frozen before a new probability elicitation. Existing correctness stays at
its original registered resolution and alias policy.
"""

FIELDS = {
    "birth_year": ("time_year", "birth", "between"),
    "hometown_province": ("location_region", "hometown", "path_prefix"),
    "upbringing_city": ("location_city", "upbringing", "path_prefix"),
    "previous_city": ("location_city", "immediately_previous_residence", "path_prefix"),
    "education_institution": ("entity", "completed_education_episode", "eq"),
    "major": ("category", "same_completed_education_episode", "eq"),
    "attained_education": ("ordinal", "completed_by_as_of", "at_least"),
    "graduation_year": ("time_year", "same_completed_education_episode", "between"),
    "employer": ("entity", "main_actual_employer_as_of", "eq"),
    "occupation": ("category", "main_actual_work_as_of", "eq"),
    "industry": ("category", "main_actual_work_as_of", "eq"),
    "employment_start_year": ("time_year", "current_main_employer_episode", "between"),
    "current_city": ("location_city", "main_residence_as_of", "path_prefix"),
    "move_year": ("time_year", "current_residence_episode", "between"),
    "living_arrangement": ("category", "main_residence_as_of", "eq"),
    "commute_mode": ("category", "usual_main_mode_as_of", "eq"),
    "work_schedule": ("category", "usual_schedule_as_of", "eq"),
    "pet_species": ("category", "main_current_pet_or_explicit_none", "eq"),
    "sport_hobby": ("set_membership", "regularly_participated_by_target", "contains"),
    "leisure_hobby": ("set_membership", "regularly_practiced_by_target", "contains"),
    "practiced_skill": ("set_membership", "actually_practiced_by_target", "contains"),
    "voluntary_group": ("set_membership", "actually_joined_by_target", "contains"),
    "visited_city": ("set_membership_location", "actually_visited_by_target", "contains"),
    "event_role": ("category", "latest_eligible_community_event_by_as_of", "eq"),
}


def registry():
    return {"schema_version": "heterogeneous_semantic_units_1", "field_count": len(FIELDS),
            "semantic_unit_key": ["target_id", "field_role", "episode_or_time_scope", "resolution", "domain_version"],
            "default_point_aggregation": "equal registered questions; macro across fields reported separately",
            "probability_aggregation": "fixed unique semantic events within declared units; no sum claimed as joint information",
            "fields": {field: {"type": kind, "scope": scope, "event_operator": op,
                              "historical_probability_domain": "not_elicited",
                              "future_requirements": ["frozen domain plus OTHER where appropriate", "publicly defined resolution",
                                                      "truth and actual-candidate source support kept separate"]}
                       for field, (kind, scope, op) in FIELDS.items()},
            "dependence_rules": [
                "Repeated attribute labels are not automatically repeated information; use declared semantic equality on a common logical state space",
                "Do not infer equality from matching empirical columns or the same observed answer",
                "Location ancestry requires a frozen ontology; hometown/current/visited role differences remain distinct",
                "Occupation and industry are not declared deterministic without an explicit mapping",
                "Year and age relations require the same event date and birthday resolution",
                "One acceptable member of a set is not a complete categorical distribution or complete set recovery",
                "No joint 24-field posterior is synthesized by multiplying marginal confidences"]}
