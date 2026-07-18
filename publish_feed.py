"""
Build a private podcast RSS feed (docs/) from the generated Q&A audio drills,
for personal listening via "add by URL" in Apple Podcasts / Overcast / Pocket
Casts. Not submitted to any public podcast directory.

Usage: python publish_feed.py <base_url>
  e.g. python publish_feed.py https://maurojosedmjr.github.io/ccfa-qea-studies
"""
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ET.register_namespace("itunes", ITUNES_NS)

QUESTIONS_PATH = Path("data/questions.json")
MANIFEST_PATH = Path("data/audio/manifest.json")
DOCS_DIR = Path("docs")
SOURCE_NOTE = (
    "Practice questions and explanations sourced from claudecertificationguide.com "
    "(independent community study guide, not affiliated with Anthropic). "
    "Personal study use only, not for redistribution."
)


def ffprobe_duration_seconds(path: Path) -> float:
    r = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(path), "-f", "null", "-"],
        capture_output=True, text=True,
    )
    for line in r.stderr.splitlines():
        line = line.strip()
        if line.startswith("Duration:"):
            hms = line.split()[1].rstrip(",")
            h, m, s = hms.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def duration_str(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python publish_feed.py <base_url>")
    base_url = sys.argv[1].rstrip("/")

    questions = {q["id"]: q for q in json.loads(QUESTIONS_PATH.read_text())}
    manifest = json.loads(MANIFEST_PATH.read_text()) if MANIFEST_PATH.exists() else {}

    (DOCS_DIR / "audio").mkdir(parents=True, exist_ok=True)

    episodes = []
    for qid, entry in sorted(manifest.items(), key=lambda kv: kv[1]["number"]):
        src = Path(entry["path"])
        if not src.exists():
            continue
        dst = DOCS_DIR / "audio" / src.name
        shutil.copyfile(src, dst)
        episodes.append((qid, entry, dst))

    if not episodes:
        sys.exit("no generated audio files found in data/audio/manifest.json")

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "CCFA Q&A Studies (private)"
    ET.SubElement(channel, "link").text = base_url
    ET.SubElement(channel, "description").text = (
        "Private study drills: Claude Certified Architect mock-exam questions, "
        f"read aloud with a thinking pause before the answer. {SOURCE_NOTE}"
    )
    ET.SubElement(channel, "language").text = "en-us"
    ET.SubElement(channel, f"{{{ITUNES_NS}}}author").text = "Personal / private feed"
    ET.SubElement(channel, f"{{{ITUNES_NS}}}explicit").text = "false"
    ET.SubElement(channel, f"{{{ITUNES_NS}}}category", {"text": "Education"})

    anchor = datetime.now(timezone.utc) - timedelta(days=len(episodes))
    for i, (qid, entry, dst) in enumerate(episodes):
        q = questions.get(qid, {})
        pub_dt = anchor + timedelta(minutes=i)
        dur = ffprobe_duration_seconds(dst)
        url = f"{base_url}/audio/{dst.name}"

        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = (
            f"{entry['number']} · {entry['domain']} · {q.get('scenario', '')}"
        )
        ET.SubElement(item, "description").text = q.get("question", "")
        ET.SubElement(item, "enclosure", {
            "url": url, "length": str(dst.stat().st_size), "type": "audio/mpeg",
        })
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = qid
        ET.SubElement(item, "pubDate").text = format_datetime(pub_dt)
        ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = duration_str(dur)
        ET.SubElement(item, f"{{{ITUNES_NS}}}explicit").text = "false"

    out_path = DOCS_DIR / "rss.xml"
    ET.ElementTree(rss).write(out_path, encoding="utf-8", xml_declaration=True)
    print(f"{len(episodes)} episodes -> {out_path}")
    print(f"feed url once pushed: {base_url}/rss.xml")


if __name__ == "__main__":
    main()
