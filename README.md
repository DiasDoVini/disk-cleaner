**English** | [Português (Brasil)](README.pt-BR.md)

# Disk Cleaner

> **BETA.** This tool is in beta: expect rough edges and changes. It never deletes anything itself, but its
> suggestions are heuristics (a false positive is possible) and the generated robocopy scripts can **move and delete
> folders** when you run them. Review everything and keep a backup. Provided as is, without warranty.

A local web app that analyzes the C: and D: drives, suggests what can be deleted, and lets you mark what should be **kept** before formatting D:.

- Python standard library only (3.10+). The app never deletes anything: it only records your marks.
- Start: `start.bat` (or `py server.py`) → http://127.0.0.1:4567
- Windows only (it scans drive letters and uses Explorer/robocopy).

## Language
The interface is in **English** by default. Use the language selector in the top-right corner to switch to
**Português (BR)**; the choice is remembered in the browser. Server-side texts (suggestion titles, notes, error
messages, generated scripts) follow the same language. For console messages, set the `DISK_CLEANER_LANG`
environment variable to `pt-BR` (default `en`).

## Tabs
- **Overview** — drive usage, scan progress, space by category, and the largest folders.
- **Explore** — folder navigation sorted by size (double-click opens in Explorer).
- **Files** — filters by drive, search, category, extension, size, date, and mark; sorting by column.
- **Suggestions** — regenerable dependencies/builds, caches, temporary files, recycle bin, chkdsk leftovers, installers in Downloads, Steam games, duplicates, large and old files, and the folders on D: that should probably be kept.
- **D: plan** — what will be kept (with compressed size estimate and whether it fits on C:) and what will be lost.
- **Distribution** — choose a destination folder for each source folder, preview the effect on C: and D:, and generate a robocopy script (dry run by default; nothing is run by the app).

## Marks
`Keep` / `Delete` apply to the folder and everything inside it; a more specific mark takes priority.
They are saved in `data/scan.db` and mirrored in `data/marks.json`. **Export plan** generates `data/plan-D.json` and `data/delete-list.json`.

## Security
The server listens on `127.0.0.1` only and rejects requests whose `Host` header is not the local address and port
(DNS rebinding) and any POST without an `Origin` header matching the app itself (cross-site requests).

## Tests
```
py -m unittest discover -s tests
```
