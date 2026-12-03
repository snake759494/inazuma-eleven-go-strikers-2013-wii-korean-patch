"""필살기 발동 자막 생성기 v2 (brlyt 배치 기반).
글자 조각을 화면 좌표로 묶어 한글 음절을 고르게 재배치하고, 장식 그림은 원본 그대로 둔다.
work/cap/names.json -> work/cap/out/<archive>_<index>.bin     mkcap2.py [key...]
"""
import sys, os, re, json, struct, math
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from multiprocessing import Pool
import s13, tpl, tex0, caplyt
os.chdir(s13.ROOT)
FONT = 'NanumSquareNeo-eHv.ttf'
SS = 2
CAT = re.compile(r'(?:^|_|\d)(bg|btm|top|all|shadow)(?:_?\d+|[A-Z])?$')
# 글자가 아닌 장식 텍스처(원본 유지)
DECO = {
 'scn_288': r'00[234]bg', 'scn_309': r'bg$', 'scn_316': r'bg$', 'scn_326': r'btm|bg', 'scn_341': r'bg[A-E]$',
 'scn_355': r'003bg', 'scn_357': r'bg$|009L', 'scn_358': r'bg\d', 'scn_372': r'bg\d', 'scn_374': r'btm', 'scn_378': r'bg$',
 'scn_389': r'bg$', 'scn_403': r'bg$', 'scn_429': r'bg$', 'scn_430': r'bg$', 'scn_435': r'bg$', 'scn_436': r'bg$', 'scn_440': r'bg$',
 'scn_sh_226': r'bg$', 'scn_sh_227': r'003bg', 'scn_sh_230': r'bg$', 'scn_sh_239': r'btm', 'scn_sh_244': r'bg$',
 'scn_sh_278': r'btm', 'scn_sh_282': r'bg$', 'scn_sh_292': r'bg_', 'scn_sh_293': r'bg$', 'scn_sh_294': r'bg$',
 'scn_sh_323': r'bg$', 'scn_sh_327': r'bg_01|top', 'scn_sh_339': r'bg[AB]', 'scn_sh_354': r'bg$', 'scn_sh_361': r'bg$|top$',
 'scn_sh_376': r'bg$|top_', 'scn_sh_378': r'bg$', 'scn_sh_407': r'btm', 'scn_sh_445': r'bg$|img$', 'scn_sh_443': r'003C|004L|005R|white',
}

# 자동 추출 색이 어울리지 않는 자막: (테두리색, 글자색)
STY = {
 'scn_sh_285': ((200, 90, 40), (255, 255, 255)), 'scn_sh_280': ((60, 170, 220), (255, 255, 255)), 'scn_445': ((150, 70, 0), (255, 190, 40)),
 'scn_sh_355': ((0, 0, 0), (242, 242, 242)), 'scn_sh_321': ((150, 40, 10), (255, 235, 220)), 'scn_sh_426': ((15, 25, 50), (130, 175, 235)),
 'scn_sh_386': ((255, 250, 225), (225, 75, 0)), 'scn_sh_434': ((20, 25, 80), (255, 130, 70)), 'scn_sh_439': ((50, 30, 0), (250, 205, 70)),
 'scn_293': ((50, 35, 20), (235, 205, 140)), 'scn_307': ((60, 25, 10), (235, 190, 150)), 'scn_sh_279': ((10, 40, 30), (70, 215, 150)),
 'scn_425': ((255, 235, 225), (150, 10, 10)), 'scn_sh_370': ((15, 45, 45), (150, 205, 190)), 'scn_sh_245': ((10, 20, 70), (140, 180, 255)),
 'scn_sh_447': ((30, 0, 20), (255, 90, 110)), 'scn_sh_423': ((255, 255, 255), (200, 20, 90)), 'scn_sh_377': ((40, 0, 40), (240, 150, 225)),
 'scn_401': ((35, 10, 60), (190, 130, 225)), 'scn_sh_244': ((45, 20, 80), (215, 210, 230)), 'scn_326': ((10, 30, 20), (60, 225, 120)),
}
NOSPLIT = {'scn_sh_386'}
KO = {'scn_436': '갓 핸드'}      # 'V'는 장식 그림에 들어 있음


class Piece:
    pass


def style(im):
    """(edge colour, fill gradient[8] or None, outline width)"""
    a = np.array(im.convert('RGBA')).astype(int)
    m = (a[..., 3] > 128).astype('uint8')
    if m.sum() < 20:
        return (0, 0, 0), None, 0
    D = cv2.distanceTransform(cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT), cv2.DIST_L2, 5)[1:-1, 1:-1]
    rgb = a[..., :3]
    edge = np.median(rgb[(D > 0) & (D <= 2.2)], axis=0)
    far = (np.abs(rgb - edge).sum(-1) > 110) & (m > 0)
    if far.sum() < 0.1 * m.sum():
        return tuple(int(x) for x in np.median(rgb[m > 0], axis=0)), None, 0
    # 가장 안쪽(굵은 획 중심) 색을 글자색으로
    th = np.percentile(D[far], 45)
    core = far & (D >= th)
    ys = np.where(core)[0]; y0, y1 = ys.min(), ys.max() + 1
    g = []
    allc = np.median(rgb[core], axis=0)
    for k in range(8):
        r0, r1 = y0 + (y1 - y0) * k // 8, y0 + (y1 - y0) * (k + 1) // 8
        c = core[r0:r1]
        g.append(np.median(rgb[r0:r1][c], axis=0) if c.sum() > 12 else allc)
    g = np.array(g)
    near = far & (cv2.erode(far.astype('uint8'), np.ones((3, 3))) == 0)
    ow = float(np.clip(np.median(D[near]), 2, 8))
    return tuple(int(x) for x in edge), g, ow


def glyph(ch, size):
    f = ImageFont.truetype(FONT, int(size * SS))
    w = int(size * SS * 1.6); im = Image.new('L', (w, w), 0)
    ImageDraw.Draw(im).text((w * 0.22, w * 0.12), ch, font=f, fill=255)
    sh = 0.16
    im = im.transform((w, w), Image.AFFINE, (1, sh, -sh * w / 2, 0, 1, 0), Image.BICUBIC)
    return im, f.getlength(ch) / SS


def arrange(text, pts, box, hmed):
    """글자 배치: [(ch, cx, cy)], size (화면 px)"""
    x0, y0, x1, y1 = box
    W, H = x1 - x0, y1 - y0
    f = ImageFont.truetype(FONT, 100)
    adv = [f.getlength(c) / 100 * (0.6 if c == ' ' else 0.97) for c in text]
    tot = sum(adv)
    tilt = np.zeros(3)
    xs, ys = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
    mono = len(pts) > 2 and (np.diff(xs) > 0).mean() > 0.85
    if mono:
        tilt = np.polyfit((xs - (x0 + x1) / 2) / max(W, 1), ys, 2 if len(pts) > 3 else 1)
        tilt = np.pad(tilt, (3 - len(tilt), 0))
    TW = min(620, max(W, math.hypot(W, H * 0.8)) * 0.97)
    TW = max(TW, min(330, tot * 62))
    size = min(TW / tot, hmed * 1.12, 104)
    size = max(size, min(44, 620 / tot))
    L = tot * size
    cx0 = (x0 + x1) / 2 - L / 2
    cx0 = min(max(cx0, 430 - 310), 430 + 310 - L) if L < 620 else 430 - L / 2
    amp = 0.6
    out = []; x = cx0; n = len(text)
    ym = (y0 + y1) / 2
    prof = []
    for c, a in zip(text, adv):
        u = ((x + a * size / 2) - (cx0 + L / 2)) / max(L, 1)
        prof.append(tilt[0] * u * u + tilt[1] * u); x += a * size
    prof = np.array(prof) * amp
    if len(prof) > 1:
        mx = np.abs(np.diff(prof)).max()
        if mx > size * 0.3: prof *= size * 0.3 / mx
    prof -= (prof.max() + prof.min()) / 2
    x = cx0
    for c, a, p in zip(text, adv, prof):
        if c != ' ': out.append((c, x + a * size / 2, ym + p))
        x += a * size
    return out, size


def paint(gl, size, edge, fill, ow, grow, white=False):
    """glyph 목록 -> (RGBA 화면 해상도 배열, x0, y0)"""
    pad = int(ow + grow + 4)
    X0 = int(min(g[1] for g in gl) - size * 0.8 - pad); X1 = int(max(g[1] for g in gl) + size * 0.8 + pad)
    Y0 = int(min(g[2] for g in gl) - size * 0.8 - pad); Y1 = int(max(g[2] for g in gl) + size * 0.8 + pad)
    w, h = (X1 - X0) * SS, (Y1 - Y0) * SS
    M = np.zeros((h, w), 'uint8'); col = np.zeros((h, w, 3)); F = fill
    for ch, cx, cy in gl:
        g, _ = glyph(ch, size); b = g.getbbox()
        if not b: continue
        # 세로는 한글 기준 중앙으로 통일
        ref = glyph('를', size)[0].getbbox()
        gx = int((cx - X0) * SS - (b[0] + b[2]) / 2); gy = int((cy - Y0) * SS - (ref[1] + ref[3]) / 2)
        arr = np.array(g)[b[1]:b[3], b[0]:b[2]]
        yy, xx = gy + b[1], gx + b[0]
        sub = M[yy:yy + arr.shape[0], xx:xx + arr.shape[1]]
        np.maximum(sub, arr[:sub.shape[0], :sub.shape[1]], out=sub)
        if F is not None:
            t = np.linspace(0, 7, ref[3] - ref[1]); grad = np.stack([np.interp(t, range(8), F[:, k]) for k in range(3)], 1)
            y0 = gy + ref[1]; pre = max(0, y0 - 8); post = min(h, y0 + len(grad) + 8)
            idx = np.clip(np.arange(pre, post) - y0, 0, len(grad) - 1)
            hw = int(size * SS * 0.6); a0 = max(0, int((cx - X0) * SS) - hw)
            col[pre:post, a0:int((cx - X0) * SS) + hw] = grad[idx][:, None]
    r = (ow + grow) * SS
    if r >= 1:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(r) * 2 + 1,) * 2)
        O = cv2.dilate(M, k)
    else: O = M
    rgb = np.zeros((h, w, 3)) + np.array(edge)
    if white:
        k = int(ow * SS * 0.6) * 2 + 1
        wm = cv2.dilate(M, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))[..., None] / 255.
        rgb = rgb * (1 - wm) + 250 * wm
    if F is not None:
        a = (M / 255.)[..., None]; rgb = rgb * (1 - a) + col * a
    al = O.astype(float)[..., None]
    out = np.concatenate([rgb * al / 255, al], 2).astype('float32')
    ys, xs = np.where(O > 8)
    q = lambda v, d: (v // SS) * SS if d else -(-v // SS) * SS
    a0, a1, b0, b1 = q(ys.min(), 1), q(ys.max() + 1, 0), q(xs.min(), 1), q(xs.max() + 1, 0)
    return out[a0:a1, b0:b1], X0 + b0 / SS, Y0 + a0 / SS


def resize(pm, w, h):
    o = cv2.resize(pm, (w, h), interpolation=cv2.INTER_AREA)
    a = o[..., 3:4]
    rgb = np.where(a > 0, o[..., :3] * 255 / np.maximum(a, 1e-3), 0)
    r = np.concatenate([rgb, a], 2).clip(0, 255).round().astype('uint8')
    r[r[..., 3] == 0] = 0
    return Image.fromarray(r, 'RGBA')


def enc_i(d, t, img):
    from mkcap import enc_gray
    return bytearray(enc_gray(bytes(d), t, img))


def put_tex(d, o, im):
    """im 크기로 텍스처를 바꿔 쓴다(원래 데이터 영역 안)."""
    t = tpl.tpl_images(bytes(d), o)[0]
    tab = struct.unpack_from('>I', d, o + 8)[0]; ih = o + struct.unpack_from('>I', d, o + tab)[0]
    bw, bh, bpp = tex0.BLK[t['fmt']]
    cap = cap_bytes(t)
    d[t['data']:t['data'] + cap] = bytes(cap)
    struct.pack_into('>HH', d, ih, im.height, im.width)
    t['w'], t['h'] = im.size
    if t['fmt'] in (5, 6, 14): return bytearray(tex0.encode_into(bytes(d), t, im))
    if t['fmt'] == 9: return bytearray(tex0.encode_ci8(d, t, im))
    return enc_i(d, t, im)


BPP = {9: 8, 0: 4, 1: 8, 2: 8, 3: 16, 4: 16, 5: 16, 6: 32, 14: 4}


def cap_bytes(t, w=None, h=None):
    bw, bh = tex0.BLK[t['fmt']][:2]; w = w or t['w']; h = h or t['h']
    return -(-w // bw) * bw * (-(-h // bh) * bh) * BPP[t['fmt']] // 8


def seals(d0, ko):
    """네 귀퉁이 도장: 글자만 지우고 한 음절씩"""
    d = bytearray(d0); n = 0
    for fn, o, s_, e in tpl.u8_list(d0):
        m = re.search(r'_00(\d)[a-z]+\.tpl$', fn)
        if not m: continue
        t = tpl.tpl_images(d0, o)[0]; a = np.array(tex0.decode(d0, t).convert('RGBA'))
        m_ = a[..., 3] > 128; rgb = a[..., :3].astype(int)
        red = np.median(rgb[m_ & (rgb[..., 0] - rgb[..., 1] > 90)], axis=0).astype(int)
        ys, xs = np.where(m_); y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
        inner = np.zeros_like(m_); inner[y0 + 5:y1 - 5, x0 + 5:x1 - 5] = True
        a[inner] = [*red, 255]
        im = Image.fromarray(a, 'RGBA'); f = ImageFont.truetype(FONT, int((x1 - x0) * .7))
        ImageDraw.Draw(im).text(((x0 + x1) / 2, (y0 + y1) / 2), ko[int(m.group(1)) - 1], font=f, fill=(255, 250, 245, 255), anchor='mm')
        d = put_tex(d, o, im)
    return bytes(d), {}


def process(key, d0, ko):
    if key == 'scn_449': return seals(d0, ko)
    d = bytearray(d0)
    L = tpl.u8_list(d0)
    T = {fn: o for fn, o, s, e in L if fn.endswith('.tpl')}
    done = {}
    for lf, lo, ls, _ in L:
        if not lf.endswith('.brlyt'): continue
        tex, mats, panes = caplyt.parse_lyt(d0[lo:lo + ls])
        P = []; move = {}
        fr, an = caplyt.get_anm(d0, lf); hf = caplyt.hold(fr, an, panes)
        for p in panes:
            v = p['v']
            for i in (6, 7):
                if (p['name'], 'RLPA', 0, i) in an: v[i] = caplyt.val(an[(p['name'], 'RLPA', 0, i)], hf)
            pm = p['parent']['g'] if p['parent'] else np.array([[1, 0, 430.], [0, -1, 240.], [0, 0, 1]])
            c, s = math.cos(math.radians(v[5])), math.sin(math.radians(v[5]))
            p['g'] = pm @ np.array([[c * v[6], -s * v[7], v[0]], [s * v[6], c * v[7], v[1]], [0, 0, 1]])
            if not p['pic'] or not mats[p['mat']]['tex']: continue
            fn = tex[mats[p['mat']]['tex'][0]]
            if fn not in T or 'num' in fn: continue
            stem = fn[:-4]
            if key in DECO and re.search(DECO[key], stem): continue
            t = tpl.tpl_images(d0, T[fn])[0]
            q = Piece(); q.p, q.fn, q.t, q.pm, q.ord = p, fn, t, pm, len(P)
            q.im = tex0.decode(d0, t).convert('RGBA')
            w, h = v[8], v[9]
            M = p['g'] @ np.array([[1, 0, -w * (p['base'] % 3) / 2], [0, -1, h * (p['base'] // 3) / 2], [0, 0, 1]])
            bb = q.im.getchannel('A').point(lambda x: 255 if x > 60 else 0).getbbox() or (0, 0, t['w'], t['h'])
            c = [M @ np.array([x * w / t['w'], y * h / t['h'], 1]) for x in (bb[0], bb[2]) for y in (bb[1], bb[3])]
            q.box = (min(z[0] for z in c), min(z[1] for z in c), max(z[0] for z in c), max(z[1] for z in c))
            q.cx, q.cy = (q.box[0] + q.box[2]) / 2, (q.box[1] + q.box[3]) / 2
            q.w, q.h = q.box[2] - q.box[0], q.box[3] - q.box[1]
            m = CAT.search(stem)
            q.cat = m.group(1) if m and m.group(1) not in ('top', 'all') else ''
            q.st = style(q.im)
            if key in STY and (q.st[1] is not None or key in NOSPLIT): q.st = (STY[key][0], np.array([STY[key][1]] * 8, float), q.st[2] or 4)
            P.append(q)
        if not P: continue
        # 글자 조각을 (형식, 단색 여부)로 나눠 앞면/그림자 층을 구분
        G = {}
        for q in P:
            if q.cat == '': G.setdefault((q.t['fmt'], q.st[1] is None), []).append(q)
        if len(G) > 1 and key not in NOSPLIT:
            area = lambda qs: sum(q.w * q.h for q in qs)
            amax = max(area(v) for v in G.values())
            big_ = {k: v for k, v in G.items() if area(v) >= 0.45 * amax}
            fk = max(big_, key=lambda k: (not k[1], np.mean([q.ord for q in big_[k]])) if any(not z[1] for z in big_) else np.mean([q.ord for q in big_[k]]))
            if all(k[1] for k in big_): fk = max(big_, key=lambda k: np.mean([q.ord for q in big_[k]]))
            for k, v in big_.items():
                if k != fk:
                    for q in v: q.cat = 'sh%d%d' % k
        cats = {}
        for q in P: cats.setdefault(q.cat, []).append(q)
        main = '' if '' in cats else max(cats, key=lambda c: np.mean([q.ord for q in cats[c]]))
        layers = {}                       # (cat, rank) -> {cluster idx: piece}
        clusters_of = {}
        for c, qs in cats.items():
            cl = []
            for q in sorted(qs, key=lambda q: q.ord):
                for g in cl:
                    r = g[0]; k = 0.3 * min(r.w, r.h, q.w, q.h) + 5
                    if abs(q.cx - r.cx) < k and abs(q.cy - r.cy) < k and 0.6 < q.w / max(r.w, 1) < 1.65 and 0.6 < q.h / max(r.h, 1) < 1.65:
                        g.append(q); break
                else: cl.append([q])
            cl.sort(key=lambda g: g[0].fn)
            clusters_of[c] = cl
            for i, g in enumerate(cl):
                for j, q in enumerate(reversed(g)):      # 0 = 맨 앞
                    layers.setdefault((c, j), {})[i] = q
        front = layers[(main, 0)]
        U = [f(q.box[i] for q in front.values()) for i, f in enumerate((min, min, max, max))]
        uc = ((U[0] + U[2]) / 2, (U[1] + U[3]) / 2)
        if len(front) > 1:
            pts = [(q.cx, q.cy) for _, q in sorted(front.items())]
            hmed = float(np.percentile([q.h for q in front.values()], 65))
        else:
            q = front[0]; a = np.array(q.im)[..., 3] > 100; pts = []
            for k in range(10):
                s_ = a[:, a.shape[1] * k // 10:a.shape[1] * (k + 1) // 10]; ys = np.where(s_)[0]
                if len(ys): pts.append((q.box[0] + q.w * (k + .5) / 10, q.box[1] + ys.mean() * q.p['v'][9] / q.t['h']))
            hmed = q.h * 0.95
        text = KO.get(key, ko)
        if any('num' in f for f in T): text = re.sub(r'[\s0-9０-９]+$', '', ko)
        text = ''.join(chr(ord(c) - 0xFEE0) if '！' <= c <= '～' else c for c in text)
        gl, size = arrange(text, pts, U, hmed)
        n = len(gl)
        fow = float(np.median([q.st[2] for q in front.values()])) if front else 3
        fsil = all(q.st[1] is None for q in front.values())
        fow = 0 if fsil else max(2.5, min(fow, size * 0.085))
        for (c, j), lay in sorted(layers.items(), key=lambda z: z[0] != (main, 0)):
            m = len(clusters_of[c])
            caps = [lay[i].t and cap_bytes(lay[i].t) * 8 / BPP[lay[i].t['fmt']] if i in lay else 0 for i in range(m)]
            best = None
            for K in range(min(n, m), 0, -1):
                pk = sorted(sorted(range(m), key=lambda i: -caps[i])[:K]); tot = sum(caps[i] for i in pk) or 1
                cnt = [1] * K                               # 용량에 비례해 글자 수 배분
                for _ in range(n - K):
                    z = max(range(K), key=lambda z: caps[pk[z]] / (cnt[z] + 1)); cnt[z] += 1
                sc = min(1, min(math.sqrt(caps[pk[z]] / (cnt[z] * (size * 1.15) ** 2)) for z in range(K)))
                if best is None or sc > best[0] + 0.04: best = (sc, pk, cnt)
            chunks = {}; z = 0
            for p_, k_ in zip(best[1], best[2]): chunks[p_] = gl[z:z + k_]; z += k_
            fronty = (c, j) == (main, 0)
            lu = [f(q.box[i] for q in lay.values()) for i, f in enumerate((min, min, max, max))]
            if len(lay) == len(front) and len(lay) > 1:
                dx = np.median([lay[i].cx - front[i].cx for i in lay if i in front] or [0]); dy = np.median([lay[i].cy - front[i].cy for i in lay if i in front] or [0])
                dg = np.median([(lay[i].w - front[i].w) / 2 for i in lay if i in front] or [0])
            else:
                dx, dy = (lu[0] + lu[2]) / 2 - uc[0], (lu[1] + lu[3]) / 2 - uc[1]; dg = 0
            dx, dy = float(np.clip(dx, -5, 5)), float(np.clip(dy, -5, 5)); dg = float(np.clip(dg, 0, 8))
            if fronty: dx = dy = 0
            fills = [q.st for q in lay.values() if q.st[1] is not None]
            big = max(lay.values(), key=lambda q: q.w * q.h)
            for i, q in lay.items():
                o = T[q.fn]; g = chunks.get(i)
                if q.fn in done:
                    if done[q.fn]:
                        r = done[q.fn]; _ = 0
                        move[id(q.p)] = (r[0] + q.cx - r[5], r[1] + q.cy - r[6], r[2], r[3])
                    continue
                if not g:
                    d = put_tex(d, o, Image.new('RGBA', (8, 8))); done[q.fn] = None; continue
                gu = (np.mean([z[1] for z in g]) - gl[0][1]) / max(1, gl[-1][1] - gl[0][1])
                cand = [z for z in lay.values() if z.w * z.h > 900 and z.st[1] is not None]
                near = min(cand, key=lambda z: abs((z.cx - lu[0]) / max(1, lu[2] - lu[0]) - gu)) if cand else q
                big = max(cand or lay.values(), key=lambda z: z.w * z.h)
                st = big.st
                if near.st[1] is not None and big.st[1] is not None:
                    cn, cb = np.median(near.st[1], 0), np.median(big.st[1], 0)
                    if np.abs(cn - cb).sum() >= 170 and cn.max() - cn.min() > 60: st = near.st
                if st[1] is None:
                    sil = big.st[0] if big.st[1] is None else st[0]
                    edge, fill, ow, gr = sil, None, 0, (0 if fronty else fow + (dg if dg > 0 else (2.5 if fsil else 0.5)))
                else:
                    edge, fill, ow, gr = big.st[0] if big.st[1] is not None else st[0], st[1], max(2.5, min(st[2], size * 0.085)), (0 if fronty else dg)
                white = False
                if fill is not None:
                    lum = lambda c: c[0] * .3 + c[1] * .59 + c[2] * .11
                    fl = np.array([lum(c) for c in fill])
                    if (abs(np.median(fl) - lum(edge)) < 75 and fl.min() < 150) or (np.median(fl) < 95 and lum(edge) < 110):
                        white = True; ow = max(ow, 4.5); gr += 0 if not fronty else 0
                pmx, x, y = paint([(a, b + dx, e + dy) for a, b, e in g], size, edge, fill, ow, gr, white)
                W, H = pmx.shape[1] / SS, pmx.shape[0] / SS
                cap = cap_bytes(q.t); bw, bh = tex0.BLK[q.t['fmt']][:2]; k = 1.0
                while True:
                    tw, th = max(4, round(W * k / 2) * 2), max(4, round(H * k / 2) * 2)
                    if cap_bytes(q.t, tw, th) <= cap: break
                    k *= 0.97
                d = put_tex(d, o, resize(pmx, tw, th))
                done[q.fn] = (x, y, W, H, k, q.cx, q.cy)
                move[id(q.p)] = (x, y, W, H)
        place(d, lo, panes, move)
    return bytes(d), {f: v[4] for f, v in done.items() if v}


def place(d, lo, panes, move):
    """글자 pane 은 새 사각형에, 부모가 움직인 나머지 pane 은 원래 화면 위치에 놓는다."""
    for p in panes:
        par = p['parent']
        pm = par['ng'] if par else np.array([[1, 0, 430.], [0, -1, 240.], [0, 0, 1]])
        v = p['v']; o = lo + p['off']
        r = move.get(id(p))
        if r is None and (par is None or np.allclose(par['ng'], par['g'])):
            p['ng'] = p['g']; continue
        A = np.array([[1, 0], [0, -1]]) @ pm[:2, :2]
        ps, ph = math.hypot(A[0, 0], A[1, 0]) or 1, math.hypot(A[0, 1], A[1, 1]) or 1
        sx, sy = v[6] or 1, v[7] or 1
        if r is None:                                          # 장식: 원래 자리 유지
            t = np.linalg.inv(pm) @ p['g'][:, 2]; w, h = v[8], v[9]; rot = v[5]
            base = math.degrees(math.atan2(*(np.array([[1, 0], [0, -1]]) @ p['g'][:2, :2])[::-1, 0]))
            rot = base - math.degrees(math.atan2(A[1, 0], A[0, 0]))
        else:
            x, y, W, H = r
            t = np.linalg.inv(pm) @ np.array([x + W / 2, y + H / 2, 1]); d[o + 9] = 4
            rot = -math.degrees(math.atan2(A[1, 0], A[0, 0])); w, h = W / ps / sx, H / ph / sy
        struct.pack_into('>2f', d, o + 36, t[0], t[1]); struct.pack_into('>f', d, o + 56, rot); struct.pack_into('>2f', d, o + 68, w, h)
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        p['ng'] = pm @ np.array([[c * sx, -s * sy, t[0]], [s * sx, c * sy, t[1]], [0, 0, 1]])


def job(a):
    k, ko = a
    try:
        nd, sc = process(k, caplyt.load(k), ko)
        open('work/cap/out/%s.bin' % k, 'wb').write(nd)
        return k, min(sc.values(), default=1)
    except Exception:
        import traceback; return k, traceback.format_exc()[-400:]


if __name__ == '__main__':
    N = json.load(open('work/cap/names.json', encoding='utf8'))
    ks = sys.argv[1:] or list(N)
    with Pool(10) as p: R = p.map(job, [(k, N[k]['ko']) for k in ks], chunksize=2)
    for k, r in R:
        if isinstance(r, str) or r < 0.5: print(k, r)
    print('done', len(R))
