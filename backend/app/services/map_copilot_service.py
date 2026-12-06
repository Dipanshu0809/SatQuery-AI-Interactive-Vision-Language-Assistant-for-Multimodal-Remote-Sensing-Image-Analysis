"""
AI Map Copilot — converts a natural-language map instruction into a
structured, VALIDATED command. Gemini (when configured) proposes the
command as JSON; this module then validates it against a strict allowlist
before it's ever returned to the frontend. The frontend executes the
command (toggling a layer, panning the map) — Gemini never touches the
map or any code path directly, and nothing here executes arbitrary code,
SQL, or shell commands.
"""

import json
import logging
import re

from app.config import get_settings
from app.services.gemini_service import GeminiService, GeminiUnavailableError

logger = logging.getLogger("satquery.map_copilot")

ALLOWED_ACTIONS = {"show_layer", "hide_layer", "zoom_to", "analyze_location", "unknown"}
ALLOWED_LAYERS = {"active_fires", "weather", "vegetation", "water"}

# Small built-in gazetteer so "zoom to Mumbai" works without a paid geocoding
# API. Intentionally short — expand as needed.
KNOWN_LOCATIONS = {
    "mumbai": (19.076, 72.8777),
    "delhi": (28.6139, 77.209),
    "amritsar": (31.634, 74.8723),
    "bangalore": (12.9716, 77.5946),
    "new york": (40.7128, -74.006),
    "los angeles": (34.0522, -118.2437),
    "london": (51.5072, -0.1276),
    "sydney": (-33.8688, 151.2093),
    "cairo": (30.0444, 31.2357),
    "sao paulo": (-23.5505, -46.6333),
    "tokyo": (35.6762, 139.6503),
}

COPILOT_PROMPT = """You control a map through structured commands only. Given the user's
instruction, respond ONLY with JSON (no markdown, no commentary) in this exact shape:
{
  "action": "show_layer" | "hide_layer" | "zoom_to" | "analyze_location" | "unknown",
  "layer": "active_fires" | "weather" | "vegetation" | "water" | null,
  "location": "<place name mentioned by the user, or null>",
  "explanation": "<one short sentence of what you're doing>"
}
Use "unknown" if the instruction doesn't map cleanly to one of these actions."""


def _validate(command: dict) -> dict:
    action = command.get("action")
    if action not in ALLOWED_ACTIONS:
        action = "unknown"

    layer = command.get("layer")
    if layer not in ALLOWED_LAYERS:
        layer = None

    location_name = (command.get("location") or "").strip().lower()
    coords = KNOWN_LOCATIONS.get(location_name)

    return {
        "action": action,
        "layer": layer,
        "location_name": command.get("location"),
        "latitude": coords[0] if coords else None,
        "longitude": coords[1] if coords else None,
        "explanation": command.get("explanation", ""),
    }


def parse_command(text: str) -> dict:
    settings = get_settings()
    if not settings.gemini_api_key and not settings.groq_api_key:
        raise GeminiUnavailableError("GEMINI_API_KEY or GROQ_API_KEY is required for AI Map Copilot.")
    gemini = GeminiService()
    raw = gemini.generate_text([COPILOT_PROMPT, f"User instruction: {text}"])
    cleaned = re.sub(r"^```(json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise GeminiUnavailableError("Gemini returned invalid map command JSON.") from e
    return {**_validate(parsed), "is_demo": False}
