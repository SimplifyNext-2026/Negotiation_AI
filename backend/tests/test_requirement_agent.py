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
