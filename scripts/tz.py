# Which time zone a ballpark is in, from its "City, ST"
import re
from zoneinfo import ZoneInfo
from datetime import datetime, timezone
E,C,M,P='America/New_York','America/Chicago','America/Denver','America/Los_Angeles'
STATE={'AL':C,'AK':'America/Anchorage','AZ':'America/Phoenix','AR':C,'CA':P,'CO':M,'CT':E,'DE':E,'DC':E,'FL':E,'GA':E,'HI':'Pacific/Honolulu','ID':M,'IL':C,'IN':E,'IA':C,'KS':C,'KY':E,'LA':C,'ME':E,'MD':E,'MA':E,'MI':E,'MN':C,'MS':C,'MO':C,'MT':M,'NE':C,'NV':P,'NH':E,'NJ':E,'NM':M,'NY':E,'NC':E,'ND':C,'OH':E,'OK':C,'OR':P,'PA':E,'RI':E,'SC':E,'SD':C,'TN':C,'TX':C,'UT':M,'VT':E,'VA':E,'WA':P,'WV':E,'WI':C,'WY':M,'PR':'America/Puerto_Rico','BAHAMAS':'America/Nassau','JAPAN':'Asia/Tokyo','MEXICO':'America/Mexico_City'}
CITY={('pensacola','FL'):C,('panama city','FL'):C,('evansville','IN'):C,('valparaiso','IN'):C,('hammond','IN'):C,('gary','IN'):C,('bowling green','KY'):C,('murray','KY'):C,('paducah','KY'):C,('owensboro','KY'):C,
 ('knoxville','TN'):E,('johnson city','TN'):E,('chattanooga','TN'):E,('kingsport','TN'):E,('greeneville','TN'):E,('el paso','TX'):M,('moscow','ID'):P,('lewiston','ID'):P,('rapid city','SD'):M}
LABEL={'ET':E,'EST':E,'EDT':E,'CT':C,'CST':C,'CDT':C,'MT':M,'MST':M,'MDT':M,'PT':P,'PST':P,'PDT':P}
def zone_for(loc):
    p=[x.strip() for x in (loc or '').split(',')]
    if len(p)<2: return None
    city,st=p[0].lower(),p[1].upper()
    return CITY.get((city,st)) or STATE.get(st)
def stamp(date,time,loc):
    """UTC time in ms for a game, or None when the time isn't a clock time"""
    m=re.search(r'(\d{1,2})(?::(\d\d))?\s*([AP])\.?M\.?',time or '',re.I)
    if not m:
        if re.match(r'\s*noon',time or '',re.I): h,mi=12,0
        else: return None
    else:
        h=int(m[1])%12+(12 if m[3].upper()=='P' else 0); mi=int(m[2] or 0)
    lab=re.search(r'\b(ET|EST|EDT|CT|CST|CDT|MT|MST|MDT|PT|PST|PDT)\b',time or '')
    z=LABEL[lab[1]] if lab else zone_for(loc)
    if not z: return None
    y,mo,d=map(int,date.split('-'))
    return int(datetime(y,mo,d,h,mi,tzinfo=ZoneInfo(z)).astimezone(timezone.utc).timestamp()*1000)
STATUS=re.compile(r'(postpon|ppd|cancel|canc\b|rain|suspend|susp\b|delay)',re.I)
def status(res):
    m=STATUS.search(res or '')
    if not m: return ''
    k=m[1].lower()
    return 'Canceled' if k.startswith('canc') else 'Suspended' if k.startswith('susp') else 'Delayed' if k.startswith('delay') else 'Postponed'

def zone(time,loc):
    """IANA zone the game's listed time is in"""
    lab=re.search(r'\b(ET|EST|EDT|CT|CST|CDT|MT|MST|MDT|PT|PST|PDT)\b',time or '')
    return LABEL[lab[1]] if lab else (zone_for(loc) or '')
