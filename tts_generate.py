"""
Generate two-voice audio drills for the scraped mock-exam Q&A (data/questions.json)
using the ElevenLabs TTS API: one voice reads the question + options, another
reads the correct answer + explanation, concatenated into one mp3 per question.

Env vars:
  ELEVENLABS_API_KEY       required
  ELEVENLABS_VOICE_QUESTION  "voice_id_question;voice_id_answer"
  ELEVENLABS_MODEL_ID       optional, default eleven_turbo_v2_5
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


load_dotenv()

API_BASE = "https://api.elevenlabs.io/v1"
QUESTIONS_PATH = Path("data/questions.json")
AUDIO_DIR = Path("data/audio")
MANIFEST_PATH = AUDIO_DIR / "manifest.json"
TICK_PATH = AUDIO_DIR / "_tick_pause.mp3"
OUTPUT_FORMAT = "mp3_44100_128"
TICK_SECONDS = 5


def get_voice_ids() -> tuple[str, str]:
    raw = os.environ.get("ELEVENLABS_VOICE_QUESTION", "")
    parts = raw.split(";")
    if len(parts) != 2 or not all(parts):
        sys.exit(
            f"ELEVENLABS_VOICE_QUESTION must be 'voice_id_question;voice_id_answer', got: {raw!r}"
        )
    return parts[0], parts[1]


def get_api_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("ELEVENLABS_API_KEY is not set")
    return key


def question_text(q: dict) -> str:
    opts = sorted(q["options"], key=lambda o: o["letter"])
    opt_lines = " ".join(f"Option {o['letter']}: {o['text']}." for o in opts)
    return f"Question {q['number']}, domain {q['domain']}. {q['scenario']}. {q['question']} {opt_lines}"


def answer_text(q: dict) -> str:
    correct = next(o for o in q["options"] if o["correct"])
    return f"The correct answer is {correct['letter']}: {correct['text']} {correct['explanation']}"


def list_voices(client: httpx.Client):
    r = client.get(f"{API_BASE}/voices")
    r.raise_for_status()
    for v in r.json()["voices"]:
        print(f"{v['voice_id']}  {v['name']}")


def concat_mp3(*segments: bytes) -> bytes:
    """Properly remux/concatenate mp3 segments with ffmpeg. Naive byte
    concatenation broke in two ways: each ElevenLabs response carries its own
    ID3/LAME-Info header (misleads players about stream length), and the
    question/answer voice clips are mono while the tick sfx is stereo (a
    channel-mode change mid-stream that made WhatsApp's player stop dead at
    the boundary). Decoding + re-encoding all segments to a single mono
    stream avoids both."""
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        inputs = []
        for i, seg in enumerate(segments):
            p = tdp / f"seg{i}.mp3"
            p.write_bytes(seg)
            inputs.append(p)
        out_path = tdp / "out.mp3"
        fmt = "".join(f"[{i}:a]aformat=channel_layouts=mono[a{i}];" for i in range(len(inputs)))
        cat = "".join(f"[a{i}]" for i in range(len(inputs)))
        filter_complex = f"{fmt}{cat}concat=n={len(inputs)}:v=0:a=1[out]"
        cmd = [FFMPEG, "-y"]
        for p in inputs:
            cmd += ["-i", str(p)]
        cmd += [
            "-filter_complex", filter_complex, "-map", "[out]",
            "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100",
            str(out_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return out_path.read_bytes()


def tts(client: httpx.Client, text: str, voice_id: str, model_id: str) -> bytes:
    last_err = None
    for attempt in range(3):
        r = client.post(
            f"{API_BASE}/text-to-speech/{voice_id}",
            params={"output_format": OUTPUT_FORMAT},
            json={"text": text, "model_id": model_id},
        )
        if r.status_code == 200:
            return r.content
        if r.status_code in (429, 500, 502, 503) and attempt < 2:
            last_err = f"{r.status_code}: {r.text[:200]}"
            time.sleep(2 * (attempt + 1))
            continue
        r.raise_for_status()
    raise RuntimeError(f"TTS failed after retries: {last_err}")


def get_tick_clip(client: httpx.Client) -> bytes:
    """5s clock-tick sfx played between question and answer (thinking pause).
    Generated once and cached to disk — reused for every question, not
    regenerated per question."""
    if TICK_PATH.exists():
        return TICK_PATH.read_bytes()
    r = client.post(
        f"{API_BASE}/sound-generation",
        params={"output_format": OUTPUT_FORMAT},
        json={
            "text": "a single mechanical clock ticking steadily, tick tock, suspenseful countdown",
            "duration_seconds": TICK_SECONDS,
            "loop": False,
        },
    )
    r.raise_for_status()
    TICK_PATH.write_bytes(r.content)
    return r.content


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-voices", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    questions = json.loads(QUESTIONS_PATH.read_text())

    if args.dry_run:
        total = 0
        for q in questions:
            total += len(question_text(q)) + len(answer_text(q))
        print(f"{len(questions)} questions, {total} total characters")
        return

    api_key = get_api_key()
    client = httpx.Client(headers={"xi-api-key": api_key}, timeout=60.0)

    if args.list_voices:
        list_voices(client)
        return

    voice_q, voice_a = get_voice_ids()
    model_id = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_turbo_v2_5")

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST_PATH.read_text()) if MANIFEST_PATH.exists() else {}
    tick = get_tick_clip(client)

    todo = questions[: args.limit] if args.limit else questions
    for i, q in enumerate(todo, 1):
        qid = q["id"]
        out_path = AUDIO_DIR / f"{qid}.mp3"
        if out_path.exists():
            print(f"[{i}/{len(todo)}] {qid}: already generated, skipping")
            continue

        qtext = question_text(q)
        atext = answer_text(q)
        try:
            audio_q = tts(client, qtext, voice_q, model_id)
            audio_a = tts(client, atext, voice_a, model_id)
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 402, 429):
                print(f"quota/auth limit hit at {qid} ({e}). stopping batch here.", file=sys.stderr)
                break
            print(f"[{i}/{len(todo)}] {qid}: FAILED ({e})", file=sys.stderr)
            continue
        except Exception as e:
            print(f"[{i}/{len(todo)}] {qid}: FAILED ({e})", file=sys.stderr)
            continue

        out_path.write_bytes(concat_mp3(audio_q, tick, audio_a))
        manifest[qid] = {
            "id": qid,
            "number": q["number"],
            "domain": q["domain"],
            "path": str(out_path),
            "chars_question": len(qtext),
            "chars_answer": len(atext),
        }
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2))
        print(f"[{i}/{len(todo)}] {qid}: OK -> {out_path}")

    print(f"done. {len(manifest)} audio files in {AUDIO_DIR}")


if __name__ == "__main__":
    main()
