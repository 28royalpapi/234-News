from app.services.director import desk_slugs_for_programme


def test_sector_watch_uses_weekly_theme_desks():
    assert desk_slugs_for_programme("daily-sector-watch", 0, True) == [
        "energy-oil-gas", "electricity-infrastructure", "agriculture-environment"
    ]
    assert desk_slugs_for_programme("daily-sector-watch", 3, True) == [
        "technology-ai", "science-innovation"
    ]


def test_week_in_review_has_all_twelve_desks():
    result = desk_slugs_for_programme("daily-deep-dive", 6, True)
    assert len(result) == 12


def test_sports_culture_routes_to_relevant_desks():
    assert desk_slugs_for_programme("sports-culture", 2) == ["sports", "entertainment-culture"]
