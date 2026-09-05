from backend.app.domain.living_condition import LivingConditionFact


def build_follow_up(fact: LivingConditionFact) -> str | None:
    if not fact.needs_follow_up:
        return None
    if fact.field.value == "UTILITY_FEE":
        return "Thanks — could you share an estimated monthly utility amount in S$ for this room, and confirm whether it is a fixed charge or billed by usage?"
    if fact.field.value == "ADDITIONAL_PHOTO_STATUS":
        return "Could you send the recent room photo when convenient?"
    return "Could you clarify this detail?"
