#!/usr/bin/env python3
"""관리대장(원본) -> 홈페이지(공개 사본) 반영.

관리대장 items 중 web 항목이 있는 물건만 본다. 관리대장에서 읽어 온 값을
아래 모양의 JSON 파일로 저장한 뒤 실행한다 (Claude 가 db_list 결과로 만든다).

  [{"id": "web-1210008", "status": "신규", "archived": false,
    "web": {"no": "1210008", "id": "20261128221521", "public": true,
            "title": "...", "price": "16억"}}, ...]

  python3 tools/sync_ledger.py ledger.json        # listings.json 갱신
  python3 tools/build.py                          # 페이지·사이트맵 다시 만들기

규칙
  - web.public 이 false 이거나 보관된 물건 -> 홈페이지에서 내림 (내용은 tools/hidden_listings.json 에 보관)
  - 다시 공개로 바꾸면 보관해 둔 내용으로 되살림
  - web.title / web.price 가 바뀌면 홈페이지 제목·가격에 반영
  - 진행상황이 '완료' -> 홈페이지에 '거래완료' 표시
  - 관리대장의 지번·문의자·메모는 읽지도 쓰지도 않는다
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTINGS = os.path.join(ROOT, 'listings.json')
HIDDEN = os.path.join(ROOT, 'tools', 'hidden_listings.json')

def parse_man(s):
    """'16억 7,670만원' -> 167670 (만원). 숫자가 없으면 None"""
    s = s.replace(',', '').replace(' ', '')
    m = re.match(r'^(?:(\d+(?:\.\d+)?)억)?(?:(\d+)만)?원?$', s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    return round(float(m.group(1) or 0) * 10000 + int(m.group(2) or 0))

def apply_price(x, price):
    x['price'] = price
    if x['deal'] == '임대':
        m = re.match(r'보증금\s*(.+?)\s*/\s*월\s*(.+)$', price)
        if m:
            d, r = parse_man(m.group(1)), parse_man(m.group(2))
            if d is not None: x['dep'] = float(d)
            if r is not None: x['rent'] = float(r)
    else:
        v = parse_man(price)
        if v is not None: x['pnum'] = v

def main():
    if len(sys.argv) < 2:
        sys.exit('사용법: python3 tools/sync_ledger.py ledger.json')
    ledger = json.load(open(sys.argv[1], encoding='utf-8'))
    L = json.load(open(LISTINGS, encoding='utf-8'))
    hidden = json.load(open(HIDDEN, encoding='utf-8')) if os.path.exists(HIDDEN) else []
    by_no = {x['no']: x for x in L}
    hid_no = {x['no']: x for x in hidden}
    report = {'내림': [], '되살림': [], '제목': [], '가격': [], '거래완료': [], '내용없음': []}

    for it in ledger:
        w = it.get('web') or {}
        no = w.get('no')
        if not no:
            continue
        show = bool(w.get('public')) and not it.get('archived')
        x = by_no.get(no) or hid_no.get(no)
        if x is None:
            if show: report['내용없음'].append(no)   # 관리대장에만 있는 새 매물: 내용을 따로 만들어야 함
            continue
        if show and no in hid_no:
            hidden = [h for h in hidden if h['no'] != no]; L.append(x); by_no[no] = x; report['되살림'].append(no)
        if not show and no in by_no:
            L = [y for y in L if y['no'] != no]; del by_no[no]; hidden.append(x); report['내림'].append(no)
        if w.get('title') and w['title'] != x['title']:
            x['title'] = w['title']; report['제목'].append(no)
        if w.get('price') and w['price'] != x['price']:
            apply_price(x, w['price']); report['가격'].append(no)
        done = it.get('status') == '완료'
        if done and x.get('status') != '거래완료':
            x['status'] = '거래완료'; report['거래완료'].append(no)
        if not done and x.get('status') == '거래완료':
            x.pop('status')

    L.sort(key=lambda x: x['id'])
    json.dump(L, open(LISTINGS, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(hidden, open(HIDDEN, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    for k, v in report.items():
        if v: print(f'{k}: {", ".join(v)}')
    print(f'홈페이지 공개 {len(L)}건, 내려둔 매물 {len(hidden)}건')

if __name__ == '__main__':
    main()
