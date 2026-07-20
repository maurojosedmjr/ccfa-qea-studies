"""
Generate docs/questions.html: all scraped mock-exam Q&A, grouped by domain,
collapsed (native <details>) with a client-side search filter. Marked
noindex — this is third-party content (claudecertificationguide.com),
reachable by direct link for personal study, not meant to be crawled.
"""
import html
import json
from pathlib import Path

QUESTIONS_PATH = Path("data/questions.json")
OUT_PATH = Path("docs/questions.html")

DOMAIN_TITLES = {
    "D1": "Agentic Architecture & Orchestration",
    "D2": "Tool Design & MCP Integration",
    "D3": "Claude Code Configuration & Workflows",
    "D4": "Prompt Engineering & Structured Output",
    "D5": "Context Management & Reliability",
}

SOURCE_NOTE = (
    "Practice questions and explanations sourced from claudecertificationguide.com "
    "(independent community study guide, not affiliated with Anthropic). "
    "Personal study use only, not for redistribution."
)


def e(s: str) -> str:
    return html.escape(s or "", quote=True)


def render_question(q: dict) -> str:
    opts = sorted(q["options"], key=lambda o: o["letter"])
    rows = []
    for o in opts:
        explanation = f'<div class="explanation">{e(o["explanation"])}</div>' if o.get("explanation") else ""
        rows.append(f"""
    <div class="option-row" data-correct="{'true' if o['correct'] else 'false'}">
      <button type="button" class="option-btn"><span class="letter">{e(o['letter'])}.</span> {e(o['text'])}</button>
      {explanation}
    </div>""")
    return f"""
<details class="question" data-search="{e((q['question'] + ' ' + q['scenario'] + ' ' + q['domain']).lower())}">
  <summary>
    <span class="qmeta">{e(q['number'])} · {e(q['scenario'])}</span>
    {e(q['question'])}
  </summary>
  <div class="quiz">
    <div class="options">
      {''.join(rows)}
    </div>
    <button type="button" class="verify-btn">Verificar resposta</button>
  </div>
</details>"""


def main():
    questions = json.loads(QUESTIONS_PATH.read_text())
    by_domain = {}
    for q in questions:
        by_domain.setdefault(q["domain"], []).append(q)

    sections = []
    toc_links = []
    for domain in sorted(by_domain):
        qs = sorted(by_domain[domain], key=lambda q: q["number"])
        title = DOMAIN_TITLES.get(domain, domain)
        heading = f"{domain} — {title}"
        items = "\n".join(render_question(q) for q in qs)
        sections.append(f'<h2 class="domain-heading" id="{e(domain)}">{e(heading)}</h2>\n{items}')
        toc_links.append(f"""
    <div class="toc-btn-wrap">
      <a class="toc-btn" href="#{e(domain)}">
        <span class="toc-code">{e(domain)}</span>
        <span class="toc-name">{e(title)}</span>
        <span class="toc-count">{len(qs)} perguntas</span>
      </a>
    </div>""")

    body = "\n".join(sections)
    toc = "\n    ".join(toc_links)

    html_out = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Perguntas — CCFA Q&amp;A Studies</title>
<link rel="stylesheet" href="style.css">
</head>
<body class="questions">
<div class="wrap">
  <header>
    <h1>Todas as perguntas</h1>
    <p class="subtitle">{len(questions)} perguntas do mock exam, por domínio</p>
  </header>

  <p class="attribution">{e(SOURCE_NOTE)}</p>

  <nav class="toc">
    {toc}
  </nav>

  <input id="search" type="search" placeholder="Buscar por palavra-chave, cenário ou domínio (D1-D5)...">
  <p class="hint">Clique numa opção e depois em "Verificar resposta" pra conferir.</p>

  {body}

  <p style="text-align:center; margin-top: 2rem;">
    <a href="index.html">&larr; Voltar</a> · <a href="rss.xml">Feed RSS</a>
  </p>
</div>
<script>
  const search = document.getElementById('search');
  const items = Array.from(document.querySelectorAll('details.question'));
  search.addEventListener('input', () => {{
    const q = search.value.trim().toLowerCase();
    for (const el of items) {{
      el.classList.toggle('hidden', q !== '' && !el.dataset.search.includes(q));
    }}
  }});

  document.querySelectorAll('.quiz').forEach(quiz => {{
    const rows = quiz.querySelectorAll('.option-row');
    const verifyBtn = quiz.querySelector('.verify-btn');

    rows.forEach(row => {{
      row.querySelector('.option-btn').addEventListener('click', () => {{
        if (quiz.classList.contains('revealed')) return;
        rows.forEach(r => r.classList.remove('selected'));
        row.classList.add('selected');
      }});
    }});

    verifyBtn.addEventListener('click', () => {{
      if (quiz.classList.contains('revealed')) return;
      if (!quiz.querySelector('.option-row.selected')) {{
        const original = verifyBtn.textContent;
        verifyBtn.textContent = 'Selecione uma opção primeiro';
        setTimeout(() => {{ verifyBtn.textContent = original; }}, 1500);
        return;
      }}
      quiz.classList.add('revealed');
      verifyBtn.textContent = 'Respondido';
    }});
  }});
</script>
</body>
</html>
"""
    OUT_PATH.write_text(html_out)
    print(f"{len(questions)} questions -> {OUT_PATH}")


if __name__ == "__main__":
    main()
