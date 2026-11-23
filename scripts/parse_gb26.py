"""Parse 2026 Gold Book Table III-2a/III-2b generator rows from pdftotext -layout output.
usage: python parse_gb26.py gb26.txt out.csv"""
import re, sys, pandas as pd
txt = open(sys.argv[1]).read().split('\f')
rx = re.compile(r'^(?P<pre>\S.*?)\s{2,}(?P<zone>[A-K])\s+(?P<ptid>\d{3,6}|-)\s+(?P<town>\S.*?)\s+(?P<cnty>\d{3})\s+(?P<st>\d{2})\s+'
                r'(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<nums>(?:-?[\d,]+\.\d\s+){5})(?P<rest>.*)$')
rows = []
for pi, p in enumerate(txt):
    if not ('Table III-2a' in p or 'Table III-2b' in p) or 'Table of Contents' in p:
        continue
    tab = 'III-2a' if 'Table III-2a' in p else 'III-2b'
    for line in p.split('\n'):
        m = rx.match(line.strip('\n').lstrip())
        if not m:
            continue
        pre = re.split(r'\s{2,}', m['pre'].strip())
        owner, station = (pre[0], ' '.join(pre[1:])) if len(pre) > 1 else ('', pre[0])
        nums = [float(x.replace(',', '')) for x in m['nums'].split()]
        rest = m['rest'].split()
        dual = 'YES' if rest and rest[0] == 'YES' else ''
        if dual: rest = rest[1:]
        utype = rest[0] if rest else ''
        f1 = rest[1] if len(rest) > 1 else ''
        tail = rest[2:]
        f2, energy, notes = '', None, []
        for t in tail:
            if re.fullmatch(r'-?[\d,]+\.\d', t) and energy is None: energy = float(t.replace(',', ''))
            elif re.fullmatch(r'[A-Z0-9]{2,4}', t) and not f2 and energy is None: f2 = t
            else: notes.append(t)
        rows.append(dict(table=tab, page=pi, owner=owner, station_unit=station, zone=m['zone'], ptid=m['ptid'], in_service=m['date'],
                         nameplate_mw=nums[0], cris_sum_mw=nums[1], cris_win_mw=nums[2], cap_sum_mw=nums[3], cap_win_mw=nums[4],
                         dual_fuel=dual, unit_type=utype, fuel1=f1, fuel2=f2, net_energy_2025_gwh=energy, notes=' '.join(notes)))
df = pd.DataFrame(rows)
df.to_csv(sys.argv[2], index=False)
print(len(df), df.table.value_counts().to_dict())
