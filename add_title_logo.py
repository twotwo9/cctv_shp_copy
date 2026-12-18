# -*- coding: utf-8 -*-
# add_title_logo.py : 메인 화면 맨 위 제목(APP_TITLE) 왼쪽 끝에 cctv_icon_40.png 를 넣는다.
# 사용법(같은 폴더):  py add_title_logo.py            또는  py add_title_logo.py 다른파일.py
# - 원본은 .logo.bak 으로 백업하고, 여러 번 실행해도 한 번만 적용된다.
# - 이 파일을 쓰려면 소스에 [ICON-PATCH] (add_icon.py 적용분)가 먼저 있어야 한다.
import os
import re
import shutil
import sys

MARK = "[LOGO-PATCH]"
HELPER = '''# ---------------- 메인 화면 제목 왼쪽 로고 [LOGO-PATCH] ----------------
def load_title_logo(win):
    # cctv_icon_40.png 를 읽어 PhotoImage 로 돌려준다. 파일이 없으면 None(제목만 표시).
    try:
        p = _find_res("cctv_icon_40.png")
        if p:
            return tk.PhotoImage(master=win, file=p)
    except Exception:
        pass
    return None


'''
TITLE_RE = re.compile(r'ttk\.Label\(\s*self\s*,\s*text\s*=\s*APP_TITLE\s*,\s*style\s*=\s*"Title\.TLabel"\s*\)')
NEW_TITLE = ('ttk.Label(self, text="  " + APP_TITLE, image=self.title_logo or "", compound="left",'
             ' style="Title.TLabel")')


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "cctv_shp_copy.py"
    if not os.path.isfile(path):
        sys.exit("[중단] 파일이 없습니다: " + path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        src = f.read()
    if MARK in src:
        print("이미 제목 로고가 적용되어 있습니다.")
        return
    nl = "\r\n" if "\r\n" in src else "\n"
    s = src.replace("\r\n", "\n")
    if "def _find_res(" not in s:
        sys.exit("[중단] 먼저 py add_icon.py 로 창 아이콘 코드를 적용하세요. (_find_res 함수가 필요합니다)")
    m = TITLE_RE.search(s)
    if not m:
        k = s.find("APP_TITLE, style")
        print("[중단] 제목 라벨 줄을 찾지 못했습니다.")
        if k >= 0:
            print(s[max(0, k - 120):k + 200])
        sys.exit(1)
    s = s[:m.start()] + "self.title_logo = load_title_logo(self)\n        " + NEW_TITLE + s[m.end():]
    k = s.find("class App(")
    if k < 0:
        sys.exit("[중단] class App 를 찾지 못했습니다.")
    s = s[:k] + HELPER + s[k:]
    shutil.copy2(path, path + ".logo.bak")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(s.replace("\n", nl))
    print("적용 완료:", path, "(백업:", path + ".logo.bak)")


main()
