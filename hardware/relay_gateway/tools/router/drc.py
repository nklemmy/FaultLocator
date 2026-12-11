import pcbnew,re,sys
b=pcbnew.LoadBoard(sys.argv[1])
if len(sys.argv)>2:
    f=pcbnew.ZONE_FILLER(b); f.Fill(b.Zones())
pcbnew.WriteDRCReport(b,sys.argv[1]+'.rpt',pcbnew.EDA_UNITS_MILLIMETRES,True)
t=open(sys.argv[1]+'.rpt').read()
from collections import Counter
bl=re.split(r'\n(?=\[)',t)
c=Counter(x.split(']')[0][1:] for x in bl if x.startswith('['))
print({k:v for k,v in c.items() if k not in('lib_footprint_issues','silk_overlap','silk_over_copper','silk_edge_clearance')})
for w in sys.argv[3:] if len(sys.argv)>3 else ['courtyards_overlap','clearance','items_not_allowed','hole_clearance','solder_mask_bridge','drill_out_of_range','shorting_items','tracks_crossing']:
    for x in [x for x in bl if x.startswith('['+w+']')][:12]: print('  ',w,' | '.join(l.strip() for l in x.split('\n')[1:] if l.strip().startswith('@'))[:190])
