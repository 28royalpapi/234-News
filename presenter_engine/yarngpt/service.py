from __future__ import annotations

import io
import os
import re
import threading
from typing import Literal

import soundfile as sf
import torch
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from huggingface_hub import hf_hub_download
from transformers import AutoModelForCausalLM

# Upstream YarnGPT source is pinned in the Dockerfile. Importing it from the
# cloned source keeps the audio-tokenizer implementation aligned with that SHA.
import sys
sys.path.insert(0, "/opt/yarngpt")
from audiotokenizer import AudioTokenizerV2  # noqa: E402


MODEL_ID = os.getenv("YARNGPT_MODEL_ID", "saheedniyi/YarnGPT2")
API_TOKEN = os.getenv("PRESENTER_TTS_TOKEN", "").strip()
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
SAMPLE_RATE = 24000
MAX_TEXT_CHARS = int(os.getenv("YARNGPT_MAX_TEXT_CHARS", "5000"))
ALLOWED_SPEAKERS = {
    "idera", "emma", "onye", "jude", "osagie", "tayo",
    "zainab", "joke", "regina", "remi", "umar", "chinenye", "saheed",
}
MODEL_LOAD_LOCK = threading.Lock()
MODEL_STATE: dict = {"loaded": False, "error": None, "model": None, "tokenizer": None}

app = FastAPI(title="234 News YarnGPT TTS", version="0.1.0")


class PronunciationRule(BaseModel):
    term: str = Field(min_length=1, max_length=240)
    pronunciation_text: str = Field(min_length=1, max_length=400)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    language: Literal["en"] = "en"
    speaker: str = "idera"
    presenter_slug: str | None = Field(default=None, max_length=80)
    synthetic_disclosure: bool = True
    pronunciations: list[PronunciationRule] = Field(default_factory=list, max_length=500)


def apply_pronunciation_overrides(text: str, rules: list[PronunciationRule]) -> str:
    """Apply editor-approved pronunciation spellings to spoken audio only.

    The stored editorial script remains unchanged. Long phrases are applied before
    short terms, and Unicode word boundaries prevent accidental substring edits.
    """
    spoken = text
    for rule in sorted(rules, key=lambda item: len(item.term), reverse=True):
        pattern = r"(?<!\\w)" + re.escape(rule.term) + r"(?!\\w)"
        spoken = re.sub(
            pattern,
            lambda _match, value=rule.pronunciation_text: value,
            spoken,
            flags=re.IGNORECASE,
        )
    return spoken


def _authorize(authorization: str | None) -> None:
    if not API_TOKEN:
        raise HTTPException(503, "PRESENTER_TTS_TOKEN is not configured")
    if authorization != f"Bearer {API_TOKEN}":
        raise HTTPException(401, "Invalid presenter service token")


def _load_models() -> tuple[object, AudioTokenizerV2]:
    if MODEL_STATE["loaded"]:
        return MODEL_STATE["model"], MODEL_STATE["tokenizer"]
    with MODEL_LOAD_LOCK:
        if MODEL_STATE["loaded"]:
            return MODEL_STATE["model"], MODEL_STATE["tokenizer"]
        try:
            config_path = hf_hub_download(
                repo_id="novateur/WavTokenizer-medium-speech-75token",
                filename="wavtokenizer_mediumdata_frame75_3s_nq1_code4096_dim512_kmeans200_attn.yaml",
            )
            weights_path = hf_hub_download(
                repo_id="novateur/WavTokenizer-large-speech-75token",
                filename="wavtokenizer_large_speech_320_24k.ckpt",
            )
            tokenizer = AudioTokenizerV2(MODEL_ID, weights_path, config_path)
            model = AutoModelForCausalLM.from_pretrained(MODEL_ID, torch_dtype="auto")
            model = model.to(tokenizer.device)
            model.eval()
            MODEL_STATE.update(
                {"loaded": True, "error": None, "model": model, "tokenizer": tokenizer}
            )
        except Exception as exc:  # keep the error visible in /health and the API response
            MODEL_STATE["error"] = f"{type(exc).__name__}: {exc}"
            raise
    return MODEL_STATE["model"], MODEL_STATE["tokenizer"]


@app.get("/health")
def health():
    return {
        "service": "234-news-yarngpt-tts",
        "ready": bool(MODEL_STATE["loaded"]),
        "model_id": MODEL_ID,
        "device": DEVICE,
        "language_support": ["en"],
        "model_loaded": bool(MODEL_STATE["loaded"]),
        "load_error": MODEL_STATE["error"],
        "token_required": True,
    }


@app.post("/v1/audio")
def synthesize(payload: SpeechRequest, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    speaker = payload.speaker.strip().lower()
    if speaker not in ALLOWED_SPEAKERS:
        raise HTTPException(422, "Unsupported YarnGPT speaker preset")
    if not payload.text.strip():
        raise HTTPException(422, "Narration text cannot be empty")
    try:
        model, tokenizer = _load_models()
        spoken_text = apply_pronunciation_overrides(payload.text.strip(), payload.pronunciations)
        prompt = tokenizer.create_prompt(spoken_text, lang="english", speaker_name=speaker)
        input_ids = tokenizer.tokenize_prompt(prompt)
        with torch.inference_mode():
            output = model.generate(
                input_ids=input_ids,
                temperature=0.1,
                repetition_penalty=1.1,
                max_length=4000,
            )
        codes = tokenizer.get_codes(output)
        if not codes:
            raise RuntimeError("YarnGPT returned no audio-code tokens")
        waveform = tokenizer.get_audio(codes).detach().float().cpu().squeeze().numpy()
        buffer = io.BytesIO()
        sf.write(buffer, waveform, SAMPLE_RATE, format="WAV", subtype="PCM_16")
        return Response(
            content=buffer.getvalue(),
            media_type="audio/wav",
            headers={
                "X-234-TTS-Model": MODEL_ID,
                "X-234-TTS-Language": "en",
                "X-234-TTS-Synthetic": "true",
                "X-234-Pronunciation-Overrides": str(len(payload.pronunciations)),
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        MODEL_STATE["error"] = f"{type(exc).__name__}: {exc}"
        raise HTTPException(502, "YarnGPT synthesis failed; inspect the private worker health/logs") from exc
