# source-check

**Finds what AI added to your document without you knowing, and fact-checks the rest on the web.**

[![Latest release](https://img.shields.io/github/v/release/emrealmaa/source-check)](https://github.com/emrealmaa/source-check/releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Türkçe README](README.tr.md)

A Claude skill for grant applications, reports, CVs and any other document an AI helped you write. It compares every concrete claim with your own sources and gives you a report. It never edits the document.

![Clicking marked claims in a report shows what the notes really said](docs/demo-en.gif)

*A real report on a made-up cover letter. The notes said "nobody measured it"; the letter said "35%".*

**Install in Claude Code** ([other ways](#install)):

```
/plugin marketplace add emrealmaa/source-check
/plugin install source-check@source-check
```

## Why

When an AI helps with a grant application, it can write commitments you never made. In an official form, those are promises you can be held to.

**Your notes say:**

> We haven't settled the milestones yet, we'll talk later.

**The AI's document says:**

> By 03/2028, 25 site visits and pre-orders from at least 6 institutions.

**source-check** marks it 🔴 and puts it at the top of the report, because it is a commitment your notes don't contain. You can see this case in [`evals/cases/bigg-ornek`](evals/cases/bigg-ornek). The report follows the language of the document, Turkish or English.

## What the marks mean

| Mark | Meaning |
|---|---|
| ⚠️ | Commitments, always listed first |
| ⬜ | Template field nobody filled in |
| 🔴 | Possibly fabricated: not in your sources |
| ↔ | Two parts of the document contradict each other, or a passage drifts away from what the document is about |
| 🟡 | Altered: your source says it differently, or less firmly |
| ❌ ❓ ✅ | Web check: false, not verified, verified (always with a link) |
| ➕ | Added detail on a topic your sources don't mention |
| ⚪ | Not checked, for example because you gave no sources |
| 🟢 | Sourced |

**🟢 does not mean "true".** It means "you have a source for it". If your notes are wrong, the document is wrong too.

**It reads the document as a whole first:** what it is about, who will read it and what it wants to say. Personal details without a source (school, past projects, awards) are collected into one question at the end, so you can confirm them together.

**Only care about consistency?** Say "missing sources are fine, just check that it doesn't contradict itself". The report then leaves out unsourced claims.

## Install

### Claude Code

As a plugin, inside Claude Code:

```
/plugin marketplace add emrealmaa/source-check
/plugin install source-check@source-check
```

This installs the latest release, not the unreleased work on `main`. It contains the skill only; for the [upload page](#upload-page), clone the repository instead.

Or with git, which gives you `main`. macOS / Linux:

```bash
git clone https://github.com/emrealmaa/source-check ~/.claude/skills/source-check
python3 -m pip install python-docx pypdf
```

Windows (PowerShell):

```powershell
git clone https://github.com/emrealmaa/source-check "$HOME\.claude\skills\source-check"
py -m pip install python-docx pypdf
```

The two Python packages are only needed to read `.docx` and `.pdf` files; with the plugin, run the `pip` line yourself. If the skill doesn't show up, run `/reload-skills`.

### claude.ai

1. Turn on code execution in **Settings > Capabilities**.
2. Download `source-check.zip` from the [latest release](https://github.com/emrealmaa/source-check/releases/latest).
3. Go to **Plugins > Add > Upload plugin** and choose the ZIP. If your sidebar still shows **Customize**, use **Customize > Skills > + > Create skill > Upload a skill**.

## Try it with a made-up example

After installing, paste this into Claude. You don't need a document of your own:

```text
Use source-check to check this cover letter against my notes.

MY NOTES:
- Two years at Larkfield Books, sales assistant.
- I helped my manager move the stock list from paper to a spreadsheet.
- There were fewer stock mistakes after that, but nobody measured it.
- First 90 days: don't promise anything yet, ask what they need.

COVER LETTER:
I worked at Larkfield Books as a sales assistant for two years.
I led the move of our stock list from paper to a spreadsheet.
This reduced stock errors by 35%.
Within 90 days, I will automate 10 weekly reports and cut reporting time in half.
```

It should flag three of the four sentences. The full example is in [`evals/cases/cover-letter-en`](evals/cases/cover-letter-en).

## Use

Give Claude the document and whatever you based it on, then ask:

- "Did the AI make anything up in application.docx? My notes are in notes.txt."
- "Fact-check this report before I send it."

Notes, old documents, emails and the current chat all count as sources. Without any source, it only does the web check and says so in the report.

It reads `.docx`, `.pdf`, `.md`, `.txt` and pasted text. Scanned PDFs without a text layer are not supported; if only some pages are scanned, it tells you which ones it couldn't check.

## HTML report

Besides the Markdown report, the skill writes a single HTML file that opens offline in any browser. Your document appears as a ruled notebook page with the findings marked on it. Click a mark to see the evidence: which note the claim seems to come from and what changed. A ring shows how much of the document has a source, and the headline counts the places you need to check.

![HTML report: notebook page with marked claims and threads to the sources](docs/demo-html-en.png)

Claude runs this for you. The command it uses:

```bash
python scripts/render_report.py findings.json report.md --text document.text.txt --html report.html --sources notes.txt
```

`--text` is the document text saved by `scripts/extract_text.py <file> --out document.text.txt`. Put `--sources` last: it takes several files. If a quote Claude gave is not found in your source file, the script prints a warning and hides that "closest note" in the HTML. The file makes no network requests.

## Upload page

If you'd rather not talk to Claude yourself, run a small local page instead. It comes with the git clone, not with the plugin or the ZIP:

```bash
python scripts/app.py
```

It opens in your browser. Drop in the document and your sources, press the button, and the HTML report opens in the same window. Press Ctrl+C in the terminal to stop it.

![Upload page: document and sources on the left, progress steps while the check runs](docs/demo-app.png)

- **Requirement:** Claude Code installed natively and logged in. The npm `.cmd` shim on Windows is not supported.
- **Where your files go:** each check gets its own folder under `~/.source-check/runs`. Set `SOURCE_CHECK_HOME` to use another location.
- **Who can open it:** the page only listens on this computer. Other devices on your network cannot reach it.
- **Cost and time:** each check uses your own Claude usage and can use a lot of it on long documents. A short document may take a few minutes. In one real run, a 28-page document with 20 sources took about 20 minutes and 120,000 tokens. A check stops after 60 minutes.
- **What Claude may do in the background:** read and write files inside that check's folder and search the web. It cannot run commands, open other files or use your connected accounts.
- **Limits:** one document and up to 20 sources, 25 MB per file, `.docx`, `.pdf`, `.md` or `.txt`. A scanned PDF without a text layer is rejected before Claude runs.
- **Web checks:** to verify facts, Claude only runs web searches with short pieces of your document. The page fetch tool (WebFetch) is turned off, so a document with hidden instructions cannot make Claude send source content to a website. Search queries do reach the search engine; keep that in mind for highly confidential documents. Some facts may therefore come back as ❓ not found.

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

`evals/cases` holds eight synthetic documents with expected results. `score.py` compares a `findings.json` produced by the skill with them.

### Releasing

The plugin installs the ZIP named in `.claude-plugin/marketplace.json`, so merging to `main` does not reach plugin users. For a new version:

1. Publish the release with its `source-check.zip`.
2. In a new PR, put the new ZIP's address and SHA-256 in `marketplace.json`. Do not replace the ZIP of a published release; installs would then fail.

## Contributing

Bug reports and pull requests are welcome. Please open an issue first for larger changes.

- **Never attach a real document or your real notes** to an issue or pull request. Reproduce the problem with a small made-up example instead.
- Test cases with real data belong in `evals/private/`, which git ignores. Only synthetic cases go into `evals/cases/`.
- Run `python -m pytest` before you open a pull request.

To report a security problem privately, see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
