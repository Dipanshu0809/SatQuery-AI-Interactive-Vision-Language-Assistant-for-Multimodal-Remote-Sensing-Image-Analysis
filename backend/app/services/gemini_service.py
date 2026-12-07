"""
GeminiService — primary AI module with automatic retry, Gemini model fallback,
and optional Groq multimodal failover.

API keys are read from backend .env (GEMINI_API_KEY, GROQ_API_KEY) and are
never exposed to the frontend.
"""

import base64
from dataclasses import dataclass
import hashlib
import json
import logging
import time

import httpx

from app.config import get_settings

logger = logging.getLogger("satquery.gemini")

_AI_CACHE: dict[str, tuple[str, float]] = {}
_AI_CACHE_TTL_S = 900  # 15 minutes
_MODEL_COOLDOWNS: dict[str, float] = {}
_COOLDOWN_S = 60

ANALYSIS_PROMPT = """You are an expert remote sensing analyst AI. Carefully inspect this satellite/aerial image.

Respond ONLY with valid JSON (no markdown fences, no commentary) in this exact shape:
{
  "summary": "2-4 sentence clear, accurate summary covering terrain, dominant land cover, water/coastal features, urban/road networks, and any notable patterns",
  "land_cover": {
    "vegetation": <0-100 or null if you cannot estimate reliably>,
    "water": <0-100 or null>,
    "built_up": <0-100 or null>,
    "bare_land": <0-100 or null>
  },
  "observations": ["specific, visually grounded observation (e.g. spatial layout, infrastructure, water clarity, vegetation density, cloud/haze)", "..."],
  "confidence": <0.0-1.0, your confidence in this analysis>
}

Rules:
- If you cannot reliably estimate land-cover percentages, set them to null rather than guessing.
- Only include observations that are clearly visible in the image.
- Do not fabricate precise numbers you cannot support.
"""

ASK_SYSTEM_PROMPT = """You are SatQuery AI, an expert remote sensing assistant. Answer questions about the
provided satellite/aerial image accurately, specifically, and concisely in plain language.
Reference visible spatial locations (e.g., upper-left, center, coastline, road network) when helpful.
If something cannot be determined from the image, say so directly instead of guessing.
Keep answers focused and under 150 words unless the question needs more detail."""

CHANGE_PROMPT = """You are an expert remote sensing analyst AI comparing two satellite/aerial images of the same
location taken at different times (Image A = earlier, Image B = later).

Respond ONLY with valid JSON (no markdown fences, no commentary) in this exact shape:
{
  "summary": "2-4 sentence clear summary of the most significant visual changes between Image A and Image B",
  "changed_regions": ["specific changed area or feature (e.g. urban expansion, vegetation loss/gain, water level shift, cloud cover difference)", "..."],
  "confidence": <0.0-1.0>
}

Only describe changes you can actually see between the two images. Do not
fabricate a numeric change percentage — that is computed separately by the
image-processing pipeline, not by you."""


@dataclass
class _ImagePart:
    data: bytes
    mime_type: str


class GeminiUnavailableError(Exception):
    """Raised when all configured AI providers are unavailable or fail."""


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(code in msg for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "TIMEOUT"))


class GeminiService:
    def __init__(self):
        settings = get_settings()
        self._gemini_api_key = settings.gemini_api_key
        self._model = getattr(settings, "gemini_model", None) or "gemini-3.6-flash"
        self._fallback_model = getattr(settings, "gemini_fallback_model", None) or "gemini-2.5-flash"
        self._groq_api_key = getattr(settings, "groq_api_key", None)
        self._groq_model = getattr(settings, "groq_model", None) or "qwen/qwen3.8-27b"

        if not self._gemini_api_key and not self._groq_api_key:
            raise GeminiUnavailableError("GEMINI_API_KEY is not configured.")

        self._client = None
        if self._gemini_api_key:
            try:
                from google import genai
            except ImportError as e:
                if not self._groq_api_key:
                    raise GeminiUnavailableError(
                        "google-genai package is not installed."
                    ) from e
            else:
                self._client = genai.Client(api_key=self._gemini_api_key)

    # ---- internal helpers -------------------------------------------------

    def _to_gemini_parts(self, parts: list) -> list:
        from google.genai import types

        converted = []
        for part in parts:
            if isinstance(part, _ImagePart):
                converted.append(types.Part.from_bytes(data=part.data, mime_type=part.mime_type))
            else:
                converted.append(part)
        return converted

    def _generate_gemini(self, model: str, parts: list) -> str:
        gemini_parts = self._to_gemini_parts(parts)
        response = self._client.models.generate_content(
            model=model,
            contents=gemini_parts,
        )
        text = getattr(response, "text", None)
        if not text:
            raise GeminiUnavailableError("Gemini returned an empty response.")
        return text

    def _generate_groq(self, parts: list, timeout_s: int = 45) -> str:
        has_image = any(isinstance(p, _ImagePart) for p in parts)
        if has_image:
            content: list | str = []
            for part in parts:
                if isinstance(part, _ImagePart):
                    b64 = base64.b64encode(part.data).decode("ascii")
                    content.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:{part.mime_type};base64,{b64}"},
                    })
                else:
                    content.append({"type": "text", "text": str(part)})
        else:
            content = "\n\n".join(str(p) for p in parts)

        groq_models = []
        for m in (self._groq_model, "qwen/qwen3.8-27b", "openai/gpt-oss-120b"):
            if m and m not in groq_models:
                groq_models.append(m)

        last_err: Exception | None = None
        for model_id in groq_models:
            for attempt in range(2):
                try:
                    resp = httpx.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self._groq_api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": model_id,
                            "messages": [{"role": "user", "content": content}],
                            "temperature": 0.3,
                        },
                        timeout=float(timeout_s),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    text = data["choices"][0]["message"]["content"]
                    if not text:
                        raise GeminiUnavailableError("Groq returned an empty response.")
                    return text
                except Exception as e:  # noqa: BLE001
                    last_err = e
                    logger.warning("Groq model %s failed (attempt %d): %s", model_id, attempt + 1, e)
                    if attempt == 0 and _is_transient_error(e):
                        time.sleep(0.8)
                        continue
                    break

        logger.exception("Groq failover request failed")
        raise GeminiUnavailableError(f"Groq failover failed: {last_err}") from last_err

    @staticmethod
    def _cache_key(parts: list) -> str:
        h = hashlib.sha256()
        for part in parts:
            if isinstance(part, _ImagePart):
                h.update(part.mime_type.encode("utf-8"))
                h.update(part.data)
            else:
                h.update(str(part).encode("utf-8"))
        return h.hexdigest()

    def _generate(self, parts: list, timeout_s: int = 45) -> str:
        key = self._cache_key(parts)
        now = time.time()
        cached = _AI_CACHE.get(key)
        if cached and now < cached[1]:
            return cached[0]

        last_error: Exception | None = None

        if self._client is not None:
            models_to_try = [self._model]
            if self._fallback_model and self._fallback_model != self._model:
                models_to_try.append(self._fallback_model)

            # Prefer models not currently on cooldown; still try all if all are cooling down.
            ready = [m for m in models_to_try if now >= _MODEL_COOLDOWNS.get(m, 0)]
            ordered_models = ready + [m for m in models_to_try if m not in ready]

            for model in ordered_models:
                for attempt in range(2):
                    try:
                        text = self._generate_gemini(model, parts)
                        if len(_AI_CACHE) >= 100:
                            _AI_CACHE.clear()
                        _AI_CACHE[key] = (text, time.time() + _AI_CACHE_TTL_S)
                        return text
                    except Exception as e:  # noqa: BLE001
                        last_error = e
                        logger.warning("Gemini model %s failed (attempt %d): %s", model, attempt + 1, e)
                        if _is_transient_error(e):
                            _MODEL_COOLDOWNS[model] = time.time() + _COOLDOWN_S
                        if attempt == 0 and _is_transient_error(e):
                            time.sleep(0.8)
                            continue
                        break

        if self._groq_api_key:
            logger.warning("Failing over to Groq (%s) after Gemini error: %s", self._groq_model, last_error)
            text = self._generate_groq(parts, timeout_s=timeout_s)
            if len(_AI_CACHE) >= 100:
                _AI_CACHE.clear()
            _AI_CACHE[key] = (text, time.time() + _AI_CACHE_TTL_S)
            return text

        raise GeminiUnavailableError(f"Gemini request failed: {last_error}") from last_error

    @staticmethod
    def _parse_json(text: str) -> dict:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:]
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise GeminiUnavailableError(
                "Gemini returned a response that could not be parsed as JSON."
            ) from e

    @staticmethod
    def _image_part(image_bytes: bytes, mime_type: str) -> _ImagePart:
        return _ImagePart(data=image_bytes, mime_type=mime_type)

    # ---- public API ---------------------------------------------------

    def analyze_image(self, image_bytes: bytes, mime_type: str) -> dict:
        """Analyze a single image; returns dict matching AnalysisResponse fields."""
        parts = [self._image_part(image_bytes, mime_type), ANALYSIS_PROMPT]
        text = self._generate(parts)
        data = self._parse_json(text)
        return {
            "summary": data.get("summary", ""),
            "land_cover": data.get("land_cover"),
            "observations": data.get("observations", []),
            "confidence": data.get("confidence"),
        }

    def ask_about_image(
        self, image_bytes: bytes, mime_type: str, question: str, history: list[dict] | None = None
    ) -> str:
        """Ask a free-form question about an image, with optional prior turns."""
        parts: list = [ASK_SYSTEM_PROMPT, self._image_part(image_bytes, mime_type)]
        if history:
            transcript = "\n".join(f"{h['role']}: {h['content']}" for h in history)
            parts.append(f"Conversation so far:\n{transcript}")
        parts.append(f"Question: {question}")
        return self._generate(parts).strip()

    def summarize_changes(
        self, image_a_bytes: bytes, mime_a: str, image_b_bytes: bytes, mime_b: str
    ) -> dict:
        """Compare two images; returns dict with summary/changed_regions/confidence."""
        parts = [
            "Image A (earlier):",
            self._image_part(image_a_bytes, mime_a),
            "Image B (later):",
            self._image_part(image_b_bytes, mime_b),
            CHANGE_PROMPT,
        ]
        text = self._generate(parts)
        data = self._parse_json(text)
        return {
            "summary": data.get("summary", ""),
            "changed_regions": data.get("changed_regions", []),
            "confidence": data.get("confidence"),
        }

    def generate_text(self, prompt_parts: list[str]) -> str:
        """General-purpose text generation for structured-output use cases
        (Map Copilot commands, Earth Analyst / Mission Mode reasoning over
        retrieved evidence). Public wrapper around _generate."""
        return self._generate(prompt_parts).strip()

    def generate_report_summary(self, analysis_context: dict) -> str:
        """Produce a short narrative conclusion for a PDF report."""
        prompt = (
            "Write a concise 3-5 sentence professional conclusion for a remote "
            "sensing analysis report, based on this data (JSON):\n"
            f"{json.dumps(analysis_context)}\n"
            "Write plain prose, no markdown, no headers."
        )
        return self._generate([prompt]).strip()
