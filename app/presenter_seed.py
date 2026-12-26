from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import ProgrammeSlot
from app.presenter_models import PresenterEngine, PresenterPlayoutChannel, PresenterProfile


PRESENTERS = (
    {
        "slug": "amara",
        "display_name": "Amara",
        "voice_gender": "female",
        "candidate_voice_preset": "idera",
        "personality_brief": "Calm, precise lead newsreader. Clear Nigerian English, measured delivery and careful treatment of uncertainty.",
    },
    {
        "slug": "zara",
        "display_name": "Zara",
        "voice_gender": "female",
        "candidate_voice_preset": "zainab",
        "personality_brief": "Confident current-affairs and business presenter. Warm, authoritative delivery without exaggerated performance.",
    },
    {
        "slug": "tunde",
        "display_name": "Tunde",
        "voice_gender": "male",
        "candidate_voice_preset": "jude",
        "personality_brief": "Grounded general-news and sports presenter. Conversational but disciplined delivery and accurate Nigerian pronunciation.",
    },
)


ENGINES = (
    {
        "slug": "yarngpt2",
        "name": "YarnGPT2 — Nigerian-accented English",
        "engine_type": "tts",
        "repository_url": "https://github.com/saheedniyi02/yarngpt",
        "model_url": "https://huggingface.co/saheedniyi/YarnGPT2",
        "code_license": "readme_claims_mit_license_file_missing",
        "weights_license": "apache-2.0",
        "commercial_status": "legal_review_and_voice_audition_required",
        "supported_languages": ["en"],
        "capabilities": ["nigerian_accented_english", "multi_voice", "24khz_audio"],
        "notes": "Candidate only. Upstream README claims MIT but the public repository root did not contain a LICENSE file. Confirm code, training-data/performer rights and voice identity before commercial use. Local-language YarnGPT weights are a separate non-commercial repository and are not used here.",
    },
    {
        "slug": "publica-nigeria-omnivoice",
        "name": "Nigeria Multilanguage TTS — OmniVoice fine-tune",
        "engine_type": "tts",
        "repository_url": "https://huggingface.co/publica-ai/Nigeria-multilanguage-tts",
        "model_url": "https://huggingface.co/publica-ai/Nigeria-multilanguage-tts",
        "code_license": "apache-2.0",
        "weights_license": "apache-2.0",
        "commercial_status": "legal_review_and_native_audition_required",
        "supported_languages": ["en", "ha", "ig", "yo"],
        "capabilities": ["multilingual_tts", "nigerian_languages"],
        "notes": "Candidate only. Public model card evaluation set is small; Yoruba quality needs particular scrutiny. Confirm training-data and voice rights and run native-speaker tests.",
    },
    {
        "slug": "qwen3-tts-voice-design",
        "name": "Qwen3-TTS 1.7B — VoiceDesign expressive TTS",
        "engine_type": "tts",
        "repository_url": "https://github.com/QwenLM/Qwen3-TTS",
        "model_url": "https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
        "code_license": "apache-2.0",
        "weights_license": "apache-2.0",
        "commercial_status": "legal_review_and_nigerian_accent_audition_required",
        "supported_languages": ["en", "zh", "ja", "ko", "de", "fr", "ru", "pt", "es", "it"],
        "capabilities": ["voice_design_from_text_description", "emotion_and_prosody_instruction", "multilingual_tts", "streaming_audio"],
        "notes": "Promising expressive TTS candidate for an original synthetic voice. English is supported, but Nigerian English accent fidelity is not guaranteed and Yoruba, Igbo and Hausa are not listed as supported. Evaluate with the same 60-second Nigerian newsroom script and a native-editor listening panel. Do not use voice cloning or real-person samples.",
    },
    {
        "slug": "sadtalker",
        "name": "SadTalker — audio-driven talking-head renderer",
        "engine_type": "avatar_renderer",
        "repository_url": "https://github.com/OpenTalker/SadTalker",
        "model_url": "https://github.com/OpenTalker/SadTalker/releases",
        "code_license": "apache-2.0",
        "weights_license": "third_party_review_required",
        "commercial_status": "third_party_checkpoint_and_face_rights_review_required",
        "supported_languages": ["audio_driven"],
        "capabilities": ["portrait_animation", "audio_driven_video", "mp4_render"],
        "notes": "Candidate renderer only. Review every checkpoint and third-party dependency licence; use only original synthetic presenter artwork with documented rights.",
    },
    {
        "slug": "musetalk",
        "name": "MuseTalk 1.5 — audio-driven lip synchronisation",
        "engine_type": "lip_sync",
        "repository_url": "https://github.com/TMElyralab/MuseTalk",
        "model_url": "https://huggingface.co/TMElyralab/MuseTalk",
        "code_license": "mit",
        "weights_license": "dataset_and_third_party_review_required",
        "commercial_status": "weights_and_dependency_clearance_required",
        "supported_languages": ["audio_driven"],
        "capabilities": ["lip_sync", "real_time_research_candidate"],
        "notes": "Candidate lip-sync stage. Code is MIT; do not assume all pretrained weights and third-party checkpoints are cleared for commercial use.",
    },
)


def seed_presenter_foundation(db: Session) -> None:
    """Idempotently create three original presenter identities and assign empty slots.

    This is an assignment foundation, not a claim that any voice/avatar has passed
    audition or that a presenter is currently cleared for broadcast.
    """
    for spec in ENGINES:
        row = db.query(PresenterEngine).filter(PresenterEngine.slug == spec["slug"]).first()
        if row is None:
            db.add(PresenterEngine(**spec, enabled=False, evaluation_status="not_auditioned"))
    db.flush()

    for spec in PRESENTERS:
        row = db.query(PresenterProfile).filter(PresenterProfile.slug == spec["slug"]).first()
        if row is None:
            db.add(
                PresenterProfile(
                    **spec,
                    role="news_presenter",
                    default_language="en",
                    supported_languages=["en"],
                    candidate_engine_slug="yarngpt2",
                    voice_status="pending_audition",
                    avatar_status="not_created",
                    active=True,
                )
            )
    db.flush()

    presenters = {
        row.slug: row
        for row in db.query(PresenterProfile).filter(PresenterProfile.active.is_(True)).all()
    }
    ordered = db.query(ProgrammeSlot).filter(ProgrammeSlot.active.is_(True)).order_by(
        ProgrammeSlot.weekday.asc(), ProgrammeSlot.start_time.asc(), ProgrammeSlot.programme_id.asc()
    ).all()
    rotation = ("amara", "zara", "tunde")
    for index, slot in enumerate(ordered):
        if not slot.presenter and presenters:
            slot.presenter = rotation[index % len(rotation)]
    db.commit()


def ensure_default_playout_channel(db: Session) -> None:
    channel = db.query(PresenterPlayoutChannel).filter(
        PresenterPlayoutChannel.slug == "234-news-preview"
    ).first()
    if channel is None:
        db.add(
            PresenterPlayoutChannel(
                slug="234-news-preview",
                display_name="234 News — Preview Playout",
                status="not_connected",
                enabled=False,
            )
        )
        db.commit()
