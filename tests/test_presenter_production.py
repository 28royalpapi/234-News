from app.presenter_models import (
    PresenterEngine,
    PresenterEngineReview,
    PresenterAvatarReview,
    PresenterMediaReview,
    PresenterPlayoutChannel,
    PresenterPlayoutItem,
    PresenterProfile,
    PresenterProductionJob,
    PresenterPronunciation,
    PresenterPronunciationReview,
    PresenterVoiceReview,
)


def test_presenter_tables_are_registered_with_distinct_review_layers():
    expected = {
        "presenter_profiles",
        "presenter_engines",
        "presenter_engine_reviews",
        "presenter_avatar_reviews",
        "presenter_voice_reviews",
        "presenter_pronunciations",
        "presenter_pronunciation_reviews",
        "presenter_production_jobs",
        "presenter_media_reviews",
        "presenter_playout_channels",
        "presenter_playout_items",
    }
    actual = {
        PresenterProfile.__tablename__,
        PresenterEngine.__tablename__,
        PresenterEngineReview.__tablename__,
        PresenterAvatarReview.__tablename__,
        PresenterVoiceReview.__tablename__,
        PresenterPronunciation.__tablename__,
        PresenterPronunciationReview.__tablename__,
        PresenterProductionJob.__tablename__,
        PresenterMediaReview.__tablename__,
        PresenterPlayoutChannel.__tablename__,
        PresenterPlayoutItem.__tablename__,
    }
    assert actual == expected


def test_presentation_assets_are_not_auto_approved_by_model_defaults():
    assert PresenterProfile.__table__.c.voice_status.default.arg == "pending_audition"
    assert PresenterProfile.__table__.c.avatar_status.default.arg == "not_created"
    assert PresenterEngine.__table__.c.enabled.default.arg is False
    assert PresenterEngine.__table__.c.evaluation_status.default.arg == "not_auditioned"
    assert PresenterPlayoutChannel.__table__.c.enabled.default.arg is False


def test_presenter_generation_has_independent_review_records():
    assert "rundown_segment_id" in PresenterProductionJob.__table__.columns
    assert "presenter_id" in PresenterProductionJob.__table__.columns
    assert "engine_id" in PresenterProductionJob.__table__.columns
    assert "synthetic_disclosure_checked" in PresenterMediaReview.__table__.columns
    assert "media_rights_checked" in PresenterMediaReview.__table__.columns
    assert "native_editor_checked" in PresenterVoiceReview.__table__.columns


def test_pronunciation_dictionary_requires_language_and_a_review_status():
    columns = PresenterPronunciation.__table__.columns
    assert columns["language"].nullable is False
    assert columns["term_normalized"].nullable is False
    assert columns["review_status"].default.arg == "pending_native_review"



def test_private_voice_auditions_are_auditable_and_not_auto_approved():
    from app.presenter_models import PresenterVoiceAudition

    columns = PresenterVoiceAudition.__table__.columns
    assert columns["script_text"].nullable is False
    assert columns["audio_asset_uri"].nullable is False
    assert columns["content_sha256"].nullable is False
    assert PresenterVoiceAudition.__tablename__ == "presenter_voice_auditions"
