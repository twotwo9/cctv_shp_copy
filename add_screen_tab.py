# -*- coding: utf-8 -*-
# add_screen_tab.py : 설정 창에 "화면 설정" 탭을 추가한다.
#   - 메인 화면 제목 왼쪽 이미지 교체 / 높이 설정 / 표시 여부
#   - 이미지 오른쪽 제목 글씨의 글꼴·크기·글자색·위치(가로 위치, 가로 간격, 위쪽 여백)
#   - 설정은 cctv_backup_config.json 의 "title" 항목에 저장
# 사용법(같은 폴더):  py add_screen_tab.py            또는  py add_screen_tab.py 다른파일.py
# 선행 조건: add_icon.py (창 아이콘) 가 적용되어 있어야 한다. add_title_logo.py 는 적용돼 있어도, 없어도 된다.
# 원본은 .screen.bak 으로 백업하고, 여러 번 실행해도 한 번만 적용된다.
import os
import re
import shutil
import sys

MARK = "[SCREEN-PATCH]"
MOD = r'''# ---------------- 메인 화면 제목(이미지+글씨) 설정 [SCREEN-PATCH] ----------------
TITLE_AUTO = "(자동)"
DEFAULT_TITLE_STYLE = {"use_image": True, "image": "", "img_h": 40,
                       "font": "", "size": 0, "color": "",
                       "align": "left", "x": 0, "y": 14}


def sanitize_title_style(raw):
    st = dict(DEFAULT_TITLE_STYLE)
    if not isinstance(raw, dict):
        return st

    def _int(key, lo, hi):
        try:
            n = int(raw.get(key, st[key]))
            if lo <= n <= hi:
                st[key] = n
        except (TypeError, ValueError):
            pass

    st["use_image"] = bool(raw.get("use_image", True))
    if isinstance(raw.get("image"), str):
        st["image"] = raw["image"].strip()
    if isinstance(raw.get("font"), str):
        st["font"] = raw["font"].strip()
    if isinstance(raw.get("color"), str) and HEX_RE.match(raw["color"].strip()):
        st["color"] = raw["color"].strip().lower()
    if raw.get("align") in ("left", "center", "right"):
        st["align"] = raw["align"]
    _int("img_h", 16, 160)
    _int("size", 0, 72)
    _int("x", -300, 600)
    _int("y", 0, 120)
    return st


def load_logo_image(win, path, h):
    # 지정한 그림(없으면 기본 cctv_icon_40.png)을 높이 h(px)로 맞춰 PhotoImage 로 돌려준다. 실패하면 None.
    try:
        p = path if (path and os.path.isfile(path)) else (_find_res("cctv_icon_40.png") or _find_res("cctv_icon.png"))
        if not p:
            return None
        h = max(8, int(h))
        try:
            from PIL import Image, ImageTk
            im = Image.open(p).convert("RGBA")
            im = im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)
            return ImageTk.PhotoImage(im, master=win)
        except Exception:
            img = tk.PhotoImage(master=win, file=p)
            f = h / max(1, img.height())
            if f >= 1.5:
                img = img.zoom(round(f))
            elif f <= 0.67:
                img = img.subsample(round(1 / f))
            return img
    except Exception:
        return None


def _box_frame(parent, text, padding):
    bf = globals().get("BoxFrame")
    if bf:
        return bf(parent, text=text, padding=padding)
    return ttk.LabelFrame(parent, text=text, padding=padding)


'''

APPM = r'''    # ----- [SCREEN-PATCH] 메인 화면 제목줄(이미지 + 글씨)
    def build_title_bar(self):
        self.title_row = ttk.Frame(self)
        self.title_row.pack(fill="x")
        self.title_box = ttk.Frame(self.title_row)
        self.title_logo_lbl = ttk.Label(self.title_box)
        self.title_text_lbl = ttk.Label(self.title_box, text=APP_TITLE, style="Title.TLabel")
        self.title_font = None
        self._title_img = None
        self.apply_title_style()

    def set_title_style(self, st):
        self.title_style = sanitize_title_style(st)
        self.apply_title_style()

    def apply_title_style(self):
        st = self.title_style
        img = load_logo_image(self, st["image"], st["img_h"]) if st["use_image"] else None
        self._title_img = img
        self.title_logo_lbl.pack_forget()
        self.title_text_lbl.pack_forget()
        if img is not None:
            self.title_logo_lbl.configure(image=img)
            self.title_logo_lbl.pack(side="left")
        self.title_text_lbl.pack(side="left", padx=((10, 0) if img is not None else 0))
        if st["font"] or st["size"]:
            fam = st["font"] or self.font["family"]
            size = st["size"] or (int(self.font["size"]) + 6)
            if self.title_font is None:
                self.title_font = tkfont.Font(root=self, family=fam, size=size, weight="bold")
            else:
                self.title_font.configure(family=fam, size=size)
            self.title_text_lbl.configure(font=self.title_font)
        else:
            self.title_text_lbl.configure(font="")
        self.title_text_lbl.configure(foreground=st["color"] or "")
        x = st["x"]
        if st["align"] == "left":
            padx = (16 + x, 16)
        elif st["align"] == "right":
            padx = (16, 16 + x)
        else:
            padx = (16 + max(x, 0) * 2, 16 + max(-x, 0) * 2)
        anchor = {"left": "w", "center": "center", "right": "e"}[st["align"]]
        self.title_box.pack_forget()
        self.title_box.pack(anchor=anchor, padx=padx, pady=(st["y"], 0))

'''

DLG = r'''    # ----- [SCREEN-PATCH] 화면 설정 탭
    def build_screen(self):
        app = self.app
        st = dict(app.title_style)
        self.orig_title = dict(st)
        self._title_loading = True
        self.tvars = {
            "use_image": tk.BooleanVar(value=st["use_image"]),
            "image": tk.StringVar(value=st["image"]),
            "img_h": tk.StringVar(value=str(st["img_h"])),
            "font": tk.StringVar(value=st["font"] or TITLE_AUTO),
            "size": tk.StringVar(value=str(st["size"]) if st["size"] else TITLE_AUTO),
            "color": tk.StringVar(value=st["color"] or TITLE_AUTO),
            "align": tk.StringVar(value=st["align"]),
            "x": tk.StringVar(value=str(st["x"])),
            "y": tk.StringVar(value=str(st["y"])),
        }
        v = self.tvars
        page = self.tab_screen

        ibox = _box_frame(page, "메인 화면 이미지", (12, 6))
        ibox.pack(fill="x")
        ibox.columnconfigure(1, weight=1)
        ttk.Checkbutton(ibox, text="이미지 표시", variable=v["use_image"]).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=2)
        ttk.Label(ibox, text="이미지 파일").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(ibox, textvariable=v["image"]).grid(row=1, column=1, sticky="ew", padx=6, pady=3)
        ttk.Button(ibox, text="찾아보기", width=9, command=self.pick_title_image).grid(row=1, column=2, pady=3)
        ttk.Button(ibox, text="기본 이미지", width=11, command=lambda: v["image"].set("")).grid(
            row=1, column=3, padx=(4, 0), pady=3)
        ttk.Label(ibox, text="이미지 높이").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Spinbox(ibox, from_=16, to=160, width=6, textvariable=v["img_h"]).grid(
            row=2, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(ibox, text="px (16~160)   ·   파일 칸이 비어 있으면 기본 이미지를 씁니다.",
                  style="Sub.TLabel").grid(row=3, column=0, columnspan=4, sticky="w", pady=(2, 0))

        fbox = _box_frame(page, "제목 글씨 (이미지 오른쪽 글씨)", (12, 6))
        fbox.pack(fill="x", pady=(8, 0))
        ttk.Label(fbox, text="글꼴").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Combobox(fbox, textvariable=v["font"], state="readonly", width=22,
                     values=[TITLE_AUTO] + list(app.font_choices)).grid(row=0, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(fbox, text="크기").grid(row=1, column=0, sticky="w", pady=3)
        szrow = ttk.Frame(fbox)
        szrow.grid(row=1, column=1, sticky="w", padx=6, pady=3)
        ttk.Combobox(szrow, textvariable=v["size"], width=8,
                     values=[TITLE_AUTO] + [str(n) for n in range(10, 49, 2)]).pack(side="left")
        ttk.Label(szrow, text="pt").pack(side="left", padx=4)
        ttk.Label(fbox, text="글자색").grid(row=2, column=0, sticky="w", pady=3)
        crow = ttk.Frame(fbox)
        crow.grid(row=2, column=1, sticky="w", padx=6, pady=3)
        self.title_swatch = tk.Label(crow, width=3, relief="solid", bd=1)
        self.title_swatch.pack(side="left")
        ttk.Entry(crow, textvariable=v["color"], width=11).pack(side="left", padx=6)
        ttk.Button(crow, text="선택", width=5, command=self.pick_title_color).pack(side="left")
        ttk.Button(crow, text="자동", width=5, command=lambda: v["color"].set(TITLE_AUTO)).pack(side="left", padx=4)

        pbox = _box_frame(page, "글씨 위치", (12, 6))
        pbox.pack(fill="x", pady=(8, 0))
        ttk.Label(pbox, text="가로 위치").grid(row=0, column=0, sticky="w", pady=3)
        arow = ttk.Frame(pbox)
        arow.grid(row=0, column=1, sticky="w", padx=6, pady=3)
        for text, val in (("왼쪽", "left"), ("가운데", "center"), ("오른쪽", "right")):
            ttk.Radiobutton(arow, text=text, value=val, variable=v["align"]).pack(side="left", padx=(0, 12))
        ttk.Label(pbox, text="가로 간격").grid(row=1, column=0, sticky="w", pady=3)
        xrow = ttk.Frame(pbox)
        xrow.grid(row=1, column=1, sticky="w", padx=6, pady=3)
        ttk.Spinbox(xrow, from_=-300, to=600, width=6, textvariable=v["x"]).pack(side="left")
        ttk.Label(xrow, text="px  (왼쪽·오른쪽: 가장자리에서 띄우기 / 가운데: 오른쪽(+)·왼쪽(-)으로 이동)",
                  style="Sub.TLabel").pack(side="left", padx=6)
        ttk.Label(pbox, text="위쪽 여백").grid(row=2, column=0, sticky="w", pady=3)
        yrow = ttk.Frame(pbox)
        yrow.grid(row=2, column=1, sticky="w", padx=6, pady=3)
        ttk.Spinbox(yrow, from_=0, to=120, width=6, textvariable=v["y"]).pack(side="left")
        ttk.Label(yrow, text="px", style="Sub.TLabel").pack(side="left", padx=6)

        foot = ttk.Frame(page)
        foot.pack(fill="x", pady=8)
        ttk.Label(foot, text="바꾸는 즉시 메인 화면에 미리 보이고, [저장]을 눌러야 확정됩니다. [취소]하면 원래대로 돌아갑니다.",
                  style="Sub.TLabel").pack(side="left")
        ttk.Button(foot, text="기본값으로", command=self.reset_screen).pack(side="right")

        self._title_loading = False
        for var in v.values():
            var.trace_add("write", lambda *a: self.on_title_change())
        self.refresh_title_swatch()

    def read_screen(self):
        v = self.tvars

        def num(key, label, lo, hi):
            try:
                n = int(v[key].get().strip())
            except ValueError:
                raise ValueError(f"'{label}' 은(는) 숫자로 입력하세요.")
            if not lo <= n <= hi:
                raise ValueError(f"'{label}' 은(는) {lo}~{hi} 사이여야 합니다.")
            return n

        img = v["image"].get().strip()
        if img and not os.path.isfile(img):
            raise ValueError("이미지 파일을 찾을 수 없습니다:\n" + img)
        col = v["color"].get().strip()
        if col == TITLE_AUTO:
            col = ""
        if col and not HEX_RE.match(col):
            raise ValueError("글자색은 #rrggbb 형식 또는 (자동) 이어야 합니다. 예: #1a2b3c")
        fam = v["font"].get().strip()
        fam = "" if fam == TITLE_AUTO else fam
        sz = v["size"].get().strip()
        size = 0 if sz in ("", TITLE_AUTO) else num("size", "글씨 크기", 8, 72)
        return {"use_image": bool(v["use_image"].get()), "image": img,
                "img_h": num("img_h", "이미지 높이", 16, 160),
                "font": fam, "size": size, "color": col.lower(),
                "align": v["align"].get(), "x": num("x", "가로 간격", -300, 600),
                "y": num("y", "위쪽 여백", 0, 120)}

    def refresh_title_swatch(self):
        col = self.tvars["color"].get().strip()
        if not HEX_RE.match(col):
            col = self.app.theme.get("tab", "#888888")
        self.title_swatch.configure(bg=col)

    def on_title_change(self):
        if self._title_loading:
            return
        self.refresh_title_swatch()
        try:
            st = self.read_screen()
        except ValueError:
            return
        self.app.set_title_style(st)

    def validate_screen(self):
        try:
            self.app.set_title_style(self.read_screen())
        except ValueError as e:
            self.tv.select(self.tab_screen)
            messagebox.showerror("오류", str(e), parent=self)
            return False
        return True

    def pick_title_image(self):
        cur = self.tvars["image"].get().strip()
        init = os.path.dirname(cur) if cur and os.path.isdir(os.path.dirname(cur)) else None
        path = filedialog.askopenfilename(
            parent=self, initialdir=init, title="메인 화면 이미지 선택",
            filetypes=[("그림 파일", "*.png *.gif *.jpg *.jpeg"), ("모든 파일", "*.*")])
        if path:
            self.tvars["image"].set(os.path.normpath(path))

    def pick_title_color(self):
        cur = self.tvars["color"].get().strip()
        res = colorchooser.askcolor(color=cur if HEX_RE.match(cur) else self.app.theme.get("tab"),
                                    parent=self, title="제목 글자색")
        if res and res[1]:
            self.tvars["color"].set(res[1].lower())

    def reset_screen(self):
        d = DEFAULT_TITLE_STYLE
        v = self.tvars
        self._title_loading = True
        v["use_image"].set(d["use_image"])
        v["image"].set("")
        v["img_h"].set(str(d["img_h"]))
        v["font"].set(TITLE_AUTO)
        v["size"].set(TITLE_AUTO)
        v["color"].set(TITLE_AUTO)
        v["align"].set(d["align"])
        v["x"].set(str(d["x"]))
        v["y"].set(str(d["y"]))
        self._title_loading = False
        self.on_title_change()

'''


def fail(msg, s=None, anchor=None):
    print("[중단] " + msg)
    if s is not None and anchor:
        k = s.find(anchor)
        if k >= 0:
            print("---- 찾은 부분(이 내용을 알려 주세요) ----")
            print(s[max(0, k - 150):k + 350])
    sys.exit(1)


def sub_once(pattern, repl, s, what, anchor=None, flags=re.M):
    new, n = re.subn(pattern, repl, s, count=1, flags=flags)
    if n != 1:
        fail(what + " 위치를 찾지 못했습니다.", s, anchor)
    return new


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "cctv_shp_copy.py"
    if not os.path.isfile(path):
        sys.exit("[중단] 파일이 없습니다: " + path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        src = f.read()
    nl = "\r\n" if "\r\n" in src else "\n"
    s = src.replace("\r\n", "\n")
    if MARK in s:
        print("이미 화면 설정 탭이 적용되어 있습니다.")
        return
    if "def _find_res(" not in s:
        sys.exit("[중단] 먼저 py add_icon.py 를 실행하세요. (_find_res 함수가 필요합니다)")

    # 1) 제목 줄(이미지+글씨)을 build_title_bar() 로 교체
    pat_logo = re.compile(r'^([ \t]*)self\.title_logo = load_title_logo\(self\)\n[ \t]*ttk\.Label\(self, text="  " \+ APP_TITLE,[^\n]*\n', re.M)
    pat_orig = re.compile(r'^([ \t]*)ttk\.Label\(\s*self\s*,\s*text\s*=\s*APP_TITLE\s*,\s*style\s*=\s*"Title\.TLabel"\s*\)[^\n]*\n', re.M)
    m = pat_logo.search(s) or pat_orig.search(s)
    if not m:
        fail("메인 화면 제목 라벨 줄을 찾지 못했습니다.", s, "APP_TITLE, style")
    s = s[:m.start()] + m.group(1) + "self.build_title_bar()\n" + s[m.end():]

    # 2) App 설정값 읽기 / 저장
    s = sub_once(r'^([ \t]*)(self\.win_auto\s*=\s*bool\(self\.cfg\.get\([^\n]*\n)',
                 r'\1\2\1self.title_style = sanitize_title_style(self.cfg.get("title"))\n', s,
                 "App 설정 읽기", "self.win_auto")
    s = sub_once(r'^([ \t]*)(self\.cfg\["win_auto"\]\s*=\s*self\.win_auto\n)',
                 r'\1\2\1self.cfg["title"] = dict(self.title_style)\n', s,
                 "설정 저장(persist)", 'self.cfg["win_auto"]')

    # 3) 설정 창: 탭 추가 / 빌드 호출 / 취소 복원 / 저장 검사
    s = sub_once(r'^([ \t]*)(self\.tab_size\s*=\s*self\.tv\.add\([^\n]*\)\n)',
                 r'\1\2\1self.tab_screen = self.tv.add("화면 설정", padding=14)\n', s,
                 "탭 추가", "self.tab_size")
    s = sub_once(r'^([ \t]*)(self\.build_size\(\)\n)', r'\1\2\1self.build_screen()\n', s,
                 "탭 내용 만들기", "self.build_size()")
    s = sub_once(r'^([ \t]*)(self\.app\.apply_all\()',
                 r'\1if not self.validate_screen():\n\1    return\n\1\2', s,
                 "저장 처리(apply_all)", "self.app.apply_all(")
    s = sub_once(r'^([ \t]+def on_cancel\(self\):\n)', r'\1        self.app.set_title_style(self.orig_title)\n', s,
                 "취소 처리(on_cancel)", "def on_cancel")

    # 4) 메서드/함수 삽입
    k = s.find("class SettingsDialog")
    j = s.find("    def on_cancel(self):", k)
    if k < 0 or j < 0:
        fail("SettingsDialog 위치를 찾지 못했습니다.", s, "class SettingsDialog")
    s = s[:j] + DLG + s[j:]
    s = sub_once(r'^(    def persist\(self\):)', lambda m: APPM + m.group(1), s, "App 메서드 삽입(persist)", "def persist")
    k = s.find("class App(")
    if k < 0:
        fail("class App 를 찾지 못했습니다.", s, "class App")
    s = s[:k] + MOD + s[k:]

    shutil.copy2(path, path + ".screen.bak")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(s.replace("\n", nl))
    print("적용 완료:", path, "(백업:", path + ".screen.bak)")


main()
