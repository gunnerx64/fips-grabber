# AGENTS.md

Guidance for AI agents working in this repository. Also read `CLAUDE.md` (behavioral guidelines: surgical changes, simplicity first, no speculative code).

## What this project is

A Selenium-based scraper that extracts computer program registrations (ПрЭВМ) from the FIPS register (fips.ru) for a list of authors given in Excel files, filters them by right-holder black/whitelists, and writes the results to an .xlsx report. Comments, log messages, and commit messages are in Russian — keep new ones in Russian to match.

## Running

```bash
# Linux (requires Firefox installed + geckodriver in PATH)
pip install -r requirements.txt
sh "install firefox.sh"   # installs geckodriver via webdrivermanager
python main.py

# Windows: double-click "Run scanner.bat" (creates venv, installs deps, runs main.py)
```

Entry point is `main.py` → `FipsSpider.process_dir('input')`. There are no tests, linters, or CI.

## Architecture / data flow

`main.py` → `FipsSpider` (fips_spider.py):
1. `__init__`: loads `.env` (python-dotenv), starts Firefox via `seleniumrequests.Firefox` (falls back to default Firefox binary if `firefox_binary` env var is unset), opens fips.ru and selects the ПрЭВМ database with hardcoded XPaths.
2. `parse_dir('input')`: reads every `.xlsx` in `input/`, finds the column whose header contains "фио" (case-insensitive), collects author names until an empty cell.
3. `fetch_author_programs`: searches each author (quoted for exact match), opens the first result, then paginates via the "next page" link; `parse_program` extracts fields with XPath into a `Program`.
4. Each program passes `Filter.is_whitelisted`/`is_blacklisted` (whitelist wins: whitelisted → keep; else not blacklisted → keep; else skip), dedup by program id via `ids_seen`.
5. `write_output`: writes `Поиск_YYYY-M-D.xlsx` (date not zero-padded) into `output/` (same folder as the state file).

- `program.py` — `Program` model; property setters strip HTML tags/whitespace from scraped values. `to_dict()`/`from_dict()` serialize a program for the state file (setters are idempotent, so round-trips are stable).
- `filter.py` — static `Filter` class.
- `crawler.py` — standalone generic requests+BeautifulSoup crawler; **not used by the main flow** (runnable directly via `python crawler.py`).

### Checkpointing (`output/state.json`)

Long runs are crash-resilient: after **every** author the spider saves state (authors list, `next_index`, `ids_seen`, parsed programs) to `output/state.json` via atomic write (tmp file + rename). On any exception, Ctrl+C, or SIGTERM inside `fetch`, state is saved and the exception re-raised. On start, `process_dir` resumes from the state file if present (saved author list is used — edits to input .xlsx files made after a crash are ignored until the run completes); after a successful completed run the state file is deleted, so the next run starts fresh.

## Gotchas

- **Selenium 3.141.0 API**: uses `find_element_by_xpath`, `find_element_by_class_name`, etc., which were removed in Selenium 4. Package versions are pinned deliberately (commit "зафиксированы версии pip-пакетов") — do not upgrade Selenium or swap in Selenium 4 idioms without a reason.
- **`filter.py` reads its files at import time**: `input/blacklist.txt` and `input/whitelist.txt` are loaded and compiled (regex per line, `re.IGNORECASE`, matched against lowercased input) when the module is first imported. Editing the files requires restarting the program. Missing files are silently treated as empty lists (empty whitelist ⇒ everything not blacklisted passes).
- **`input/` is not in the repo** (gitignored, along with all `*.xlsx`). It must exist before running; put author .xlsx files and optional `blacklist.txt`/`whitelist.txt` (UTF-8) there.
- **Duplicate output write**: `process_dir` already calls `write_output` internally; `main.py` then calls `write_output` again. Harmless (same filename), but be aware when changing output logic.
- **Brittle XPaths**: the DB-selection step (`//form/div[7]`, `db-selection-form:dbsGrid9:0:dbsGrid9checkbox`) and the page title assertion (`'Информационно-поисковая система'`) are tied to current FIPS markup and have broken before when the site changed.
- **Python 3.10+ required**: `filter.py` uses `str | None` union syntax.
- **Run from repo root**: `from filter import Filter` relies on the working directory being the repo root (module name shadows the `filter` builtin otherwise unavailable).
- `.env` is expected at `./.env` (see `.env.sample`); only `firefox_binary` is used, and only to override the default Firefox location (sample value is a Windows path).
- Author names are read until the first empty cell in the ФИО column; blank-but-not-empty cells are skipped with a warning.
- Progress output uses `end='\r'` single-line updates; errors are caught broadly and printed, not raised — failures on individual authors/files don't stop the run.

## Conventions

- Single flat directory of small modules; no packages, no configs beyond `.env` and `requirements.txt`.
- Log/print messages and comments in Russian; user-facing filenames in Russian (`Поиск_...`).
- Deliberate error handling style: broad `try/except` around each Selenium interaction, print the error, skip and continue (with a short `time.sleep` for search-input failures).
- Type hints are sparse and occasionally wrong (`parse_dir` is annotated `-> None` but returns a list) — don't treat annotations as authoritative.
