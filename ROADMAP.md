# Roadmap — Disk Cleaner

Status: **beta**. The app only reads the disk; it records marks and generates (but never runs) robocopy scripts.

## Done
- Local web app (Python standard library + SQLite): Overview, Explore, Files, Suggestions, D: plan, Distribution.
- English UI by default with Brazilian Portuguese as an option (`static/i18n.js`, `i18n.py`).
- Local server hardening: `Host` validation (DNS rebinding) and mandatory same-origin `Origin` on POST.
- Basic tests (`py -m unittest discover -s tests`).

## Before a stable release
- [ ] Detect drives instead of the fixed C:/D: pair (D: keep rule, D: plan tab, filters, buttons).
- [ ] Review the robocopy generator: paths with special `cmd` characters; the real mode uses `/MOVE`.
- [ ] More tests for `rules`, `distribution` and `scanner` on a temporary tree.
- [ ] License and an explicit "no warranty" notice for scripts and deletions.
- [ ] Screenshots of the English UI taken on a demo disk.

## Distribution
- [ ] A more distinctive name ("Disk Cleaner" is too generic for package managers and search).
- [ ] Packaging: executable (PyInstaller or zipapp with embedded Python) and/or `pipx`.
- [ ] Keep `data/` in `%LOCALAPPDATA%` instead of the program folder.
- [ ] CI on GitHub Actions (Windows) with tests and releases.
- [ ] Code signing (unsigned disk cleaners trigger antivirus warnings).
- [ ] Scoop bucket and winget manifest; `CHANGELOG` and issue templates.

## Maintenance
- Review the "safe to delete" rules whenever a report comes in: a false positive is the worst possible bug.
- No third-party dependencies; watch new Python versions and Windows disk cmdlets.
