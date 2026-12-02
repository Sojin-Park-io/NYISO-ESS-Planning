# Large load sources

Used by `scripts/build_largeload_v4.py`, which writes `data_v4/LargeLoad_v4.xlsx`.

The PDF files are copyright NYISO and are not stored in this repository. Download them from the links and save them under
the names below (the Gold Book in `data_raw/nyiso/`) if you want to check the numbers.

| file | what | where from |
|---|---|---|
| `../2026-Gold-Book-Public.pdf` | Table IV-7 (48 load interconnection requests, queue of 2026-03-15), Table I-14 (large loads in the baseline forecast), "Flexible Load by Zone", "Large Loads by Forecast" | https://www.nyiso.com/load-capacity-data-report-gold-book- (save as `data_raw/nyiso/2026-Gold-Book-Public.pdf`) |
| `NYISO-2026-Power-Trends.pdf` | section "Large load growth and reliability planning": 51 proposals, 12,670 MW seeking interconnection by 2030 as of 2026-05-01; Figure 10 (study status) | https://www.nyiso.com/documents/d/guest/2026-power-trends (downloaded 2026-11-27) |

The project list comes from the Gold Book. Power Trends gives only totals, so it is used as a check on the size of the queue,
not as data: the three requests filed between 2026-03-15 and 2026-05-01 are not in `LargeLoad_v4.xlsx`.
