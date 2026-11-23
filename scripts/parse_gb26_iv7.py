"""Parse 2026 Gold Book Table IV-7 (load interconnection requests). usage: python parse_gb26_iv7.py gb26.txt out.csv"""
import re, sys, pandas as pd
pages = open(sys.argv[1]).read().split('\f')
rx = re.compile(r'^\s*(?P<q>\d{3,5})\s+(?P<pre>\S.*?)\s{2,}(?P<zone>[A-K])\s+(?P<date>[A-Z][a-z]{2}-\d{2})\s+(?P<s>[\d,]+\.\d)\s+(?P<w>[\d,]+\.\d)?\s*(?P<notes>.*)$')
rows = []
for p in pages:
    if 'Table IV-7' not in p or 'Table of Contents' in p: continue
    for l in p.split('\n'):
        m = rx.match(l)
        if m:
            pre = re.split(r'\s{2,}', m['pre'].strip())
            rows.append(dict(queue=int(m['q']), owner=pre[0], project=' '.join(pre[1:]), zone=m['zone'], proposed_isd=m['date'],
                             summer_mw=float(m['s'].replace(',', '')), winter_mw=float((m['w'] or m['s']).replace(',', '')),
                             in_goldbook_forecast=int('(2)' in m['notes']), notes=m['notes'].strip()))
df = pd.DataFrame(rows); df.to_csv(sys.argv[2], index=False)
print(len(df), round(df.summer_mw.sum(), 1)); print(df.groupby('zone').winter_mw.sum().round(0).to_dict())
