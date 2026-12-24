#!/usr/bin/env python3
"""국토교통부 실거래가(토지, 공장·창고)를 받아 deals.json 을 만든다.
인증키는 환경변수 DATA_GO_KR_KEY 로만 받고, 어떤 출력에도 적지 않는다."""
import collections, datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
TOWNS = ('성환읍', '직산읍')
SEOBUK, DONGNAM, ASAN = '44133', '44131', '44200'
# 토지는 성환·직산, 공장·창고는 거래가 적어 천안·아산 전체
JOBS = [('land', 'RTMSDataSvcLandTrade', SEOBUK, TOWNS)] + [('factory', 'RTMSDataSvcInduTrade', c, None) for c in (SEOBUK, DONGNAM, ASAN)]
KST = datetime.timezone(datetime.timedelta(hours=9))


def get(svc, lawd, ym, page):
    q = urllib.parse.urlencode({'serviceKey': KEY, 'LAWD_CD': lawd, 'DEAL_YMD': ym, 'pageNo': page, 'numOfRows': 1000})
    url = f'https://apis.data.go.kr/1613000/{svc}/get{svc}?{q}'
    why = ''
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
                x = ET.fromstring(r.read())
            code = (x.findtext('.//resultCode') or x.findtext('.//returnReasonCode') or '').strip()
            if code in ('00', '000'):
                return x
            why = f'응답 코드 {code}'
        except urllib.error.HTTPError as e:
            why = f'HTTP {e.code}'
        except Exception as e:      # 주소에 키가 들어 있으므로 예외 내용은 적지 않는다
            why = type(e).__name__
        time.sleep(3 * (n + 1))
    sys.exit(f'{svc} {ym}: 자료를 받지 못함 ({why})')


def months(n):
    t = datetime.datetime.now(KST)
    y, m = t.year, t.month
    for _ in range(n):
        yield f'{y}{m:02d}'
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)


def main():
    if not KEY:
        sys.exit('DATA_GO_KR_KEY 가 비어 있음')
    out, seen = [], collections.Counter()
    for kind, svc, lawd, towns in JOBS:
        for ym in months(13):
            page = 1
            while True:
                x = get(svc, lawd, ym, page)
                items = x.findall('.//item')
                for it in items:
                    d = {c.tag: (c.text or '').strip() for c in it}
                    seen[kind] += 1
                    if not towns or d.get('umdNm', '').split(' ')[0] in towns:
                        out.append({'kind': kind, **d})
                if page * 1000 >= int(x.findtext('.//totalCount') or 0):
                    break
                page += 1
            time.sleep(.2)
    print('받은 건수', dict(seen), '/ 저장', dict(collections.Counter(d['kind'] for d in out)))
    json.dump({'fetched': datetime.datetime.now(KST).isoformat(timespec='minutes'), 'raw': out},
              open(os.path.join(ROOT, 'deals_raw.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)


main()
