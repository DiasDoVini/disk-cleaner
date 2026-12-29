**English** | [Português (Brasil)](README.pt-BR.md)

# Disk Cleaner

A local web app that analyzes the C: and D: drives, suggests what can be deleted, and lets you mark what should be **kept** before formatting D:.

- Python standard library only (3.10+). The app never deletes anything: it only records your marks.
- Start: `iniciar.bat` (or `py server.py`) → http://127.0.0.1:4567

## Tabs
- **Visão geral** (Overview) — drive usage, scan progress, space by category, and the largest folders.
- **Explorar** (Explore) — folder navigation sorted by size (double-click opens in Explorer).
- **Arquivos** (Files) — filters by drive, search, category, extension, size, date, and mark; sorting by column.
- **Sugestões** (Suggestions) — regenerable dependencies/builds, caches, temporary files, recycle bin, chkdsk leftovers, installers in Downloads, Steam games, duplicates, large and old files, and the folders on D: that should probably be kept.
- **Plano D:** (D: plan) — what will be kept (with compressed size estimate and whether it fits on C:) and what will be lost.

## Marks
`Manter` (Keep) / `Excluir` (Delete) apply to the folder and everything inside it; a more specific mark takes priority.
They are saved in `data/scan.db` and mirrored in `data/marks.json`. **Exportar plano** (Export plan) generates `data/plano-D.json` and `data/excluir.json`.
