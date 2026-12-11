import pcbnew, re, subprocess
M=1e6
for it in range(1):
    t=open('routed.kicad_pcb.rpt').read()
    bl=[x for x in re.split(r'\n(?=\[)',t) if x.startswith('[via_dangling]') or x.startswith('[track_dangling]')]
    if not bl: print('clean'); break
    b=pcbnew.LoadBoard('routed.kicad_pcb'); n=0; TR=list(b.GetTracks()); kill=[]
    for x in bl:
        m=re.search(r'@\(([\d.]+) mm, ([\d.]+) mm\): (Via|Track) \[(.+?)\](?:.*length ([\d.]+))?',x)
        px,py=float(m.group(1)),float(m.group(2))
        for tr in TR:
            if tr.GetNetname()!=m.group(4): continue
            if m.group(3)=='Via' and tr.GetClass()=='PCB_VIA' and abs(tr.GetPosition().x/M-px)<1e-3 and abs(tr.GetPosition().y/M-py)<1e-3:
                kill.append(tr); n+=1
            if m.group(3)=='Track' and tr.GetClass()=='PCB_TRACK' and abs(tr.GetLength()/M-float(m.group(5)))<1e-3 and (abs(tr.GetStart().x/M-px)<1e-3 and abs(tr.GetStart().y/M-py)<1e-3 or abs(tr.GetEnd().x/M-px)<1e-3 and abs(tr.GetEnd().y/M-py)<1e-3 or abs((tr.GetStart().x+tr.GetEnd().x)/2/M-px)<2e-3):
                kill.append(tr); n+=1
    for k in kill: b.Remove(k)
    print('removed',n)
    f=pcbnew.ZONE_FILLER(b); f.Fill(b.Zones()); b.Save('routed.kicad_pcb')
    subprocess.run(['python3','drc.py','routed.kicad_pcb'],capture_output=True)
