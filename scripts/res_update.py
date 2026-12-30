"""Refresh data/res_daily.json: daily storage at California's major reservoirs, from the state's CDEC web service.
Needs res_normals.json (stored beside this script) in the working directory."""
import csv,io,json,os,sys,time,urllib.request,statistics as S,datetime as dt
D=dt.date; day=dt.timedelta(1); today=D.today()
B=json.load(open('res_normals.json')); CAP=B['capacity_taf']; NORM=B['normal']; IDS=list(CAP)
wy=today.year+(today.month>=10)
if (today-D(wy-1,10,1)).days<3: wy-=1                      # wait for the new season's first readings
s0,p0,end=D(wy-1,10,1),D(wy-2,10,1),D(wy,10,1)
raw={i:{} for i in IDS}
for a in range(0,len(IDS),12):
    u='https://cdec.water.ca.gov/dynamicapp/req/CSVDataServlet?Stations='+','.join(IDS[a:a+12])+f'&SensorNums=15&dur_code=D&Start={p0}&End={min(today,end-day)}'
    for t in range(4):
        try: b=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'calrain/1.0 (https://github.com/rodrigozuniga/calrain)'}),timeout=180).read().decode(); break
        except Exception as e: err=e; time.sleep(10)
    else: raise err
    for r in csv.DictReader(io.StringIO(b)):
        try: v=float(r['VALUE'])/1000
        except (TypeError,ValueError): continue
        q=r['DATE TIME']; raw[r['STATION_ID']][D(int(q[:4]),int(q[4:6]),int(q[6:8]))]=v
    time.sleep(1)
def clean(i):                                              # drop impossible values and one-off spikes
    o=raw[i]; ks=sorted(o); vs=[o[k] for k in ks]
    return {k:v for n,(k,v) in enumerate(zip(ks,vs)) if 0<=v<=1.15*CAP[i] and abs(v-S.median(vs[max(0,n-5):n+6]))<=.12*CAP[i]}
C={i:clean(i) for i in IDS}
seen={}
for o in C.values():
    for k in o:
        if k>=s0: seen[k]=seen.get(k,0)+1
if not seen: sys.exit('Not safe to publish: no readings this season')
asof=max(k for k,n in seen.items() if n>=.8*max(seen.values()))   # newest day most reservoirs have reported
nd=(asof-s0).days+1
ser=lambda o,a,n:[round(o[a+x*day],2) if a+x*day in o else None for x in range(n)]
def norm(i):                                               # Feb 29 repeats Feb 28
    if i not in NORM: return None
    out=[]; j=0
    for x in range((end-s0).days):
        d=s0+x*day
        if d.month==2 and d.day==29: out.append(NORM[i][j-1])
        else: out.append(NORM[i][j]); j+=1
    return out
def fill(x):
    k=[n for n,a in enumerate(x) if a is not None]; y=x[:]
    for a,b in zip(k,k[1:]):
        for n in range(a+1,b): y[n]=x[a]+(x[b]-x[a])*(n-a)/(b-a)
    for n in range(k[-1]+1,len(x)): y[n]=x[k[-1]]
    for n in range(k[0]): y[n]=x[k[0]]
    return y
out={}; F=[]
for i in IDS:
    n,p,m=ser(C[i],s0,nd),ser(C[i],p0,(s0-p0).days),norm(i)
    out[i]=dict(now=n,prev=p,normal=m)
    if m and any(a is not None for a in n[-10:]) and sum(a is not None for a in n)>=.7*nd and sum(a is not None for a in p)>=250: F.append((i,fill(n),fill(p),m))
if len(F)<40: sys.exit(f'Not safe to publish: only {len(F)} reservoirs have enough readings')
tot=lambda k:[round(sum(c),1) for c in zip(*(f[k] for f in F))]
al=dict(n=len(F),capacity=round(sum(CAP[f[0]] for f in F),1),now=tot(1),prev=tot(2),normal=tot(3))
os.makedirs('out',exist_ok=True)
json.dump(dict(as_of=str(asof),season_start=str(s0),prev_season_start=str(p0),updated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),unit='thousand acre-feet',all=al,reservoirs=out),open('out/res_daily.json','w'),separators=(',',':'))
print(f"OK as of {asof}: {len(F)} of {len(IDS)} reservoirs in the total; {al['now'][-1]/1000:.1f} million acre-feet, {100*al['now'][-1]/al['normal'][nd-1]:.0f}% of normal, last year {al['prev'][nd-1]/1000:.1f}; left out: {[i for i in IDS if i not in [f[0] for f in F]]}")
