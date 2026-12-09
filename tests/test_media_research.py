from app.services.media_research import clean_metadata, map_license


def test_creative_commons_attribution_license_is_identified_but_not_cleared():
    assert map_license("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "true") == "cc_by"


def test_creative_commons_sharealike_is_identified():
    assert map_license("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/", "true") == "cc_by_sa"


def test_creative_commons_noncommercial_and_noderivatives_are_not_mapped_to_by():
    assert map_license("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/", "true") == "cc_by_nc"
    assert map_license("CC BY-ND 4.0", "https://creativecommons.org/licenses/by-nd/4.0/", "true") == "cc_by_nd"


def test_public_domain_is_identified():
    assert map_license("Public domain", "https://commons.wikimedia.org/wiki/Commons:Licensing", "false") == "public_domain"


def test_missing_license_stays_unknown():
    assert map_license("", "", "") == "unknown"


def test_html_metadata_is_cleaned():
    assert clean_metadata({"Artist": {"value": "<b>Jane Doe</b>"}}, "Artist") == "Jane Doe"
