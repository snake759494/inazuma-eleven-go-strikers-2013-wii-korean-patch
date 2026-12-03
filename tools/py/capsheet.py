"""전체 자막 화면 비교 시트 -> work/v/s_NN.png ; capsheet.py [prefix] [keys...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import caplyt
from PIL import Image, ImageDraw
from multiprocessing import Pool
CW, CH = 230, 78

def one(k0):
    k = k0.split(':')[0]
    try:
        d = caplyt.load(k); n = open('work/cap/out/%s.bin' % k, 'rb').read()
        from PIL import ImageChops
        li = 0
        if ':' in k0: li = int(k0.split(':')[1])
        a, b = caplyt.render(d, li=li)[0].convert('RGB'), caplyt.render(n, li=li)[0].convert('RGB')
        e = Image.new('RGB', a.size, (90, 110, 150))
        x, y = ImageChops.difference(a, e).getbbox() or (400, 200, 460, 280), ImageChops.difference(b, e).getbbox() or (400, 200, 460, 280)
        bb = (max(0, min(x[0], y[0]) - 6), max(0, min(x[1], y[1]) - 6), min(860, max(x[2], y[2]) + 6), min(480, max(x[3], y[3]) + 6))
        o = Image.new('RGB', (CW, CH * 2 + 12), (0, 0, 0))
        for i, im in enumerate((a, b)):
            im = im.crop(bb); im.thumbnail((CW - 2, CH - 1), Image.LANCZOS); o.paste(im, (0, 12 + i * CH))
        ImageDraw.Draw(o).text((1, 0), k0, fill=(255, 255, 0))
        return o
    except Exception as e:
        print(k, repr(e)); return Image.new('RGB', (CW, CH * 2 + 12), (200, 0, 0))

if __name__ == '__main__':
    pre = sys.argv[1] if len(sys.argv) > 1 else 's'
    keys = sys.argv[2:] or [k + (':%d' % i if i else '') for k in json.load(open('work/cap/names.json', encoding='utf8')) for i in range(sum(x[0].endswith('.brlyt') for x in caplyt.tpl.u8_list(caplyt.load(k))))]
    with Pool(10) as p: S = p.map(one, keys, chunksize=4)
    C, R = 8, 8
    for q in range(0, len(S), C * R):
        o = Image.new('RGB', (C * (CW + 3), R * (CH * 2 + 14)))
        for i, s in enumerate(S[q:q + C * R]): o.paste(s, (i % C * (CW + 3), i // C * (CH * 2 + 14)))
        o.save('work/v/%s_%02d.png' % (pre, q // (C * R)))
    print(len(S))
