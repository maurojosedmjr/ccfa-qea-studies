#!/usr/bin/env python3
"""Generate study material PDF from questions.json using Playwright"""
import json
import html
from pathlib import Path
from playwright.sync_api import sync_playwright

QUESTIONS_PATH = Path("data/questions.json")
DOMAIN_TITLES = {
    "D1": "Agentic Architecture & Orchestration",
    "D2": "Tool Design & MCP Integration",
    "D3": "Claude Code Configuration & Workflows",
    "D4": "Prompt Engineering & Structured Output",
    "D5": "Context Management & Reliability",
}

def e(s: str) -> str:
    return html.escape(s or "", quote=True)

def generate_html():
    """Generate HTML for PDF"""
    questions = json.loads(QUESTIONS_PATH.read_text())

    # Group by domain
    by_domain = {}
    for q in questions:
        by_domain.setdefault(q["domain"], []).append(q)

    html_parts = ["""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>CCFA Mock Exam - Study Material</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.6;
    color: #1a1a1a;
    background: white;
  }
  @page { size: A4; margin: 1.5cm; }
  @media print { body { margin: 0; } }

  h1 {
    font-size: 2rem;
    margin-bottom: 0.5rem;
    color: #0B1D3A;
    border-bottom: 3px solid #6FCF97;
    padding-bottom: 0.5rem;
  }

  .subtitle {
    font-size: 1rem;
    color: #666;
    margin-bottom: 2rem;
  }

  h2 {
    font-size: 1.4rem;
    color: #0B1D3A;
    margin: 2rem 0 1rem;
    padding-top: 1rem;
    border-top: 2px solid #ddd;
    page-break-after: avoid;
  }

  .question {
    margin-bottom: 1.5rem;
    padding: 1rem;
    border-left: 4px solid #6FCF97;
    background: #f9f9f9;
    page-break-inside: avoid;
  }

  .q-num {
    font-weight: bold;
    color: #0B1D3A;
    font-size: 1.05rem;
    margin-bottom: 0.3rem;
  }

  .q-scenario {
    font-size: 0.9rem;
    color: #666;
    font-style: italic;
    margin-bottom: 0.5rem;
  }

  .q-text {
    margin-bottom: 0.8rem;
    line-height: 1.7;
  }

  .options {
    margin: 0.8rem 0;
    padding-left: 1.5rem;
  }

  .option {
    margin: 0.4rem 0;
    line-height: 1.5;
  }

  .answer {
    margin-top: 1rem;
    padding: 0.8rem;
    background: #e8f5e9;
    border-left: 4px solid #6FCF97;
    font-weight: bold;
  }

  .answer-label {
    color: #0B1D3A;
    font-weight: bold;
  }

  .answer-text {
    color: #1a1a1a;
    margin-top: 0.3rem;
  }
</style>
</head>
<body>
<h1>CCFA Mock Exam</h1>
<p class="subtitle">Complete Study Material — 194 questions from claudecertificationguide.com</p>
"""]

    for domain in sorted(by_domain):
        qs = sorted(by_domain[domain], key=lambda q: q["number"])
        title = DOMAIN_TITLES.get(domain, domain)
        html_parts.append(f'<h2>{e(domain)} — {e(title)}</h2>\n')

        for q in qs:
            num = q.get("number", "?")
            scenario = q.get("scenario", "")
            text = q.get("question", "")
            correct = q.get("correct_answer", "N/A")
            opts = q.get("options", [])

            html_parts.append(f'<div class="question">\n')
            html_parts.append(f'  <div class="q-num">Question {num}</div>\n')
            if scenario:
                html_parts.append(f'  <div class="q-scenario">{e(scenario)}</div>\n')
            html_parts.append(f'  <div class="q-text">{e(text)}</div>\n')
            html_parts.append(f'  <div class="options">\n')
            for opt in opts:
                opt_text = opt.get('text', '') if isinstance(opt, dict) else opt
                html_parts.append(f'    <div class="option">• {e(opt_text)}</div>\n')
            html_parts.append(f'  </div>\n')
            html_parts.append(f'  <div class="answer">\n')
            html_parts.append(f'    <span class="answer-label">✓ Answer:</span>\n')
            html_parts.append(f'    <div class="answer-text">{e(correct)}</div>\n')
            html_parts.append(f'  </div>\n')
            html_parts.append(f'</div>\n')

    html_parts.append("</body>\n</html>")
    return "".join(html_parts)

def main():
    questions = json.loads(QUESTIONS_PATH.read_text())
    html_content = generate_html()

    # Save temp HTML
    tmp_html = Path("/tmp/study_material.html")
    tmp_html.write_text(html_content)

    # Convert to PDF using Playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{tmp_html.resolve()}")
        page.pdf(
            path="study_material.pdf",
            format="A4",
            margin={"top": "1.5cm", "bottom": "1.5cm", "left": "1.5cm", "right": "1.5cm"}
        )
        browser.close()

    pdf_size = Path("study_material.pdf").stat().st_size
    print(f"✓ study_material.pdf gerado")
    print(f"✓ {len(questions)} perguntas processadas")
    print(f"✓ Tamanho: {pdf_size / 1024 / 1024:.1f} MB")

if __name__ == "__main__":
    main()
