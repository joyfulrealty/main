#!/usr/bin/env python3
"""즐거운부동산 홈페이지 생성기.

listings.json(공개용 매물 데이터) 하나로 아래를 모두 다시 만든다.
  - listing/<id>/index.html  (매물 상세 페이지)
  - sitemap.xml, rss.xml
  - index.html 안의 매물 수 문구

사용법:  python3 tools/build.py            (저장소 루트에서 실행)
         python3 tools/build.py --check    (파일은 쓰지 않고 바뀔 페이지 수만 출력)

주의: listings.json 에는 지번·연락처 같은 비공개 정보를 절대 넣지 않는다.
      (원본은 비공개 '매물·업무 관리대장', 이 파일은 공개용 사본)
"""
import json, re, os, sys, glob, html, statistics, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(ROOT, 'tools', 'templates')
SITE = 'https://joyfulrealty.kr'
OFFICE_ADDR = '충남 천안시 서북구 성환읍 왕지1길 237, 103호'
TEL = '010-4899-0052'

def tpl(name):
    return open(os.path.join(TPL, name), encoding='utf-8').read()

def E(s, quote=True):
    return html.escape(str(s), quote=quote)

# ---------- 금액 ----------
def man(v):
    """만원 단위 정수 -> '16억 8,979만원' / '16억' / '7,360만원'"""
    v = int(round(v))
    eok, rest = divmod(v, 10000)
    if eok and rest:
        return f'{eok}억 {rest:,}만원'
    if eok:
        return f'{eok}억'
    return f'{rest:,}만원'

def man_short(v):
    """임대 조건 박스용: 2000 -> '2,000만', 15000 -> '1억 5,000만'"""
    v = int(round(v))
    eok, rest = divmod(v, 10000)
    if eok and rest:
        return f'{eok}억 {rest:,}만'
    if eok:
        return f'{eok}억'
    return f'{rest:,}만'

# ---------- 주소 ----------
def addr_parts(addr):
    t = addr.split()
    city = t[0] if t else ''
    gu = t[1] if len(t) > 1 and t[1].endswith('구') else None
    eup = next((w for w in t if re.search(r'[읍면]$', w)), None)
    dong = next((w for w in t[1:] if w.endswith('동')), None)
    ri = next((w for w in t if w.endswith('리') and len(w) >= 2), None)
    return t, city, gu, eup, dong, ri

def others_label(addr):
    t, city, gu, eup, dong, ri = addr_parts(addr)
    if city.startswith('천안'):
        rest = [w for w in t[1:] if not w.endswith('구')]
        return ' '.join(rest) or addr
    return t[-1] if t else addr

def compare_label(addr):
    t, city, gu, eup, dong, ri = addr_parts(addr)
    if eup:
        return ' '.join(w for w in [eup, ri or (t[-1] if t[-1] != eup else '')] if w)
    if dong:
        return f'{gu or city} {dong}'
    return ' '.join(t[1:]) or addr

def py_of(x):
    if x.get('land_py'):
        return int(x['land_py'])
    m = re.search(r'\(([\d,]+)평\)', x.get('area', ''))
    return int(m.group(1).replace(',', '')) if m else None

# ---------- 분류 ----------
BODY_CLASS = {'토지': 'c-land', '공장·창고': 'c-fac', '상가·사무실': 'c-shop', '주거·건물': 'c-home'}

def row(x, key):
    return next((r[1] for r in x.get('rows', []) if r[0] == key and str(r[1]).strip()), None)

# ---------- 검색 태그 ----------
TAG_KW = {'토지': '토지', '공장·창고': '공장'}
TAG_KIND = {'상가건물': '상가건물', '상가점포': '상가', '사무실': '사무실', '단독/다가구': '다가구',
            '빌라/연립/다세대': '빌라', '아파트': '아파트', '아파트분양권': '아파트분양권', '오피스텔/도시형': '오피스텔'}
TAG_KIND_EXTRA = {'단독/다가구': ['원룸건물']}
TAG_FEAT = [('계획관리', '계획관리지역'), ('자연녹지', '자연녹지'), ('생산관리', '생산관리지역'), ('보전관리', '보전관리지역'),
            ('농림', '농림지역'), ('공장용지', '공장용지'), ('창고', '창고'), ('신축', '신축'), ('급매', '급매'), ('카페', '카페'),
            ('전원주택', '전원주택부지'), ('원룸', '원룸'), ('태양광', '태양광'), ('국가산단', '국가산단'), ('산업단지', '산업단지'),
            ('공단', '공단인근'), ('계곡', '계곡'), ('전망', '전망좋은'), ('8m', '8m도로'), ('2차선', '2차선도로'), ('대로변', '대로변'),
            ('수익', '수익형부동산'), ('호이스트', '호이스트'), ('창고임대', '창고임대'), ('물류', '물류창고'), ('병원', '병원부지'),
            ('식당', '식당'), ('주유소', '주유소')]

def short_loc(eup):
    return eup[:-1] if eup and len(eup) > 2 else eup

def make_tags(x):
    t = []
    add = lambda s: (s and s not in t) and t.append(s)
    toks, city0, gu, eup, dong, ri = addr_parts(x['addr'])
    city = re.sub(r'[시군]$', '', city0)
    loc = short_loc(eup) if eup else (dong or '')
    k = TAG_KW.get(x['cat']) or TAG_KIND.get(x['kind'], x['kind'].split('/')[0])
    if x['kind'] == '단독/다가구':   # 단독주택이면 태그도 '단독주택'
        txt0 = x['title'] + ' ' + x.get('desc', '')
        if '단독주택' in txt0 and not re.search(r'원룸|다가구', txt0):
            k = '단독주택'
    d = x['deal']
    add(f'{city}{k}{d}')
    if loc: add(f'{loc}{k}{d}')
    if eup: add(f'{eup}{k}')
    if ri: add(f'{ri}{k}')
    text = x['title'] + ' ' + x.get('desc', '')
    if x['cat'] == '토지':
        add(f'{city}토지')
        if '공장' in text: add(f'{city}공장부지')
    if x['cat'] == '공장·창고':
        add(f'{city}공장'); add(f'{city}창고{d}')
        if d == '매매': add(f'{city}공장부지')
    if x['cat'] == '상가·사무실': add(f'{city}{k}')
    for w in TAG_KIND_EXTRA.get(x['kind'], []): add(f'{city}{w}')
    txt = text + ' ' + ' '.join(r[1] for r in x.get('rows', [])) + ' ' + ' '.join(x.get('badges', []))
    for key, tag in TAG_FEAT:
        if key in txt: add(tag)
    if '투자' in txt: add('투자용토지' if x['cat'] == '토지' else '투자용부동산')
    if '전속' in txt: add('전속매물')
    return t[:12]

# ---------- 페이지 제목(SEO) ----------
SEO_KW = {'토지': '토지', '공장·창고': '공장'}
SEO_KIND = {'상가건물': '상가건물', '상가점포': '상가', '사무실': '사무실', '단독/다가구': '원룸건물', '빌라/연립/다세대': '빌라',
            '아파트': '아파트', '아파트분양권': '아파트분양권', '오피스텔/도시형': '오피스텔'}

def seo_bits(x):
    toks, city0, gu, eup, dong, ri = addr_parts(x['addr'])
    city = re.sub(r'[시군]$', '', city0)
    loc = eup or dong or ''   # 제목은 '직산읍'처럼 읍·면을 줄이지 않고 그대로 표기 (태그에는 '직산'·'직산읍' 둘 다 남음)
    k = SEO_KW.get(x['cat']) or SEO_KIND.get(x['kind'], x['kind'].split('/')[0])
    if x['kind'] == '단독/다가구':   # 단독주택이면 '원룸건물' 대신 '단독주택'
        txt = x['title'] + ' ' + x.get('desc', '')
        if '단독주택' in txt and not re.search(r'원룸|다가구', txt):
            k = '단독주택'
    d = x['deal']
    if d == '매매' and len(x['price']) <= 12:
        pr = x['price']
    else:
        m = re.search(r'월\s*[\d,]+만원', x['price'])
        pr = m.group(0) if m else ''
    head = ' '.join(w for w in [city, loc, ri, k, d, pr] if w)
    label = ' '.join(w for w in [city, loc, ri, k] if w)
    return f"{head} · {x['title']}", label

# ---------- 설명에서 글머리표 ----------
def bullets(desc):
    """설명에서 첫 번째 글머리표 묶음(✔ · - 등으로 시작하는 줄이 2줄 이상 연속)만 뽑는다."""
    runs, cur = [], []
    for ln in desc.split('\n'):
        if not ln.strip():
            continue
        m = re.match(r'^\s*(?:[✔✅·•▶■]|-)\s*(.+?)\s*$', ln)
        if m and not re.search(r'[✔✅•]', m.group(1)):
            cur.append(m.group(1))
        else:
            if cur: runs.append(cur)
            cur = []
    if cur: runs.append(cur)
    return next((r for r in runs if len(r) >= 2), [])

SKIP_LABELS = ('매매가', '소재지', '토지', '면적', '보증금', '월세', '임대료', '임대조건', '매물번호', '주소', '위치')

def cut_chip(s, limit=19):
    s = re.split(r'\s\(|\(', s)[0].strip()
    if len(s) <= limit:
        return s
    words, out = s.split(' '), ''
    for w in words:
        nxt = (out + ' ' + w).strip()
        if len(nxt) > limit: break
        out = nxt
    return (out or s[:limit]).rstrip(',')

def chips_of(x):
    if 'chips' in x:          # 저장된 값이 있으면 그대로 사용
        return x['chips']
    if x.get('points2'):
        return [p[0] for p in x['points2'][:3]]
    bs = bullets(x.get('desc', ''))
    if bs:
        out = []
        for b in bs:
            if ':' in b:
                lab, val = [p.strip() for p in b.split(':', 1)]
                if lab in SKIP_LABELS: continue
                b = val
            c = cut_chip(b)
            if c: out.append(c)
            if len(out) == 3: break
        if out: return out
    return [x['area']] if x.get('area') else []

# ---------- 섹션 ----------
def gallery(x):
    no = x['no']
    imgs = sorted(glob.glob(os.path.join(ROOT, 'img', 'listings', no, '[0-9]*.jpg')),
                  key=lambda p: int(re.sub(r'\D', '', os.path.basename(p)) or 0))
    if not x.get('photo') or not imgs:
        return '<div class="gal"><div class="gmain empty"><span>사진 준비 중이에요</span></div></div>'
    seo, label = seo_bits(x)
    n = len(imgs)
    alt = f"{label} {x['deal']} - {x['title']}"
    th = ''.join(
        f'<button class="gt{" on" if i == 1 else ""}" type="button" data-src="../../img/listings/{no}/{i}.jpg" aria-label="사진 {i}">'
        f'<img src="../../img/listings/{no}/t{i}.jpg" alt="{E(alt + " 사진 " + str(i))}" loading="lazy"></button>'
        for i in range(1, n + 1))
    return (f'<div class="gal"><div class="gmain"><img id="gimg" src="../../img/listings/{no}/1.jpg" alt="{E(alt + " 대표 사진")}">'
            f'<span class="gcount">1 / {n}</span></div>' + (f'<div class="gthumbs">{th}</div>' if n > 1 else '') + '</div>')

def cond_box(x):
    if x['deal'] == '임대' and x.get('dep') is not None and x.get('rent') is not None:
        small, b, span = '임대 조건', f"{man_short(x['dep'])} / {man_short(x['rent'])}", '보증금 / 월 임대료'
    else:
        small, b = f"{x['deal']} 조건", x['price']
        if x['cat'] == '토지' and x['deal'] == '매매' and x.get('land_py') and x.get('pnum'):
            span = f"평당 약 {round(x['pnum'] / x['land_py']):,}만원 · 대지 {int(x['land_py']):,}평"
        else:
            span = x.get('area', '')
    chips = ''.join(f'<div class="chip">{E(c, False)}</div>' for c in chips_of(x))
    return (f'      <div class="cond">\n        <small>{small}</small>\n        <b>{E(b, False)}</b>\n        <span>{E(span, False)}</span>\n'
            f'        {chips}\n        <a class="ccall" href="tel:01048990052">상담 {TEL}</a>\n      </div>')

def overview(x):
    rs = [r for r in x.get('rows', []) if r[0] not in ('거래 형태', '등록일') and str(r[1]).strip()]
    trs = []
    for i in range(0, len(rs), 2):
        a = rs[i]; b = rs[i + 1] if i + 1 < len(rs) else ['', '']
        trs.append(f'<tr><th>{E(a[0], False)}</th><td>{E(a[1], False)}</td><th>{E(b[0], False)}</th><td>{E(b[1], False)}</td></tr>')
    return f'<div class="ovw"><table class="ov"><tbody>{"".join(trs)}</tbody></table></div>'

def floors_html(x):
    f = x.get('floors')
    if not f: return ''
    body = ''.join('<tr>' + ''.join(f'<td>{E(c, False)}</td>' for c in r) + '</tr>' for r in f)
    return (f'<h2 class="sh">층별 구성</h2><div class="ovw"><table class="fl"><thead><tr><th>층</th><th>용도</th><th>면적</th><th>비고</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>')

def p2_html(x):
    p = x.get('points2')
    if not p: return ''
    return '<h2 class="sh">투자 포인트</h2><div class="p2">' + ''.join(f'<div><b>{E(a, False)}</b><p>{E(b, False)}</p></div>' for a, b in p) + '</div>'

def geo_attr(x):
    g = x.get('geo')
    return f' data-lat="{g[0]}" data-lng="{g[1]}"' if g else ''

def map_note(x):
    if x.get('geo'):
        return '표시된 곳이 매물 위치예요. 지번과 현장 안내는 상담 시 알려 드립니다.'
    return f'지도는 {E(x["addr"], False)} 일대의 대략적인 위치예요. 정확한 위치는 상담 시 안내해 드립니다.'

def steps_html(x):
    st = x.get('steps')
    if not st: return ''
    n = len(st)
    lis = ''.join(f'<li{" class=last" if i == n else ""}><em>{i}</em><b>{E(a, False)}</b><span>{E(b, False)}</span></li>'
                  for i, (a, b) in enumerate(st, 1))
    return f'<h2 class="sh">진행 순서</h2><ol class="steps">{lis}</ol>'

def fund_html(x):
    f = x.get('fund')
    if not f: return ''
    trs = ''.join(f'<tr><td>{E(a, False)}</td><td>{E(b, False)}</td></tr>' for a, b in f['rows'])
    tot = f.get('total')
    if tot: trs += f'<tr class="tot"><td>{E(tot[0], False)}</td><td>{E(tot[1], False)}</td></tr>'
    note = f'<p class="fine">{E(f["note"], False)}</p>' if f.get('note') else ''
    return f'<h2 class="sh">{E(f.get("title", "자금 계획"), False)}</h2><div class="ovw"><table class="fund"><tbody>{trs}</tbody></table></div>{note}'

DEFAULT_NOTE = ('상담 안내', '정확한 위치와 현장 방문은 전화로 예약해 주세요. 공장등록, 전기 용량, 진입로처럼 세부 조건은 확인 후 정확하게 안내해 드립니다.')

def notes_html(x):
    parts = []
    if x.get('notes'):
        for h, p in x['notes']:
            parts.append(f'<div class="note"><h4>{E(h, False)}</h4><p>{E(p, False)}</p></div>')
    else:
        bs = x['pt'] if 'pt' in x else bullets(x.get('desc', ''))[:6]
        if bs:
            parts.append('<div class="note"><h4>매물 포인트</h4><ul class="pt">' + ''.join(f'<li>{E(b, False)}</li>' for b in bs) + '</ul></div>')
        parts.append(f'<div class="note"><h4>{DEFAULT_NOTE[0]}</h4><p>{DEFAULT_NOTE[1]}</p></div>')
    return f'    <h2 class="sh">참고 사항</h2>\n    <div class="notes">{"".join(parts)}</div>'

def keys_html(x):
    k = x.get('keys')
    if not k: return ''
    return '<div class="keys">' + ''.join(
        f'<div class="kb {E(c)}"><small>{E(a, False)}</small><b>{E(b, False)}</b><span>{E(s, False)}</span></div>' for a, b, s, c in k) + '</div>'

def badges_html(x):
    b = ([x['status']] if x.get('status') else []) + list(x.get('badges') or [])
    if not b: return ''
    return '<div class="bdgs">' + ''.join(f'<span class="bdg{" hot" if t == "급매" else ""}">{E(t, False)}</span>' for t in b) + '</div>'

# 가격 비교
def ppy(y):
    return y['pnum'] / y['land_py']

def compare_html(x, L):
    if x['deal'] != '매매' or x['cat'] not in ('토지', '공장·창고') or not x.get('land_py') or not x.get('pnum'):
        return ''
    P = [y for y in L if y is not x and y['cat'] == x['cat'] and y['deal'] == '매매' and y.get('land_py') and y.get('pnum')]
    toks, city, gu, eup, dong, ri = addr_parts(x['addr'])
    groups = []
    if gu and eup: groups.append((f'{gu} {eup}', [y for y in P if gu in y['addr'].split() and eup in y['addr'].split()]))
    if gu: groups.append((gu, [y for y in P if gu in y['addr'].split()]))
    groups.append((x['region'], [y for y in P if y['region'] == x['region']]))
    if x['region'] == '기타':
        groups = groups[:-1]
    sel = next(((n, g) for n, g in groups if len(g) >= 4), None)
    if not sel: return ''
    gname, peers = sel
    me = ppy(x)
    vals = sorted(ppy(y) for y in peers)
    med = statistics.median(vals)
    lo, hi = min(vals[0], me), max(vals[-1], me)
    n = len(peers) + 1
    higher = sum(1 for v in vals if v >= me); lower = sum(1 for v in vals if v < me)
    if higher + 1 <= lower + 1:
        rank = '가장 높음' if higher == 0 else f'{higher + 1}번째로 높음'
    else:
        rank = '가장 낮음' if lower == 0 else f'{lower + 1}번째로 낮음'
    pct = round(abs(me / med - 1) * 100)
    word = '높아요' if me > med else '낮아요'
    catname = '토지' if x['cat'] == '토지' else '공장(대지 기준)'
    span = (hi - lo) or 1
    pos = lambda v: 4 + (min(max(v, lo), hi) - lo) / span * 92
    strip = ''.join(f'<i style="left:{pos(v):.1f}%"></i>' for v in vals)
    strip += f'<i class="m" style="left:{pos(med):.1f}%"></i><i class="x" style="left:{pos(me):.1f}%"><em>이 매물 {round(me)}</em></i>'
    strip += f'<span class="l">{round(lo)}</span><span class="r">{round(hi)}만원/평</span>'
    near = sorted(peers, key=lambda y: abs(ppy(y) - me))[:6]
    rows = [(ppy(y), f'<tr class=""><td><a href="../{y["id"]}/">{E(compare_label(y["addr"]), False)}</a></td><td>{int(y["land_py"]):,}평</td><td>{E(y["price"], False)}</td><td><b>{round(ppy(y))}</b></td></tr>') for y in near]
    rows.append((me, f'<tr class="me"><td>이 매물</td><td>{int(x["land_py"]):,}평</td><td>{E(x["price"], False)}</td><td><b>{round(me)}</b></td></tr>'))
    rows.sort(key=lambda r: r[0])
    return (f'<section class="card" id="compare"><h3>비슷한 {catname} 매물과 가격 비교</h3>\n'
            f'<div class="hl"><b>{n}곳 중 {rank}</b><p>{gname}의 {catname} 매매 매물 {len(peers)}곳과 대지 평당가를 비교했어요. 가운데 값보다 {pct}% {word}.</p></div>\n'
            f'<div class="stats"><div class="me"><small>이 매물</small><b>평당 {round(me)}만원</b><span>{E(x["price"], False)} · 대지 {int(x["land_py"]):,}평</span></div>'
            f'<div><small>비교 매물 가운데 값</small><b>평당 {round(med)}만원</b><span>비교 {len(peers)}곳의 중간 금액</span></div>'
            f'<div><small>비교 매물 범위</small><b>{round(vals[0])}~{round(vals[-1])}만원</b><span>가장 낮은 곳 ~ 가장 높은 곳</span></div></div>\n'
            f'<div class="strip" aria-hidden="true">{strip}</div>\n'
            f'<div class="tw"><table class="tb"><thead><tr><th>위치</th><th>대지</th><th>매매가</th><th>평당(만원)</th></tr></thead><tbody>{"".join(r[1] for r in rows)}</tbody></table></div>\n'
            '<p class="fine">· 평당가 = 매매가 ÷ 대지 면적. 비교 매물은 즐거운부동산중개사무소에 등록된 매매 <b>희망가(호가)</b>이며 실제 거래 금액과 다를 수 있어요.<br>'
            '· 도로·지목·모양·인허가 조건이 매물마다 달라서 같은 조건의 비교는 아니에요. 이 매물의 가격대를 가늠하는 참고용으로 봐 주세요.</p></section>')

def stamp_tax(p):
    if p >= 100000: return 35
    if p >= 10000: return 15
    if p >= 5000: return 7
    if p >= 3000: return 4
    if p >= 1000: return 2
    return 0

def cost_html(x):
    if x['deal'] != '매매' or x['cat'] == '주거·건물' or not x.get('pnum') or x.get('fund'):
        return ''
    p = x['pnum']
    tax_raw, fee_raw = p * 46 / 1000, p * 0.009 * 1.1
    tax, fee, st = round(tax_raw), round(fee_raw), stamp_tax(p)
    total = round(p + tax_raw + fee_raw + st); extra = total - p
    return (f'<section class="card" id="cost"><h3>사실 때 드는 돈 (예상)</h3>\n'
            f'<div class="hl"><b>합계 약 {man(total)}</b><p>매매가 {E(x["price"], False)} + 세금·보수 약 <b>{man(extra)}</b> (매매가의 {(tax_raw + fee_raw + st) / p * 100:.1f}%)</p></div>\n'
            '<div class="tw"><table class="tb"><thead><tr><th>항목</th><th>금액</th><th>설명</th></tr></thead><tbody>\n'
            f'<tr><td>매매대금</td><td><b>{E(x["price"], False)}</b></td><td></td></tr>\n'
            f'<tr><td>취득세 등</td><td><b>{man(tax)}</b></td><td>취득세 4% + 지방교육세 0.4% + 농어촌특별세 0.2%</td></tr>\n'
            f'<tr><td>중개보수 (부가세 포함, 최대)</td><td><b>{man(fee)}</b></td><td>상한 0.9% 이내에서 협의</td></tr>\n'
            f'<tr><td>인지세</td><td><b>{man(st)}</b></td><td>계약서 금액 구간별</td></tr>\n'
            f'<tr class="me"><td>합계</td><td><b>약 {man(total)}</b></td><td></td></tr></tbody></table></div>\n'
            '<p class="fine">· 농지(전·답)는 취득세율이 다르고(약 3.4%), 건물이 있는 경우 건물분 부가가치세가 따로 붙을 수 있어요.<br>'
            '· 국민주택채권 할인 비용, 법무사 보수 등 등기 비용은 별도예요. 모든 금액은 추정치이며 세금은 세무사 확인 사항입니다. 계약 시점에 다시 계산해 드려요.</p></section>')

# ---------- 토지 정보·주변 시설 (공공자료 조회 결과, 지번·원 단위 공시지가는 넣지 않음) ----------
def land_html(x):
    d = x.get('land')
    if not d: return ''
    cells = ''.join(f'<div><span>{E(a, False)}</span><b>{E(b, False)}</b></div>' for a, b in d['rows'])
    top = ''
    if d.get('price'):
        top = (f'<div class="lp"><small>개별공시지가 ({E(d["year"], False)}년)</small><b>평당 약 {int(d["price"]):,}만원</b>'
               '<span>세금 계산 등에 쓰는 기준 가격으로, 실제 거래 가격과는 다릅니다.</span></div>')
    ys = d.get('years') or []
    if len(ys) > 1:
        hi = max(v for _, v in ys)
        top += '<div class="ly">' + ''.join(f'<div><b>{int(v)}</b><i style="height:{v / hi * 90:.0f}px"></i><span>{y}</span></div>' for y, v in ys) + '</div><p class="fine">연도별 개별공시지가 (만원/평)</p>'
    zones = ''.join(f'<li>{E(z, False)}</li>' for z in d.get('zones', []))
    zones = f'<h4>지역·지구</h4><ul class="lz">{zones}</ul>' if zones else ''
    return (f'<section class="card" id="land"><h3>토지 정보</h3>{top}<div class="info">{cells}</div>{zones}'
            f'<p class="fine">· 자료: 국토교통부 공공자료 ({E(d["asof"], False)} 조회). 인허가와 계약 전에는 토지이용계획확인서와 토지대장으로 다시 확인해 드립니다.</p></section>')

def near_html(x):
    ns = x.get('near')
    if not ns: return ''
    items = ''.join(f'<div><small>{E(a, False)}</small><b>{E(b, False)}</b><span>{E(c, False)}</span></div>' for a, b, c in ns)
    return f'<h4 class="nh">주변 시설</h4><div class="near">{items}</div><p class="fine">· 매물에서 가장 가까운 곳까지의 직선거리입니다. 자료: 카카오맵</p>'

def others_html(x, L):
    oth = sorted([y for y in L if y is not x and y['cat'] == x['cat']], key=lambda y: y['id'], reverse=True)[:6]
    items = ''.join(f'<a href="../{y["id"]}/"><small>{E(others_label(y["addr"]), False)}</small><p>{E(y["title"][:40], False)}</p><b>{E(y["price"], False)}</b></a>' for y in oth)
    return f'<section class="card" id="others"><h3>다른 {x["cat"]} 매물</h3><div class="others">{items}</div></section>'

def meta_desc(x):
    flat = re.sub(r'\s+', ' ', x.get('desc', '')).strip()
    s = f"{x['addr']} {x['kind']} {x['deal']} {x['price']}, {x['area']}. {flat}"
    return (s[:150].rstrip() + '…') if len(s) > 150 else s

# ---------- 페이지 ----------
def page(x, L):
    no = x['no']; lid = x['id']
    url = f'{SITE}/listing/{lid}/'
    seo, label = seo_bits(x)
    tags = x.get('tags') or make_tags(x)
    desc = meta_desc(x)
    img = f'{SITE}/img/listings/{no}/1.jpg' if x.get('photo') else f'{SITE}/img/hero.jpg'
    img_alt = f"{label} {x['deal']} - {x['title']}" if x.get('photo') else '즐거운부동산중개사무소'
    ld = {"@context": "https://schema.org", "@type": "RealEstateListing"}
    if x.get('photo'): ld["image"] = img
    ld.update({"name": x['title'], "url": url, "datePosted": x['date'], "description": desc,
               "offers": {"@type": "Offer", "description": x['price']},
               "provider": {"@type": "RealEstateAgent", "name": "즐거운부동산중개사무소", "telephone": TEL, "address": OFFICE_ADDR}})
    py = py_of(x)
    dtag = x['kind'].replace('/', '·') + ' ' + x['deal'] + (f' · {py:,}평' if py else '')
    zone = row(x, '용도지역')
    dsub = E(x['addr'], False) + (f' · {E(zone, False)}' if zone else '')
    d8 = x['date'].replace('-', '.')
    comp = compare_html(x, L); cost = cost_html(x)
    tabs = ''.join(t for t in [('<a href="#land">토지 정보</a>' if x.get('land') else ''), ('<a href="#compare">가격 비교</a>' if comp else ''), ('<a href="#cost">사실 때 드는 돈</a>' if cost else ''),
                               '<a href="#loc">위치</a>', '<a href="#others">다른 매물</a>'])
    stag = ''.join(f'<a href="../../?q={E(t)}#listings">#{E(t, False)}</a>' for t in tags)
    deal_cls = 'r' if x['deal'] == '임대' else 'd'
    zone_fact = f'<div><span style="color:var(--soft)">용도지역</span><br>{E(zone, False)}</div>' if zone else ''
    T = f"[매물번호 {no}] {x['title']}"
    out = []
    out.append('<!DOCTYPE html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
               '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
               f'<title>{E(seo, False)} | 즐거운부동산중개사무소</title>\n'
               f'<meta name="keywords" content="{E(",".join(tags))}">\n'
               f'<meta name="description" content="{E(desc)}">\n'
               f'<link rel="canonical" href="{url}">\n'
               '<meta property="og:type" content="article">\n<meta property="og:site_name" content="즐거운부동산-천안아산 공장토지 전문">\n'
               f'<meta property="og:title" content="{E(seo)}">\n<meta property="og:description" content="{E(desc)}">\n'
               f'<meta property="og:url" content="{url}">\n<meta property="og:image" content="{img}">\n'
               f'<meta property="og:image:alt" content="{E(img_alt)}">\n')
    out.append(tpl('head_static.html'))
    out.append(f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n</head>\n')
    out.append(f'<body class="{BODY_CLASS.get(x["cat"], "c-fac")}">\n')
    out.append(tpl('top.html'))
    out.append(f'<main>\n  <div class="crumb"><a href="../../">홈</a> › <a href="../../?cat={x["cat"]}#listings">{x["cat"]}</a> › 매물번호 {no}</div>\n'
               '  <article class="doc">\n'
               f'    {badges_html(x)}<div class="dtag">{E(dtag, False)}</div>\n'
               f'    <h1>{E(x["title"], False)}</h1>\n'
               f'    <div class="dsub"><span>{dsub}</span><span class="dd">매물번호 {no} · 등록일 {d8}</span></div>\n'
               f'    {keys_html(x)}\n'
               '    <div class="dtop">\n'
               f'      {gallery(x)}\n{cond_box(x)}\n    </div>\n'
               f'    <h2 class="sh" id="info">물건 개요</h2>\n    {overview(x)}\n'
               f'    {floors_html(x)}\n    {p2_html(x)}\n    {steps_html(x)}\n    {fund_html(x)}\n'
               f'{notes_html(x)}\n'
               f'    <h2 class="sh" id="desc">상세 설명</h2>\n    <div class="desc dbox">{E(x.get("desc", ""))}</div>\n'
               f'    <h2 class="sh" id="tags">검색 태그</h2>\n    <div class="stags">{stag}</div>\n'
               '    <div class="dfoot"><div><b>즐거운부동산중개사무소</b> · 대표공인중개사 지혜원<br><span>천안시 서북구 성환읍 왕지1길 237, 103호 · 등록번호 44133-2025-00115</span></div><a href="tel:01048990052">☎ 010-4899-0052</a></div>\n'
               '  </article>\n'
               f'  <nav class="tabs">{tabs}</nav>\n  {land_html(x)}{comp}\n  {cost}\n'
               f'  <section class="card" id="loc"><h3>위치</h3><div id="kmap" data-addr="{E(x["addr"])}"{geo_attr(x)}></div><p class="mapnote">{map_note(x)}</p>{near_html(x)}</section>\n'
               f'  {others_html(x, L)}\n</main>\n')
    out.append('<aside class="rside">\n  <div class="box rcard">\n'
               f'    <div class="tags" style="margin:0"><span class="tag {deal_cls}">{x["deal"]}</span><span class="tag">{x["cat"]}</span><span class="tag g">{no}</span></div>\n'
               f'    <div class="t">{E(x["title"], False)}</div>\n'
               f'    <div class="p"><i class="{"r" if x["deal"] == "임대" else ""}">{x["deal"]}</i>{E(x["price"], False)}</div>\n'
               f'    <div class="l">{E(x["addr"], False)}</div>\n'
               f'    <div class="facts"><div><span style="color:var(--soft)">매물 종류</span><br>{E(x["kind"], False)}</div><div><span style="color:var(--soft)">면적</span><br>{E(x["area"], False)}</div>{zone_fact}<div><span style="color:var(--soft)">등록일</span><br>{x["date"]}</div></div>\n    ')
    out.append(tpl('rside_tail.html'))
    out.append(tpl('foot.html'))
    out.append(f'<div class="mbar"><a href="sms:01048990052?body={E(T)} 문의드립니다.">문자 문의</a><a class="c" href="tel:01048990052">전화 문의</a></div>\n')
    out.append(tpl('script.html').replace('{{T}}', T.replace('\\', '\\\\').replace('"', '\\"')))
    return ''.join(out)

# ---------- 사이트맵·RSS ----------
def sitemap(L):
    today = datetime.date.today().isoformat()
    u = [f'  <url><loc>{SITE}/</loc><lastmod>{today}</lastmod></url>']
    u += [f'  <url><loc>{SITE}/listing/{x["id"]}/</loc><lastmod>{x["date"]}</lastmod></url>' for x in L]
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(u) + '\n</urlset>\n'

def rss(L):
    e = lambda s: html.escape(str(s), quote=False)
    items = []
    for x in sorted(L, key=lambda x: x['id'], reverse=True)[:50]:
        u = f"{SITE}/listing/{x['id']}/"
        d = datetime.datetime.strptime(str(x['id']), '%Y%m%d%H%M%S').strftime('%a, %d %b %Y %H:%M:%S +0900')
        dsc = f"{x['addr']} {x['kind']} {x['deal']} {x['price']}, {x['area']}. " + x.get('desc', '').split('\n\n즐거운부동산중개사무소')[0][:300]
        img = f'<enclosure url="{SITE}/img/listings/{x["no"]}/1.jpg" type="image/jpeg"/>' if x.get('photo') else ''
        cats = ''.join(f'<category>{e(t)}</category>' for t in (x.get('tags') or [])[:6])
        items.append(f'<item><title>{e(x["title"])}</title><link>{u}</link><guid>{u}</guid><pubDate>{d}</pubDate><description>{e(dsc)}</description>{cats}{img}</item>')
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%a, %d %b %Y %H:%M:%S +0900')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>즐거운부동산중개사무소 매물</title>'
            f'<link>{SITE}/</link><description>천안·아산 공장·토지·상가 매물 — 즐거운부동산중개사무소 (대표 공인중개사 지혜원)</description>'
            f'<language>ko</language><lastBuildDate>{now}</lastBuildDate>\n' + '\n'.join(items) + '\n</channel></rss>\n')

def all_list(L):
    lis = ''.join(f'<li><a href="listing/{x["id"]}/">{E(x["title"], False)}</a> · {E(x["addr"], False)} · {E(x["price"], False)}</li>'
                  for x in sorted(L, key=lambda x: x['id'], reverse=True))
    return f'<details class="all"><summary>전체 매물 목록 ({len(L)}건)</summary><ul>{lis}</ul></details>'

PRIVATE_KEYS = ('jibun', 'lot', 'owner', 'contact', 'memo', 'private', 'ledgerId')

def main():
    check = '--check' in sys.argv
    L = json.load(open(os.path.join(ROOT, 'listings.json'), encoding='utf-8'))
    for x in L:
        bad = [k for k in PRIVATE_KEYS if k in x]
        if bad:
            sys.exit(f'중단: 매물 {x.get("no")} 에 비공개 항목 {bad} 이 들어 있어요. listings.json 은 공개 파일입니다.')
        if not x.get('tags'): x['tags'] = make_tags(x)
    changed = 0
    ids = set()
    for x in L:
        ids.add(str(x['id']))
        p = os.path.join(ROOT, 'listing', str(x['id']), 'index.html')
        new = page(x, L)
        old = open(p, encoding='utf-8').read() if os.path.exists(p) else None
        if new != old:
            changed += 1
            if not check:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, 'w', encoding='utf-8').write(new)
    stale = [d for d in os.listdir(os.path.join(ROOT, 'listing')) if d not in ids]
    if check:
        print(f'바뀔 페이지 {changed}개, 목록에 없는 페이지 {len(stale)}개: {stale}')
        return
    for d in stale:  # 목록에서 빠진 매물 페이지 삭제
        import shutil; shutil.rmtree(os.path.join(ROOT, 'listing', d))
    json.dump(L, open(os.path.join(ROOT, 'listings.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(sitemap(L))
    open(os.path.join(ROOT, 'rss.xml'), 'w', encoding='utf-8').write(rss(L))
    idx = os.path.join(ROOT, 'index.html'); s = open(idx, encoding='utf-8').read()
    s2 = re.sub(r'매물 \d+건', f'매물 {len(L)}건', s)
    s2 = re.sub(r'<!-- all -->.*?<!-- /all -->', lambda m: '<!-- all -->\n    ' + all_list(L) + '\n    <!-- /all -->', s2, count=1, flags=re.S)
    if s2 != s: open(idx, 'w', encoding='utf-8').write(s2)
    print(f'완료: 매물 {len(L)}건, 페이지 {changed}개 갱신, 삭제 {len(stale)}개')

if __name__ == '__main__':
    main()
