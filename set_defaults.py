# -*- coding: utf-8 -*-
# set_defaults.py : 지금 쓰는 설정(cctv_backup_config.json)의 값을 프로그램의 기본값으로 반영한다.
#   - 메인 창 기본 크기  1011 x 761
#   - 설정 창 항목 제목 글자색 기본값 #fafafa
#   - 화면 설정 탭(메인 화면 이미지/제목 글씨) 기본값
# 경로, 복사 항목, 버퍼, 연도, 글꼴, 색상 등 나머지는 이미 같은 값이라 바꾸지 않는다.
# 사용법(같은 폴더):  py set_defaults.py            또는  py set_defaults.py 다른파일.py
# 원본은 .defaults.bak 으로 백업하고, 여러 번 실행해도 결과가 같다.
import os
import re
import shutil
import sys

NEW_WIN = 'WIN_DEFAULTS = {"main": (1011, 761), "settings": (1447, 811), "history": (1000, 560)}'
NEW_TITLE = """DEFAULT_TITLE_STYLE = {"use_image": True, "image": "", "img_w": 40, "img_h": 212, "keep_ratio": True,
                       "img_align": "left", "img_x": 33, "img_y": 14,
                       "follow": False,
                       "font": "", "size": 26, "color": "",
                       "align": "center", "x": 123, "y": 83}
"""


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "cctv_shp_copy.py"
    if not os.path.isfile(path):
        sys.exit("[중단] 파일이 없습니다: " + path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        src = f.read()
    nl = "\r\n" if "\r\n" in src else "\n"
    s = src.replace("\r\n", "\n")
    done = []

    s, n = re.subn(r'^WIN_DEFAULTS\s*=\s*\{[^}]*\}', NEW_WIN, s, count=1, flags=re.M)
    if n != 1:
        sys.exit("[중단] WIN_DEFAULTS 를 찾지 못했습니다.")
    done.append("메인 창 기본 크기 1011x761")

    a = s.find("DEFAULT_THEME = {")
    if a < 0:
        sys.exit("[중단] DEFAULT_THEME 를 찾지 못했습니다.")
    b = s.find("\n}", a)
    block = s[a:b]
    block2, n = re.subn(r'"box_fg":\s*"#[0-9a-fA-F]{6}"', '"box_fg": "#fafafa"', block, count=1)
    if n != 1:
        sys.exit("[중단] DEFAULT_THEME 안에서 box_fg 를 찾지 못했습니다.")
    s = s[:a] + block2 + s[b:]
    done.append("항목 제목 글자색 #fafafa")

    s, n = re.subn(r'^DEFAULT_TITLE_STYLE\s*=\s*\{.*?\}\n', NEW_TITLE, s, count=1, flags=re.M | re.S)
    if n == 1:
        done.append("화면 설정 탭 기본값")
    else:
        print("[알림] 화면 설정 탭(add_screen_tab.py)이 아직 적용되지 않아 그 기본값은 건너뜁니다.")

    if s.replace("\n", nl) == src:
        print("이미 모두 반영되어 있습니다.")
        return
    shutil.copy2(path, path + ".defaults.bak")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(s.replace("\n", nl))
    print("기본값을 반영했습니다:", ", ".join(done))
    print("백업:", path + ".defaults.bak")
    print("※ 이미 저장된 cctv_backup_config.json 의 값이 우선하므로, 화면의 [기본값으로] 버튼이나 설정 파일 삭제 후 첫 실행에서 새 기본값이 보입니다.")


main()
