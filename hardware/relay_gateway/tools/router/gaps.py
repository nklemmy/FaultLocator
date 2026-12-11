import re, json, sys
t=open(sys.argv[1]).read()
bl=[x for x in re.split(r'\n(?=\[)',t) if x.startswith('[unconnected_items]')]
extra=json.load(open('extra.json')) if len(sys.argv)>2 else []
def item(s):
    m=re.match(r'@\(([\d.]+) mm, ([\d.]+) mm\): (.*)',s.strip())
    x,y,rest=float(m.group(1)),float(m.group(2)),m.group(3)
    pm=re.match(r'Pad (\S+) \[(.+?)\] of (\S+) on',rest)
    if pm: return dict(type='pad',num=pm.group(1),ref=pm.group(3)),pm.group(2)
    vm=re.match(r'Via \[(.+?)\]',rest)
    if vm: return dict(type='pt',layer='both',x=x,y=y,r=0.25),vm.group(1)
    tm=re.match(r'Track \[(.+?)\] on (\S+)',rest)
    if tm: return dict(type='pt',layer=tm.group(2)[0],x=x,y=y,r=0.08),tm.group(1)
    raise Exception(rest)
for x in bl:
    ls=[l for l in x.split('\n')[1:] if l.strip().startswith('@')]
    a,na=item(ls[0]); c,nc=item(ls[1])
    extra.append(dict(name=f'{na}#{len(extra)}',net=na,items=[a,c]))
json.dump(extra,open('extra.json','w'),indent=1); print(json.dumps(extra,indent=0))
