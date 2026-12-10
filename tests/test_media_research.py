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
