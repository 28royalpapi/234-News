from __future__ import annotations

from sqlalchemy.orm import Session

from app.orchestration_models import InterviewEngineCandidate


CANDIDATES = (
    {
        "slug": "mynah-realtime",
        "engine_type": "orchestration",
        "name": "Mynah real-time digital human stack",
        "repository_url": "https://github.com/honwee/mynah",
        "model_url": "https://github.com/honwee/mynah",
        "code_license": "apache-2.0",
        "weights_license": "component_specific_review_required",
        "commercial_status": "review_required",
        "supported_languages": ["en"],
        "capabilities": ["webrtc", "barge_in", "rag", "local_llm", "tts_adapter", "avatar_workers", "session_control"],
        "notes": "Candidate only. Review each model, runtime and default endpoint. Keep admin APIs private; add origin allowlists, authentication and channel tokens before exposing browser sessions.",
    },
    {
        "slug": "qwen3.5-4b",
        "engine_type": "brain",
        "name": "Qwen 3.5 4B local interview brain",
        "repository_url": "https://github.com/QwenLM/Qwen3.5",
        "model_url": "https://huggingface.co/Qwen/Qwen3.5-4B",
        "code_license": "apache-2.0",
        "weights_license": "apache-2.0",
        "commercial_status": "review_required_until_local_audition",
        "supported_languages": ["en"],
        "capabilities": ["local_dialogue", "structured_json", "brief_rag", "uncertainty_handling"],
        "notes": "Candidate local model. Not downloaded or tested on the 234 News host. It must be grounded in the approved interview context and pass Nigerian English conversation tests.",
    },
    {
        "slug": "mynah-flashhead",
        "engine_type": "avatar",
        "name": "Mynah FlashHead talking-head renderer",
        "repository_url": "https://github.com/honwee/mynah",
        "model_url": "https://github.com/Soul-AILab/SoulX-FlashHead",
        "code_license": "apache-2.0",
        "weights_license": "apache-2.0_with_ltx_vae_variant_check",
        "commercial_status": "review_required_until_checkpoint_review",
        "supported_languages": ["audio_driven"],
        "capabilities": ["portrait_animation", "half_body", "expressions", "gesture"],
        "notes": "Mynah documents FlashHead as Apache-2.0. Avoid the Lite variant until LTX-Video VAE terms are checked. Use only original synthetic 234 News character artwork.",
    },
    {
        "slug": "mynah-wav2lips",
        "engine_type": "lip_sync",
        "name": "Mynah wav2lipLS lip-sync worker",
        "repository_url": "https://github.com/honwee/mynah",
        "model_url": "https://github.com/honwee/mynah",
        "code_license": "mit_family_architecture",
        "weights_license": "self_trained_weights_training_data_must_be_cleared",
        "commercial_status": "review_required_until_training_data_clearance",
        "supported_languages": ["audio_driven"],
        "capabilities": ["low_latency_lip_sync", "audio_to_mouth_motion"],
        "notes": "Mynah distinguishes this engine from classic research-only Wav2Lip. Verify the actual weights release and training-data rights before use.",
    },
    {
        "slug": "mynah-smart-turn",
        "engine_type": "turn_detector",
        "name": "Mynah Smart Turn v3.2 endpoint detector",
        "repository_url": "https://github.com/honwee/mynah",
        "model_url": "https://github.com/honwee/mynah/tree/main/workers/turn",
        "code_license": "bsd-2-clause",
        "weights_license": "bsd-2-clause",
        "commercial_status": "review_required_until_pinned_package_review",
        "supported_languages": ["audio"],
        "capabilities": ["barge_in", "turn_end_detection", "onnx_cpu"],
        "notes": "Candidate turn detector. Confirm exact bundled model/version and notices in the pinned deployment revision.",
    },
    {
        "slug": "talking-avatar-browser",
        "engine_type": "avatar",
        "name": "Talking Avatar browser 3D character SDK",
        "repository_url": "https://github.com/interviewflowai/talking-avatar",
        "model_url": "https://github.com/interviewflowai/talking-avatar",
        "code_license": "mit",
        "weights_license": "custom_glb_asset_rights_required",
        "commercial_status": "review_required_until_character_audition",
        "supported_languages": ["browser_audio_visemes"],
        "capabilities": ["glb_avatar", "audio_visemes", "facial_animation"],
        "notes": "Browser close-up/3D SDK candidate, not a complete cinematic programme video pipeline. Use an original commissioned/generated GLB with cleared texture/rig assets.",
    },
)


def seed_interview_engine_candidates(db: Session) -> int:
    inserted = 0
    for values in CANDIDATES:
        row = db.query(InterviewEngineCandidate).filter(
            InterviewEngineCandidate.slug == values["slug"]
        ).first()
        if row is None:
            db.add(InterviewEngineCandidate(**values, enabled=False))
            inserted += 1
        else:
            for key, value in values.items():
                if key != "slug":
                    setattr(row, key, value)
            row.enabled = False
    db.commit()
    return inserted
