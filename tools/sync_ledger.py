#!/usr/bin/env python3
"""관리대장(원본) -> 홈페이지(공개 사본) 반영. '바뀐 것만' 처리한다.

관리대장에서 webDirty 가 true 인 물건만 읽어(db_query items where webDirty == true)
아래 모양의 JSON 파일로 저장한 뒤 실행한다.

  [{"id": "web-1210008", "version": 7, "status": "신규", "archived": false,
    "web": {"no": "1210008", "id": "20261128221521", "public": true,
            "title": "...", "price": "16억", "listing": {...홈페이지 내용...}}},
   ...]

  python3 tools/sync_ledger.py dirty.json [--photos DIR]
      DIR 에는 사진에서 '홈페이지'를 고른 순서대로 <매물번호>_<순번>.jpg (1부터) 파일을 넣어 둔다.
      (관리대장 photos 중 web:true 인 것, 배열 순서)
  python3 tools/build.py      # 전체 생성. 실제로 내용이 달라진 페이지만 파일이 바뀜

규칙
  - web.public=false, 보관, 진행상황 '완료' -> 홈페이지에서 내림 (내용은 tools/hidden_listings.json 에 보관)
    · '완료' 매물은 계약 후 광고를 지체 없이 내려야 하므로 반드시 내림
  - web.listing 이 있으면 그 내용으로 홈페이지 매물을 바꿈 (공개용 항목만 골라서)
  - 관리대장에만 있는 새 매물도 web.listing 으로 새로 만듦
  - 사진 파일이 있으면 그 매물 사진을 그 사진들로 바꿈 (없으면 기존 사진 유지)
  - 관리대장의 지번(location)·문의자·메모는 읽지도 쓰지도 않는다
"""
import json, os, re, sys, glob, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTINGS = os.path.join(ROOT, 'listings.json')
HIDDEN = os.path.join(ROOT, 'tools', 'hidden_listings.json')

# 홈페이지에 내보내도 되는 항목만
PUBLIC_KEYS = {'id', 'no', 'cat', 'kind', 'deal', 'title', 'addr', 'region', 'price', 'pnum', 'dep', 'rent', 'area',
               'land_py', 'date', 'rows', 'desc', 'photo', 'badges', 'keys', 'points2', 'steps', 'fund', 'notes', 'floors',
               'chips', 'pt', 'tags', 'geo', 'land', 'near'}
KIND_CAT = {'토지/임야': '토지', '공장/창고': '공장·창고', '상가건물': '상가·사무실', '상가점포': '상가·사무실', '사무실': '상가·사무실',
            '단독/다가구': '주거·건물', '빌라/연립/다세대': '주거·건물', '아파트': '주거·건물', '아파트분양권': '주거·건물', '오피스텔/도시형': '주거·건물'}
DERIVED = ('chips', 'pt', 'tags')

def parse_man(s):
    """'16억 7,670만원' -> 167670 (만원). 숫자가 없으면 None"""
    s = s.replace(',', '').replace(' ', '')
    m = re.match(r'^(?:(\d+(?:\.\d+)?)억)?(?:(\d+)만)?원?$', s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    return round(float(m.group(1) or 0) * 10000 + int(m.group(2) or 0))

def apply_price(x, price, old=None):
    x['price'] = price
    for k in ('pnum', 'dep', 'rent'):
        x.pop(k, None)
    if old and old.get('price') == price and old.get('deal') == x['deal']:   # 가격이 그대로면 기존 계산값 유지
        for k in ('pnum', 'dep', 'rent'):
            if k in old: x[k] = old[k]
        return
    if x['deal'] == '임대':
        m = re.match(r'보증금\s*(.+?)\s*/\s*월\s*(.+)$', price)
        if m:
            d, r = parse_man(m.group(1)), parse_man(m.group(2))
            if d is not None: x['dep'] = float(d)
            if r is not None: x['rent'] = float(r)
    else:
        v = parse_man(price)
        if v is not None: x['pnum'] = v

def region_of(addr):
    a = addr.split()[0] if addr.split() else ''
    if a.startswith('천안'): return '천안'
    if a.startswith('아산'): return '아산'
    return '기타'

def land_py_of(x):
    for key in ('대지면적', '면적'):
        v = next((r[1] for r in x.get('rows', []) if r[0] == key), '')
        m = re.search(r'\(([\d,]+(?:\.\d+)?)평\)', v or '')
        if m: return float(m.group(1).replace(',', ''))
    if x.get('cat') == '토지':
        m = re.search(r'\(([\d,]+(?:\.\d+)?)평\)', x.get('area', ''))
        if m: return float(m.group(1).replace(',', ''))
    return None

def from_ledger(old, w):
    """관리대장 web.listing -> 홈페이지 매물 기록"""
    src = dict(w.get('listing') or {})
    x = {k: v for k, v in src.items() if k in PUBLIC_KEYS}
    old = old or {}
    x['no'] = w['no']
    x['id'] = int(w.get('id') or src.get('id') or old.get('id'))
    x['title'] = (w.get('title') or x.get('title') or '').strip()
    x['kind'] = x.get('kind') or old.get('kind', '토지/임야')
    x['cat'] = KIND_CAT.get(x['kind'], x.get('cat') or '토지')
    x['deal'] = x.get('deal') or old.get('deal', '매매')
    x['addr'] = (x.get('addr') or '').strip()
    x['region'] = old.get('region') if old.get('addr') == x['addr'] and old.get('region') else region_of(x['addr'])
    x['date'] = x.get('date') or old.get('date')
    x.setdefault('rows', []); x.setdefault('desc', ''); x.setdefault('area', '')
    apply_price(x, (w.get('price') or x.get('price') or '').strip(), old)
    if 'land_py' in old and old.get('rows') == x['rows'] and old.get('area') == x['area']:
        x['land_py'] = old['land_py']
    else:
        lp = land_py_of(x)
        if lp: x['land_py'] = lp
        else: x.pop('land_py', None)
    if 'photo' in old: x['photo'] = old['photo']
    else: x.pop('photo', None)
    if old:
        if x.get('desc') != old.get('desc'):          # 설명이 바뀌면 설명에서 뽑은 강조 문구는 다시 뽑음
            x.pop('chips', None); x.pop('pt', None)
        else:
            for k in ('chips', 'pt'):
                if k in old: x[k] = old[k]
        if (x['title'], x['addr'], x.get('desc'), x['rows']) != (old.get('title'), old.get('addr'), old.get('desc'), old.get('rows')):
            x.pop('tags', None)
        elif 'tags' in old: x['tags'] = old['tags']
    else:
        for k in DERIVED: x.pop(k, None)
    # 기존 기록의 공개 항목 중 관리대장에 없는 것(투자 포인트 등)은 유지
    for k, v in old.items():
        if k in PUBLIC_KEYS and k not in x and k not in DERIVED + ('pnum', 'dep', 'rent', 'land_py', 'photo'):
            x[k] = v
    return x

def put_photos(no, files):
    from PIL import Image, ImageOps
    out = os.path.join(ROOT, 'img', 'listings', no)
    if os.path.isdir(out): shutil.rmtree(out)
    os.makedirs(out)
    for i, f in enumerate(files, 1):
        im = ImageOps.exif_transpose(Image.open(f)).convert('RGB')
        a = im.copy(); a.thumbnail((1280, 1280), Image.LANCZOS); a.save(os.path.join(out, f'{i}.jpg'), quality=82, optimize=True, progressive=True)
        t = im.copy(); t.thumbnail((240, 240), Image.LANCZOS); t.save(os.path.join(out, f't{i}.jpg'), quality=80, optimize=True)
    return f'img/listings/{no}/t1.jpg'

def main():
    if len(sys.argv) < 2:
        sys.exit('사용법: python3 tools/sync_ledger.py dirty.json [--photos DIR]')
    ledger = json.load(open(sys.argv[1], encoding='utf-8'))
    pdir = sys.argv[sys.argv.index('--photos') + 1] if '--photos' in sys.argv else None
    L = json.load(open(LISTINGS, encoding='utf-8'))
    hidden = json.load(open(HIDDEN, encoding='utf-8')) if os.path.exists(HIDDEN) else []
    rep = {'내림': [], '되살림': [], '새로 올림': [], '내용 변경': [], '사진 변경': [], '확인 필요': []}

    for it in ledger:
        w = it.get('web') or {}
        no = w.get('no')
        if not no: continue
        show = bool(w.get('public')) and not it.get('archived') and it.get('status') != '완료'
        cur = next((x for x in L if x['no'] == no), None)
        hid = next((x for x in hidden if x['no'] == no), None)
        old = cur or hid
        rec = old
        if w.get('listing'):
            rec = from_ledger(old, w)
            if old is not None:
                if rec == old: rec = old      # 그대로면 손대지 않음
                else: rec = {**{k: rec[k] for k in old if k in rec}, **rec}   # 항목 순서 유지
            if old is None: rep['새로 올림'].append(no)
            elif {k: v for k, v in rec.items() if k not in DERIVED} != {k: v for k, v in old.items() if k not in DERIVED}:
                rep['내용 변경'].append(no)
        elif old is None:
            rep['확인 필요'].append(f'{no}(홈페이지 내용 없음)'); continue
        files = glob.glob(os.path.join(pdir, f'{no}_*')) if pdir else []
        files.sort(key=lambda p: int(re.search(r'_(\d+)\.\w+$', p).group(1)))
        if files:
            rec['photo'] = put_photos(no, files); rep['사진 변경'].append(no)
        L = [x for x in L if x['no'] != no]
        hidden = [x for x in hidden if x['no'] != no]
        if show:
            L.append(rec)
            if hid is not None and cur is None: rep['되살림'].append(no)
        else:
            hidden.append(rec)
            if cur is not None: rep['내림'].append(no)

    L.sort(key=lambda x: x['id'])
    json.dump(L, open(LISTINGS, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(hidden, open(HIDDEN, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    for k, v in rep.items():
        if v: print(f'{k}: {", ".join(v)}')
    print(f'홈페이지 공개 {len(L)}건, 내려둔 매물 {len(hidden)}건')

if __name__ == '__main__':
    main()
