# -*- coding: utf-8 -*-
# make_icon_40.py : 큰 그림을 40x40 PNG(cctv_icon_40.png)로 줄인다.  (Pillow 필요: py -m pip install pillow)
# 사용법:  py make_icon_40.py 원본그림.png        -> cctv_icon_40.png 생성
import sys
from PIL import Image

src = sys.argv[1] if len(sys.argv) > 1 else "cctv_icon.png"
im = Image.open(src).convert("RGBA")
im.thumbnail((40, 40), Image.LANCZOS)
im.save("cctv_icon_40.png")
print("만들었습니다: cctv_icon_40.png", im.size)
