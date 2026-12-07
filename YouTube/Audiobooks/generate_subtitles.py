#!/usr/bin/env python3
"""
Synchronized Word-Level Subtitle (.ass & .srt) Generator for *The Hands On*.

Extracts word-level timestamps from the audiobook audio using faster-whisper,
aligns them cleanly to the script .txt file (preserving exact literary
punctuation and character spelling), groups words into natural 1-2 line phrases,
and writes an .ass subtitle file that highlights each word in real time as it is spoken.
"""

from __future__ import annotations

import argparse
import bisect
import difflib
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

LINE_TAG_RE = re.compile(r"^\[([A-Z0-9_]+)\]\s*(.*)$")
PAUSE_TAG_RE = re.compile(r"^\[PAUSE\s+([0-9]+(?:\.[0-9]+)?)\]$")

# ASS BGR color constants
COLOR_ACTIVE_WORD = "&H0054D1FF&"    # Warm gold (#FFD154)
COLOR_SPOKEN_WORD = "&H00E8EEF5&"    # Crisp soft white (#F5EEE8)
COLOR_UPCOMING_WORD = "&H00FFFFFF&"  # Pure white (#FFFFFF)
BOX_BG_COLOR = "&H680A0F1A&"         # Deep translucent obsidian (#0A0F1A @ ~60% opacity)


@dataclass
class TimedWord:
    text: str
    start: float
    end: float
    break_after: bool = False


@dataclass
class ScriptToken:
    text: str
    norm: str
    break_after: bool = False


def norm_word(token: str) -> str:
    """Normalize a word token for resilient alignment between script and ASR."""
    s = token.strip()
    s = s.replace("ß", "ss").replace("’", "'").replace("‘", "'")
    s = s.replace("“", '"').replace("”", '"')
    s = s.lower()
    s = re.sub(r"[^a-z0-9äöüß']", "", s)
    s = s.replace("ä", "a").replace("ö", "o").replace("ü", "u")
    s = s.strip("'")
    return s


def split_speech_tokens(text: str) -> List[str]:
    """
    Split a line of book text into display tokens while separating em-dashes
    and ellipses cleanly so TTS word counts match.
    """
    expanded = re.sub(r"(\S)—(\S)", r"\1— \2", text.strip())
    expanded = re.sub(r"(\S)\.\.\.(\S)", r"\1... \2", expanded)
    return [tok for tok in expanded.split() if tok]


def parse_script_tokens(script_path: Path) -> List[ScriptToken]:
    """Parse an audiobook part .txt file into ordered ScriptToken items."""
    tokens: List[ScriptToken] = []
    raw_lines = script_path.read_text(encoding="utf-8").splitlines()

    for raw in raw_lines:
        line = raw.strip()
        if not line:
            continue

        pause_match = PAUSE_TAG_RE.match(line)
        if pause_match:
            pause_sec = float(pause_match.group(1))
            if pause_sec >= 0.45 and tokens:
                tokens[-1].break_after = True
            continue

        tag_match = LINE_TAG_RE.match(line)
        if tag_match:
            text = tag_match.group(2).strip()
        else:
            text = line

        if not text or not any(ch.isalnum() for ch in text):
            continue

        line_words = split_speech_tokens(text)
        for w in line_words:
            tokens.append(ScriptToken(text=w, norm=norm_word(w), break_after=False))

    return tokens


def transcribe_words(
    audio_path: Path,
    model_name: str,
    device: str = "cpu",
    compute_type: str = "int8",
) -> Tuple[List[TimedWord], float]:
    """Run faster-whisper with VAD and word-level timestamps."""
    from faster_whisper import WhisperModel

    print(f"Loading faster-whisper model '{model_name}' ({device}/{compute_type})...", flush=True)
    t0 = time.time()
    model = WhisperModel(model_name, device=device, compute_type=compute_type)

    segments, info = model.transcribe(
        str(audio_path),
        language="en",
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 250},
    )

    duration = float(getattr(info, "duration", 0.0) or 0.0)
    words: List[TimedWord] = []
    next_log_sec = 300.0

    for seg in segments:
        if seg.end >= next_log_sec:
            pct = f" ({(seg.end / duration * 100):.1f}%)" if duration > 0 else ""
            print(
                f"  transcribed {seg.end / 60:.1f}m{pct} — {len(words)} words so far",
                flush=True,
            )
            next_log_sec += 300.0

        seg_words = getattr(seg, "words", None) or []
        for w in seg_words:
            txt = (w.word or "").strip()
            if not txt:
                continue
            start = max(0.0, float(w.start))
            end = max(start + 0.04, float(w.end))
            words.append(TimedWord(text=txt, start=start, end=end))

    print(
        f"Whisper extraction finished in {time.time() - t0:.1f}s: "
        f"{len(words)} spoken words extracted.",
        flush=True,
    )
    return words, duration


def _unique_trigram_anchors(
    s_norms: Sequence[str], w_norms: Sequence[str]
) -> List[Tuple[int, int]]:
    """
    Find strictly monotonic (si, wi) anchors via unique 3-word sequences
    followed by O(N log N) Longest Increasing Subsequence filtering.
    """
    def build_unique_trigrams(seq: Sequence[str]) -> Dict[Tuple[str, str, str], int]:
        counts: Dict[Tuple[str, str, str], int] = {}
        first_idx: Dict[Tuple[str, str, str], int] = {}
        for i in range(len(seq) - 2):
            a, b, c = seq[i], seq[i + 1], seq[i + 2]
            if not (a and b and c):
                continue
            tri = (a, b, c)
            counts[tri] = counts.get(tri, 0) + 1
            if counts[tri] == 1:
                first_idx[tri] = i
        return {tri: idx for tri, idx in first_idx.items() if counts[tri] == 1}

    s_tri = build_unique_trigrams(s_norms)
    w_tri = build_unique_trigrams(w_norms)

    candidates: List[Tuple[int, int]] = []
    for tri, si in s_tri.items():
        wi = w_tri.get(tri)
        if wi is not None:
            candidates.append((si, wi))
    candidates.sort(key=lambda pair: pair[0])

    if not candidates:
        return []

    tails_val: List[int] = []
    tails_cand_idx: List[int] = []
    parent = [-1] * len(candidates)

    for idx, (_, wi) in enumerate(candidates):
        pos = bisect.bisect_left(tails_val, wi)
        if pos == len(tails_val):
            tails_val.append(wi)
            tails_cand_idx.append(idx)
        else:
            tails_val[pos] = wi
            tails_cand_idx[pos] = idx
        if pos > 0:
            parent[idx] = tails_cand_idx[pos - 1]

    lis: List[Tuple[int, int]] = []
    cur = tails_cand_idx[-1]
    while cur != -1:
        lis.append(candidates[cur])
        cur = parent[cur]
    lis.reverse()
    return lis


def _distribute_span(
    tokens: Sequence[ScriptToken],
    span_start: float,
    span_end: float,
) -> List[Tuple[float, float]]:
    """Distribute a time window across tokens proportionally to character length."""
    n = len(tokens)
    if n == 0:
        return []
    span_end = max(span_end, span_start + 0.04 * n)
    total_dur = span_end - span_start
    weights = [max(len(t.norm), 2) for t in tokens]
    weight_sum = sum(weights) or n
    out: List[Tuple[float, float]] = []
    cursor = span_start
    for idx, w in enumerate(weights):
        if idx == n - 1:
            nxt = span_end
        else:
            nxt = cursor + total_dur * (w / weight_sum)
        out.append((cursor, max(cursor + 0.03, nxt)))
        cursor = nxt
    return out


def align_script_to_whisper(
    script_tokens: Sequence[ScriptToken],
    whisper_words: Sequence[TimedWord],
    total_duration: Optional[float] = None,
) -> Tuple[List[TimedWord], float]:
    """
    Align canonical script tokens to Whisper word timestamps using unique-trigram
    anchoring plus local SequenceMatcher on inter-anchor gaps.
    Returns (aligned_words, match_ratio).
    """
    if not script_tokens or not whisper_words:
        return list(whisper_words), 0.0

    s_norms = [t.norm for t in script_tokens]
    w_norms = [norm_word(w.text) for w in whisper_words]

    anchors = _unique_trigram_anchors(s_norms, w_norms)
    boundaries: List[Tuple[int, int]] = [(-1, -1)]
    for si, wi in anchors:
        for k in range(3):
            if si + k > boundaries[-1][0] and wi + k > boundaries[-1][1]:
                boundaries.append((si + k, wi + k))
    boundaries.append((len(script_tokens), len(whisper_words)))

    assigned: List[Optional[Tuple[float, float]]] = [None] * len(script_tokens)
    matched_count = 0

    for b_idx in range(len(boundaries) - 1):
        s_anchor, w_anchor = boundaries[b_idx]
        s_next, w_next = boundaries[b_idx + 1]

        if s_anchor >= 0 and w_anchor >= 0:
            assigned[s_anchor] = (whisper_words[w_anchor].start, whisper_words[w_anchor].end)
            matched_count += 1

        s_gap_start = s_anchor + 1
        s_gap_end = s_next
        w_gap_start = w_anchor + 1
        w_gap_end = w_next

        if s_gap_start >= s_gap_end:
            continue

        if w_gap_start >= w_gap_end:
            continue

        sm = difflib.SequenceMatcher(
            None,
            s_norms[s_gap_start:s_gap_end],
            w_norms[w_gap_start:w_gap_end],
            autojunk=False,
        )
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for offset in range(i2 - i1):
                    ww = whisper_words[w_gap_start + j1 + offset]
                    assigned[s_gap_start + i1 + offset] = (ww.start, ww.end)
                matched_count += (i2 - i1)
            elif tag == "replace" and (i2 - i1) > 0 and (j2 - j1) > 0:
                span_s = whisper_words[w_gap_start + j1].start
                span_e = whisper_words[w_gap_start + j2 - 1].end
                spans = _distribute_span(
                    script_tokens[s_gap_start + i1 : s_gap_start + i2],
                    span_s,
                    span_e,
                )
                for offset, pair in enumerate(spans):
                    assigned[s_gap_start + i1 + offset] = pair
                matched_count += min(i2 - i1, j2 - j1)

    match_ratio = matched_count / max(len(script_tokens), 1)
    if match_ratio < 0.35:
        return list(whisper_words), match_ratio

    audio_end = max(
        whisper_words[-1].end,
        float(total_duration or 0.0),
    )
    i = 0
    n = len(script_tokens)
    while i < n:
        if assigned[i] is not None:
            i += 1
            continue
        run_start = i
        while i < n and assigned[i] is None:
            i += 1
        run_end = i

        prev_end = assigned[run_start - 1][1] if run_start > 0 else max(0.0, whisper_words[0].start)
        next_start = assigned[run_end][0] if run_end < n else audio_end
        if next_start <= prev_end:
            next_start = prev_end + 0.18 * (run_end - run_start)
        spans = _distribute_span(script_tokens[run_start:run_end], prev_end, next_start)
        for offset, pair in enumerate(spans):
            assigned[run_start + offset] = pair

    aligned: List[TimedWord] = []
    last_t = 0.0
    for tok, span in zip(script_tokens, assigned):
        assert span is not None
        s, e = span
        s = max(last_t, s)
        e = max(s + 0.04, e)
        aligned.append(
            TimedWord(
                text=tok.text,
                start=s,
                end=e,
                break_after=tok.break_after,
            )
        )
        last_t = s

    return aligned, match_ratio


def group_phrases(
    words: Sequence[TimedWord],
    max_words: int = 6,
    max_chars: int = 40,
    pause_break_sec: float = 0.55,
) -> List[List[TimedWord]]:
    """Group timed words into natural, easy-to-read phrases of 1-2 short lines."""
    if not words:
        return []

    phrases: List[List[TimedWord]] = []
    current: List[TimedWord] = []
    current_chars = 0

    sentence_end_re = re.compile(r'[.!?][”"\'’\)]*$')
    soft_clause_re = re.compile(r'[,;:—][”"\'’\)]*$')

    for idx, word in enumerate(words):
        w_len = len(word.text)
        added_len = w_len + (1 if current else 0)

        if current and (len(current) >= max_words or current_chars + added_len > max_chars):
            split_at = None
            for back in range(len(current) - 1, max(1, len(current) - 4) - 1, -1):
                if soft_clause_re.search(current[back].text):
                    split_at = back + 1
                    break
            if split_at and split_at < len(current):
                phrases.append(current[:split_at])
                rem = current[split_at:]
                current = rem
                current_chars = sum(len(x.text) for x in current) + max(0, len(current) - 1)
            else:
                phrases.append(current)
                current = []
                current_chars = 0

        current.append(word)
        current_chars += w_len + (1 if len(current) > 1 else 0)

        gap_next = (words[idx + 1].start - word.end) if idx + 1 < len(words) else 999.0
        is_sentence_end = bool(sentence_end_re.search(word.text))

        if word.break_after or is_sentence_end or gap_next >= pause_break_sec:
            phrases.append(current)
            current = []
            current_chars = 0

    if current:
        phrases.append(current)

    return phrases


def _choose_line_break(phrase: Sequence[TimedWord], line_wrap_chars: int = 19) -> Optional[int]:
    """Pick an index where a long phrase splits cleanly across two balanced lines."""
    joined = " ".join(w.text for w in phrase)
    if len(joined) <= line_wrap_chars or len(phrase) < 4:
        return None

    best_idx = None
    best_diff = 10**9
    total_len = len(joined)
    running = 0
    for i in range(1, len(phrase)):
        running += len(phrase[i - 1].text) + (1 if i > 1 else 0)
        right = total_len - running - 1
        diff = abs(running - right)
        if phrase[i - 1].text.endswith((",", ";", ":", "—")):
            diff -= 6
        if diff < best_diff:
            best_diff = diff
            best_idx = i
    return best_idx


def _escape_ass(text: str) -> str:
    """Escape characters that have special meaning inside ASS override tags."""
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def _format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    cs_total = int(round(seconds * 100))
    cs = cs_total % 100
    s_total = cs_total // 100
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _format_srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    ms_total = int(round(seconds * 1000))
    ms = ms_total % 1000
    s_total = ms_total // 1000
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_ass_subtitles(
    phrases: Sequence[Sequence[TimedWord]],
    output_path: Path,
    pause_clear_sec: float = 0.55,
    font_name: str = "DejaVu Sans",
    font_size: int = 104,
    alignment: int = 5,
    margin_v: int = 0,
    line_wrap_chars: int = 19,
) -> int:
    """
    Write an ASS v4+ file where each phrase appears centered on screen and highlights
    the currently spoken word in warm gold as the audiobook plays.
    """
    outline_px = max(18, int(round(font_size * 0.28)))
    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "ScaledBorderAndShadow: yes",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        (
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding"
        ),
        (
            f"Style: ReadAlong,{font_name},{font_size},{COLOR_UPCOMING_WORD},"
            f"{COLOR_ACTIVE_WORD},{BOX_BG_COLOR},{BOX_BG_COLOR},"
            f"-1,0,0,0,100,100,0,0,3,{outline_px},0,{alignment},90,90,{margin_v},1"
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])

    num_phrases = len(phrases)
    phrase_bounds: List[Tuple[float, float]] = []
    for p_idx, phrase in enumerate(phrases):
        if not phrase:
            phrase_bounds.append((0.0, 0.0))
            continue
        p_start = phrase[0].start
        if p_idx == 0 or (p_start - phrases[p_idx - 1][-1].end) >= 0.12:
            p_start = max(0.0, p_start - 0.03)
        else:
            p_start = max(phrase_bounds[-1][1], p_start) if phrase_bounds else p_start

        p_end = phrase[-1].end + 0.14
        if p_idx + 1 < num_phrases and phrases[p_idx + 1]:
            next_start = phrases[p_idx + 1][0].start
            gap = next_start - phrase[-1].end
            if gap <= pause_clear_sec:
                p_end = max(phrase[-1].end + 0.04, next_start)
            else:
                p_end = min(phrase[-1].end + 0.25, max(phrase[-1].end + 0.04, next_start - 0.05))
        phrase_bounds.append((p_start, max(p_start + 0.04, p_end)))

    events: List[str] = []
    prev_ev_end = 0.0

    for p_idx, phrase in enumerate(phrases):
        if not phrase:
            continue

        split_idx = _choose_line_break(phrase, line_wrap_chars=line_wrap_chars)
        p_start, p_end = phrase_bounds[p_idx]

        for w_idx, word in enumerate(phrase):
            ev_start = max(prev_ev_end, p_start if w_idx == 0 else word.start)
            if w_idx + 1 < len(phrase):
                ev_end = min(p_end, max(ev_start + 0.02, phrase[w_idx + 1].start))
            else:
                ev_end = p_end

            if ev_end <= ev_start:
                continue
            prev_ev_end = ev_end

            parts: List[str] = []
            for k, token in enumerate(phrase):
                if k > 0:
                    parts.append("\\N" if split_idx is not None and k == split_idx else " ")
                esc = _escape_ass(token.text)
                if k == w_idx:
                    parts.append(f"{{\\c{COLOR_ACTIVE_WORD}}}{esc}")
                elif k < w_idx:
                    parts.append(f"{{\\c{COLOR_SPOKEN_WORD}}}{esc}")
                else:
                    parts.append(f"{{\\c{COLOR_UPCOMING_WORD}}}{esc}")

            text_body = "".join(parts)
            events.append(
                f"Dialogue: 0,{_format_ass_time(ev_start)},{_format_ass_time(ev_end)},"
                f"ReadAlong,,0,0,0,,{text_body}"
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(header + "\n" + "\n".join(events) + "\n", encoding="utf-8")
    return len(events)


def write_srt_subtitles(
    phrases: Sequence[Sequence[TimedWord]],
    output_path: Path,
    pause_clear_sec: float = 0.55,
) -> int:
    """Write a clean standard .srt subtitle file alongside the .ass file."""
    blocks: List[str] = []
    num_phrases = len(phrases)

    for idx, phrase in enumerate(phrases, start=1):
        if not phrase:
            continue
        start = phrase[0].start
        end = phrase[-1].end + 0.14
        if idx < num_phrases:
            next_start = phrases[idx][0].start
            if next_start - phrase[-1].end <= pause_clear_sec:
                end = max(phrase[-1].end + 0.04, next_start)
            else:
                end = min(phrase[-1].end + 0.25, next_start - 0.05)
        end = max(start + 0.08, end)

        split_idx = _choose_line_break(phrase)
        if split_idx is not None:
            line1 = " ".join(w.text for w in phrase[:split_idx])
            line2 = " ".join(w.text for w in phrase[split_idx:])
            body = f"{line1}\n{line2}"
        else:
            body = " ".join(w.text for w in phrase)

        blocks.append(f"{idx}\n{_format_srt_time(start)} --> {_format_srt_time(end)}\n{body}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return len(blocks)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate synchronized live-word-highlighted .ass subtitles from audiobook audio."
    )
    parser.add_argument("--audio", required=True, help="Input audio/video WAV/MP3/MP4 path.")
    parser.add_argument(
        "--script",
        default="",
        help="Optional script .txt path to restore exact book spelling & punctuation.",
    )
    parser.add_argument("--output", required=True, help="Output .ass subtitle path.")
    parser.add_argument("--srt-output", default="", help="Optional output .srt subtitle path.")
    parser.add_argument("--model", default="base.en", help="faster-whisper model name (default: base.en).")
    parser.add_argument("--max-words", type=int, default=6, help="Max words per caption phrase.")
    parser.add_argument("--max-chars", type=int, default=40, help="Max characters per caption phrase.")
    parser.add_argument(
        "--pause-clear",
        type=float,
        default=0.55,
        help="Hide caption overlay during silences longer than this many seconds.",
    )
    parser.add_argument("--font", default="DejaVu Sans", help="ASS font name.")
    parser.add_argument("--font-size", type=int, default=104, help="ASS font size at 1080p.")
    parser.add_argument("--alignment", type=int, default=5, help="ASS alignment (5 = middle-center, 2 = bottom-center).")
    parser.add_argument("--margin-v", type=int, default=0, help="ASS vertical margin.")
    parser.add_argument("--line-wrap-chars", type=int, default=19, help="Target chars before wrapping onto two lines.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_arg_parser().parse_args(argv)
    audio_path = Path(args.audio)
    if not audio_path.is_file():
        print(f"ERROR: Audio input not found: {audio_path}", file=sys.stderr)
        return 1

    whisper_words, duration = transcribe_words(audio_path, model_name=args.model)
    if not whisper_words:
        print("ERROR: No spoken words detected in audio.", file=sys.stderr)
        return 1

    final_words = whisper_words
    script_arg = (args.script or "").strip()
    if script_arg:
        script_path = Path(script_arg)
        if script_path.is_file():
            script_tokens = parse_script_tokens(script_path)
            print(
                f"Aligning {len(script_tokens)} script words against "
                f"{len(whisper_words)} Whisper words...",
                flush=True,
            )
            aligned, match_ratio = align_script_to_whisper(
                script_tokens, whisper_words, total_duration=duration
            )
            print(f"Alignment match ratio: {match_ratio * 100:.1f}%", flush=True)
            if match_ratio >= 0.35:
                final_words = aligned
            else:
                print(
                    "WARNING: Alignment ratio below 35%; falling back directly to Whisper words.",
                    flush=True,
                )
        else:
            print(
                f"WARNING: Script file not found ({script_path}); using Whisper text directly.",
                flush=True,
            )

    phrases = group_phrases(
        final_words,
        max_words=args.max_words,
        max_chars=args.max_chars,
        pause_break_sec=args.pause_clear,
    )
    ass_count = write_ass_subtitles(
        phrases,
        Path(args.output),
        pause_clear_sec=args.pause_clear,
        font_name=args.font,
        font_size=args.font_size,
        alignment=args.alignment,
        margin_v=args.margin_v,
        line_wrap_chars=args.line_wrap_chars,
    )
    print(f"Wrote {ass_count} live word events across {len(phrases)} phrases -> {args.output}")

    if args.srt_output:
        srt_count = write_srt_subtitles(
            phrases, Path(args.srt_output), pause_clear_sec=args.pause_clear
        )
        print(f"Wrote {srt_count} SRT cues -> {args.srt_output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
