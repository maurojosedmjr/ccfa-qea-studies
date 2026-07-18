"""
Scrape practice Q&A + explanations from claudecertificationguide.com's free mock
exam (unofficial, community-run study guide for Anthropic's Claude Certified
Architect exam — NOT the real proctored exam).

Each attempt samples ~60 questions from a larger bank (240+ per the site), all
questions unanswered/skipped, submitted, then "Show Detail" reveals every
question's correct answer + per-option explanation regardless of what (if
anything) was answered. Run multiple attempts and dedup by the site's own
stable question id (q-D-L-NNN) to build coverage of the bank.
"""
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

START_URL = "https://claudecertificationguide.com/mock-exam/start"
OUT_PATH = Path("data/questions.json")

EXTRACT_JS = """
() => {
  const cards = document.querySelectorAll('.space-y-6 > div.rounded-sm.border-l-4');
  const out = [];
  cards.forEach(card => {
    const header = card.querySelector(':scope > div.flex.flex-wrap');
    if (!header) return;
    const spans = Array.from(header.children);
    const qnum = spans[0]?.textContent.trim();
    const idSpan = spans.find(s => (s.getAttribute('title') || '').includes('Stable question ID'));
    const subSpan = spans.find(s => (s.getAttribute('title') || '') === 'Sub-domain tag');
    const domainSpan = spans.find(s => /^D\\d$/.test(s.textContent.trim()));
    const statusSpan = header.querySelector('.ml-auto');
    const plainSpans = spans.filter(s => s.children.length === 0 && s.textContent.trim() !== '·'
      && s !== idSpan && s !== domainSpan && s !== statusSpan);
    const scenario = plainSpans.length ? plainSpans[plainSpans.length - 1].textContent.trim() : null;

    const question = card.querySelector('p.text-sm.font-medium.mb-4')?.textContent.trim();

    const options = [];
    card.querySelectorAll('div.space-y-2 > div').forEach(optDiv => {
      const btn = optDiv.querySelector('button');
      const letter = btn?.querySelector('span.font-mono')?.textContent.trim();
      const text = btn?.querySelector('p')?.textContent.trim();
      const expEl = optDiv.querySelector('p.text-xs.text-muted-foreground');
      const correct = (btn?.className || '').includes('border-emerald-500');
      let explanation = expEl ? expEl.textContent.trim() : null;
      if (explanation) explanation = explanation.replace(/\\(correct answer\\)\\s*$/, '').trim();
      options.push({ letter, text, explanation, correct });
    });

    const refs = Array.from(card.querySelectorAll('.mt-5 ul li a')).map(a => ({
      text: a.textContent.trim(),
      href: a.getAttribute('href'),
    }));

    out.push({
      number: qnum,
      id: idSpan ? idSpan.textContent.trim() : null,
      domain: domainSpan ? domainSpan.textContent.trim() : null,
      sub_domain_tag: subSpan ? subSpan.textContent.trim() : null,
      scenario,
      status: statusSpan ? statusSpan.textContent.trim() : null,
      question,
      options,
      lesson_refs: refs,
    });
  });
  return out;
}
"""


def run_one_attempt(page):
    page.goto(START_URL, wait_until="networkidle")
    page.wait_for_timeout(800)
    page.locator("button", has_text="Full-length mock").first.click()
    page.wait_for_timeout(300)
    page.locator("button", has_text=re.compile("^START", re.I)).first.click()
    page.wait_for_timeout(1200)
    page.locator("button", has_text=re.compile("SUBMIT EXAM", re.I)).first.click()
    page.wait_for_timeout(800)
    page.locator("button", has_text=re.compile("^SUBMIT EXAM$", re.I)).last.click()
    page.wait_for_timeout(1500)
    page.locator("button", has_text=re.compile("SHOW DETAIL", re.I)).first.click()
    page.wait_for_timeout(800)
    return page.evaluate(EXTRACT_JS)


def main(n_attempts: int):
    OUT_PATH.parent.mkdir(exist_ok=True)
    by_id = {}
    if OUT_PATH.exists():
        for q in json.loads(OUT_PATH.read_text()):
            by_id[q["id"]] = q

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for i in range(n_attempts):
            before = len(by_id)
            try:
                questions = run_one_attempt(page)
            except Exception as e:
                print(f"attempt {i+1}: failed ({e}), skipping", file=sys.stderr)
                continue
            for q in questions:
                if q["id"]:
                    by_id[q["id"]] = q
            print(f"attempt {i+1}/{n_attempts}: +{len(by_id) - before} new, {len(by_id)} total unique")
            OUT_PATH.write_text(json.dumps(list(by_id.values()), indent=2))
        browser.close()

    print(f"done. {len(by_id)} unique questions -> {OUT_PATH}")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    main(n)
