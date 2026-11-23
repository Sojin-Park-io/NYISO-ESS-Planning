# data_raw: original sources

Everything `scripts/` reads lives here, so `data_v3/` can be rebuilt and checked from this folder alone.
`SOURCES.md` lists every source: the file here or the link, version, licence, and which sheets and columns use it.

```
data_raw/
├── SOURCES.md          source register (start here)
├── nyiso/              NYISO documents (2026 Gold Book PDF, ...) and load/ (actual hourly load, monthly zips)
├── nrel/               NREL 2025 ATB workbook and battery cost report
├── nysrc/              NYSRC / ICS documents            (create when downloading D04, D05)
├── epa/                EPA documents                    (create when downloading D06)
├── ext/                files copied from public GitHub repos, upstream folder layout kept
│   └── boyuan276_NYgrid-python/repo/  (MIT licence, only the files the build uses)
├── derived/            small summaries of sources we cannot store (see SOURCES.md L01)
└── local/              your own scratch files (git-ignored)
```

Adding a source
1. Save the file under the matching folder with a descriptive name (`<org>/<title>-<date>.pdf`).
2. In `SOURCES.md`, change its status to `in repo` and fill in the path. A new source gets a new ID row.
3. Commit it on a branch with the script change that uses it.

Files over ~50 MB do not go here. Store totals or an extract in `derived/` and link the original.
