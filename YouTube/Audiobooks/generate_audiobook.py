#!/usr/bin/env python3
"""
Kokoro TTS Audiobook Generator for *The Life of Jeffrey Preston Bezos* by Walusimbi Leon.

Reads cleaned part files from ./parts/ ("The Life of Jeffrey Preston Bezos Audiobook-part X.txt"),
synthesizes narration using Kokoro voice `af_heart`, streams 24 kHz WAV output
to disk to keep RAM usage low, and optionally encodes a 128 kbps MP3 via ffmpeg.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    import numpy as np

from voices import CHARACTER_PROFILES, VoiceProfile, get_voice_profile

SAMPLE_RATE = 24_000
MAX_CHARS_PER_CHUNK = 400
SPEAKER_SWITCH_PAUSE_SEC = 0.14

LINE_TAG_RE = re.compile(r"^\[([A-Z0-9_]+)\]\s*(.*)$")
PAUSE_TAG_RE = re.compile(r"^\[PAUSE\s+([0-9]+(?:\.[0-9]+)?)\]$")

BASE_DIR = Path(__file__).resolve().parent
PARTS_DIR = BASE_DIR / "parts"
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"

PART_FILENAMES = {
    1: "The Life of Jeffrey Preston Bezos Audiobook-part 1.txt",
    2: "The Life of Jeffrey Preston Bezos Audiobook-part 2.txt",
    3: "The Life of Jeffrey Preston Bezos Audiobook-part 3.txt",
    4: "The Life of Jeffrey Preston Bezos Audiobook-part 4.txt",
}


@dataclass
class ScriptEvent:
    kind: str  # "speech" | "pause"
    speaker: Optional[str] = None
    text: Optional[str] = None
    pause_seconds: float = 0.0
    line_no: int = 0


def parse_script_file(path: Path) -> Tuple[List[ScriptEvent], Dict[str, int]]:
    """Parse an audiobook part .txt file into ordered speech and pause events."""
    events: List[ScriptEvent] = []
    speaker_counts: Dict[str, int] = {}

    raw_lines = path.read_text(encoding="utf-8").splitlines()
    for line_no, raw in enumerate(raw_lines, start=1):
        line = raw.strip()
        if not line:
            continue

        pause_match = PAUSE_TAG_RE.match(line)
        if pause_match:
            events.append(
                ScriptEvent(
                    kind="pause",
                    pause_seconds=float(pause_match.group(1)),
                    line_no=line_no,
                )
            )
            continue

        tag_match = LINE_TAG_RE.match(line)
        if tag_match:
            speaker = tag_match.group(1)
            text = tag_match.group(2).strip()
            if text and any(ch.isalnum() for ch in text):
                speaker_counts[speaker] = speaker_counts.get(speaker, 0) + 1
                events.append(
                    ScriptEvent(
                        kind="speech",
                        speaker=speaker,
                        text=text,
                        line_no=line_no,
                    )
                )
            continue

        if any(ch.isalnum() for ch in line):
            speaker_counts["NARRATOR"] = speaker_counts.get("NARRATOR", 0) + 1
            events.append(
                ScriptEvent(
                    kind="speech",
                    speaker="NARRATOR",
                    text=line,
                    line_no=line_no,
                )
            )

    return events, speaker_counts


def normalize_text_for_kokoro(text: str) -> str:
    """
    Clean typography gently so English Kokoro phonemizers handle symbols,
    em-dashes, and punctuation smoothly without awkward pauses or skips.
    """
    cleaned = text.strip()
    cleaned = cleaned.replace("E=mc²", "E equals mc squared")
    cleaned = re.sub(r"={2,}", " ", cleaned)
    cleaned = re.sub(r"[*#_`~]", "", cleaned)
    cleaned = re.sub(r"\s*—\s*", ", ", cleaned)
    cleaned = re.sub(r"\.\.\.", ", ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def split_into_tts_chunks(text: str, max_chars: int = MAX_CHARS_PER_CHUNK) -> List[str]:
    """Split long paragraphs at sentence boundaries so Kokoro preserves steady prosody."""
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: List[str] = []
    current = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(current) + len(sent) + 1 <= max_chars:
            current = f"{current} {sent}".strip()
        else:
            if current:
                chunks.append(current)
            if len(sent) > max_chars:
                sub_parts = re.split(r"(?<=[,;:])\s+", sent)
                sub_buf = ""
                for sub in sub_parts:
                    if len(sub_buf) + len(sub) + 1 <= max_chars:
                        sub_buf = f"{sub_buf} {sub}".strip()
                    else:
                        if sub_buf:
                            chunks.append(sub_buf)
                        sub_buf = sub
                current = sub_buf
            else:
                current = sent

    if current:
        chunks.append(current)

    return chunks or [text]


class KokoroEngine:
    """Manages Kokoro pipelines lazily."""

    def __init__(self, device: Optional[str] = None) -> None:
        from kokoro import KPipeline  # Imported lazily so --dry-run works without torch

        self._KPipeline = KPipeline
        self._device = device
        self._pipelines: Dict[str, object] = {}
        self._shared_model: Optional[object] = None

    def get_pipeline(self, lang_code: str):
        if lang_code not in self._pipelines:
            kwargs = {"lang_code": lang_code, "repo_id": "hexgrad/Kokoro-82M"}
            if self._device:
                kwargs["device"] = self._device
            if self._shared_model is not None:
                kwargs["model"] = self._shared_model
            print(f"[Kokoro] Loading KPipeline(lang_code='{lang_code}')...")
            pipeline = self._KPipeline(**kwargs)
            if self._shared_model is None and hasattr(pipeline, "model"):
                self._shared_model = pipeline.model
            self._pipelines[lang_code] = pipeline
        return self._pipelines[lang_code]

    def synthesize_line(self, profile: VoiceProfile, text: str) -> "np.ndarray":
        import numpy as np

        normalized = normalize_text_for_kokoro(text)
        if not normalized or not any(ch.isalnum() for ch in normalized):
            return np.zeros(0, dtype=np.float32)

        pipeline = self.get_pipeline(profile.lang_code)
        chunks = split_into_tts_chunks(normalized)

        audio_pieces: List[np.ndarray] = []
        inter_chunk_silence = np.zeros(int(SAMPLE_RATE * 0.08), dtype=np.float32)

        for idx, chunk in enumerate(chunks):
            generator = pipeline(
                chunk,
                voice=profile.voice_id,
                speed=profile.speed,
                split_pattern=r"\n+",
            )
            for _gs, _ps, audio in generator:
                if audio is None:
                    continue
                if hasattr(audio, "detach"):
                    arr = audio.detach().cpu().numpy().astype(np.float32)
                else:
                    arr = np.asarray(audio, dtype=np.float32)
                if arr.size > 0:
                    audio_pieces.append(arr)
            if idx < len(chunks) - 1:
                audio_pieces.append(inter_chunk_silence)

        if not audio_pieces:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(audio_pieces)


def convert_wav_to_mp3(
    wav_path: Path,
    mp3_path: Path,
    speed: str = "0.85",
    bitrate: str = "128k",
) -> bool:
    """Convert rendered WAV to mono MP3 at configured speed and bitrate via ffmpeg."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        print("[Info] ffmpeg not found; skipping MP3 export (WAV file is ready).")
        return False

    cmd = [ffmpeg_bin, "-y", "-i", str(wav_path)]
    if speed not in ("1", "1.0"):
        cmd.extend(["-af", f"atempo={speed}"])
    cmd.extend([
        "-ar", "44100",
        "-ac", "1",
        "-codec:a", "libmp3lame",
        "-b:a", bitrate,
        str(mp3_path),
    ])
    print(f"[FFmpeg] Encoding {mp3_path.name} (speed={speed}, bitrate={bitrate})...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[Warning] ffmpeg MP3 conversion failed:\n{result.stderr}")
        return False
    return True


def synthesize_part(
    part_num: int,
    input_path: Optional[Path] = None,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    device: Optional[str] = None,
    export_mp3: bool = True,
    speed: str = "0.85",
    bitrate: str = "128k",
    sample_lines: Optional[int] = None,
    dry_run: bool = False,
) -> Optional[Path]:
    """Generate audiobook audio for one part (1..4)."""
    if part_num not in PART_FILENAMES and input_path is None:
        raise ValueError(f"Invalid part number: {part_num}. Must be 1, 2, 3, or 4.")

    src_path = input_path or (PARTS_DIR / PART_FILENAMES[part_num])
    if not src_path.exists():
        raise FileNotFoundError(f"Audiobook part script not found: {src_path}")

    events, speaker_counts = parse_script_file(src_path)
    unknown_speakers = [s for s in speaker_counts if s not in CHARACTER_PROFILES]

    speech_events = [e for e in events if e.kind == "speech"]
    total_speech = len(speech_events)
    if sample_lines is not None and sample_lines > 0:
        kept_events: List[ScriptEvent] = []
        seen_speech = 0
        for ev in events:
            kept_events.append(ev)
            if ev.kind == "speech":
                seen_speech += 1
                if seen_speech >= sample_lines:
                    break
        events = kept_events
        speech_events = [e for e in events if e.kind == "speech"]

    print(f"\n=== Audiobook Part {part_num}: {src_path.name} ===")
    print(f"Voice: {CHARACTER_PROFILES['NARRATOR'].voice_id} | Target Speed: {speed} | Target Bitrate: {bitrate}")
    print(f"Speech segments: {len(speech_events)} (of {total_speech} total)")
    print("Speakers:", ", ".join(f"{k}({v})" for k, v in speaker_counts.items()))
    if unknown_speakers:
        print(f"[Info] Speakers mapped to default NARRATOR (af_heart): {unknown_speakers}")

    if dry_run:
        print("[Dry Run] Script parsed cleanly with 0 errors.")
        return None

    import numpy as np
    import soundfile as sf

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = src_path.stem + (f"_sample_{sample_lines}" if sample_lines else "")
    wav_path = output_dir / f"{stem}.wav"
    mp3_path = output_dir / f"{stem}.mp3"

    engine = KokoroEngine(device=device)
    started_at = time.time()
    prev_speaker: Optional[str] = None
    processed_speech = 0
    total_samples = 0

    with sf.SoundFile(
        str(wav_path),
        mode="w",
        samplerate=SAMPLE_RATE,
        channels=1,
        subtype="PCM_16",
    ) as wav_file:
        for ev in events:
            if ev.kind == "pause":
                n_samples = int(SAMPLE_RATE * ev.pause_seconds)
                if n_samples > 0:
                    wav_file.write(np.zeros(n_samples, dtype=np.float32))
                    total_samples += n_samples
                continue

            speaker = ev.speaker or "NARRATOR"
            text = ev.text or ""
            profile = get_voice_profile(speaker)

            if prev_speaker is not None and prev_speaker != speaker:
                turn_samples = int(SAMPLE_RATE * SPEAKER_SWITCH_PAUSE_SEC)
                wav_file.write(np.zeros(turn_samples, dtype=np.float32))
                total_samples += turn_samples

            audio = engine.synthesize_line(profile, text)
            if audio.size > 0:
                peak = float(np.max(np.abs(audio)))
                if peak > 0.98:
                    audio = audio * (0.98 / peak)
                wav_file.write(audio)
                total_samples += int(audio.size)

            prev_speaker = speaker
            processed_speech += 1
            if processed_speech % 50 == 0 or processed_speech == len(speech_events):
                elapsed = time.time() - started_at
                audio_mins = (total_samples / SAMPLE_RATE) / 60.0
                print(
                    f"  [{processed_speech}/{len(speech_events)}] "
                    f"Audio generated: {audio_mins:.1f} min | Elapsed: {elapsed:.0f}s"
                )

    total_mins = (total_samples / SAMPLE_RATE) / 60.0
    print(f"[Done] Wrote {wav_path} ({total_mins:.2f} minutes)")

    if export_mp3:
        convert_wav_to_mp3(wav_path, mp3_path, speed=speed, bitrate=bitrate)

    return wav_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate Kokoro TTS (af_heart) audiobooks for The Life of Jeffrey Preston Bezos."
    )
    parser.add_argument(
        "--part",
        default="1",
        choices=["1", "2", "3", "4", "all"],
        help="Which audiobook part to generate (1, 2, 3, 4, or 'all').",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional custom path to an audiobook .txt file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where WAV/MP3 output files will be saved.",
    )
    parser.add_argument(
        "--device",
        default=None,
        choices=["cpu", "cuda", "mps"],
        help="Torch device override (default: Kokoro auto-detect).",
    )
    parser.add_argument(
        "--speed",
        default="0.85",
        help="Target MP3 playback tempo multiplier when exporting MP3 (default: 0.85).",
    )
    parser.add_argument(
        "--bitrate",
        default="128k",
        help="Target MP3 bitrate when exporting MP3 (default: 128k).",
    )
    parser.add_argument(
        "--no-mp3",
        action="store_true",
        help="Skip MP3 conversion even if ffmpeg is installed.",
    )
    parser.add_argument(
        "--sample-lines",
        type=int,
        default=None,
        help="Synthesize only the first N speech lines for quick checks.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse scripts and verify voice mappings without loading Kokoro models.",
    )
    args = parser.parse_args(argv)

    parts_to_run = [1, 2, 3, 4] if args.part == "all" else [int(args.part)]
    if args.input is not None and len(parts_to_run) == 1:
        m = re.search(r"part[\s_-]*(\d+)", args.input.stem, re.IGNORECASE)
        if m:
            parts_to_run = [int(m.group(1))]
    for part_num in parts_to_run:
        synthesize_part(
            part_num=part_num,
            input_path=args.input if len(parts_to_run) == 1 else None,
            output_dir=args.output_dir,
            device=args.device,
            export_mp3=not args.no_mp3,
            speed=args.speed,
            bitrate=args.bitrate,
            sample_lines=args.sample_lines,
            dry_run=args.dry_run,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
