import streamlit as st
import requests
import pandas as pd
import math, time, json, uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

st.set_page_config(page_title='EdgeFinder V6', page_icon='🎯', layout='wide')
TZ=ZoneInfo('America/Los_Angeles')
SPORTS={'NBA':4,'NFL':2,'College Football':1,'College Basketball':5,'NHL':6,'MLB':3,'WNBA':8}
BOOKS={'19':'DraftKings','22':'BetMGM','23':'FanDuel'}
MARKETS={1:'Moneyline',2:'Spread',3:'Total'}
START=1000.0
st.title('EdgeFinder AI V6')
st.caption('Research simulator • No real money • Experimental market probabilities')

class Limited(Exception): pass
@st.cache_data(ttl=600,show_spinner=False)
def fetch(sport,date,offset):
    time.sleep(3)
    r=requests.get(f'https://therundown.io/api/v2/sports/{sport}/events/{date}',headers={'X-TheRundown-Key':st.secrets['RUNDOWN_API_KEY']},params={'offset':offset,'market_ids':'1,2,3','affiliate_ids':'19,22,23','main_line':'true','hide_closed':'true'},timeout=25)
    if r.status_code==429: raise Limited('Rate limited; wait before scanning again. Retry-After: '+r.headers.get('Retry-After','not supplied'))
    r.raise_for_status()
    return r.json().get('events',[])

def offset(date):
    return -int(datetime.combine(date,datetime.min.time(),tzinfo=TZ).utcoffset().total_seconds()/60)
def dec(p): return 1+p/100 if p>0 else 1+100/abs(p)
def team(t): return (t.get('name','')+' '+t.get('mascot','')).strip()
def extract(events,sport,cutoff):
    rows=[]
    for e in events:
        try: start=datetime.fromisoformat(e['event_date'].replace('Z','+00:00')).astimezone(TZ)
        except (ValueError,KeyError,TypeError): continue
        if not datetime.now(TZ)<start<=cutoff or (e.get('score') or {}).get('event_status')!='STATUS_SCHEDULED': continue
        teams=e.get('teams') or []
        away=next((team(t) for t in teams if t.get('is_away')),None)
        home=next((team(t) for t in teams if t.get('is_home')),None)
        if not away or not home or not e.get('event_id'): continue
        for m in e.get('markets') or []:
            try: mid=int(m.get('market_id'))
            except (TypeError,ValueError): continue
            if mid not in MARKETS or str(m.get('period_id',0))!='0': continue
            for p in m.get('participants') or []:
                name=p.get('name')
                if name not in ([away,home] if mid!=3 else ['Over','Under']): continue
                for line in p.get('lines') or []:
                    try: value=0.0 if mid==1 else float(line.get('value'))
                    except (TypeError,ValueError): continue
                    if not math.isfinite(value): continue
                    prices=line.get('prices') or {}
                    if not isinstance(prices,dict): continue
                    for bid,item in prices.items():
                        if str(bid) not in BOOKS: continue
                        if isinstance(item,dict):
                            if item.get('closed_at') or item.get('is_main_line') is False: continue
                            price=item.get('price')
                        else: price=item
                        try: price=float(price)
                        except (ValueError,TypeError): continue
                        if not math.isfinite(price) or abs(price)<100: continue
                        rows.append(dict(event=e['event_id'],sport=sport,date=start.date().isoformat(),start=start.isoformat(),away=away,home=home,market=MARKETS[mid],selection=name,line=value,book=BOOKS[str(bid)],odds=price))
    return rows

def estimates(rows):
    if not rows:return []
    df=pd.DataFrame(rows)
    keys=['event','market','selection','line','book']
    df=df.drop_duplicates(keys+['odds']).drop_duplicates(keys,keep=False)
    out=[]
    for r in df.to_dict('records'):
        if r['market']!='Moneyline' and abs(r['line']%1-.5)>1e-8: continue
        if r['market']=='Moneyline' and r['sport']=='NHL': continue
        other= ('Under' if r['selection']=='Over' else 'Over') if r['market']=='Total' else (r['home'] if r['selection']==r['away'] else r['away'])
        opposite=-r['line'] if r['market']=='Spread' else r['line']
        market=df[(df.event==r['event']) & (df.market==r['market'])]
        probs=[]
        for book in BOOKS.values():
            if book==r['book']:continue
            a=market[(market.book==book)&(market.selection==r['selection'])&(market.line==r['line'])]
            b=market[(market.book==book)&(market.selection==other)&(market.line==opposite)]
            if len(a)==len(b)==1:
                x,y=1/dec(a.iloc[0].odds),1/dec(b.iloc[0].odds)
                probs.append(x/(x+y))
        if len(probs)!=2:continue
        r['probability']=sum(probs)/len(probs)
        r['ev']=100*(r['probability']*dec(r['odds'])-1)
        out.append(r)
    return sorted(out,key=lambda r:r['ev'],reverse=True)

def pnl(b):
    return b['stake']*(dec(b['odds'])-1) if b['status']=='Win' else -b['stake'] if b['status']=='Loss' else 0

def settle(b,e):
    s=e.get('score') or {}
    if s.get('event_status')!='STATUS_FINAL':return None
    try: a,h=float(s['score_away']),float(s['score_home'])
    except (KeyError,TypeError,ValueError):return None
    if not all(math.isfinite(x) and x>=0 for x in (a,h)):return None
    if b['market']=='Total': margin=(a+h-b['line'])*(1 if b['selection']=='Over' else -1)
    elif b['selection'] in (b['away'],b['home']):
        margin=(a-h if b['selection']==b['away'] else h-a)+(b['line'] if b['market']=='Spread' else 0)
        if b['market']=='Moneyline' and margin==0:return None
    else:return None
    return 'Win' if margin>0 else 'Loss' if margin<0 else 'Push'

def mark(b,status):
    b['status']=status
    b['settled_at']=datetime.now(timezone.utc).isoformat() if status!='Pending' else None

if 'journal' not in st.session_state:st.session_state.journal=[]
if 'quotes' not in st.session_state:st.session_state.quotes=[]
journal=st.session_state.journal
cash=START+sum(pnl(b) for b in journal)-sum(b['stake'] for b in journal if b['status']=='Pending')
a,b,c=st.columns(3)
a.metric('Available virtual funds',f'${cash:,.2f}')
b.metric('Pending virtual stakes',f"${sum(b['stake'] for b in journal if b['status']=='Pending'):,.2f}")
c.metric('Settled P/L',f'${sum(pnl(b) for b in journal):,.2f}')
scan,history,backup=st.tabs(['Market research','Simulation history','Save / restore'])
with scan:
    sports=st.multiselect('Sports',list(SPORTS),default=['NBA','NFL'])
    window=st.selectbox('Window',['Today','Next 72 hours'])
    if st.button('Scan markets'):
        now=datetime.now(TZ); cutoff=now+timedelta(hours=72) if window=='Next 72 hours' else datetime.combine(now.date()+timedelta(days=1),datetime.min.time(),tzinfo=TZ)
        rows=[]; stop=False
        with st.spinner('Scanning slowly to protect free allowance…'):
            for i in range(4 if window=='Next 72 hours' else 1):
                date=now.date()+timedelta(days=i)
                for sport in sports:
                    try: rows.extend(extract(fetch(SPORTS[sport],date.isoformat(),offset(date)),sport,cutoff))
                    except Limited as ex: st.warning(str(ex));stop=True;break
                    except requests.RequestException as ex: st.warning(f'{sport}: request failed ({type(ex).__name__})')
                if stop:break
        st.session_state.quotes=estimates(rows)
        st.session_state.scan_time=now.isoformat()
    quotes=[r for r in st.session_state.quotes if datetime.fromisoformat(r['start'])>datetime.now(TZ)]
    if quotes:
        st.caption('Scan timestamp: '+st.session_state.scan_time+' • Delayed data; not live quotes.')
        st.subheader('Top 5 simulated market comparisons')
        st.caption('Ranked by experimental estimated EV, not verified winning predictions. Only positive estimates are shown.')
        stake=st.number_input('Virtual stake per observation ($)',min_value=1.0,max_value=max(1.0,float(cash)),value=min(100.0,max(1.0,float(cash))))
        unique={}
        for q in quotes:
            key=(q['event'],q['market'],q['selection'],q['line'])
            if key not in unique or q['ev']>unique[key]['ev']:unique[key]=q
        top=sorted((q for q in unique.values() if q['ev']>0),key=lambda q:q['ev'],reverse=True)[:5]
        if not top:st.info('No positive estimates with sufficient matching reference data.')
        for rank,q in enumerate(top,1):
            name=q['selection']+(' ML' if q['market']=='Moneyline' else f" {q['line']:+g}" if q['market']=='Spread' else f" {q['line']:g}")
            with st.container(border=True):
                left,right=st.columns([3,2])
                left.caption(f"#{rank} · {q['sport']} · {q['market']}")
                left.subheader(name)
                left.write(f"{q['away']} @ {q['home']}")
                left.caption(datetime.fromisoformat(q['start']).astimezone(TZ).strftime('%b %d, %I:%M %p Pacific'))
                right.metric('Estimated EV',f"{q['ev']:+.2f}%")
                right.write(q['book'])
                x,y,z=st.columns(3)
                x.metric('American odds',f"{q['odds']:+g}")
                y.metric('Virtual return if won',f"${stake*dec(q['odds']):,.2f}")
                z.metric('Estimated win probability',f"{q['probability']:.1%}")
                st.caption(f"Virtual profit if won: ${stake*(dec(q['odds'])-1):,.2f} · Loss if unsuccessful: ${stake:,.2f} · Two reference books")
                keys=['event','market','selection','line','book']
                duplicate=any(all(b[k]==q[k] for k in keys) for b in journal)
                if st.button('Record paper observation',key='paper'+str(rank),disabled=duplicate or stake>cash):
                    journal.append(dict(q,id=uuid.uuid4().hex,stake=float(stake),status='Pending',recorded_at=datetime.now(timezone.utc).isoformat(),settled_at=None));st.rerun()
        with st.expander('All market comparisons'):
            table=pd.DataFrame(quotes)
            table['Probability (%)']=(table.probability*100).round(2)
            table['Estimated EV (%)']=table.ev.round(2)
            st.dataframe(table[['sport','away','home','market','selection','line','book','odds','Probability (%)','Estimated EV (%)']],hide_index=True)
    else:st.info('No comparable upcoming quotes yet. Run a scan.')
with history:
    if st.button('Check final scores'):
        groups={}
        for entry in journal:
            if entry['status']=='Pending' and datetime.fromisoformat(entry['start'])<=datetime.now(TZ):groups.setdefault((entry['sport'],entry['date']),[]).append(entry)
        changed=0
        for (sport,date),entries in groups.items():
            try: events=fetch(SPORTS[sport],date,offset(datetime.fromisoformat(date).date()))
            except Limited as ex:st.warning(str(ex));break
            except requests.RequestException:st.warning(f'{sport} {date}: results unavailable');continue
            lookup={e.get('event_id'):e for e in events}
            for entry in entries:
                result=settle(entry,lookup.get(entry['event'],{}))
                if result:mark(entry,result);changed+=1
        st.session_state.notice=f'{changed} records settled. Others remain pending.';st.rerun()
    if 'notice' in st.session_state:st.info(st.session_state.pop('notice'))
    settled=[b for b in journal if b['status'] in ('Win','Loss','Push')]
    binary=[b for b in settled if b['status'] in ('Win','Loss')]
    if binary:
        actual=sum(b['status']=='Win' for b in binary)/len(binary)
        predicted=sum(b['probability'] for b in binary)/len(binary)
        brier=sum((b['probability']-int(b['status']=='Win'))**2 for b in binary)/len(binary)
        a,b,c=st.columns(3);a.metric('Observed win rate',f'{actual:.1%}');b.metric('Mean estimated probability',f'{predicted:.1%}');c.metric('Brier score',f'{brier:.3f}')
        st.caption(f'{len(binary)} resolved binary observations. Lower Brier score is better; small samples are inconclusive.')
        bins=pd.DataFrame([{'Probability band':f"{min(9,int(b['probability']*10))*10}–{min(9,int(b['probability']*10))*10+10}%",'Predicted':b['probability'],'Observed':int(b['status']=='Win')} for b in binary])
        st.dataframe(bins.groupby('Probability band').agg(Count=('Observed','size'),Predicted=('Predicted','mean'),Observed=('Observed','mean')))
    if settled:
        ordered=sorted(settled,key=lambda b:b.get('settled_at') or '')
        balance=START; curve=[balance]
        for entry in ordered:balance+=pnl(entry);curve.append(balance)
        st.line_chart(pd.DataFrame({'Settled virtual equity':curve}))
        st.metric('Simulated ROI',f"{100*sum(pnl(b) for b in settled)/sum(b['stake'] for b in settled):.2f}%")
    for entry in journal:
        with st.expander(f"{entry['selection']} | {entry['market']} | {entry['status']}"):
            st.write(f"{entry['away']} @ {entry['home']} • ${entry['stake']:.2f} virtual • {entry['odds']:+g}")
            result=st.selectbox('Manual result',['Pending','Win','Loss','Push','Void'],index=['Pending','Win','Loss','Push','Void'].index(entry['status']),key='result'+entry['id'])
            if st.button('Save result',key='save'+entry['id']):mark(entry,result);st.rerun()
with backup:
    st.warning('Session storage is temporary. Export after every change; restore on your next visit. Keep your backup private.')
    st.download_button('Save complete journal',json.dumps({'version':1,'journal':journal},indent=2),'edgefinder_journal.json','application/json')
    upload=st.file_uploader('Restore saved journal',type=['json'])
    if upload and st.button('Replace current journal with backup'):
        try:
            data=json.load(upload); records=data['journal']; assert data['version']==1 and isinstance(records,list)
            required={'id','event','sport','date','start','away','home','market','selection','line','book','odds','probability','ev','stake','status','recorded_at','settled_at'}
            ids=set()
            for r in records:
                assert required<=r.keys() and r['id'] not in ids;ids.add(r['id'])
                assert r['sport'] in SPORTS and r['market'] in MARKETS.values() and r['status'] in ['Pending','Win','Loss','Push','Void']
                assert all(math.isfinite(float(r[k])) for k in ['odds','stake','probability','line','ev'])
                assert abs(r['odds'])>=100 and r['stake']>0 and 0<=r['probability']<=1
                datetime.fromisoformat(r['start']);datetime.fromisoformat(r['date'])
            st.session_state.journal=records;st.rerun()
        except Exception:st.error('Invalid journal backup. Current history was not replaced.')
    if journal:st.download_button('Export history CSV',pd.DataFrame(journal).to_csv(index=False),'edgefinder_history.csv','text/csv')
st.caption('Simulation only. No deposits or withdrawals. Market probabilities are unvalidated. Final-score settlement assumes standard full-game rules; verify unusual results manually.')
