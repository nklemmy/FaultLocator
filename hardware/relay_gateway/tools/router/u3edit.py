s=open('placed.kicad_pcb').read()
def block_end(s,i):
    d=0
    for j in range(i,len(s)):
        if s[j]=='(': d+=1
        elif s[j]==')':
            d-=1
            if d==0: return j+1
i=s.index('(footprint "RF_Module:ESP32-S3-WROOM-1"'); e=block_end(s,i); fp=s[i:e]
j=fp.index('(',1); res=fp[:j]; removed=0
while j<len(fp)-1:
    if fp[j]=='(':
        ee=block_end(fp,j); child=fp[j:ee]; head=child[1:child.find(' ')]
        if head=='zone' or (head in('fp_line','fp_rect','fp_poly','fp_arc','fp_circle') and '"F.CrtYd"' in child): removed+=1
        else: res+=child
        j=ee
    else: res+=fp[j]; j+=1
res=res.rstrip(')').rstrip()+'\n    (fp_rect (start -10 -13) (end 10 13.75) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))\n  )'
open('placed.kicad_pcb','w').write(s[:i]+res+s[e:]); print('U3 edited, removed',removed)
