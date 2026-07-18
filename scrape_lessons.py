"""
Fetch the study-guide's static reference content (lessons, quick-reference,
glossary, build exercises) for use as a RAG corpus alongside the mock-exam
Q&A pulled by scrape_exam.py.
"""
import json
import re
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

SITEMAP = "https://claudecertificationguide.com/sitemap.xml"
SKIP = {"/learn/exercises", "/learn/diagnostic", "/learn/drill", "/learn/progress", "/learn"}
OUT_PATH = Path("data/lessons.json")


def lesson_urls():
    xml = httpx.get(SITEMAP, headers={"User-Agent": "Mozilla/5.0"}).text
    urls = re.findall(r"<loc>([^<]+)</loc>", xml)
    for u in urls:
        path = u.replace("https://claudecertificationguide.com", "")
        if path.startswith("/learn/") and path not in SKIP:
            yield u


def main():
    OUT_PATH.parent.mkdir(exist_ok=True)
    urls = list(lesson_urls())
    print(f"{len(urls)} lesson/reference pages")

    docs = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for url in urls:
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(400)
            title = page.title()
            article = page.locator("article")
            text = (article.first if article.count() else page.locator("main")).inner_text()
            docs.append({"url": url, "title": title, "text": text})
            print(f"  {url} -> {len(text)} chars")
        browser.close()

    OUT_PATH.write_text(json.dumps(docs, indent=2))
    print(f"done -> {OUT_PATH}")


if __name__ == "__main__":
    main()
