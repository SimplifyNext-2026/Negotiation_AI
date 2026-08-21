from backend.app.domain.living_condition import LivingConditionFact


def build_follow_up(fact: LivingConditionFact) -> str | None:
    if not fact.needs_follow_up:
        return None
    if fact.field.value == "UTILITY_FEE":
        return "Could you confirm whether utilities are fixed monthly, usage-based, or an estimated monthly amount?"
    if fact.field.value == "ADDITIONAL_PHOTO_STATUS":
        return "Could you send the recent room photo when convenient?"
    return "Could you clarify this detail?"
