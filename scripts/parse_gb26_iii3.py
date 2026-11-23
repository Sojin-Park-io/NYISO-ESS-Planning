"""Parse 2026 Gold Book Tables III-3a (summer) and III-3b (winter): existing capability by zone and type (MW).
usage: python parse_gb26_iii3.py gb26.txt out_dir      -> out_dir/gb26_III3a.csv, out_dir/gb26_III3b.csv
gb26.txt = pdftotext -layout output of the Gold Book PDF."""
import os, re, sys
import pandas as pd

COLS = list("ABCDEFGHIJK") + ["NYCA"]
pages = open(sys.argv[1]).read().split("\f")
out = sys.argv[2]
for tab in ("III-3a", "III-3b"):
    page = next(p for p in pages if f"Table {tab}:" in p and "...." not in p)
    rows, pending = {}, None
    for line in page.split("\n"):
        nums = re.findall(r"-?[\d,]+\.\d", re.sub(r"(?<=[\d,.]) (?=[\d,.])", "", line))   # numbers are printed spaced: "2 ,4 5 4 .0"
        text = re.sub(r"\(\s*\d\s*\)", "", line[: len(line) - len(line.lstrip())] + line.strip())   # drop footnote marks "( 1 )"
        if len(nums) != 12:
            lone = re.sub(r"^\s*(Fossil|Nuclear|Renewable|Storage|Other)\s{2,}", "", text).strip()
            pending = lone if lone and not re.search(r"\d", lone) and len(lone) < 40 else pending
            continue
        head = re.match(r"\s*(?:(?:Fossil|Nuclear|Renewable|Storage|Other)\b\s*)?(.*?)\s{2,}", text)
        name = head.group(1).strip() if head else ""
        if not name or re.match(r"^-?[\d,. ]+$", name):      # numbers-only line: its label was on the line above
            name, pending = pending, None
        rows[name] = [float(n.replace(",", "")) for n in nums]
    df = pd.DataFrame.from_dict(rows, orient="index", columns=COLS)
    df.to_csv(os.path.join(out, f"gb26_{tab.replace('-', '')}.csv"))
    print(tab, len(df), "rows; NYCA total", df.loc[df.index.str.startswith("Total"), "NYCA"].tolist())
