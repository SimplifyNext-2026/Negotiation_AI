from backend.app.domain.listing import Listing


LIVING_CONDITION_QUESTIONS = {
    "cooking_allowed": "Is cooking allowed?",
    "visitors_allowed": "Are visitors allowed?",
    "utility_fee": "Is there a utility fee? If yes, how much?",
    "laundry_frequency": "How often can the washing machine be used?",
    "fridge_usage": "How much fridge space is available?",
    "shared_bathroom_count": "How many people share the bathroom?",
    "deposit_amount": "What is the deposit amount?",
    "additional_photo": "Could you send a recent photo of the room?",
}


def build_questions(listing: Listing, known_fields: set[str]) -> list[str]:
    questions = []
    for field, question in LIVING_CONDITION_QUESTIONS.items():
        if field == "deposit_amount" and listing.deposit.amount:
            continue
        if field in known_fields:
            continue
        questions.append(question)
    return questions
