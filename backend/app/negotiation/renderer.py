from backend.app.negotiation.models import ProposedAction
from backend.app.simulator.broker import voice_for


def render_message(action: ProposedAction, listing_name: str, *, initial: bool, round_number: int = 0, voice: int | None = None) -> str:
    voice = voice_for(listing_name) if voice is None else voice % 5
    lease = f"a {action.lease_months}-month lease"
    move_in = f", with move-in {action.move_in}" if action.move_in else ""
    proposal = f"${action.rent:,}/month for {lease}{move_in}"
    if action.keep_lease:
        return f"We need to keep the {action.lease_months}-month lease. Would ${action.rent:,}/month{move_in} work on that basis?"
    if initial:
        return [
            f"Hi, is {listing_name} still available? Would the owner be open to {proposal}? Just an enquiry for now.",
            f"Hello! Interested in {listing_name}. Could we discuss {proposal}? Subject to the tenant's final review.",
            f"Good afternoon. I'm enquiring about {listing_name} on behalf of a tenant. Our proposal is {proposal}, subject to final approval.",
            f"Hi there — checking on {listing_name}. Would {proposal} work? Nothing binding at this stage.",
            f"Hi! Re {listing_name}: would you consider {proposal}? We'd like to explore it before committing.",
        ][voice]
    intros = ["Thanks for getting back to me.", "Got it, thanks.", "Thank you for the counteroffer.", "Understood.", "Appreciate that."]
    followups = [
        f"Could we meet at {proposal}?",
        f"Would {proposal} get us closer?",
        f"We can propose {proposal}, subject to final review.",
        f"How about {proposal}?",
        f"Can you check whether {proposal} would work?",
    ]
    return f"{intros[(voice + round_number - 1) % 5]} {followups[(voice + round_number - 1) % 5]}"
