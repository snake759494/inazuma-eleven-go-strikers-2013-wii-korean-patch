"""원본/한글 자막 텍스처 비교 시트: capview.py out.png key [key...]"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import s13, tpl, tex0
from PIL import Image, ImageDraw
os.chdir(s13.ROOT)
A = {}
def sheet(key, names=True):
    an, i = key.rsplit('_', 1)
    a = A.get(an) or A.setdefault(an, s13.Archive('work/orig/%s.bin' % an))
    d = s13.lz_decompress(a.raw(int(i))); n = open('work/cap/out/%s.bin' % key, 'rb').read()
    ims = []
    for fn, o, s, e in tpl.u8_list(d):
        if fn.endswith('.tpl'):
            for t in tpl.tpl_images(d, o):
                if t['fmt'] in tex0.BLK:
                    ims.append((fn[:-4].split('_', 1)[-1], t['fmt'], tex0.decode(d, t).convert('RGBA'), tex0.decode(n, t).convert('RGBA')))
    H = max(x[2].height for x in ims)
    W = sum(max(x[2].width, 60) + 4 for x in ims)
    sh = Image.new('RGBA', (W, H * 2 + 30), (90, 110, 150, 255)); dr = ImageDraw.Draw(sh); x = 0
    dr.text((0, 0), key, fill=(255, 255, 0))
    for nm, f, o, w in ims:
        dr.text((x, 12), '%s/%d' % (nm, f), fill=(255, 255, 255))
        sh.alpha_composite(o, (x, 26)); sh.alpha_composite(w, (x, 28 + H)); x += max(o.width, 60) + 4
    return sh
if __name__ == '__main__':
    S = [sheet(k) for k in sys.argv[2:]]
    out = Image.new('RGB', (max(s.width for s in S), sum(s.height + 6 for s in S))); y = 0
    for s in S: out.paste(s, (0, y)); y += s.height + 6
    out.save(sys.argv[1]); print(out.size)
