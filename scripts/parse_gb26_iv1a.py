"""Parse 2026 Gold Book Table IV-1a (proposed generator additions). usage: python parse_gb26_iv1a.py gb26.txt out.csv"""
import re, sys, pandas as pd
pages = open(sys.argv[1]).read().split('\f')
rx = re.compile(r'^\s*(?P<q>\d{2,5}|N/A)\s+(?P<pre>\S.*?)\s{2,}(?P<zone>[A-K])\s+(?P<cod>[A-Z][a-z]{2}-\d{2}|I/S|TBD)\s+'
                r'(?P<nums>(?:(?:[\d\.]+|N/A)\s+){5})(?P<type>[A-Za-z][A-Za-z\- \+]*?)\s{2,}(?P<rest>.*)$')
rows = []; section = ''
for pi, p in enumerate(pages):
    if 'Table IV-1a' not in p or 'Table of Contents' in p:
        continue
    for line in p.split('\n'):
        s = line.strip()
        if s.startswith(('Completed Class', 'Class Year', 'Small Generator', 'Other', 'Completed CRIS', 'CRIS')) and len(s) < 120:
            section = s
        m = rx.match(line)
        if not m:
            continue
        pre = re.split(r'\s{2,}', m['pre'].strip())
        nums = [None if x == 'N/A' else float(x) for x in m['nums'].split()]
        rest = m['rest'].split()
        cy = next((t for t in rest if re.fullmatch(r'20\d\d', t)), '')
        dur = next((t for t in rest if re.fullmatch(r'\d{1,2}', t)), '')
        rows.append(dict(page=pi, section=section, queue=m['q'], owner=pre[0], project=' '.join(pre[1:]) or pre[0], zone=m['zone'], cod=m['cod'],
                         nameplate_mw=nums[0], cris_sum_mw=nums[1], cris_win_mw=nums[2], cap_sum_mw=nums[3], cap_win_mw=nums[4],
                         type=re.sub(r'\s+', ' ', m['type'].replace('Land- Based', 'Land-Based')).strip(), class_year=cy, duration_h=dur,
                         notes=' '.join(t for t in rest if t.startswith('('))))
df = pd.DataFrame(rows); df.to_csv(sys.argv[2], index=False)
print(len(df)); print(df.type.value_counts().to_dict()); print(df.section.value_counts().to_dict())
