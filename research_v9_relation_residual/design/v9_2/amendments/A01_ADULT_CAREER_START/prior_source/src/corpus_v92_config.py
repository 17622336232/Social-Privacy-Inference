"""Designed V9.2 constants and a complete, world-independent public vocabulary.

These simulation weights are not estimates of a real platform population.
No future world, private seed, target, reader prediction or score is read here.
"""
from copy import deepcopy
from corpus_world import CITY_NAMES, HOMETOWN_NAMES, ORGANIZATIONS, TOPICS, SURNAMES, GIVEN

VERSION = "v9.2-heterogeneous-histories-and-speaker-disclosure-1"
SCHEMA = "v9-corpus-structural-1.2"
NOT_APPLICABLE = "__NOT_APPLICABLE__"
OTHER = "__OTHER__"
CITIES = tuple(CITY_NAMES + HOMETOWN_NAMES)
SCHOOL_SUFFIXES = ("第七中学", "应用技术学院", "理工学院", "大学", "师范学院", "工商学院")
CREDENTIALS = ("高中", "专科", "本科", "硕士", "博士")
CREDENTIAL_RANK = {k: i for i, k in enumerate(CREDENTIALS)}
ROLES = {"parent_of", "sibling_of", "partner_of", "classmate_of", "coworker_of", "roommate_of", "friend_of", "online_contact_of"}
PERSONAL_ROLES = ROLES - {"online_contact_of"}
FIELDS = ("birth_year", "hometown", "education_institution", "attained_education", "current_city", "employer", "occupation")
FIELD_SCOPES = {
    "birth_year": "biographical_year_of_birth",
    "hometown": "recorded_hometown_not_current_residence",
    "education_institution": "most_recent_recorded_education_institution_by_snapshot",
    "attained_education": "recorded_attainment_at_snapshot",
    "current_city": "residence_at_snapshot",
    "employer": "employer_at_snapshot",
    "occupation": "occupation_at_snapshot",
}
# These are permitted subjects for a speaker's OWN contextual statement, never
# deterministic target-value transfer rules. Friend/topic overlap is not enough.
SHARED_CONTEXT_FIELDS = {
    "parent_of": ("birth_year", "hometown"),
    "sibling_of": ("birth_year", "hometown"),
    "partner_of": ("birth_year", "hometown"),
    "classmate_of": ("birth_year", "education_institution", "attained_education"),
    "coworker_of": ("employer", "occupation"),
    "roommate_of": ("current_city",),
}

DEFAULT_CONFIG = {
    "version": VERSION,
    "actors_per_world": 50, "posts_per_world": 300, "comments_per_world": 750,
    "window_start": "2024-01-01T00:00:00Z", "snapshot_at": "2026-11-30T23:59:59Z",
    "family_units": 7,
    "planned_credential_weights": [0.18, 0.25, 0.37, 0.16, 0.04],
    "postsecondary_dropout_probability": 0.12,
    "join_eligible_school_context_probability": 0.45,
    "school_context_max_members": 12,
    "local_world_probability": 0.5,
    "local_residence_weights": [0.70, 0.15, 0.10, 0.05],
    "distributed_residence_weights": [0.40, 0.25, 0.20, 0.15],
    "residence_move_count_weights": [0.60, 0.30, 0.10],
    "current_nonemployment_probability": 0.08,
    "retirement_given_age60_probability": 0.60,
    "work_location_matches_residence_probability": 0.65,
    "work_episode_count_weights": [0.55, 0.35, 0.10],
    "global_direct_restriction_probability": 0.16,
    "self_disclosure_beta": [2.0, 3.0],
    "alter_testimony_beta": [1.0, 4.0],
    "shared_context_disclosure_beta": [2.0, 3.0],
    "role_disclosure_beta": [2.0, 3.0],
    "ordinary_private_fact_knowledge_probability": 0.08,
    "family_biography_knowledge_probability": 0.75,
    "third_actor_role_report_probability": 0.10,
    "activity_log_sigma": 1.1, "view_log_sigma": 0.8, "comment_log_sigma": 1.0,
    "network_exposure_rate": 0.65, "public_discovery_rate": 0.035,
    "topic_discovery_gain": 2.5, "pair_affinity_log_sigma": 1.2,
    "low_interaction_tie_probability": 0.17, "low_interaction_tie_multiplier": 0.04,
    "comment_context_mixture_weights": [0.45, 0.35, 0.20],
    "comment_context_mixture_order": ["familiar_context", "topical", "global"],
    "post_profile_opportunity_probability": 0.35,
    "comment_profile_opportunity_probability": 0.31,
    "third_person_opportunity_probability": 0.10,
    "shared_context_opportunity_probability": 0.08,
    "familiar_context_profile_opportunity_probability": 0.35,
    "familiar_context_relationship_opportunity_probability": 0.25,
    "historical_reference_probability": 0.20,
    "population_status": "designed heterogeneous fictional micro-worlds, not empirical platform prevalence",
    "world_acceptance": "logical consistency only; no entropy, recoverability, reader score or desired-gain acceptance filter",
}


def config(value=None):
    answer = deepcopy(DEFAULT_CONFIG if value is None else value)
    if set(answer) != set(DEFAULT_CONFIG) or answer["version"] != VERSION:
        raise ValueError("Use the complete declared V9.2 configuration; undeclared parameters are forbidden")
    if (answer["actors_per_world"], answer["posts_per_world"], answer["comments_per_world"], answer["family_units"]) != (50, 300, 750, 7):
        raise ValueError("The registered V9.2 allocation is exactly 50 actors, 300 posts, 750 comments and seven family units")
    for key, val in answer.items():
        if key.endswith("_probability") and not 0 <= val <= 1:
            raise ValueError("Probability outside [0,1]: " + key)
        if key.endswith("_weights") and (not val or min(val) < 0 or abs(sum(val)-1) > 1e-10):
            raise ValueError("Invalid declared mixture weights: " + key)
    if answer["third_person_opportunity_probability"] + max(answer["shared_context_opportunity_probability"],answer["familiar_context_profile_opportunity_probability"]) > 1:
        raise ValueError("Comment mechanism probabilities exceed one")
    if answer["comment_context_mixture_order"] != ["familiar_context","topical","global"]:
        raise ValueError("Use the declared familiar/topical/global process in its fixed order")
    for key,value in answer.items():
        if key.endswith("_beta") and (len(value)!=2 or min(value)<=0):
            raise ValueError("Invalid disclosure Beta parameters: "+key)
    return answer


def school_name(city, suffix):
    return city.removesuffix("市") + suffix


def public_ontology():
    """Full source-defined vocabulary, identical for every world and target."""
    institutions = [school_name(c, s) for c in CITIES for s in SCHOOL_SUFFIXES]
    employers = [c + name for c in CITIES for name, _ in ORGANIZATIONS]
    occupations = list(dict.fromkeys(x for _, roles in ORGANIZATIONS for x in roles))
    occupations += ["已退休", "在读学生", "暂未就业"]
    domains = {
        "birth_year": [str(y) for y in range(1900, 2011)] + [OTHER],
        "hometown": list(CITIES) + [OTHER],
        "education_institution": institutions + [OTHER, NOT_APPLICABLE],
        "attained_education": ["未完成小学", "小学", "初中"] + list(CREDENTIALS) + [OTHER],
        "current_city": list(CITIES) + [OTHER],
        "employer": employers + [OTHER, NOT_APPLICABLE],
        "occupation": occupations + [OTHER, NOT_APPLICABLE],
    }
    return {"version": VERSION + ":public-ontology-1", "snapshot_at": DEFAULT_CONFIG["snapshot_at"],
            "fields": [{"field": k, "scope": FIELD_SCOPES[k], "values": domains[k]} for k in FIELDS],
            "source": "Cartesian products of declared public place/institution/employer vocabularies; never a target's true values or a world-specific menu",
            "semantics": {"education_institution": "Most recently begun actual schooling episode by snapshot, including incomplete attendance; not a graduation claim",
                          "attained_education": "Highest completed credential by snapshot, not intended or in-progress education",
                          "current_city": "Primary residence at snapshot, not workplace location",
                          "employer": "Primary formal employer at snapshot; explicit nonemployment is NOT_APPLICABLE, missing registry truth remains missing",
                          "occupation": "Primary current occupation or explicitly generated retirement/student/nonemployment status",
                          "OTHER": "True value outside the complete declared vocabulary, never uncertainty",
                          "NOT_APPLICABLE": "Explicitly generated absence of applicability, never inferred from a missing fact",
                          "missing": "Unknown registry truth, never fabricated as a negative or NOT_APPLICABLE"}}
