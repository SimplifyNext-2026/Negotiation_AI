from backend.app.domain.listing import Listing


def render_initial_message(listing: Listing, questions: list[str]) -> str:
    numbered = "\n".join(f"{index}. {question}" for index, question in enumerate(questions, start=1))
    return (
        f"Hi, I am checking whether this room near {listing.nearest_mrt} is still available.\n\n"
        f"Could you please confirm:\n{numbered}\n\n"
        "Thank you."
    )
