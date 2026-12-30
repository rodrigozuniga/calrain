"""Refresh the snowpack data files (snow.json, snow_daily.json, april1.json) from the USDA NRCS AWDB web service."""
import json,urllib.request,urllib.parse,os,sys,datetime as dt
B="https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/"
def get(p,**k):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(B+p+'?'+urllib.parse.urlencode(k),timeout=180))
        except Exception as e: err=e
    raise err
today=dt.date.today()
wy=today.year+(today.month>=10)
stations=get('stations',stationTriplets='*:CA:SNTL,*:CA:MSNT,*:CA:SNOW',elements='WTEQ')
SENS=[x['stationTriplet'] for x in stations if x['networkCode']!='SNOW']; CRS=[x['stationTriplet'] for x in stations if x['networkCode']=='SNOW']
def pull(T,n,**k):
    o={}
    for i in range(0,len(T),n):
        for r in get('data',stationTriplets=','.join(T[i:i+n]),elements='WTEQ',centralTendencyType='AVERAGE',**k):
            if r['data']: o[r['stationTriplet']]=r['data'][0]['values']
    return o
now=pull(SENS,20,duration='DAILY',beginDate=f'{wy-1}-10-01',endDate=str(today))
prev=pull(SENS,20,duration='DAILY',beginDate=f'{wy-2}-10-01',endDate=f'{wy-1}-09-30')
crs=pull(CRS,25,duration='SEMIMONTHLY',beginDate='1930-01-01',endDate=str(today))
import statistics as S
D=dt.date; day=dt.timedelta(1)
st={x['stationTriplet']:x for x in stations}
seen={}
for v in now.values():
    for a in v:
        if a.get('value') is not None: seen[a['date']]=seen.get(a['date'],0)+1
last=max(d for d,n in seen.items() if n>=.8*max(seen.values()))   # newest day most stations have reported
asof=D.fromisoformat(last); wy=asof.year+(asof.month>=10); s0,p0=D(wy-1,10,1),D(wy-2,10,1)
NOR,CEN,SOU='Northern','Central','Southern'
BASIN={'1801':('Trinity–Klamath',NOR),'1712':('Surprise Valley',NOR),'1808':('Lassen–Honey Lake',NOR),
 '18020002':('Pit',NOR),'18020003':('Pit',NOR),'18020004':('McCloud–Sacramento',NOR),'18020005':('Sacramento',NOR),'18020115':('Stony Creek',NOR),'18020156':('Feather–Lassen',NOR),
 '18020121':('Feather',NOR),'18020122':('Feather',NOR),'18020123':('Feather',NOR),'18020125':('Yuba',CEN),'18020128':('American',CEN),'18020129':('American',CEN),
 '16050101':('Lake Tahoe',CEN),'16050102':('Truckee',CEN),'16050201':('Carson',CEN),'16050301':('Walker',CEN),'16050302':('Walker',CEN),
 '18040012':('Mokelumne',CEN),'18040010':('Stanislaus',CEN),'18040009':('Tuolumne',CEN),'18040008':('Merced',CEN),
 '18040006':('San Joaquin',SOU),'18030010':('Kings',SOU),'18030012':('Kings',SOU),'18030007':('Kaweah',SOU),'18030006':('Tule',SOU),'18030001':('Kern',SOU),'18030002':('Kern',SOU),'18090102':('Owens',SOU),'18090103':('Owens',SOU),'18090101':('Mono Lake',CEN)}
def basin(h): return BASIN.get(h[:8]) or BASIN.get(h[:4])
def series(v,start,n):
    m={a['date']:a.get('value') for a in v or []}
    x=[m.get(str(start+i*day)) for i in range(n)]
    x=[None if a is None or a<-0.5 or a>150 else max(0,a) for a in x]
    y=x[:]                                   # drop one-off sensor spikes
    for i,a in enumerate(x):
        w=[b for b in x[max(0,i-3):i+4] if b is not None]
        if a is not None and len(w)>=4 and abs(a-S.median(w))>8: y[i]=None; spikes.append((str(start+i*day),a))
    return y
def fill(x):                                 # straight line across gaps inside the record, then hold the last value
    k=[i for i,a in enumerate(x) if a is not None]; y=x[:]
    for a,b in zip(k,k[1:]):
        for i in range(a+1,b): y[i]=x[a]+(x[b]-x[a])*(i-a)/(b-a)
    for i in range(k[-1]+1,len(x)): y[i]=x[k[-1]]
    for i in range(k[0]): y[i]=x[k[0]]
    return y
days=(D(wy,10,1)-s0).days; pdays=(s0-p0).days; nd=(asof-s0).days+1
rows=[]; daily={}; full={}; skipped=[]
r2=lambda a:None if a is None else round(a,2)
for t in sorted(now,key=lambda t:st[t]['name']):
    spikes=[]; m=st[t]; nm=m['name'].replace(' CDWR',' (DWR)').replace('Willow Flat CA','Willow Flat').replace('Css Lab','Central Sierra Snow Lab').replace(' #2','').replace(' #3','').replace('Middle Boulder 3','Middle Boulder').replace(' Cross','')
    n=series(now[t],s0,nd); p=series(prev.get(t),p0,pdays)
    av={a['date'][5:]:a['average'] for a in (prev.get(t) or [])+now[t] if a.get('average') is not None}
    norm=[av.get((s0+i*day).strftime('%m-%d')) for i in range(days)]
    rec=[i for i,a in enumerate(n) if a is not None and i>=nd-4]
    if not rec or not basin(m['huc']): skipped.append(nm); continue
    i=rec[-1]; b,reg=basin(m['huc']); a=norm[i]; ap=av.get('04-01')
    rows.append(dict(id=t,station=nm,region=reg,basin=b,elev_ft=int(m['elevation']),lat=round(m['latitude'],4),lon=round(m['longitude'],4),network='NRCS SNOTEL' if t.endswith('SNTL') else 'State snow sensor',
      date=str(s0+i*day),swe_in=n[i],normal_in=a,apr1_normal_in=ap,pct_normal=round(100*n[i]/a) if a and a>=0.5 else None))
    daily[nm]=dict(now=n,prev=p,normal=norm)
    if sum(x is not None for x in norm)>=360 and sum(x is not None for x in n)>=.9*nd and sum(x is not None for x in p)>=330:
        full[t]=dict(reg=reg,now=fill(n),prev=fill(p),norm=fill(norm))
    if spikes: print('spikes',nm,spikes)
areas={}
for key,regs in {'California':[NOR,CEN,SOU],NOR:[NOR],CEN:[CEN],SOU:[SOU]}.items():
    F=[f for f in full.values() if f['reg'] in regs]; mean=lambda k:[round(sum(c)/len(F),2) for c in zip(*(f[k] for f in F))]
    areas[key]=dict(n=len(F),now=mean('now'),prev=mean('prev'),normal=mean('norm'))
a1=(D(wy,4,1)-s0).days
ov=[]
pc=lambda a,b:round(100*a/b) if b>=0.5 else None        # no % in summer, when normal is about zero
for k,a in areas.items():
    ov.append(dict(area=k,n=a['n'],swe_in=a['now'][-1],normal_in=a['normal'][nd-1],apr1_normal_in=a['normal'][a1],pct_normal=pc(a['now'][-1],a['normal'][nd-1]),pct_apr1=pc(a['now'][-1],a['normal'][a1]),pct_prev=pc(a['prev'][nd-1],a['normal'][nd-1])))
by={k:{} for k in ('California',NOR,CEN,SOU)}       # April 1 survey readings per year, statewide and by region
for t,v in crs.items():
    b=basin(st[t]['huc']) if t in st else None
    for a in v:
        if a['month']==3 and a['monthPart']=='2' and a.get('value') is not None and a.get('average'):
            for k in ['California']+([b[1]] if b else []): by[k].setdefault(a['year'],[]).append((a['value'],a['average']))
def april(k,least): return [dict(year=y,n=len(v),pct=round(100*sum(a for a,_ in v)/sum(b for _,b in v)),swe_in=round(sum(a for a,_ in v)/len(v),1)) for y,v in sorted(by[k].items()) if y>=1950 and len(v)>=least]
hist=april('California',60); hareas={'California':hist,**{k:april(k,20) for k in (NOR,CEN,SOU)}}
upd=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
if len(rows)<85 or areas['California']['n']<70 or min(len(h) for h in hareas.values())<75 or (dt.date.today()-asof).days>4: sys.exit(f"Not safe to publish: {len(rows)} stations, {areas['California']['n']} in the average, {len(hist)} April years, latest reading {asof}")
os.makedirs('out',exist_ok=True)
W=lambda f,o:json.dump(o,open('out/'+f,'w'),ensure_ascii=False,separators=(',',':'))
W('snow.json',dict(as_of=str(asof),updated=upd,areas=ov,stations=rows)); W('snow_daily.json',dict(season_start=str(s0),prev_season_start=str(p0),areas=areas,stations=daily)); W('april1.json',dict(baseline='1991–2020',years=hist,areas=hareas))
c=ov[0]; print(f"OK as of {asof}: {len(rows)} stations; California {c['swe_in']} in, {c['pct_normal']}% of normal ("+', '.join(f"{o['area']} {o['pct_normal']}%" for o in ov[1:])+')')
