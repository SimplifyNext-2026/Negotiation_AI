"""Local broker decisions and voices, grounded in the selected listing's rent."""
import hashlib
import json
import re
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field
from backend.app.domain.listing import Listing


class BrokerScenario(BaseModel):
    broker_id: str
    listing_id: str
    name: str
    scenario_type: Literal["PRICE_NEGOTIATOR", "MOVE_IN_CONSTRAINT", "LEASE_CONSTRAINT", "FIRM"]
    rules: dict[str, int | str]
    response_delay_ms: int = Field(default=1000, ge=0)
    voice: int = 0


def load_scenarios() -> dict[str, BrokerScenario]:
    path = Path(__file__).resolve().parents[2] / "data" / "brokers.json"
    return {s.listing_id: s.model_copy(update={"voice": i})
            for i, s in enumerate(map(BrokerScenario.model_validate, json.loads(path.read_text())))}


def voice_for(identity: str) -> int:
    return int.from_bytes(hashlib.sha256(identity.encode()).digest()[:4], "big") % 5


def scenario_for_listing(listing: Listing, name: str) -> BrokerScenario:
    voice = voice_for(name)
    asking = listing.monthly_rent
    discounted = lambda ratio: max(1, min(asking, round(asking * ratio / 25) * 25))
    kind = ["PRICE_NEGOTIATOR", "MOVE_IN_CONSTRAINT", "LEASE_CONSTRAINT", "FIRM", "PRICE_NEGOTIATOR"][voice]
    if kind == "MOVE_IN_CONSTRAINT" and not listing.available_from:
        kind = "PRICE_NEGOTIATOR"
    rules = {
        "asking_rent": asking, "minimum_rent": discounted(.95),
        "counter_rent": discounted(.97), "reject_below": discounted(.88),
        "move_in": listing.available_from or "", "short_lease_months": 12,
        "short_lease_rent": discounted(.98), "long_lease_months": 24,
        "long_lease_rent": discounted(.92), "reject_after_rounds": 3,
    }
    return BrokerScenario(broker_id=f"SIM_{listing.listing_id}", listing_id=listing.listing_id,
        name=name, scenario_type=kind, rules=rules, voice=voice,
        response_delay_ms=650 + voice * 350)


def offered_rent(message: str) -> int | None:
    amounts = re.findall(r"\$([0-9][0-9,]*)", message)
    return int(amounts[-1].replace(",", "")) if amounts else None


def render_reply(scenario: BrokerScenario, kind: str, rent: int, rounds: int, condition: str = "") -> str:
    price = f"${rent:,}/month"
    terms = f" {condition}" if condition else ""
    # Each voice has its own rhythm; later counters acknowledge the conversation.
    replies = {
        "counter": [
            f"Hi! A bit too low for the owner, I'm afraid. Could you come up to {price}{terms}?" if rounds == 1 else f"Appreciate you coming up. Owner's still looking for {price}{terms} though.",
            f"hey, thx for the offer 🙂 {price}{terms} is closer to what owner wants" if rounds == 1 else f"hmm still a little short. can do {price}{terms}?",
            f"Thank you for the proposal. The owner's counter is {price}{terms}." if rounds == 1 else f"There is limited room to reduce further. The counter remains {price}{terms}.",
            f"{price}{terms}. That's the owner's figure." if rounds == 1 else f"Still {price}{terms}. No more room on price.",
            f"Hi there, reckon we can get closer at {price}{terms}. Would that work?" if rounds == 1 else f"We're close! {price}{terms} would get this moving.",
        ],
        "condition": [
            f"There's some flexibility: {price}{terms}. Would that suit you?",
            f"ok, {price}{terms} could work. lmk if that's doable?",
            f"The owner can offer {price}{terms}. Please confirm whether that arrangement suits the tenant.",
            f"{price}{terms} only. Does that work?",
            f"One option we could try — {price}{terms}. How does that sound?",
        ],
        "agreed": [
            f"Yes, that works — owner can consider {price}{terms}. We'd still need to sort out the paperwork.",
            f"yep, owner is open to {price}{terms} 👍 pending paperwork ofc",
            f"The owner is agreeable to {price}{terms}, subject to contract and final approval.",
            f"OK at {price}{terms}. Subject to contract.",
            f"Good news, {price}{terms} works for the owner. Let's treat that as provisional until the paperwork is done.",
        ],
        "rejected": [
            "Sorry, we won't be able to agree on the rent. Owner has declined the offer.",
            "sry, owner said no. no further negotiation on this one",
            "The owner has declined the offer and will not negotiate further.",
            "Offer is rejected. Owner won't negotiate further.",
            "Afraid that's as far as we can go. Owner has declined the offer.",
        ],
    }
    return replies[kind][scenario.voice % 5]


class BrokerSimulator:
    def __init__(self, scenarios: dict[str, BrokerScenario] | None = None):
        self.scenarios = scenarios if scenarios is not None else load_scenarios()

    def scenario(self, listing: Listing, name: str) -> BrokerScenario:
        return self.scenarios.get(listing.listing_id) or scenario_for_listing(listing, name)

    def reply(self, listing_id: str, message: str, rounds: int, *, scenario: BrokerScenario | None = None) -> str:
        if "Could you please confirm:" in message:
            # Information enquiries use the same deterministic fixture through
            # the queued adapter as the operator's explicit demo-reply control.
            path = Path(__file__).resolve().parents[3] / "data" / "demo_replies.json"
            replies = json.loads(path.read_text(encoding="utf-8"))
            return next(
                (reply["text"] for reply in replies if reply["listing_id"] == listing_id),
                "Cooking is allowed. Visitors need approval. Utilities are separate.",
            )
        if "estimated monthly utility amount" in message.casefold():
            # Synthetic demo answer: never infer an actual fee from the rent.
            return "Utilities are around $80 per month for this room. Billed by actual usage, so that's an estimate."
        scenario = scenario or self.scenarios.get(listing_id)
        if message.startswith("Please clarify") and scenario:
            # Clarification is a question, not a new monetary proposal. State a
            # complete standing offer so the normal negotiation loop can resume.
            rules = scenario.rules
            condition = f"for a {rules.get('short_lease_months', 12)}-month lease"
            if rules.get('move_in'):
                condition += f" with move-in {rules['move_in']}"
            rent = next(rules[key] for key in ('asking_rent', 'counter_rent', 'short_lease_rent', 'minimum_rent')
                        if key in rules)
            return render_reply(scenario, "counter", rent, rounds, condition)
        rent = offered_rent(message)
        if scenario is None or rent is None:
            return "Thanks for your enquiry. The unit is available. What monthly rent would you like to propose?"
        rules = scenario.rules
        kind, condition = "counter", ""
        if scenario.scenario_type == "PRICE_NEGOTIATOR":
            if rent >= rules["minimum_rent"]:
                kind = "agreed"
            else:
                rent = rules["counter_rent"]
        elif scenario.scenario_type == "MOVE_IN_CONSTRAINT":
            condition = f"with move-in {rules['move_in']}"
            kind = "agreed" if rent >= rules["minimum_rent"] and condition.casefold() in message.casefold() else "condition"
            rent = max(rent, rules["minimum_rent"])
        elif scenario.scenario_type == "LEASE_CONSTRAINT":
            months = re.search(r"(\d+)-month lease", message)
            lease = int(months[1]) if months else rules["short_lease_months"]
            minimum = rules["long_lease_rent"] if lease == rules["long_lease_months"] else rules["short_lease_rent"]
            if rent >= minimum:
                kind = "agreed"
            elif "keep the" in message.lower():
                rent, lease = rules["short_lease_rent"], rules["short_lease_months"]
            else:
                kind, rent, lease = "condition", rules["long_lease_rent"], rules["long_lease_months"]
            # Vary lease wording as well as the surrounding sentences.
            condition = f"for {lease} mths" if scenario.voice == 1 else f"for a {lease}-month lease"
        else:
            if rent >= rules["asking_rent"]:
                kind = "agreed"
            elif rounds >= rules["reject_after_rounds"]:
                kind = "rejected"
            rent = rules["asking_rent"]
        return render_reply(scenario, kind, rent, rounds, condition)
