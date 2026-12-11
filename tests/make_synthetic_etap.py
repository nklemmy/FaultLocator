"""Creates ETAP-like ZIP archives with synthetic short-circuit reports, for testing only."""
import os, sys, zipfile, io
import numpy as np, xlwt
out=sys.argv[1]; os.makedirs(out,exist_ok=True)
rng=np.random.default_rng(3)
D={'110m':0.11,'1100m':1.1,'4.1km':4.1,'7.3km':7.3,'8.6km':8.6,'9.6km':9.6,'11.1km':11.1}
R=[0,5,10,20,30,40,50]
names={'LGF':'Short-Circuit LG Report','LLF':'Short-Circuit LL Report','LLG':'Short-Circuit LLG Report','LLL':'Short-Circuit Report'}
z1=complex(0.221,0.697); z0=complex(0.724,1.905); zs=complex(0.05,1.2); V=33e3/np.sqrt(3); a=np.exp(2j*np.pi/3)
def phasors(ft,d,r):
    Z1=zs+z1*d; Z2=Z1; Z0=0.8*zs+z0*d
    if ft=='LGF': I1=V/(Z1+Z2+Z0+3*r); I2=I1; I0=I1
    elif ft=='LLF': I1=V/(Z1+Z2+r); I2=-I1; I0=0*I1
    elif ft=='LLG':
        Zp=Z2*(Z0+3*r)/(Z2+Z0+3*r); I1=V/(Z1+Zp); I2=-I1*(Z0+3*r)/(Z2+Z0+3*r); I0=-I1*Z2/(Z2+Z0+3*r)
    else: I1=V/(Z1+r); I2=0*I1; I0=0*I1
    Ia=I0+I1+I2; Ib=I0+a*a*I1+a*I2; Ic=I0+a*I1+a*a*I2
    V1=V-I1*zs; V2=-I2*zs; V0=-I0*0.8*zs
    Va=V0+V1+V2; Vb=V0+a*a*V1+a*V2; Vc=V0+a*V1+a*a*V2
    m=lambda x:abs(x); g=lambda x:np.degrees(np.angle(x))
    return [m(Va)/V*100,g(Va),m(Vb)/V*100,g(Vb),m(Vc)/V*100,g(Vc),m(Ia)/1e3,g(Ia),m(Ib)/1e3,m(Ic)/1e3,m(I1)/1e3,m(I2)/1e3,m(I0)/1e3]
for dn,d in D.items():
    with zipfile.ZipFile(os.path.join(out,dn+'.zip'),'w') as z:
        for r in R:
            for ft,nm in names.items():
                wb=xlwt.Workbook(); ws=wb.add_sheet('SC')
                ws.write(0,0,'ETAP Short-Circuit Report'); ws.write(2,0,'Bus ID'); ws.write(2,1,'Va %')
                vals=phasors(ft,d,r)
                broken=rng.random()<0.12
                if broken: vals=vals[:4]
                row=6
                if ft=='LLG':
                    ws.write(row,0,'Total')
                    for k,v in enumerate(vals): ws.write(row+1,k+1,float(v))
                else:
                    ws.write(row,0,'Total')
                    for k,v in enumerate(vals): ws.write(row,k+1,float(v))
                b=io.BytesIO(); wb.save(b)
                folder=f'{r} ohms/' if r else ''
                z.writestr(f'{folder}{nm} {dn} {r}ohm.xls',b.getvalue())
        z.writestr('Summary Report.xls',b'junk')
print('ok')
