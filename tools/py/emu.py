"""Emulator helper.
python emu.py start <iso>      start DSU server + Dolphin (no focus steal)
python emu.py cmd "press cross" "wait 1" ...
python emu.py shot <out.png>   capture Dolphin render window (PrintWindow)
python emu.py stop
"""
import sys, os, socket, subprocess, time, ctypes
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOL = os.path.join(ROOT, 'tools', 'Dolphin', 'Dolphin.exe')
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32


def cmd(lines):
    s = socket.create_connection(('127.0.0.1', 26801))
    f = s.makefile('rw')
    for l in lines:
        f.write(l + '\n'); f.flush(); f.readline()
    s.close()


def find_windows():
    res = []
    pids = set()
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Dolphin.exe', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    for line in out.splitlines():
        p = line.split('","')
        if len(p) > 1:
            pids.add(int(p[1]))

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, l):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(h):
            n = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(h, n, 256)
            r = wintypes.RECT(); user32.GetClientRect(h, ctypes.byref(r))
            res.append((h, n.value, r.right, r.bottom))
        return True
    user32.EnumWindows(cb, 0)
    return res


def frames(sec=2.0):
    """기록 중인 영상 덤프(AVI, MPEG-4) 끝부분을 풀어 PIL 이미지 목록으로 돌려준다. 파일은 지우지 않는다."""
    import glob, av, struct
    d = os.path.join(os.path.dirname(DOL), 'User', 'Dump', 'Frames', '*.avi')
    p = max(glob.glob(d), key=os.path.getmtime)
    n = os.path.getsize(p)
    with open(p, 'rb') as f:
        head = f.read(4096)
        f.seek(max(0, n - int((sec + 1) * 1500000)))
        b = f.read()
    cc = av.CodecContext.create('mpeg4', 'r')
    k = head.find(b'strf')
    size = struct.unpack('<I', head[k + 4:k + 8])[0]
    if size > 40:
        cc.extradata = head[k + 8 + 40:k + 8 + size]
    out = []; i = b.find(b'00dc'); started = False
    while 0 <= i and i + 8 <= len(b):
        m = struct.unpack('<I', b[i + 4:i + 8])[0]
        if i + 8 + m > len(b):
            break
        d = b[i + 8:i + 8 + m]
        v = d.find(bytes([0, 0, 1, 0xb6]))
        if v >= 0 and d[v + 4] >> 6 == 0:
            started = True
        if started and m:
            try:
                out += [x.to_image() for x in cc.decode(av.Packet(d))]
            except Exception:
                pass
        i = b.find(b'00dc', i + 8 + m)
    return out[-int(sec * 60):]


def shot(path):
    fr = frames(0.5)
    fr[-1].save(path); print('captured', fr[-1].size)


def start(iso):
    py = sys.executable
    subprocess.Popen([py, os.path.join(os.path.dirname(__file__), 'dsu.py')], creationflags=0x08000000)
    si = subprocess.STARTUPINFO()
    si.dwFlags = 1  # STARTF_USESHOWWINDOW
    si.wShowWindow = 4  # SW_SHOWNOACTIVATE
    subprocess.Popen([DOL, '-b', '-e', iso], startupinfo=si)


def stop():
    try:
        cmd(['quit'])
    except Exception:
        pass
    subprocess.run(['powershell', '-NoProfile', '-Command',
                    "Get-Process Dolphin -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq '%s' } | Stop-Process -Force" % DOL],
                   capture_output=True)


if __name__ == '__main__':
    a = sys.argv[1]
    if a == 'start':
        start(sys.argv[2])
    elif a == 'cmd':
        cmd(sys.argv[2:])
    elif a == 'shot':
        shot(sys.argv[2])
    elif a == 'stop':
        stop()
    elif a == 'wins':
        print(find_windows())
