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
    print('받은 건수', dict(seen))
    rows = compact(out)
    print('홈페이지에 싣는 건수', dict(collections.Counter(r[0] for r in rows)))
    if min(collections.Counter(r[0] for r in rows).get(k, 0) for k in 'lf') == 0:
        sys.exit('비어 있는 종류가 있어 이전 자료를 그대로 둠')
    with open(os.path.join(ROOT, 'deals.json'), 'w', encoding='utf-8') as f:
        f.write('{"date":"%s","rows":[\n' % datetime.datetime.now(KST).date())
        f.write(',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows) + '\n]}\n')


def compact(raw):
    """[종류 l토지 f공장, 날짜, 시군구, 읍면동, 리, 용도지역, 지목/건물용도, 토지㎡, 건물㎡, 금액(만원), 중개 1/직거래 0, 준공연도]
    해제된 거래, 지분 거래, 도로·하천 같은 땅, 지식산업센터(집합)는 뺀다. 지번과 매도·매수인 구분은 싣지 않는다."""
    today = datetime.datetime.now(KST).date()
    start = today.replace(day=1).replace(year=today.year - 1).isoformat()
    rows = []
    for d in raw:
        if d.get('cdealType') or d.get('shareDealingType'):
            continue
        date = f"{d['dealYear']}-{int(d['dealMonth']):02d}-{int(d['dealDay']):02d}"
        if date < start:
            continue
        won = int(d['dealAmount'].replace(',', ''))
        town, _, ri = d['umdNm'].partition(' ')
        use = d.get('landUse', '')
        use = use if not use or use.endswith('지역') or use == '용도미지정' else use + '지역'
        head = [date, d['sggNm'], town, ri, use]
        tail = [won, 1 if d.get('dealingGbn') == '중개거래' else 0]
        if d['kind'] == 'land':
            if d['jimok'] in ('도로', '철도용지', '유지', '구거', '하천', '제방', '묘지'):
                continue
            rows.append(['l', *head, d['jimok'], float(d['dealArea']), 0, *tail, ''])
        elif d.get('buildingType') == '일반' and d.get('buildingUse') in ('공장', '창고시설'):
            rows.append(['f', *head, d['buildingUse'].replace('시설', ''), float(d.get('plottageAr') or 0),
                         float(d.get('buildingAr') or 0), *tail, d.get('buildYear', '')])
    rows.sort(key=lambda r: (r[1], r[3], r[4], r[9]), reverse=True)
    return rows


if __name__ == '__main__':
    main()
