"""Kokoro TTS voice configuration for *The Life of Jeffrey Preston Bezos* by Walusimbi Leon.

Configured to narrate with Kokoro voice `af_heart` (American English, `lang_code='a'`).
Playback tempo (SPEED=0.85) and MP3 bitrate (BITRATE=128k) are applied during
encoding in the GitHub Actions pipeline (and optionally via CLI flags).
"""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class VoiceProfile:
    speaker: str
    display_name: str
    gender: str          # "female" | "male"
    role_tier: str       # "primary" | "secondary"
    voice_id: str        # Kokoro voice ID
    speed: float         # Base synthesis speed multiplier (1.0; workflow applies SPEED=0.85)
    notes: str

    @property
    def lang_code(self) -> str:
        """Return Kokoro KPipeline lang_code derived from voice prefix ('a' or 'b')."""
        return "b" if self.voice_id.startswith("b") else "a"


DEFAULT_VOICE_ID = "af_heart"

CHARACTER_PROFILES: Dict[str, VoiceProfile] = {
    "NARRATOR": VoiceProfile(
        speaker="NARRATOR",
        display_name="Narrator (af_heart)",
        gender="female",
        role_tier="primary",
        voice_id=DEFAULT_VOICE_ID,
        speed=1.0,
        notes="Primary Kokoro af_heart narrator voice for The Life of Jeffrey Preston Bezos; tempo 0.85 applied on encode.",
    ),
}

CHARACTER_VOICES: Dict[str, str] = {
    tag: profile.voice_id for tag, profile in CHARACTER_PROFILES.items()
}


def get_voice_profile(speaker_tag: str) -> VoiceProfile:
    """Return the VoiceProfile for a speaker tag, defaulting to NARRATOR (af_heart)."""
    normalized = speaker_tag.strip().upper()
    if normalized in CHARACTER_PROFILES:
        return CHARACTER_PROFILES[normalized]
    return CHARACTER_PROFILES["NARRATOR"]


def get_lang_code(voice_id: str) -> str:
    """Derive Kokoro pipeline language code ('a' American / 'b' British) from voice ID."""
    return "b" if voice_id.startswith("b") else "a"
