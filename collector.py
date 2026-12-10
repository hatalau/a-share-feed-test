"""Read-only six-stock collector. Python stdlib only; no trading endpoints."""
import argparse
import datetime as dt
import json
import math
import os
import pathlib
import re
import time
import urllib.request

TZ = dt.timezone(dt.timedelta(hours=8))
SYMBOLS = ('sh600838','sh601727','sz002356','sh600210','sz002340','sh600884')

def get(url, referer=None):
    headers={'User-Agent':'Mozilla/5.0'}
    if referer:headers['Referer']=referer
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=10) as r:
        b=r.read()
    try:return b.decode('utf-8')
    except UnicodeDecodeError:return b.decode('gb18030')

def quote_source(source):
    syms=','.join(SYMBOLS)
    if source=='tencent':
        body=get('https://qt.gtimg.cn/q='+syms)
        rows=[]
        for s,v in re.findall(r'v_(\w+)="([^"]*)"',body):
            a=v.split('~')
            if len(a)<33:continue
            stamp=dt.datetime.strptime(a[30],'%Y%m%d%H%M%S').replace(tzinfo=TZ)
            rows.append(dict(symbol=s,name=a[1],price=float(a[3]),as_of=stamp.isoformat(),volume_shares=float(a[6])*100,volume_precision='rounded_to_lots'))
    elif source=='sina':
        body=get('https://hq.sinajs.cn/list='+syms,'https://finance.sina.com.cn/')
        rows=[]
        for s,v in re.findall(r'hq_str_(\w+)="([^"]*)"',body):
            a=v.split(',')
            if len(a)<32:continue
            stamp=dt.datetime.fromisoformat(a[30]+'T'+a[31]).replace(tzinfo=TZ)
            rows.append(dict(symbol=s,name=a[0],price=float(a[3]),as_of=stamp.isoformat(),volume_shares=float(a[8]),volume_precision='shares'))
    elif source=='eastmoney':
        ids=','.join(('1.' if s[:2]=='sh' else '0.')+s[2:] for s in SYMBOLS)
        obj=json.loads(get('https://push2.eastmoney.com/api/qt/ulist.np/get?secids='+ids+'&fields=f12,f14,f2,f5,f124&fltt=2'))
        rows=[]
        for a in (obj.get('data') or {}).get('diff',[]):
            s=next(s for s in SYMBOLS if s[2:]==a['f12'])
            stamp=dt.datetime.fromtimestamp(a['f124'],TZ)
            rows.append(dict(symbol=s,name=a['f14'],price=float(a['f2']),as_of=stamp.isoformat(),volume_shares=float(a['f5'])*100,volume_precision='rounded_to_lots'))
    else:raise ValueError(source)
    return rows

def validate(rows, now):
    if len(rows)!=6 or {x['symbol'] for x in rows}!=set(SYMBOLS):raise ValueError('six_stock_coverage_failed')
    for x in rows:
        age=(now-dt.datetime.fromisoformat(x['as_of'])).total_seconds()
        x['age_seconds']=round(age,3)
        if not math.isfinite(x['price']) or not math.isfinite(age) or x['price']<=0 or age < -5 or age > 60:raise ValueError('invalid_or_stale_quote:'+x['symbol'])
    return rows

def quotes(sources=('tencent','sina','eastmoney'),fetcher=quote_source):
    attempts=[]
    # Always fail closed for old snapshots, including holidays/after hours.
    # A fresh source timestamp is not exchange-to-client latency proof.
    for source in sources:
        for trial in range(2):
            start=time.monotonic()
            try:
                rows=validate(fetcher(source),dt.datetime.now(TZ))
                attempts.append(dict(source=source,trial=trial+1,ok=True,seconds=round(time.monotonic()-start,3)))
                return dict(status='fresh_snapshot',source=source,received_at=dt.datetime.now(TZ).isoformat(),quotes=rows,attempts=attempts)
            except Exception as e:
                attempts.append(dict(source=source,trial=trial+1,ok=False,error=type(e).__name__+': '+str(e)))
                if trial==0:time.sleep(0.25)
    return dict(status='unavailable_or_stale',received_at=dt.datetime.now(TZ).isoformat(),quotes=[],attempts=attempts)

def history(symbol, source):
    if source=='tencent':
        obj=json.loads(get('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param='+symbol+',day,,,100,qfq'))['data'][symbol]
        raw=obj.get('qfqday',obj.get('day',[]))
        rows=[dict(date=a[0],open=float(a[1]),close=float(a[2]),high=float(a[3]),low=float(a[4]),volume_shares=float(a[5])*100) for a in raw]
    else:
        sid=('1.' if symbol[:2]=='sh' else '0.')+symbol[2:]
        obj=json.loads(get('https://push2his.eastmoney.com/api/qt/stock/kline/get?secid='+sid+'&klt=101&fqt=1&lmt=100&end=20500101&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61'))
        rows=[]
        for line in (obj.get('data') or {}).get('klines',[]):
            a=line.split(',')
            rows.append(dict(date=a[0],open=float(a[1]),close=float(a[2]),high=float(a[3]),low=float(a[4]),volume_shares=float(a[5])*100))
    today=dt.datetime.now(TZ).date().isoformat()
    # Conservative: exclude current-day K even after close. No trading-calendar assumption.
    rows=[x for x in rows if x['date']<today]
    dates=[x['date'] for x in rows]
    if len(rows)<60 or dates!=sorted(set(dates)):raise ValueError('insufficient_or_duplicate_history')
    for x in rows:
        if not (0<x['low']<=min(x['open'],x['close'])<=max(x['open'],x['close'])<=x['high']) or x['volume_shares']<0:raise ValueError('invalid_ohlcv')
    return dict(symbol=symbol,source=source,adjust='qfq',through=dates[-1],rows=rows)

def histories():
    # Whole-basket fallback: never silently mix adjustment implementations across stocks.
    attempts=[]
    for source in ('tencent','eastmoney'):
        try:
            rows=[history(s,source) for s in SYMBOLS]
            if len({x['through'] for x in rows})!=1:raise ValueError('inconsistent_history_dates')
            return dict(status='historical_snapshot',source=source,adjust='qfq',stocks=rows,attempts=attempts)
        except Exception as e:attempts.append(dict(source=source,error=str(e)))
    return dict(status='unavailable',stocks=[],attempts=attempts)

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',default='data');p.add_argument('--history',action='store_true');p.add_argument('--skip-tencent',action='store_true');args=p.parse_args()
    out=pathlib.Path(args.out);out.mkdir(parents=True,exist_ok=True)
    q=quotes(('sina','eastmoney') if args.skip_tencent else ('tencent','sina','eastmoney'))
    provenance={k:os.environ.get(k) for k in ('GITHUB_RUN_ID','GITHUB_SHA','GITHUB_RUN_ATTEMPT') if os.environ.get(k)}
    q['provenance']=provenance
    (out/'quotes.json').write_text(json.dumps(q,ensure_ascii=False,indent=2))
    h=histories() if args.history else None
    if h is not None:h['provenance']=provenance
    if h is not None:(out/'history.json').write_text(json.dumps(h,ensure_ascii=False,indent=2))
    print(json.dumps(q,ensure_ascii=False))
    if q['status']!='fresh_snapshot' or (h is not None and h['status']=='unavailable'):raise SystemExit(2)

if __name__=='__main__':main()
