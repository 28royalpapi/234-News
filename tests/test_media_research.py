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



def test_visual_media_type_excludes_documents_audio_and_unknown_items():
    from app.services.media_research import normalise_visual_media_type

    assert normalise_visual_media_type("BITMAP", "https://upload.wikimedia.org/photo.jpg") == "bitmap"
    assert normalise_visual_media_type("DRAWING", "https://upload.wikimedia.org/map.svg") == "drawing"
    assert normalise_visual_media_type("VIDEO", "https://upload.wikimedia.org/clip.webm") == "video"
    assert normalise_visual_media_type("UNKNOWN", "https://upload.wikimedia.org/file.pdf") is None
    assert normalise_visual_media_type("OFFICE", "https://upload.wikimedia.org/file.pdf") is None
    assert normalise_visual_media_type("BITMAP", "https://upload.wikimedia.org/report.pdf") is None
    assert normalise_visual_media_type("AUDIO", "https://upload.wikimedia.org/audio.ogg") is None



def test_commons_search_builds_separate_image_and_video_queries():
    from app.services.media_research import commons_search_params

    image = commons_search_params("Dangote Refinery", "bitmap", 6)
    video = commons_search_params("Dangote Refinery", "video", 6)
    assert image["gsrsearch"] == "Dangote Refinery filetype:bitmap"
    assert video["gsrsearch"] == "Dangote Refinery filetype:video"
    assert image["gsrlimit"] == video["gsrlimit"] == "6"



def test_commons_boolean_attribution_flags_become_useful_editor_instructions():
    from app.services.media_research import describe_attribution_requirements

    no_attribution = describe_attribution_requirements("false", "Whitehouse.gov", "Public domain")
    assert "not required" in no_attribution
    assert "Whitehouse.gov" in no_attribution
    assert no_attribution != "false"

    attribution_required = describe_attribution_requirements("true", "Jane Doe", "CC BY 4.0")
    assert "Attribution is required" in attribution_required
    assert "Jane Doe" in attribution_required
    assert "CC BY 4.0" in attribution_required
    assert attribution_required != "true"


def test_missing_commons_attribution_flag_still_requires_source_page_review():
    from app.services.media_research import describe_attribution_requirements

    result = describe_attribution_requirements("", None, "")
    assert "not supplied by metadata" in result
    assert "original file page" in result
