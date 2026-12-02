# NYISO operating reserve sources

Read by hand into `scripts/build_reserve_v4.py`, which writes `data_v4/Reserve_v4.xlsx`.

The two PDF files are copyright NYISO and are not stored in this repository. Download them from the links and save them
in this folder under the names below if you want to check the numbers.

| file | what | where from |
|---|---|---|
| `NYISO-Locational-Reserve-Requirements.pdf` | reserve regions, requirements in MW by product, hours of the SENY requirement | https://www.nyiso.com/documents/20142/3694424/Locational-Reserves-Requirements.pdf (downloaded 2026-11-26) |
| `NYISO-MST-15.4-Rate-Schedule-4-clean.pdf` | Market Services Tariff, Rate Schedule 4; Section 15.4.7 holds the Operating Reserve Demand Curves | https://nyisoviewer.etariff.biz/ViewerDocLibrary/Filing/Filing1723/Attachments/Att%20I%20clean%20tariff.pdf (clean tariff sheets of eTariff filing 1723, downloaded 2026-11-26) |

The tariff file is the clean version attached to a filing; its effective date is not printed in the file. The 30-minute
prices used by the model ($750 top step for NYCA with nine steps over the last 655 MW, $40 EAST, $500 SENY, $25 NYC,
$25 LI) are the same in the October 2022 posting of Section 15.4 on nyiso.com.
