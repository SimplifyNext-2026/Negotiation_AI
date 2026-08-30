import pytest

from backend.app.agents.requirement_agent import parse_requirement


def test_above_amount_sets_minimum_not_maximum():
    policy = parse_requirement("Find rooms near Clementi above S$1,000. Cooking is required.")

    assert policy.rent.min_monthly == 1000
    assert policy.rent.max_monthly is None
    assert policy.needs_max_budget is True


def test_korean_minimum_marker_sets_minimum_not_maximum():
    policy = parse_requirement("Clementi \uadfc\ucc98\uc5d0\uc11c S$1,000 \uc774\uc0c1 \uc9d1\ub4e4 \uc54c\uc544\ubd10\uc918.")

    assert policy.rent.min_monthly == 1000
    assert policy.rent.max_monthly is None
    assert policy.needs_max_budget is True


def test_maximum_budget_is_parsed_when_present():
    policy = parse_requirement("Clementi above S$1,000 up to S$1,400 with cooking and visitors.")

    assert policy.rent.min_monthly == 1000
    assert policy.rent.max_monthly == 1400
    assert policy.needs_max_budget is False
    assert policy.hard_constraints.cooking_allowed is True
    assert policy.preferences.visitors_allowed is True


@pytest.mark.parametrize("marker", ["above", "over", "at least", "from", "minimum"])
def test_english_minimum_markers_never_set_maximum(marker: str):
    policy = parse_requirement(f"{marker} S$1,000")
    assert policy.rent.min_monthly == 1000
    assert policy.rent.max_monthly is None
    assert policy.needs_max_budget is True


@pytest.mark.parametrize("marker", ["under", "below", "up to", "max", "maximum"])
def test_english_maximum_markers(marker: str):
    policy = parse_requirement(f"{marker} S$1,500")
    assert policy.rent.min_monthly is None
    assert policy.rent.max_monthly == 1500


@pytest.mark.parametrize(
    "message",
    [
        "S$1,000 to S$1,500",
        "between S$1,000 and S$1,500",
        "S$1,000-S$1,500",
        "S$1,000~S$1,500",
        "S$1,000부터 S$1,500까지",
    ],
)
def test_range_markers(message: str):
    policy = parse_requirement(message)
    assert policy.rent.min_monthly == 1000
    assert policy.rent.max_monthly == 1500


def test_korean_budget_markers():
    minimum = parse_requirement("월세 1000달러 이상이고 요리 가능한 방")
    maximum = parse_requirement("월세 1500달러 이하")
    rental_range = parse_requirement("1100달러부터 1500달러까지")

    assert (minimum.rent.min_monthly, minimum.rent.max_monthly) == (1000, None)
    assert minimum.hard_constraints.cooking_allowed is True
    assert (maximum.rent.min_monthly, maximum.rent.max_monthly) == (None, 1500)
    assert (rental_range.rent.min_monthly, rental_range.rent.max_monthly) == (1100, 1500)


def test_rental_fields_are_extracted_in_english():
    policy = parse_requirement(
        "Need a common room near Clementi MRT, visitors allowed, moving in 1 October, 6 month lease"
    )
    assert policy.room_type == "COMMON_ROOM"
    assert policy.area.mrt_names == ["Clementi MRT"]
    assert policy.move_in_date == "1 October"
    assert policy.lease_duration_months == 6
    assert policy.preferences.visitors_allowed is True


def test_supported_room_types_and_one_year_lease():
    assert parse_requirement("master room").room_type == "MASTER_ROOM"
    studio = parse_requirement("studio, one year lease")
    assert studio.room_type == "STUDIO"
    assert studio.lease_duration_months == 12


def test_korean_location_visitors_move_in_and_lease():
    policy = parse_requirement("클레멘티 MRT 근처, 방문객 가능한 방, 10월 입주, 6개월 계약")
    assert "Clementi" in policy.area.names
    assert policy.area.mrt_names == ["Clementi MRT"]
    assert policy.preferences.visitors_allowed is True
    assert policy.move_in_date == "October"
    assert policy.lease_duration_months == 6


def test_restrictive_cooking_and_visitor_phrases():
    policy = parse_requirement("No cooking and no visitors")
    assert policy.hard_constraints.cooking_allowed is False
    assert policy.preferences.visitors_allowed is False


def test_unqualified_amount_is_not_fabricated_as_budget():
    policy = parse_requirement("Clementi S$1,500")
    assert policy.rent.min_monthly is None
    assert policy.rent.max_monthly is None


def test_contradictory_range_produces_warning():
    policy = parse_requirement("above S$1,800 and under S$1,200")
    assert policy.rent.min_monthly == 1800
    assert policy.rent.max_monthly == 1200
    assert policy.warnings
    assert "rent_range" in policy.unknowns_to_ask


def test_budget_mrt_and_required_visitors_are_understood():
    policy = parse_requirement(
        "My monthly budget is S$1,500. Visitors must be allowed and I need "
        "a furnished room within 10 minutes of MRT."
    )

    assert policy.rent.max_monthly == 1500
    assert policy.area.max_mrt_minutes == 10
    assert policy.hard_constraints.visitors_allowed is True
    assert policy.hard_constraints.furnished is True
