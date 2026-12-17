# source-check

**Finds what AI added to your document without you knowing, and fact-checks the rest on the web.**

[Türkçe README](README.tr.md)

A Claude skill for grant applications, reports, CVs and any other document an AI helped you write. It compares every concrete claim with your own sources and gives you a report. It never edits the document.

## Why

While filling in a grant application, an AI wrote commitments the applicant had never mentioned. In an official form, those are promises you can be held to.

**Your notes say:**

> We haven't settled the milestones yet, we'll talk later.

**The AI's document says:**

> By 03/2028, 25 site visits and pre-orders from at least 6 institutions.

**source-check reports:**

![Report with four fabricated commitments marked red](docs/demo.png)

This report is from the synthetic test case in [`evals/cases/bigg-ornek`](evals/cases/bigg-ornek). It is in Turkish because the document is: the report follows the document's language, Turkish or English.

## What the marks mean

| Mark | Meaning |
|---|---|
| ⚠️ | Commitments, always listed first |
| ⬜ | Template field nobody filled in |
| 🔴 | Possibly fabricated: not in your sources |
| ↔ | Two parts of the document contradict each other |
| 🟡 | Altered: your source says it differently, or less firmly |
| ❌ ❓ ✅ | Web check: false, not verified, verified (always with a link) |
| ➕ | Added detail on a topic your sources don't mention |
| ⚪ | Not checked, for example because you gave no sources |
| 🟢 | Sourced |

**🟢 does not mean "true".** It means "you have a source for it". If your notes are wrong, the document is wrong too.

## Install

### Claude Code

macOS / Linux:

```bash
git clone https://github.com/emrealmaa/source-check ~/.claude/skills/source-check
python3 -m pip install python-docx pypdf
```

Windows (PowerShell):

```powershell
git clone https://github.com/emrealmaa/source-check "$HOME\.claude\skills\source-check"
py -m pip install python-docx pypdf
```

The two Python packages are only needed to read `.docx` and `.pdf` files. If the skill doesn't show up, run `/reload-skills`.

### claude.ai

1. Turn on code execution in **Settings > Capabilities**.
2. Download `source-check.zip` from the [latest release](https://github.com/emrealmaa/source-check/releases/latest).
3. Go to **Plugins > Add > Upload plugin** and choose the ZIP. If your sidebar still shows **Customize**, use **Customize > Skills > + > Create skill > Upload a skill**.

## Use

Give Claude the document and whatever you based it on, then ask:

- "Did the AI make anything up in application.docx? My notes are in notes.txt."
- "Fact-check this report before I send it."

Notes, old documents, emails and the current chat all count as sources. Without any source, it only does the web check and says so in the report.

It reads `.docx`, `.pdf`, `.md`, `.txt` and pasted text. Scanned PDFs without a text layer are not supported; if only some pages are scanned, it tells you which ones it couldn't check.

## What it doesn't do

- Rewrite, correct or restyle your text
- Check spelling or grammar
- Judge whether the content is good
- Call something fabricated when you gave no sources

It is run by an AI model, so it can miss things and results can vary between runs. Read the flagged items yourself before you send the document.

## Development

```bash
python -m pip install -r requirements.txt
python -m pytest
python evals/score.py evals/cases/<case> <findings.json>
```

`evals/cases` holds four synthetic documents with expected results. `score.py` compares a `findings.json` produced by the skill with them.

## License

[MIT](LICENSE)
