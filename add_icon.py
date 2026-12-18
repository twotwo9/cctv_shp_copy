# -*- coding: utf-8 -*-
# add_icon.py : cctv_shp_copy.py 의 제목 표시줄(창) 아이콘을 cctv.ico 로 바꾼다.
# 사용법(같은 폴더):  py add_icon.py            또는  py add_icon.py 다른파일.py
# - 원본은 .icon.bak 으로 백업하고, 여러 번 실행해도 한 번만 적용된다.
# - cctv.ico, cctv_icon.png 를 cctv_shp_copy.py 와 같은 폴더에 둔다.
import os
import shutil
import sys

MARK = "[ICON-PATCH]"
HELPER = '''# ---------------- 창(제목 표시줄) 아이콘 [ICON-PATCH] ----------------
def _find_res(name):
    bases = []
    if getattr(sys, "_MEIPASS", None):
        bases.append(sys._MEIPASS)
    if getattr(sys, "frozen", False):
        bases.append(os.path.dirname(sys.executable))
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    for b in bases:
        p = os.path.join(b, name)
        if os.path.isfile(p):
            return p
    return None


def apply_window_icon(win):
    # 설정/이전 내역 창까지 같은 아이콘 적용. 파일이 없으면 조용히 건너뜀.
    try:
        ico = _find_res("cctv.ico")
        if ico and os.name == "nt":
            win.iconbitmap(default=ico)
            return
        png = _find_res("cctv_icon.png")
        if png:
            img = tk.PhotoImage(file=png)
            win.iconphoto(True, img)
            win._icon_img = img
    except Exception:
        pass


'''
import re

APP_RE = re.compile(
    r"(class\s+App\s*\(\s*tk\.Tk\s*\)\s*:[^\n]*\n"
    r"(?:(?!\nclass\s)[\s\S]){0,4000}?"
    r"(?<=\n)[ \t]+def\s+__init__\s*\(\s*self\s*\)\s*:[^\n]*\n"
    r"(?:[ \t]*(?:#[^\n]*)?\n)*"
    r"([ \t]+)super\s*\(\s*\)\s*\.\s*__init__\s*\(\s*\)[^\n]*\n)"
)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "cctv_shp_copy.py"
    if not os.path.isfile(path):
        sys.exit("[중단] 파일이 없습니다: " + path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        src = f.read()
    if MARK in src:
        print("이미 아이콘이 적용되어 있습니다.")
        return
    nl = "\r\n" if "\r\n" in src else "\n"
    norm = src.replace("\r\n", "\n")
    m = APP_RE.search(norm)
    if not m:
        k = norm.find("class App")
        print("[중단] class App 의 __init__ 시작 부분을 찾지 못했습니다.")
        if k >= 0:
            print("---- 찾은 부분(이 내용을 알려 주세요) ----")
            print(norm[k:k + 400])
        else:
            print("class App 자체가 이 파일에 없습니다. 파일 이름을 확인하세요: " + path)
        sys.exit(1)
    if not re.search(r"^import sys\b", norm, re.M):
        norm = re.sub(r"^(import os\b[^\n]*\n)", r"\1import sys\n", norm, count=1, flags=re.M)
    m = APP_RE.search(norm)
    indent = m.group(2)
    out = norm[:m.end()] + indent + "apply_window_icon(self)\n" + norm[m.end():]
    k = out.index("class App")
    out = out[:k] + HELPER + out[k:]
    shutil.copy2(path, path + ".icon.bak")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(out.replace("\n", nl))
    print("적용 완료:", path, "(백업:", path + ".icon.bak)")


main()
