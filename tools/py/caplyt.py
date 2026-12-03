"""필살기 자막 레이아웃(brlyt+brlan) 렌더러.  caplyt.py out.png frame%|auto key..."""
import sys, os, struct, math
sys.path.insert(0, os.path.dirname(__file__))
import s13, tpl, tex0
import numpy as np
from PIL import Image, ImageDraw
os.chdir(s13.ROOT)
A = {}
cs = lambda b: b.split(b'\0')[0].decode('ascii', 'replace')


def load(key):
    an, i = key.rsplit('_', 1)
    a = A.get(an) or A.setdefault(an, s13.Archive('work/orig/%s.bin' % an))
    return s13.lz_decompress(a.raw(int(i)))


def parse_lyt(b):
    p, n = struct.unpack_from('>HH', b, 12)
    tex, mats, panes, stack, cur = [], [], [], [None], None
    for _ in range(n):
        t = b[p:p + 4]; sz = struct.unpack_from('>I', b, p + 4)[0]
        if t == b'txl1':
            c = struct.unpack_from('>H', b, p + 8)[0]
            for k in range(c):
                o = struct.unpack_from('>I', b, p + 12 + 8 * k)[0]
                tex.append(cs(b[p + 12 + o:p + sz]))
        elif t == b'mat1':
            c = struct.unpack_from('>H', b, p + 8)[0]
            for k in range(c):
                o = p + struct.unpack_from('>I', b, p + 12 + 4 * k)[0]
                cols = struct.unpack_from('>12h', b, o + 20)
                fl = struct.unpack_from('>I', b, o + 60)[0]
                tm = [struct.unpack_from('>H', b, o + 64 + 4 * j)[0] for j in range(fl & 15)]
                mats.append({'name': cs(b[o:o + 20]), 'cols': cols, 'fl': fl, 'tex': tm})
        elif t in (b'pan1', b'pic1', b'wnd1', b'txt1', b'bnd1'):
            v = struct.unpack_from('>10f', b, p + 36)
            cur = {'name': cs(b[p + 12:p + 28]), 'fl': b[p + 8], 'base': b[p + 9], 'alpha': b[p + 10], 'v': list(v),
                   'parent': stack[-1], 'pic': t == b'pic1', 'off': p}
            if cur['pic']:
                cur['vc'] = [tuple(b[p + 76 + 4 * j:p + 80 + 4 * j]) for j in range(4)]
                cur['mat'] = struct.unpack_from('>H', b, p + 92)[0]
            panes.append(cur)
        elif t == b'pas1': stack.append(cur)
        elif t == b'pae1': stack.pop()
        p += sz
    return tex, mats, panes


def parse_anm(b):
    p = struct.unpack_from('>H', b, 12)[0]
    res = {}; frames = 0
    for _ in range(struct.unpack_from('>H', b, 14)[0]):
        sz = struct.unpack_from('>I', b, p + 4)[0]
        if b[p:p + 4] == b'pai1':
            frames, lp, _x, nt, ne, eo = struct.unpack_from('>HBBHHI', b, p + 8)
            for k in range(ne):
                o = p + struct.unpack_from('>I', b, p + eo + 4 * k)[0]
                nm = cs(b[o:o + 20]); nc, ism = b[o + 20], b[o + 21]
                for j in range(nc):
                    q = o + struct.unpack_from('>I', b, o + 24 + 4 * j)[0]
                    tag = b[q:q + 4].decode('ascii', 'replace')
                    for e in range(b[q + 4]):
                        r = q + struct.unpack_from('>I', b, q + 8 + 4 * e)[0]
                        idx, tgt, dt = b[r], b[r + 1], b[r + 2]
                        kc = struct.unpack_from('>H', b, r + 4)[0]; ko = r + struct.unpack_from('>I', b, r + 8)[0]
                        ks = [struct.unpack_from('>fff', b, ko + 12 * z) if dt == 2 else struct.unpack_from('>fH', b, ko + 8 * z) + (0,) for z in range(kc)]
                        res[(nm, tag, idx, tgt)] = (dt, ks)
        p += sz
    return frames, res


def val(tr, f):
    dt, ks = tr
    if f <= ks[0][0]: return ks[0][1]
    for a, b in zip(ks, ks[1:]):
        if f < b[0]:
            if dt == 1: return a[1]
            L = b[0] - a[0]; t = (f - a[0]) / L
            return (2*t**3-3*t*t+1)*a[1] + (t**3-2*t*t+t)*L*a[2] + (-2*t**3+3*t*t)*b[1] + (t**3-t*t)*L*b[2]
    return ks[-1][1]


def hold(frames, an, panes):
    """모든 글자가 보이는(유지) 구간의 중간 프레임"""
    S = []
    for f in range(0, int(frames) + 1):
        a = sum(max(0, min(255, val(an[(p['name'], 'RLVC', 0, 16)], f) if (p['name'], 'RLVC', 0, 16) in an else p['alpha'])) for p in panes if p['pic'])
        z = sum(abs(val(an[k], f) - 1) for k in an if k[1] == 'RLPA' and k[3] in (6, 7))
        S.append(a - z * 300)
    m = max(S); I = [i for i, x in enumerate(S) if x > m - 4]
    return I[len(I) // 2]


def get_anm(d, lf):
    for fn, o, s, e in tpl.u8_list(d):
        if fn == lf.replace('.brlyt', '.brlan'): return parse_anm(d[o:o + s])
    return 0, {}


def render(d, f=None, pct=0.6, size=(860, 480), bg=(90, 110, 150, 255), only=None, li=0):
    L = tpl.u8_list(d); lyt = anm = None; T = {}
    for fn, o, s, e in L:
        if fn.endswith('.brlyt'):
            if li == 0: lyt = d[o:o + s]; anm = get_anm(d, fn)
            li -= 1
        elif fn.endswith('.tpl'): T[fn] = o
    tex, mats, panes = parse_lyt(lyt)
    frames, an = anm
    if f is None: f = hold(frames, an, panes)
    out = Image.new('RGBA', size, bg)
    info = []
    for p in panes:
        v = list(p['v'])
        for i in range(10):
            if (p['name'], 'RLPA', 0, i) in an: v[i] = val(an[(p['name'], 'RLPA', 0, i)], f)
        vis = p['fl'] & 1
        if (p['name'], 'RLVI', 0, 0) in an: vis = val(an[(p['name'], 'RLVI', 0, 0)], f)
        al = p['alpha']
        if (p['name'], 'RLVC', 0, 16) in an: al = val(an[(p['name'], 'RLVC', 0, 16)], f)
        pm, pv, pa = p['parent']['g'] if p['parent'] else (np.eye(3), 1, 1.0)
        c, s = math.cos(math.radians(v[5])), math.sin(math.radians(v[5]))
        m = pm @ np.array([[c * v[6], -s * v[7], v[0]], [s * v[6], c * v[7], v[1]], [0, 0, 1]])
        p['g'] = (m, pv and vis, pa * (max(0, min(255, al)) / 255 if (p['fl'] & 2 or p['pic']) else 1))
        if not p['pic'] or not p['g'][1] or (only and not only(p['name'])): continue
        mt = mats[p['mat']]
        if not mt['tex']: continue
        fn = tex[mt['tex'][0]]
        if fn not in T: continue
        w, h = v[8], v[9]
        x0 = -w * (p['base'] % 3) / 2; y0 = h * (p['base'] // 3) / 2
        M = m @ np.array([[1, 0, x0], [0, -1, y0], [0, 0, 1]])       # pane px (y down) -> world
        S = np.array([[1, 0, size[0] / 2], [0, -1, size[1] / 2], [0, 0, 1]]) @ M
        info.append((p['name'], fn, S, w, h))
        t = tpl.tpl_images(d, T[fn])[0]
        im = tex0.decode(d, t).convert('RGBA')
        S = S @ np.diag([w / im.width, h / im.height, 1])
        if abs(np.linalg.det(S)) < 1e-4: continue
        I = np.linalg.inv(S)
        im = im.transform(size, Image.AFFINE, tuple(I[:2].ravel()), Image.BILINEAR)
        a = p['g'][2]
        arr = np.array(im).astype(float)
        c0, c1 = np.array(mt['cols'][0:4], float), np.array(mt['cols'][4:8], float)
        if not (mt['fl'] >> 18 & 0x1f):
            arr = c0 + arr * (c1 - c0) / 255
        arr *= np.array(p['vc'][0]) / 255.
        arr[..., 3] *= a
        arr[np.array(im)[..., 3] == 0, 3] = 0
        out.alpha_composite(Image.fromarray(arr.clip(0, 255).astype('uint8'), 'RGBA'))
    return out, info, frames


def pair(key, pct=0.6, scale=0.5):
    d = load(key); n = open('work/cap/out/%s.bin' % key, 'rb').read()
    a, b = render(d, pct=pct)[0], render(n, pct=pct)[0]
    o = Image.new('RGB', (860, 960)); o.paste(a, (0, 0)); o.paste(b, (0, 480))
    o = o.resize((int(860 * scale), int(960 * scale)), Image.LANCZOS)
    ImageDraw.Draw(o).text((2, 2), key, fill=(255, 255, 0))
    return o


if __name__ == '__main__':
    P = float(sys.argv[2]); S = [pair(k, P, 0.45) for k in sys.argv[3:]]
    c = min(4, len(S)); w, h = S[0].size
    o = Image.new('RGB', (c * (w + 4), -(-len(S) // c) * (h + 4)))
    for i, s in enumerate(S): o.paste(s, (i % c * (w + 4), i // c * (h + 4)))
    o.save(sys.argv[1]); print(o.size)
