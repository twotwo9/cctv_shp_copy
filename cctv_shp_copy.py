# [BUILD-PATCH] 1: 콘솔 없는 exe 대응
import sys as _sys
import os as _os
if _sys.stdout is None:
    _sys.stdout = open(_os.devnull, "w", encoding="utf-8")
if _sys.stderr is None:
    _sys.stderr = open(_os.devnull, "w", encoding="utf-8")

import geopandas as gpd
import pandas as pd
import datetime
import fnmatch
import shutil
import os
import re
import sys
import json
import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, filedialog, colorchooser


# ---------------- shutil 복사 속도 패치 (버퍼 크기는 설정 > 기본 설정 탭에서 지정) ----------------
BUFFER_MB = 16


def _copyfileobj_patched(fsrc, fdst, length=None):
    length = length or BUFFER_MB * 1024 * 1024
    while True:
        buf = fsrc.read(length)
        if not buf:
            break
        fdst.write(buf)


shutil.copyfileobj = _copyfileobj_patched


# ---------------- 연도 범위 ----------------
YEAR_MIN = 2026
YEAR_MAX = 2100
YEAR_CHOICES = [str(y) for y in range(YEAR_MIN, YEAR_MAX + 1)]


def clamp_year(y):
    return max(YEAR_MIN, min(YEAR_MAX, int(y)))


# ---------------- 창 크기 설정 ----------------
WIN_KEYS = [("main", "메인 창"), ("settings", "설정 창"), ("history", "이전 내역 창")]
WIN_DEFAULTS = {"main": (1011, 761), "settings": (1447, 811), "history": (1000, 560)}
WIN_MIN = {"main": (900, 600), "settings": (860, 560), "history": (700, 400)}
WIDTH_CHOICES = ["800", "900", "1000", "1100", "1200", "1280", "1400", "1600", "1800", "1920"]
HEIGHT_CHOICES = ["500", "600", "700", "780", "800", "860", "900", "1000", "1080"]


def clamp_size(key, w, h, root):
    """창 종류별 최소 크기 ~ 화면 크기 사이로 맞춘다."""
    mw, mh = WIN_MIN[key]
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    return max(mw, min(int(w), sw)), max(mh, min(int(h), sh))


def sanitize_win(raw, root):
    out = {}
    for key, _ in WIN_KEYS:
        w, h = WIN_DEFAULTS[key]
        if isinstance(raw, dict):
            v = raw.get(key)
            if isinstance(v, (list, tuple)) and len(v) == 2:
                try:
                    w, h = int(v[0]), int(v[1])
                except (TypeError, ValueError):
                    pass
        out[key] = clamp_size(key, w, h, root)
    return out


# ---------------- 글꼴 (cctv_backup_config_2.json 기준: 맑은 고딕 10pt) ----------------
FONT_CANDIDATES = ["맑은 고딕", "Malgun Gothic", "Apple SD Gothic Neo", "NanumGothic",
                   "Noto Sans CJK KR", "Noto Sans KR", "Segoe UI", "Arial"]
FONT_SIZES = [9, 10, 11, 12, 13, 14]
DEFAULT_FONT_FAMILY = "맑은 고딕"
DEFAULT_FONT_SIZE = 10


def installed_families(root):
    fams = set(tkfont.families(root))
    return [f for f in FONT_CANDIDATES if f in fams]


def pick_font_family(root):
    avail = installed_families(root)
    if DEFAULT_FONT_FAMILY in avail:
        return DEFAULT_FONT_FAMILY
    if avail:
        return avail[0]
    return tkfont.nametofont("TkDefaultFont").actual("family")


def sanitize_font(raw, root):
    avail = installed_families(root)
    default_family = pick_font_family(root)
    fam, size = default_family, DEFAULT_FONT_SIZE
    if isinstance(raw, dict):
        if raw.get("family") in avail:
            fam = raw["family"]
        try:
            s = int(raw.get("size", DEFAULT_FONT_SIZE))
            if s in FONT_SIZES:
                size = s
        except (TypeError, ValueError):
            pass
    return {"family": fam, "size": size}


# ---------------- 색상 테마 (버튼/진행 바는 기본 모양 유지) ----------------
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

# 화면 색상 탭 표시 순서: 항상 '글자색 -> 배경색'.
# 앞의 LEFT_N개는 왼쪽 묶음(창·작업 현황·제목줄·진행 현황), 나머지는 오른쪽 묶음(로그·작업 상태).
#   list_fg/list_bg = '작업 현황' 탭 전체(보기 줄 + 표 바탕 + 모든 줄 글씨)의 글자색/배경색
THEME_KEYS = [
    ("win_fg", "창 글자색"),
    ("win_bg", "창 배경색"),
    ("list_fg", "작업 현황 글자색"),
    ("list_bg", "작업 현황 배경색"),
    ("head_fg", "제목줄 글자색"),
    ("head_bg", "제목줄 배경색"),
    ("stat_fg", "진행 현황 글자색"),
    ("stat_bg", "진행 현황 배경색"),
    ("tab", "선택 탭·제목 색"),
    ("log_fg", "로그 글자색"),
    ("log_bg", "로그 배경색"),
    ("log_hl", "로그 강조 글자색"),
    ("copy", "복사 글자색"),
    ("create", "생성 글자색"),
    ("skip", "생략 글자색"),
    ("fail", "실패 글자색"),
    ("fail_bg", "실패 배경색"),
]
LEFT_N = 9

# 설정 창 항목(박스)의 윤곽선·제목 색 (굵기 line_w 는 따로 선택)
BOX_KEYS = [
    ("line", "윤곽선 색"),
    ("box_fg", "제목 글자색"),
    ("box_bg", "제목 배경색"),
]
LINE_W_CHOICES = ["1", "2", "3", "4", "5", "6"]

DEFAULT_THEME = {
    "win_fg": "#3b3226", "win_bg": "#f4efe6",
    "list_fg": "#3b3226", "list_bg": "#f8f2e7", "head_fg": "#3b3226", "head_bg": "#e8dfcf",
    "stat_fg": "#3b3226", "stat_bg": "#ece4d3", "tab": "#b07a2a",
    "log_fg": "#3b3226", "log_bg": "#fbf8f1", "log_hl": "#b45309",
    "copy": "#2f7d4f", "create": "#2a6fb0", "skip": "#9a8f80", "fail": "#b3382c",
    "fail_bg": "#f6dcd6", "status_color": "on",
    "line": "#bcb6ac", "line_w": 1, "box_fg": "#fafafa", "box_bg": "#0000ff",
}

PRESETS = {
    "기본(밝게)": dict(DEFAULT_THEME),
    "다크": {
        "win_fg": "#e6e6e6", "win_bg": "#2b2b2b",
        "list_fg": "#e6e6e6", "list_bg": "#1e1e1e", "head_fg": "#f2f2f2", "head_bg": "#3d3d3d",
        "stat_fg": "#e6e6e6", "stat_bg": "#363636", "tab": "#3b82f6",
        "log_fg": "#ffffff", "log_bg": "#000000", "log_hl": "#ffd93b",
        "copy": "#4ade80", "create": "#60a5fa", "skip": "#9ca3af", "fail": "#ff6b6b",
        "fail_bg": "#4a1f1f", "status_color": "on",
        "line": "#636363", "line_w": 1, "box_fg": "#e6e6e6", "box_bg": "#2b2b2b"},
    "로그와 같은 검정+노랑": {
        "win_fg": "#1f2f5c", "win_bg": "#f4f6fa",
        "list_fg": "#ffd93b", "list_bg": "#000000", "head_fg": "#ffd93b", "head_bg": "#333333",
        "stat_fg": "#1f2f5c", "stat_bg": "#e9eef7", "tab": "#2b5fb8",
        "log_fg": "#ffd93b", "log_bg": "#000000", "log_hl": "#ffffff",
        "copy": "#4ade80", "create": "#60a5fa", "skip": "#9ca3af", "fail": "#ff6b6b",
        "fail_bg": "#4a1f1f", "status_color": "off",
        "line": "#b4bacb", "line_w": 1, "box_fg": "#1f2f5c", "box_bg": "#f4f6fa"},
    "고대비": {
        "win_fg": "#000000", "win_bg": "#ffffff",
        "list_fg": "#000000", "list_bg": "#ffffff", "head_fg": "#ffffff", "head_bg": "#000000",
        "stat_fg": "#000000", "stat_bg": "#ffffff", "tab": "#000000",
        "log_fg": "#ffffff", "log_bg": "#000000", "log_hl": "#ffff00",
        "copy": "#006400", "create": "#0000cd", "skip": "#555555", "fail": "#b00000",
        "fail_bg": "#ffd6d6", "status_color": "on",
        "line": "#000000", "line_w": 2, "box_fg": "#000000", "box_bg": "#ffffff"},
    "눈이 편한 베이지": {
        "win_fg": "#3b3226", "win_bg": "#f4efe6",
        "list_fg": "#3b3226", "list_bg": "#fbf8f1", "head_fg": "#3b3226", "head_bg": "#e8dfcf",
        "stat_fg": "#3b3226", "stat_bg": "#ece4d3", "tab": "#b07a2a",
        "log_fg": "#3b3226", "log_bg": "#fbf8f1", "log_hl": "#b45309",
        "copy": "#2f7d4f", "create": "#2a6fb0", "skip": "#9a8f80", "fail": "#b3382c",
        "fail_bg": "#f6dcd6", "status_color": "on",
        "line": "#bdb6ac", "line_w": 1, "box_fg": "#3b3226", "box_bg": "#f4efe6"},
}
CUSTOM_PRESET = "사용자 지정"


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def contrast_fg(c):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else "#000000"


def sanitize_theme(raw):
    t = dict(DEFAULT_THEME)
    if isinstance(raw, dict):
        raw = dict(raw)
        for new, old in (("list_fg", "table_fg"), ("list_bg", "table_bg")):
            if new not in raw and old in raw:
                raw[new] = raw[old]
        for k in t:
            v = raw.get(k)
            if k == "status_color":
                if v in ("on", "off"):
                    t[k] = v
            elif k == "line_w":
                try:
                    if 1 <= int(v) <= 6:
                        t[k] = int(v)
                except (TypeError, ValueError):
                    pass
            elif isinstance(v, str) and HEX_RE.match(v):
                t[k] = v.lower()
        if "head_fg" not in raw:
            t["head_fg"] = t["list_fg"]
        if "head_bg" not in raw:
            t["head_bg"] = mix(t["list_bg"], t["list_fg"], 0.12)
        if "stat_fg" not in raw:
            t["stat_fg"] = t["win_fg"]
        if "stat_bg" not in raw:
            t["stat_bg"] = mix(t["win_bg"], t["win_fg"], 0.06)
        if "box_fg" not in raw:
            t["box_fg"] = t["win_fg"]
        if "box_bg" not in raw:
            t["box_bg"] = t["win_bg"]
        if "line" not in raw:
            t["line"] = mix(t["win_bg"], t["win_fg"], 0.3)
    return t


def guess_preset(theme):
    for name, p in PRESETS.items():
        if all(str(p[k]).lower() == str(theme.get(k)).lower() for k in p):
            return name
    return CUSTOM_PRESET


def tag_styles(t):
    bg = t["list_bg"]
    alt = mix(bg, t["list_fg"], 0.07)
    if t.get("status_color", "on") == "on":
        fg = {"복사": t["copy"], "생성": t["create"], "생략": t["skip"], "실패": t["fail"]}
    else:
        fg = {k: t["list_fg"] for k in ("복사", "생성", "생략", "실패")}
    out = {}
    for st in ("복사", "생성", "생략", "실패"):
        for par, b in ((0, bg), (1, alt)):
            out[f"{st}|{par}"] = {"foreground": fg[st],
                                  "background": t["fail_bg"] if st == "실패" else b}
    return out


# ---------------- 구분이 뚜렷한 탭 위젯 ----------------
class TabView(tk.Frame):
    def __init__(self, parent, theme):
        super().__init__(parent)
        self.theme = dict(theme)
        self.bar = tk.Frame(self)
        self.bar.pack(fill="x")
        self.body = tk.Frame(self, highlightthickness=2, bd=0)
        self.body.pack(fill="both", expand=True)
        self.body.grid_rowconfigure(0, weight=1)
        self.body.grid_columnconfigure(0, weight=1)
        self.tabs = []
        self.current = None
        self.restyle(theme)

    def add(self, text, padding=8, style="TFrame"):
        frame = ttk.Frame(self.body, padding=padding, style=style)
        frame.grid(row=0, column=0, sticky="nsew")
        lbl = tk.Label(self.bar, text=text, font="UIBold", padx=22, pady=8, cursor="hand2")
        lbl.pack(side="left", padx=(0, 4))
        lbl.bind("<Button-1>", lambda e, f=frame: self.select(f))
        self.tabs.append((lbl, frame))
        if self.current is None:
            self.select(frame)
        else:
            self.current.tkraise()
        return frame

    def select(self, frame):
        frame.tkraise()
        self.current = frame
        self.restyle(self.theme)
        self.update_idletasks()

    def restyle(self, theme):
        self.theme = dict(theme)
        accent = theme["tab"]
        idle_bg = theme["head_bg"]
        idle_fg = mix(theme["head_fg"], theme["head_bg"], 0.35)
        self.configure(bg=theme["win_bg"])
        self.bar.configure(bg=theme["win_bg"])
        self.body.configure(bg=theme["win_bg"], highlightbackground=accent, highlightcolor=accent)
        for lbl, f in self.tabs:
            if f is self.current:
                lbl.configure(bg=accent, fg=contrast_fg(accent))
            else:
                lbl.configure(bg=idle_bg, fg=idle_fg)


# ---------------- 항목(박스): 윤곽선 색·굵기, 제목 글자/배경색 조절 가능 ----------------
BOX_STYLE = {
    "line": DEFAULT_THEME["line"],
    "line_w": DEFAULT_THEME["line_w"],
    "box_fg": DEFAULT_THEME["box_fg"],
    "box_bg": DEFAULT_THEME["box_bg"],
    "win_bg": DEFAULT_THEME["win_bg"],
}
BOXES = []


class _BoxInner(tk.Frame):
    def __init__(self, master, outer):
        super().__init__(master, bd=0, highlightthickness=0)
        self._outer = outer

    def pack(self, *a, **k):
        return self._outer.pack(*a, **k)

    def grid(self, *a, **k):
        return self._outer.grid(*a, **k)

    def place(self, *a, **k):
        return self._outer.place(*a, **k)

    def pack_forget(self):
        return self._outer.pack_forget()

    def grid_forget(self):
        return self._outer.grid_forget()


class _Box:
    def __init__(self, parent, text, padding):
        if isinstance(padding, (tuple, list)):
            self.px, self.py = int(padding[0]), int(padding[1])
        else:
            self.px = self.py = int(padding)
        self.outer = tk.Frame(parent, bd=0, highlightthickness=0)
        self.border = tk.Frame(self.outer, bd=0)
        self.border.pack(fill="both", expand=True)
        self.inner = _BoxInner(self.border, self.outer)
        tk.Frame.pack(self.inner, fill="both", expand=True)
        self.title = tk.Label(self.outer, text=text, font="UIBold", bd=0, padx=4, pady=0)
        if text:
            self.title.place(x=12, y=0)
        self.has_title = bool(text)
        self.inner.box = self
        BOXES.append(self)
        self.restyle()

    def alive(self):
        try:
            return bool(self.outer.winfo_exists())
        except tk.TclError:
            return False

    def restyle(self):
        st = BOX_STYLE
        w = int(st["line_w"])
        th = (tkfont.nametofont("UIBold").metrics("linespace") + 2) if self.has_title else 0
        half = th // 2
        self.outer.configure(bg=st["win_bg"])
        self.border.configure(bg=st["win_bg"], highlightthickness=w,
                              highlightbackground=st["line"], highlightcolor=st["line"])
        self.border.pack_configure(pady=(half, 0))
        self.inner.configure(bg=st["win_bg"])
        top = max(self.py, th - half - w + 3) if self.has_title else self.py
        tk.Frame.pack_configure(self.inner, padx=self.px, pady=(top, self.py))
        self.title.configure(bg=st["box_bg"], fg=st["box_fg"])
        self.title.lift()


def BoxFrame(parent, text="", padding=0):
    return _Box(parent, text, padding).inner


def restyle_boxes():
    BOXES[:] = [b for b in BOXES if b.alive()]
    for b in BOXES:
        b.restyle()


# ---------------- 공통 헬퍼 ----------------
def center_on_screen(win, w, h):
    win.update_idletasks()
    x = max((win.winfo_screenwidth() - w) // 2, 0)
    y = max((win.winfo_screenheight() - h) // 2, 0)
    win.geometry(f"{w}x{h}+{x}+{y}")


def center_on_parent(win, parent, w, h):
    parent.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{x}+{y}")


def fmt_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def fmt_duration(sec):
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    if h:
        return f"{h}시간 {m}분 {s}초"
    if m:
        return f"{m}분 {s}초"
    return f"{s}초"


# ---------------- 증분 복사 함수 (진행률 + 파일별 이벤트) ----------------
def load_log(log_path):
    logged = {}
    if not os.path.exists(log_path):
        return logged
    with open(log_path, 'r', encoding='utf-8') as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip('\n')
            if not line.strip():
                continue
            parts = line.split('|')
            if len(parts) < 2:
                print(f"[경고] 로그 {n}번째 줄 형식 오류, 무시: {line}")
                continue
            try:
                mt = int(float(parts[1]))
            except ValueError:
                print(f"[경고] 로그 {n}번째 줄 mtime 오류, 무시: {line}")
                continue
            logged[parts[0]] = (mt, parts[2] if len(parts) >= 3 else '')
    return logged


def save_log(log_path, logged):
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    tmp = log_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        for rel, (mt, copied_at) in logged.items():
            f.write(f"{rel}|{mt}|{copied_at}\n")
    os.replace(tmp, log_path)


def incremental_copy(source_folder, target_folder, log_path, on_progress=None, on_file=None):
    logged = load_log(log_path)
    copied, skipped, failed = [], [], []

    entries = []
    for root, _, files in os.walk(source_folder):
        for name in files:
            p = os.path.join(root, name)
            try:
                size = os.path.getsize(p)
            except OSError:
                size = 0
            entries.append((root, name, size))
    total_files = len(entries)
    total_bytes = sum(e[2] for e in entries)
    done_files = done_bytes = 0
    if on_progress:
        on_progress(0, total_bytes, 0, total_files)

    try:
        for root, file_name, size in entries:
            rel_dir = os.path.relpath(root, source_folder)
            target_root = os.path.normpath(os.path.join(target_folder, rel_dir))
            src = os.path.join(root, file_name)
            dst = os.path.join(target_root, file_name)
            rel = os.path.relpath(src, source_folder)
            try:
                mt = int(os.path.getmtime(src))
                if rel in logged and logged[rel][0] == mt and os.path.exists(dst):
                    skipped.append(rel)
                    if on_file:
                        on_file("skipped", rel, size, "")
                else:
                    if on_file:
                        on_file("copying", rel, size, "")
                    os.makedirs(target_root, exist_ok=True)
                    shutil.copy2(src, dst)
                    logged[rel] = (mt, now_str())
                    copied.append(rel)
                    if on_file:
                        on_file("copied", rel, size, "")
            except Exception as e:
                failed.append((rel, str(e)))
                print(f"[복사 실패] {rel} -> {e}")
                if on_file:
                    on_file("failed", rel, size, str(e))
            done_files += 1
            done_bytes += size
            if on_progress:
                on_progress(done_bytes, total_bytes, done_files, total_files)
    finally:
        save_log(log_path, logged)
    return copied, skipped, failed


# ---------------- 설정 / 작업 이력 파일 ----------------
# [BUILD-PATCH] 2: exe로 실행하면 exe가 있는 폴더를 기준으로 한다
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "cctv_backup_config.json")
HISTORY_FILE = os.path.join(BASE_DIR, "cctv_backup_history.json")
MAX_HISTORY = 10
MAX_RUNS = 30
MAX_FILES_PER_RUN = 20000

DEFAULT_YEAR = 2026
GIS = r"D:\hasu-pc\02-GIS 관련 자료\02-동대문구 하수도 GIS (SHP) 파일\1-추가사항\CCTV촬영구간"
SETTINGS = {
    "cur_gpkg": ("금년 기동반 촬영 gpkg (파일/폴더)", GIS + r"\00-기동반 촬영\CCTV촬영구간 {year}년.gpkg", "file"),
    "prev_gpkg": ("전년도 통합본 gpkg (파일/폴더)", GIS + r"\CCTV촬영_통합_{prev_year}년등록(서울시_2018년누락).gpkg", "file"),
    "out_gpkg": ("병합 결과 gpkg (파일/폴더)", GIS + r"\CCTV촬영_통합_{year}년등록(서울시_2018년누락).gpkg", "file"),
    "video_src": ("CCTV 영상 원본 폴더", r"Z:\01-CCTV촬영\01-기동반\{year}년", "dir"),
    "video_dst": ("CCTV 영상 대상 폴더(구글드라이브)", r"G:\내 드라이브\01-출장소 공유폴더\03-CCTV영상\{year}년", "dir"),
    "log_dir": ("복사이력 로그 폴더(자동 생성)", r"Z:\01-CCTV촬영\01-기동반\00-복사이력_log파일", "dir"),
    "gis_dst": ("GPKG자료 대상 폴더(구글드라이브)", r"G:\내 드라이브\01-출장소 공유폴더\06-GIS자료", "dir"),
    "shp_src": ("빗물받이 준설 SHP 원본 폴더", r"\\출장소3\d\02-GIS 관련 자료(2024-09-23)\SHP 구글 업로드 파일\{year}년", "dir"),
}
BUFFER_CHOICES = ["1", "4", "8", "16", "32"]
DEFAULT_BUFFER_MB = 16

PATH_GROUPS = [
    ("소스 폴더", ["video_src", "log_dir", "shp_src"]),
    ("타겟 폴더", ["video_dst", "gis_dst"]),
    ("GPKG 파일", ["cur_gpkg", "prev_gpkg", "out_gpkg"]),
]

COPY_ITEMS = [
    ("copy_cur", "cur_target", "금년 기동반 촬영 gpkg"),
    ("copy_out", "out_target", "병합 결과 gpkg"),
    ("copy_shp", "shp_target", "빗물받이 준설 SHP 폴더"),
]
GPKG_ITEMS = [it for it in COPY_ITEMS if it[0] != "copy_shp"]
COPY_DEFAULTS = {"copy_cur": False, "copy_out": True, "copy_shp": True}
TARGET_DEFAULT = "{gis_dst}"


def _load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return default


def _save_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_config():
    return _load_json(CONFIG_FILE, {})


def save_config(cfg):
    _save_json(CONFIG_FILE, cfg)


def load_history():
    h = _load_json(HISTORY_FILE, {"runs": []})
    h.setdefault("runs", [])
    return h


def save_history(h):
    _save_json(HISTORY_FILE, h)


def resolve(template, year):
    return template.format(year=year, prev_year=year - 1)


def resolve_target(s, key, year):
    gis = resolve(s["gis_dst"], year)
    v = (s.get(key) or "").strip()
    if not v:
        return gis
    v = v.replace("{gis_dst}", gis.replace("{", "{{").replace("}", "}}"))
    return resolve(v, year)


def check_exists(path, label, is_dir=False):
    ok = os.path.isdir(path) if is_dir else os.path.isfile(path)
    if not ok:
        raise FileNotFoundError(f"{label} 경로가 없습니다: {path}")


def find_input(path, pattern):
    if os.path.isfile(path):
        return path
    if os.path.isdir(path):
        pat = pattern.lower()
        cands = [os.path.join(path, n) for n in os.listdir(path)
                 if fnmatch.fnmatch(n.lower(), pat) and os.path.isfile(os.path.join(path, n))]
        if cands:
            return max(cands, key=os.path.getmtime)
    return None


def output_path(path, year):
    if os.path.isdir(path):
        return os.path.join(path, f"CCTV촬영_통합_{year}년등록(서울시_2018년누락).gpkg")
    return path


def output_dirs(year, s):
    out = resolve(s["out_gpkg"], year)
    out_dir = os.path.dirname(out) if out.lower().endswith(".gpkg") else out
    lst = [
        ("CCTV 영상 대상", resolve(s["video_dst"], year)),
        ("복사이력 로그", resolve(s["log_dir"], year)),
        ("GPKG자료 대상", resolve(s["gis_dst"], year)),
    ]
    if s.get("copy_out", True):
        lst.insert(1, ("병합 결과 gpkg", out_dir))
    for flag, key, name in COPY_ITEMS:
        if s.get(flag):
            lst.append((f"{name} 복사 대상", resolve_target(s, key, year)))
    return lst


def ensure_output_dirs(year, s):
    created, failed, seen = [], [], set()
    for name, path in output_dirs(year, s):
        if not path or path in seen:
            continue
        seen.add(path)
        if os.path.isdir(path):
            continue
        try:
            os.makedirs(path, exist_ok=True)
            created.append((name, path))
        except Exception as e:
            failed.append((name, path, str(e)))
    return created, failed


# ---------------- 작업 컨텍스트 (진행률 / 파일 현황 전달) ----------------
class Ctx:
    def __init__(self, q, idx, n, name, shared):
        self.q, self.idx, self.n, self.name, self.shared = q, idx, n, name, shared
        self.frac = 0.0
        self.text = ""

    def prog(self, frac, text=""):
        self.frac, self.text = max(0.0, min(1.0, frac)), text
        self._send(text)

    def current(self, rel):
        self._send(f"{self.text} · 복사 중: {rel}")

    def _send(self, text):
        pct = (self.idx + self.frac) / self.n * 100
        self.shared["pct"] = pct
        self.q.put(("progress", pct, f"[{self.idx + 1}/{self.n}] {self.name} · {text}"))

    def rec(self, status, rel, size=0, note=""):
        t = datetime.datetime.now().strftime("%H:%M:%S")
        self.q.put(("rec", (t, self.name, status, rel, int(size), note)))

    def file_cb(self):
        kr = {"copied": "복사", "skipped": "생략", "failed": "실패"}

        def cb(st, rel, size, note=""):
            if st == "copying":
                self.current(rel)
            else:
                self.rec(kr[st], rel, size, note)
        return cb


# ---------------- 개별 작업 ----------------
def task_merge(year, s, ctx):
    print(f"\n===== [1] CCTV촬영 파일 병합 ({year}년) =====")
    if not s.get("copy_out", True):
        print("[건너뜀] 병합 결과 gpkg를 만들지 않습니다 (GIS 파일 복사의 '병합 결과 gpkg' 체크 해제)")
        ctx.prog(1.0, "병합 건너뜀 (체크 해제)")
        return
    cur_set = resolve(s["cur_gpkg"], year)
    prev_set = resolve(s["prev_gpkg"], year)
    cur_path = find_input(cur_set, f"CCTV촬영구간 {year}년*.gpkg")
    prev_path = find_input(prev_set, f"CCTV촬영_통합_{year - 1}년등록*.gpkg")
    out_path = output_path(resolve(s["out_gpkg"], year), year)

    missing = []
    if prev_path is None:
        missing.append((f"{year - 1}년 통합본", prev_set))
    if cur_path is None:
        missing.append((f"{year}년 촬영본", cur_set))
    if missing:
        for label, p in missing:
            print(f"[건너뜀] {label} 파일이 없습니다: {p}")
            ctx.rec("생략", f"병합 건너뜀 · {label} 없음", 0, p)
        print("입력 파일이 없어 병합을 건너뜁니다. (결과 파일을 만들지 않음)")
        ctx.prog(1.0, "병합 건너뜀 (입력 파일 없음)")
        return
    print(f"전년도 통합본: {prev_path}")
    print(f"금년 촬영본: {cur_path}")

    ctx.prog(0.0, "금년 기동반 gpkg 읽는 중")
    cur = gpd.read_file(cur_path)
    cur = cur[['geometry', '민원번호', '주소', '촬영내용', '촬영자', '촬영일',
               '관로상태', '관로상태A', '관로상태B', '관로상태C', '비고', 'CCTV파일']].copy()
    cur['촬영처'] = '기동반'
    cur['촬영일'] = cur['촬영일'].astype(str)
    cur['촬영년도'] = cur['촬영일'].str.slice(stop=4)

    ctx.prog(0.15, "전년도 통합본 gpkg 읽는 중")
    total = gpd.read_file(prev_path)

    ctx.prog(0.55, "병합 및 컬럼 계산 중")
    df = pd.concat([total, cur], ignore_index=True)
    df['공유'] = df['CCTV파일'].str.lower().str.replace('z:', r'\\qgis', n=1, regex=False)
    df['연장[m]'] = df.geometry.length.round(2)
    df['촬영년월'] = pd.to_datetime(df['촬영일'], errors='coerce').dt.strftime('%Y-%m')

    ctx.prog(0.75, "결과 gpkg 저장 중")
    df.to_file(out_path, driver="GPKG")
    ctx.rec("생성", os.path.basename(out_path), os.path.getsize(out_path), os.path.dirname(out_path))
    ctx.prog(1.0, "병합 완료")
    print(f"저장: {out_path}")
    print("CCTV촬영 파일 병합 완료")


def task_video(year, s, ctx):
    print(f"\n===== [2] CCTV 영상 증분 복사 ({year}년) =====")
    src = resolve(s["video_src"], year)
    dst = resolve(s["video_dst"], year)
    check_exists(src, "영상 원본 폴더", is_dir=True)
    log = os.path.join(resolve(s["log_dir"], year), f'{year}년_복사된_파일_목록(로그파일).txt')

    ctx.prog(0.0, "파일 목록 확인 중")

    def on_p(db, tb, df, tf):
        frac = db / tb if tb else (df / tf if tf else 1.0)
        ctx.prog(frac, f"파일 {df}/{tf} · {fmt_size(db)}/{fmt_size(tb)}")

    copied, skipped, failed = incremental_copy(src, dst, log, on_p, ctx.file_cb())
    print('-' * 60)
    print(f"{len(copied)}개 복사 / {len(skipped)}개 생략 / {len(failed)}개 실패")
    ctx.prog(1.0, "영상 복사 완료")


def copy_gpkgs(year, s, ctx):
    out_p = output_path(resolve(s["out_gpkg"], year), year)
    found = {
        "copy_cur": find_input(resolve(s["cur_gpkg"], year), f"CCTV촬영구간 {year}년*.gpkg"),
        "copy_out": out_p if os.path.isfile(out_p) else None,
    }
    for flag, key, name in GPKG_ITEMS:
        if not s.get(flag):
            print(f"[건너뜀] {name}: 체크 해제 (복사하지 않음)")
            continue
        srcf = found[flag]
        if srcf is None:
            print(f"[건너뜀] {name}: 파일이 없어 복사하지 않습니다")
            ctx.rec("생략", f"{name} (파일 없음)", 0, "")
            continue
        try:
            dest_dir = resolve_target(s, key, year)
            dst = os.path.join(dest_dir, os.path.basename(srcf))
            if os.path.normcase(os.path.abspath(srcf)) == os.path.normcase(os.path.abspath(dst)):
                print(f"[건너뜀] {name}: 원본과 대상이 같은 위치입니다")
                ctx.rec("생략", os.path.basename(srcf), 0, "원본과 같은 위치")
                continue
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copy2(srcf, dst)
            ctx.rec("복사", os.path.basename(srcf), os.path.getsize(dst), "→ " + dest_dir)
            print(f"{name} 복사 완료 → {dest_dir}")
        except Exception as e:
            ctx.rec("실패", os.path.basename(srcf), 0, str(e))
            print(f"[오류] {name} 복사 실패: {e}")


def task_shp(year, s, ctx):
    print(f"\n===== [3] SHP(GPKG) 파일 복사 ({year}년) =====")
    dest = resolve(s["gis_dst"], year)
    os.makedirs(dest, exist_ok=True)
    ctx.prog(0.0, "gpkg 파일 복사 중")
    copy_gpkgs(year, s, ctx)
    if not s.get("copy_shp"):
        print("[건너뜀] 빗물받이 준설 SHP 폴더: 복사 사용 안 함 (체크 해제)")
        ctx.prog(1.0, "SHP 복사 건너뜀")
        return
    ctx.prog(0.1, "빗물받이 SHP 파일 목록 확인 중")

    src2 = resolve(s["shp_src"], year)
    dest2 = resolve_target(s, "shp_target", year)
    log2 = os.path.join(resolve(s["log_dir"], year), f'{year}년_SHP복사_목록(로그파일).txt')

    def on_p(db, tb, df, tf):
        frac = db / tb if tb else (df / tf if tf else 1.0)
        ctx.prog(0.1 + 0.9 * frac, f"SHP 파일 {df}/{tf} · {fmt_size(db)}/{fmt_size(tb)}")

    try:
        c, sk, f = incremental_copy(src2, dest2, log2, on_p, ctx.file_cb())
        print(f"빗물받이 준설 SHP → {dest2}: 복사 {len(c)} / 생략 {len(sk)} / 실패 {len(f)}")
    except Exception as e:
        ctx.rec("실패", src2, 0, f"네트워크 경로 오류: {e}")
        print(f"빗물받이 준설 SHP 네트워크 경로 오류: {e}")
    ctx.prog(1.0, "SHP 복사 완료")


TASKS = {
    "전체 실행 (병합 → 영상 복사 → SHP 복사)": [task_merge, task_video, task_shp],
    "CCTV촬영 파일 병합만": [task_merge],
    "CCTV 영상 복사만": [task_video],
    "SHP 파일 복사만": [task_shp],
}
TASK_NAMES = {task_merge: "병합", task_video: "영상 복사", task_shp: "SHP 복사"}


class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(text)

    def flush(self):
        pass


# ---------------- 현황 표 (Treeview + 색 지정 가능한 제목줄 + 줄무늬) ----------------
FILTERS = ["전체", "복사", "생략", "실패"]
HEADER_H = 28
TREE_COLS = [("time", "시각", 70, "center"), ("task", "작업", 80, "center"),
             ("status", "상태", 60, "center"), ("file", "파일", 420, "center"),
             ("size", "크기", 80, "center"), ("note", "비고", 220, "center")]
ANCHOR_MAP = {"center": "center", "w": "w", "e": "e"}
LOG_HL_RE = re.compile(r"^\s*(=====|\[오류\]|\[경고\]|\[건너뜀\]|\[폴더 생성\]|\[복사 실패\]|\[설정 저장|-{10,})")


def match_filter(status, flt):
    if flt == "전체":
        return True
    if flt == "복사":
        return status in ("복사", "생성")
    return status == flt


def setup_tree_field(style):
    try:
        try:
            style.element_create("CCTV.field", "from", "clam", "Treeview.field")
        except tk.TclError:
            pass
        style.layout("Treeview", [
            ("CCTV.field", {"sticky": "nswe", "border": "1", "children": [
                ("Treeview.padding", {"sticky": "nswe", "children": [
                    ("Treeview.treearea", {"sticky": "nswe"})]})]})])
        return True
    except Exception:
        return False


class TreeHeader(tk.Frame):
    def __init__(self, parent, tree, theme):
        super().__init__(parent, height=HEADER_H)
        self.tree = tree
        self.labels = []
        for col, text, _, anchor in TREE_COLS:
            lbl = tk.Label(self, text=text, font="UIBold", anchor=ANCHOR_MAP[anchor], padx=8, bd=0)
            self.labels.append((col, lbl))
        self.restyle(theme)

    def sync(self):
        h = HEADER_H
        self.configure(height=h)
        widths = [int(self.tree.column(c, "width")) for c, _ in self.labels]
        total = sum(widths)
        try:
            off = int(self.tree.xview()[0] * total) if total else 0
        except Exception:
            off = 0
        x = -off
        for (_, lbl), w in zip(self.labels, widths):
            lbl.place(x=x, y=0, width=max(w - 1, 1), height=h)
            x += w

    def restyle(self, theme):
        self.configure(bg=mix(theme["head_bg"], theme["head_fg"], 0.3))
        for _, lbl in self.labels:
            lbl.configure(bg=theme["head_bg"], fg=theme["head_fg"])


def make_tree(parent, theme):
    frame = ttk.Frame(parent, style="Status.TFrame")
    cols = tuple(c[0] for c in TREE_COLS)
    tree = ttk.Treeview(frame, columns=cols, show="tree", selectmode="extended")
    tree.column("#0", width=0, minwidth=0, stretch=False)
    for c, t, w, a in TREE_COLS:
        tree.heading(c, text=t)
        tree.column(c, width=w, anchor=a, stretch=(c in ("file", "note")))
    for tag, cfg in tag_styles(theme).items():
        tree.tag_configure(tag, **cfg)
    tree.row_n = 0

    header = TreeHeader(frame, tree, theme)
    vs = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    hs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)

    def xscroll(a, b):
        hs.set(a, b)
        header.sync()

    tree.configure(yscrollcommand=vs.set, xscrollcommand=xscroll)
    header.grid(row=0, column=0, sticky="ew")
    tree.grid(row=1, column=0, sticky="nsew")
    vs.grid(row=1, column=1, sticky="ns")
    hs.grid(row=2, column=0, sticky="ew")
    frame.rowconfigure(1, weight=1)
    frame.columnconfigure(0, weight=1)
    tree.bind("<Configure>", lambda e: tree.after_idle(header.sync))
    tree.header = header
    return frame, tree


def clear_tree(tree):
    tree.delete(*tree.get_children())
    tree.row_n = 0


def insert_rec(tree, rec, see=False):
    t, task, status, rel, size, note = rec
    tag = f"{status}|{tree.row_n % 2}"
    tree.row_n += 1
    iid = tree.insert("", "end", values=(t, task, status, rel, fmt_size(size) if size else "", note),
                      tags=(tag,))
    if see:
        tree.see(iid)


# ---------------- 설정 창 (기본 설정 / 화면 색상 / 창 크기 탭) ----------------
class SettingsDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("설정")
        self.withdraw()
        self.transient(app)
        self.orig_theme = dict(app.theme)
        self.work = dict(app.theme)
        self.orig_font = dict(app.font)
        self.work_font = dict(app.font)
        self.configure(bg=self.work["win_bg"])
        self._loading = False

        btns = ttk.Frame(self, padding=(12, 6, 12, 12))
        btns.pack(side="bottom", fill="x")
        ttk.Button(btns, text="저장", width=9, command=self.on_save).pack(side="right", padx=4)
        ttk.Button(btns, text="취소", width=9, command=self.on_cancel).pack(side="right")

        self.tv = TabView(self, self.work)
        self.tv.pack(side="top", fill="both", expand=True, padx=12, pady=(12, 4))
        app.tabviews.append(self.tv)
        self.tab_basic = self.tv.add("기본 설정", padding=12)
        self.tab_color = self.tv.add("화면 색상", padding=12)
        self.tab_size = self.tv.add("창 크기", padding=14)
        self.tab_screen = self.tv.add("화면 설정", padding=14)

        self.build_basic()
        self.build_color()
        self.build_size()
        self.build_screen()

        self.bind("<Escape>", lambda e: self.on_cancel())
        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

        self.tv.select(self.tab_basic)
        self.update_idletasks()
        w, h = app.win_size["settings"]
        self.minsize(*WIN_MIN["settings"])
        center_on_parent(self, app, w, h)
        self.deiconify()
        self.grab_set()

    def apply_theme_dict(self, theme_dict):
        self._loading = True
        for k, v in theme_dict.items():
            if k in self.cvars:
                self.cvars[k].set(v)
                self.swatches[k].configure(bg=v)
            self.work[k] = v
        self.sc_var.set(self.work.get("status_color", "on") == "on")
        self.lw_var.set(str(self.work["line_w"]))
        self._loading = False
        self.preset_var.set(guess_preset(self.work))
        self.preview()

    # ----- 탭별 기본값 복원
    def reset_basic(self):
        if not messagebox.askyesno(
            "기본값 복원",
            "'기본 설정' 탭(연도·경로·GIS 복사·복사 버퍼)을 기본값으로 되돌릴까요?",
            parent=self,
        ):
            return
        self.year_var.set(str(DEFAULT_YEAR))
        for key, (_, default, _) in SETTINGS.items():
            self.pvars[key].set(default)
        for flag, key, _ in COPY_ITEMS:
            self.fvars[flag].set(COPY_DEFAULTS[flag])
            self.pvars[key].set(TARGET_DEFAULT)
            self.sync_copy(flag, key)
        self.buf_var.set(str(DEFAULT_BUFFER_MB))

    def reset_color(self):
        if not messagebox.askyesno(
            "기본값 복원",
            "'화면 색상' 탭(색상·윤곽선·글꼴·상태별 글자색)을 기본값으로 되돌릴까요?",
            parent=self,
        ):
            return
        self.apply_theme_dict(DEFAULT_THEME)
        default_font = sanitize_font({}, self.app)
        self.font_var.set(default_font["family"])
        self.size_var.set(str(default_font["size"]))
        self.on_font_change()

    def reset_size(self):
        if not messagebox.askyesno(
            "기본값 복원",
            "'창 크기' 탭(창 크기 및 자동 기억 옵션)을 기본값으로 되돌릴까요?",
            parent=self,
        ):
            return
        self.reset_sizes()
        self.auto_var.set(True)

    # ----- 기본 설정 탭
    def build_basic(self):
        top_row = ttk.Frame(self.tab_basic)
        top_row.pack(fill="x")
        ybox = BoxFrame(top_row, text="작업 연도", padding=(10, 6))
        ybox.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(ybox, text="연도").grid(row=0, column=0, sticky="w")
        self.year_var = tk.StringVar(value=str(self.app.year))
        self.cb_year = ttk.Combobox(ybox, textvariable=self.year_var, values=YEAR_CHOICES, width=8)
        self.cb_year.grid(row=0, column=1, padx=8)
        ttk.Label(ybox, text="년").grid(row=0, column=2, sticky="w")
        ttk.Label(ybox, text=f"{YEAR_MIN}~{YEAR_MAX} 사이 선택 또는 직접 입력",
                  style="Sub.TLabel").grid(row=0, column=3, sticky="w", padx=(14, 0))
        ttk.Label(ybox, text="경로의 {year}=작업 연도, {prev_year}=전년도",
                  style="Sub.TLabel").grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))

        box = BoxFrame(self.tab_basic, text="경로 설정", padding=(8, 2))
        box.pack(fill="x", pady=(6, 0))
        self.pvars = {}
        self.pcombos = {}
        for g_title, g_keys in PATH_GROUPS:
            grp = BoxFrame(box, text=g_title, padding=(8, 2))
            grp.pack(fill="x", pady=(2, 3))
            grp.columnconfigure(1, weight=1)
            for r, key in enumerate(g_keys):
                label, default, kind = SETTINGS[key]
                ttk.Label(grp, text=label, width=30).grid(row=r, column=0, sticky="w", pady=1)
                var = tk.StringVar(value=self.app.settings[key])
                hist = self.app.cfg["history"].get(key, [])
                cb = ttk.Combobox(grp, textvariable=var,
                                  values=list(dict.fromkeys([var.get(), default] + hist)))
                cb.grid(row=r, column=1, sticky="ew", padx=6, pady=1)
                ttk.Button(grp, text="찾아보기", width=9,
                           command=lambda k=key, kd=kind: self.browse(k, kd)).grid(row=r, column=2, pady=1)
                ttk.Button(grp, text="기본값", width=7,
                           command=lambda k=key, d=default: self.pvars[k].set(d)).grid(
                    row=r, column=3, padx=(4, 0), pady=1)
                self.pvars[key] = var
                self.pcombos[key] = cb

        ttk.Label(box, text="※ gpkg 3종은 파일 경로 대신 폴더 경로만 지정해도 됩니다. "
                            "폴더면 연도에 맞는 파일을 찾아 쓰고, 입력 파일이 없으면 병합을 건너뜁니다.\n"
                            "※ 저장할 때와 실행 직전에, 없는 출력 폴더(영상 대상·병합 결과·복사이력 로그·GPKG자료 대상)는 자동으로 만듭니다.",
                  style="Sub.TLabel", justify="left").pack(anchor="w", pady=(2, 0))

        cbx = BoxFrame(self.tab_basic, padding=(8, 4),
                       text="GIS 파일 만들기·복사  (V 체크한 항목만 처리 · 해제하면 건너뜀)")
        cbx.pack(fill="x", pady=(6, 0))
        cbx.columnconfigure(1, weight=1)
        self.fvars = {}
        for r, (flag, key, name) in enumerate(COPY_ITEMS):
            fv = tk.BooleanVar(value=self.app.flags.get(flag, COPY_DEFAULTS[flag]))
            ttk.Checkbutton(cbx, text=name, variable=fv, width=24,
                            command=lambda f=flag, k=key: self.sync_copy(f, k)).grid(
                row=r, column=0, sticky="w", pady=1)
            var = tk.StringVar(value=self.app.settings[key])
            hist = self.app.cfg["history"].get(key, [])
            cb = ttk.Combobox(cbx, textvariable=var,
                              values=list(dict.fromkeys([var.get(), TARGET_DEFAULT] + hist)))
            cb.grid(row=r, column=1, sticky="ew", padx=6, pady=1)
            ttk.Button(cbx, text="찾아보기", width=9,
                       command=lambda k=key: self.browse(k, "dir")).grid(row=r, column=2, pady=1)
            ttk.Button(cbx, text="기본값", width=7,
                       command=lambda k=key: self.pvars[k].set(TARGET_DEFAULT)).grid(
                row=r, column=3, padx=(4, 0), pady=1)
            self.pvars[key] = var
            self.pcombos[key] = cb
            self.fvars[flag] = fv
        ttk.Label(cbx, text="※ 대상 폴더 기본값 {gis_dst} = 위 'GPKG자료 대상 폴더'와 같은 폴더. 다른 폴더를 직접 지정해도 됩니다.\n※ 병합 결과 gpkg: 해제하면 파일을 만들지 않고 복사도 하지 않음 / 금년 기동반 촬영 gpkg: 직접 만드는 파일이 아니라 복사만 해당 / SHP 폴더: 원본 폴더를 복사만 함",
                  style="Sub.TLabel").grid(row=len(COPY_ITEMS), column=0, columnspan=4, sticky="w", pady=(4, 0))
        for flag, key, _ in COPY_ITEMS:
            self.sync_copy(flag, key)

        buf = BoxFrame(top_row, text="복사 설정", padding=(10, 6))
        buf.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(buf, text="복사 버퍼(MB)").grid(row=0, column=0, sticky="w")
        self.buf_var = tk.StringVar(value=str(self.app.buffer_mb))
        ttk.Combobox(buf, textvariable=self.buf_var, values=BUFFER_CHOICES,
                     width=6, state="readonly").grid(row=0, column=1, padx=8)
        ttk.Label(buf, text="네트워크 드라이브는 4~16MB 권장", style="Sub.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))

        foot = ttk.Frame(self.tab_basic)
        foot.pack(fill="x", pady=(8, 0))
        ttk.Button(foot, text="기본값 복원", command=self.reset_basic).pack(side="right")

    def sync_copy(self, flag, key):
        self.pcombos[key].configure(state="normal" if self.fvars[flag].get() else "disabled")

    def browse(self, key, kind):
        init = os.path.dirname(self.pvars[key].get().split("{")[0]) or None
        if init and not os.path.isdir(init):
            init = None
        if kind == "dir":
            path = filedialog.askdirectory(initialdir=init, parent=self)
        else:
            path = filedialog.askopenfilename(
                initialdir=init, parent=self,
                filetypes=[("GeoPackage", "*.gpkg"), ("모든 파일", "*.*")])
        if path:
            self.pvars[key].set(os.path.normpath(path))

    # ----- 화면 색상 탭
    def build_color(self):
        cbox = BoxFrame(self.tab_color, text="화면 색상  (#rrggbb 직접 입력 또는 [선택] 버튼)",
                        padding=(12, 6))
        cbox.pack(fill="x")

        ttk.Label(cbox, text="프리셋").grid(row=0, column=0, sticky="w")
        self.preset_var = tk.StringVar(value=guess_preset(self.work))
        pcb = ttk.Combobox(cbox, textvariable=self.preset_var, state="readonly", width=22,
                           values=list(PRESETS) + [CUSTOM_PRESET])
        pcb.grid(row=0, column=1, columnspan=2, sticky="w", padx=8, pady=(0, 4))
        pcb.bind("<<ComboboxSelected>>", lambda e: self.on_preset())
        ttk.Button(cbox, text="색상 기본값", command=lambda: self.set_preset("기본(밝게)")).grid(
            row=0, column=3, sticky="w", pady=(0, 4))

        ttk.Label(cbox, text="창 · 작업 현황 · 제목줄 · 진행 현황", font="UIBold").grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(2, 0))
        ttk.Label(cbox, text="로그 · 작업 상태", font="UIBold").grid(
            row=1, column=5, columnspan=4, sticky="w", pady=(2, 0))

        self.cvars = {}
        self.swatches = {}
        for c in (0, 5):
            cbox.columnconfigure(c, minsize=150)
            cbox.columnconfigure(c + 2, weight=1)
        cbox.columnconfigure(4, minsize=70)
        right_n = len(THEME_KEYS) - LEFT_N
        ttk.Separator(cbox, orient="vertical").grid(
            row=1, column=4, rowspan=max(LEFT_N, right_n) + 1, sticky="ns", padx=30)

        single_gap = ("tab", "log_hl", "copy")
        for idx, (key, label) in enumerate(THEME_KEYS):
            block = 0 if idx < LEFT_N else 1
            pos = idx if block == 0 else idx - LEFT_N
            r = pos + 2
            c = block * 5
            top_gap = 7 if (pos > 0 and (key.endswith("_fg") or key in single_gap)) else 1
            ttk.Label(cbox, text=label).grid(row=r, column=c, sticky="w", pady=(top_gap, 1))
            sw = tk.Label(cbox, width=3, bg=self.work[key], relief="solid", bd=1)
            sw.grid(row=r, column=c + 1, padx=6, pady=(top_gap, 1))
            var = tk.StringVar(value=self.work[key])
            ttk.Entry(cbox, textvariable=var, width=9).grid(
                row=r, column=c + 2, padx=6, pady=(top_gap, 1), sticky="ew")
            ttk.Button(cbox, text="선택", width=5,
                       command=lambda k=key: self.choose(k)).grid(row=r, column=c + 3, pady=(top_gap, 1))
            var.trace_add("write", lambda *a, k=key: self.on_color_change(k))
            self.cvars[key] = var
            self.swatches[key] = sw

        lbox = BoxFrame(self.tab_color, text="항목 박스 윤곽선 · 제목  (설정 창의 모든 항목 박스에 적용)",
                        padding=(12, 6))
        lbox.pack(fill="x", pady=(8, 0))
        for c in (0, 5):
            lbox.columnconfigure(c, minsize=150)
            lbox.columnconfigure(c + 2, weight=1)
        lbox.columnconfigure(4, minsize=70)
        ttk.Separator(lbox, orient="vertical").grid(row=0, column=4, rowspan=2, sticky="ns", padx=30)
        self.add_color_row(lbox, 0, 0, "line", "윤곽선 색")
        ttk.Label(lbox, text="윤곽선 굵기").grid(row=1, column=0, sticky="w", pady=(4, 1))
        self.lw_var = tk.StringVar(value=str(self.work["line_w"]))
        lw = ttk.Combobox(lbox, textvariable=self.lw_var, values=LINE_W_CHOICES, state="readonly", width=5)
        lw.grid(row=1, column=2, sticky="w", padx=6, pady=(4, 1))
        ttk.Label(lbox, text="px", style="Sub.TLabel").grid(row=1, column=3, sticky="w", pady=(4, 1))
        lw.bind("<<ComboboxSelected>>", lambda e: self.on_line_w())
        self.add_color_row(lbox, 0, 5, "box_fg", "제목 글자색")
        self.add_color_row(lbox, 1, 5, "box_bg", "제목 배경색", top_gap=4)

        bottom = ttk.Frame(self.tab_color)
        bottom.pack(fill="x", pady=(8, 0))

        fbox = BoxFrame(bottom, text="글꼴", padding=(10, 6))
        fbox.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(fbox, text="글꼴").grid(row=0, column=0, sticky="w")
        self.font_var = tk.StringVar(value=self.work_font["family"])
        fam_values = list(dict.fromkeys(self.app.font_choices + [self.work_font["family"]]))
        fcb = ttk.Combobox(fbox, textvariable=self.font_var, values=fam_values, state="readonly", width=20)
        fcb.grid(row=0, column=1, padx=8, pady=1, sticky="w")
        fcb.bind("<<ComboboxSelected>>", lambda e: self.on_font_change())
        ttk.Label(fbox, text="크기").grid(row=1, column=0, sticky="w")
        self.size_var = tk.StringVar(value=str(self.work_font["size"]))
        scb = ttk.Combobox(fbox, textvariable=self.size_var, values=[str(s) for s in FONT_SIZES],
                           state="readonly", width=6)
        scb.grid(row=1, column=1, padx=8, pady=1, sticky="w")
        scb.bind("<<ComboboxSelected>>", lambda e: self.on_font_change())

        obox = BoxFrame(bottom, text="작업 현황 탭 옵션", padding=(10, 6))
        obox.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self.sc_var = tk.BooleanVar(value=(self.work.get("status_color", "on") == "on"))
        ttk.Checkbutton(obox, text="상태별 글자색 사용 (복사·생성·생략·실패)",
                        variable=self.sc_var, command=self.on_status_color).pack(anchor="w")
        ttk.Label(obox, text="끄면 모든 줄이 '작업 현황 글자색' 하나로 표시됩니다.\n"
                             "('작업 현황 글자색'을 바꾸면 자동으로 꺼집니다)",
                  style="Sub.TLabel", justify="left").pack(anchor="w", pady=(2, 0))

        foot = ttk.Frame(self.tab_color)
        foot.pack(fill="x", pady=(8, 0))
        ttk.Label(foot,
                  text="※ 작업 현황 = 메인 화면 '작업 현황' 탭 전체(보기 줄·표의 빈 바탕·파일 목록 글씨) / "
                       "제목줄 = 표 맨 위 줄 / 선택 탭·제목 색 = 선택된 탭과 창 제목\n"
                       "※ 진행 현황 = 진행 문구('[1/3] 병합 …')·복사/생략/실패 숫자·마지막 실행 줄이 놓인 바탕과 글자\n"
                       "※ '로그' 탭 색은 오른쪽 '로그 글자색 / 로그 배경색'에서 바꿉니다. 버튼과 진행 바는 기본 모양을 유지합니다.\n"
                       "※ 항목 박스 = 설정 창의 '작업 연도·경로 설정·복사 설정·글꼴…' 같은 네모 칸. 선 모양(사각 윤곽선 + 왼쪽 위 제목)은 그대로이고 색·굵기·제목 색만 바뀝니다.",
                  style="Sub.TLabel", justify="left").pack(side="left", anchor="w")
        ttk.Button(foot, text="기본값 복원", command=self.reset_color).pack(side="right", anchor="s")

    def add_color_row(self, parent, r, c, key, label, top_gap=1):
        ttk.Label(parent, text=label).grid(row=r, column=c, sticky="w", pady=(top_gap, 1))
        sw = tk.Label(parent, width=3, bg=self.work[key], relief="solid", bd=1)
        sw.grid(row=r, column=c + 1, padx=6, pady=(top_gap, 1))
        var = tk.StringVar(value=self.work[key])
        ttk.Entry(parent, textvariable=var, width=9).grid(
            row=r, column=c + 2, padx=6, pady=(top_gap, 1), sticky="ew")
        ttk.Button(parent, text="선택", width=5,
                   command=lambda k=key: self.choose(k)).grid(row=r, column=c + 3, pady=(top_gap, 1))
        var.trace_add("write", lambda *a, k=key: self.on_color_change(k))
        self.cvars[key] = var
        self.swatches[key] = sw

    def on_line_w(self):
        self.work["line_w"] = int(self.lw_var.get())
        self.preset_var.set(guess_preset(self.work))
        self.preview()

    # ----- 창 크기 탭
    def build_size(self):
        box = BoxFrame(self.tab_size, text="창마다 크기 지정 (가로 × 세로, px)", padding=(14, 8))
        box.pack(fill="x")
        gap_px = int(round(self.winfo_fpixels("5c")))
        box.columnconfigure(6, weight=1)
        self.wvars, self.hvars = {}, {}
        for r, (key, label) in enumerate(WIN_KEYS):
            w, h = self.app.win_size[key]
            ttk.Label(box, text=label, font="UIBold").grid(row=r, column=0, sticky="w", pady=3, padx=(0, 16))
            wv, hv = tk.StringVar(value=str(w)), tk.StringVar(value=str(h))
            ttk.Combobox(box, textvariable=wv, values=WIDTH_CHOICES, width=7).grid(row=r, column=1, pady=3)
            ttk.Label(box, text="×").grid(row=r, column=2, padx=8)
            ttk.Combobox(box, textvariable=hv, values=HEIGHT_CHOICES, width=7).grid(row=r, column=3, pady=3)
            if key in ("main", "settings"):
                ttk.Button(box, text="현재 크기", width=10,
                           command=lambda k=key: self.use_current(k)).grid(
                    row=r, column=4, pady=3, padx=(gap_px, 0))
            mw, mh = WIN_MIN[key]
            ttk.Label(box, text=f"최소 {mw}×{mh}", style="Sub.TLabel").grid(
                row=r, column=5, padx=(14, 0), sticky="w")
            self.wvars[key], self.hvars[key] = wv, hv

        opt = BoxFrame(self.tab_size, text="옵션", padding=12)
        opt.pack(fill="x", pady=(10, 0))
        self.auto_var = tk.BooleanVar(value=self.app.win_auto)
        ttk.Checkbutton(opt, text="창을 닫을 때 현재 크기를 자동으로 기억 (마우스로 늘리거나 줄인 크기 유지)",
                        variable=self.auto_var).pack(anchor="w")
        ttk.Button(opt, text="모든 창 기본 크기로", command=self.reset_sizes).pack(anchor="w", pady=(8, 0))

        foot = ttk.Frame(self.tab_size)
        foot.pack(fill="x", pady=(10, 0))
        ttk.Label(foot,
                  text="※ 메인 창은 저장하면 바로 바뀌고, 설정 창·이전 내역 창은 다음에 열 때 적용됩니다.\n"
                       "※ 입력한 크기는 최소 크기와 모니터 해상도 범위를 벗어날 수 없습니다.",
                  style="Sub.TLabel", justify="left").pack(side="left", anchor="w")
        ttk.Button(foot, text="기본값 복원", command=self.reset_size).pack(side="right", anchor="s")

    def use_current(self, key):
        win = self.app if key == "main" else self
        w, h = clamp_size(key, win.winfo_width(), win.winfo_height(), self)
        self.wvars[key].set(str(w))
        self.hvars[key].set(str(h))

    def reset_sizes(self):
        for key, _ in WIN_KEYS:
            w, h = WIN_DEFAULTS[key]
            self.wvars[key].set(str(w))
            self.hvars[key].set(str(h))

    def read_sizes(self):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        out = {}
        for key, label in WIN_KEYS:
            ws, hs = self.wvars[key].get().strip(), self.hvars[key].get().strip()
            if not (ws.isdigit() and hs.isdigit()):
                raise ValueError(f"'{label}' 크기는 숫자(px)로 입력하세요.")
            w, h = int(ws), int(hs)
            mw, mh = WIN_MIN[key]
            if not (mw <= w <= sw and mh <= h <= sh):
                raise ValueError(f"'{label}' 크기는 {mw}×{mh} 이상, 화면({sw}×{sh}) 이하여야 합니다.")
            out[key] = (w, h)
        return out

    # ----- 색상/글꼴 동작
    def choose(self, key):
        res = colorchooser.askcolor(color=self.work[key], parent=self, title="색상 선택")
        if res and res[1]:
            self.cvars[key].set(res[1].lower())

    def on_font_change(self):
        self.work_font = {"family": self.font_var.get(), "size": int(self.size_var.get())}
        self.app.apply_font(self.work_font)

    def on_status_color(self):
        self.work["status_color"] = "on" if self.sc_var.get() else "off"
        self.preset_var.set(guess_preset(self.work))
        self.preview()

    def set_preset(self, name):
        if name in PRESETS:
            self.apply_theme_dict(PRESETS[name])

    def on_preset(self):
        name = self.preset_var.get()
        if name in PRESETS:
            self.set_preset(name)

    def on_color_change(self, key):
        if self._loading:
            return
        v = self.cvars[key].get().strip()
        if HEX_RE.match(v):
            self.work[key] = v.lower()
            self.swatches[key].configure(bg=v)
            if key == "list_fg" and self.work.get("status_color") == "on":
                self.work["status_color"] = "off"
                self.sc_var.set(False)
            self.preset_var.set(guess_preset(self.work))
            self.preview()

    def preview(self):
        self.configure(bg=self.work["win_bg"])
        self.app.apply_theme(self.work)

    # ----- 저장 / 취소
    # ----- [SCREEN-PATCH] 화면 설정 탭 v2
    def build_screen(self):
        app = self.app
        st = dict(app.title_style)
        self.orig_title = dict(st)
        self._title_loading = True
        self._pv_w = 0
        self._pv_img = None
        self.tvars = {
            "use_image": tk.BooleanVar(value=st["use_image"]),
            "image": tk.StringVar(value=st["image"]),
            "img_w": tk.StringVar(value=str(st["img_w"])),
            "img_h": tk.StringVar(value=str(st["img_h"])),
            "keep_ratio": tk.BooleanVar(value=st["keep_ratio"]),
            "img_align": tk.StringVar(value=st["img_align"]),
            "img_x": tk.StringVar(value=str(st["img_x"])),
            "img_y": tk.StringVar(value=str(st["img_y"])),
            "follow": tk.BooleanVar(value=st["follow"]),
            "font": tk.StringVar(value=st["font"] or TITLE_AUTO),
            "size": tk.StringVar(value=str(st["size"]) if st["size"] else TITLE_AUTO),
            "color": tk.StringVar(value=st["color"] or TITLE_AUTO),
            "align": tk.StringVar(value=st["align"]),
            "x": tk.StringVar(value=str(st["x"])),
            "y": tk.StringVar(value=str(st["y"])),
        }
        v = self.tvars
        page = self.tab_screen
        page.columnconfigure(0, weight=1, uniform="scr")
        page.columnconfigure(1, weight=1, uniform="scr")
        aligns = (("왼쪽", "left"), ("가운데", "center"), ("오른쪽", "right"))

        # ---- 왼쪽: 메인 화면 이미지 (크기·위치)
        ibox = _box_frame(page, "메인 화면 이미지", (12, 6))
        ibox.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ibox.columnconfigure(1, weight=1)
        ttk.Checkbutton(ibox, text="이미지 표시", variable=v["use_image"]).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(ibox, text="이미지 파일").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(ibox, textvariable=v["image"]).grid(row=1, column=1, sticky="ew", padx=6, pady=3)
        brow = ttk.Frame(ibox)
        brow.grid(row=2, column=1, sticky="w", padx=6)
        ttk.Button(brow, text="찾아보기", width=9, command=self.pick_title_image).pack(side="left")
        ttk.Button(brow, text="기본 이미지", width=11, command=lambda: v["image"].set("")).pack(side="left", padx=4)
        ttk.Label(ibox, text="사용 가능한 파일: " + image_types_text() + "\n칸이 비어 있으면 기본 이미지를 씁니다.",
                  style="Sub.TLabel", justify="left").grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 6))
        ttk.Label(ibox, text="크기").grid(row=4, column=0, sticky="w", pady=3)
        srow = ttk.Frame(ibox)
        srow.grid(row=4, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(srow, text="가로").pack(side="left")
        self.sp_img_w = ttk.Spinbox(srow, from_=16, to=400, width=5, textvariable=v["img_w"])
        self.sp_img_w.pack(side="left", padx=(4, 10))
        ttk.Label(srow, text="세로").pack(side="left")
        ttk.Spinbox(srow, from_=16, to=300, width=5, textvariable=v["img_h"]).pack(side="left", padx=(4, 4))
        ttk.Label(srow, text="px").pack(side="left")
        ttk.Checkbutton(ibox, text="가로세로 비율 유지 (세로 크기 기준)", variable=v["keep_ratio"]).grid(
            row=5, column=1, sticky="w", padx=6)
        ttk.Label(ibox, text="가로 위치").grid(row=6, column=0, sticky="w", pady=(8, 3))
        arow = ttk.Frame(ibox)
        arow.grid(row=6, column=1, sticky="w", padx=6, pady=(8, 3))
        for text, val in aligns:
            ttk.Radiobutton(arow, text=text, value=val, variable=v["img_align"]).pack(side="left", padx=(0, 10))
        ttk.Label(ibox, text="간격").grid(row=7, column=0, sticky="w", pady=3)
        prow = ttk.Frame(ibox)
        prow.grid(row=7, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(prow, text="가로").pack(side="left")
        ttk.Spinbox(prow, from_=-1000, to=2000, width=6, textvariable=v["img_x"]).pack(side="left", padx=(4, 10))
        ttk.Label(prow, text="위쪽").pack(side="left")
        ttk.Spinbox(prow, from_=0, to=300, width=5, textvariable=v["img_y"]).pack(side="left", padx=(4, 4))
        ttk.Label(prow, text="px").pack(side="left")

        # ---- 오른쪽: 제목 글씨 (글꼴·색·위치)
        fbox = _box_frame(page, "제목 글씨", (12, 6))
        fbox.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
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
        ttk.Checkbutton(fbox, text="이미지 옆에 자동으로 붙이기 (이미지를 따라 이동)", variable=v["follow"]).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(10, 3))
        ttk.Label(fbox, text="가로 위치").grid(row=4, column=0, sticky="w", pady=3)
        tarow = ttk.Frame(fbox)
        tarow.grid(row=4, column=1, sticky="w", padx=6, pady=3)
        self.text_pos_widgets = []
        for text, val in aligns:
            rb = ttk.Radiobutton(tarow, text=text, value=val, variable=v["align"])
            rb.pack(side="left", padx=(0, 10))
            self.text_pos_widgets.append(rb)
        ttk.Label(fbox, text="간격").grid(row=5, column=0, sticky="w", pady=3)
        tprow = ttk.Frame(fbox)
        tprow.grid(row=5, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(tprow, text="가로").pack(side="left")
        sx = ttk.Spinbox(tprow, from_=-1000, to=2000, width=6, textvariable=v["x"])
        sx.pack(side="left", padx=(4, 10))
        ttk.Label(tprow, text="위쪽").pack(side="left")
        sy = ttk.Spinbox(tprow, from_=0, to=300, width=5, textvariable=v["y"])
        sy.pack(side="left", padx=(4, 4))
        ttk.Label(tprow, text="px").pack(side="left")
        self.text_pos_widgets += [sx, sy]
        ttk.Label(fbox, text="이미지와 글씨는 각각 따로 위치를 정합니다.\n(자동으로 붙이기를 끄면 글씨 위치를 직접 정할 수 있습니다.)",
                  style="Sub.TLabel", justify="left").grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))

        # ---- 미리보기 (메인 화면 제목 부분을 줄여서 표시)
        pv = _box_frame(page, "미리보기 (메인 화면 제목 부분, 축소)", (12, 6))
        pv.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.pv_canvas = tk.Canvas(pv, height=80, bd=0, highlightthickness=1)
        self.pv_canvas.pack(fill="x")
        self.pv_canvas.bind("<Configure>", self._on_preview_configure)

        foot = ttk.Frame(page)
        foot.grid(row=2, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Label(foot, text="바꾸는 즉시 메인 화면에도 미리 반영됩니다. [저장]으로 확정, [취소]하면 원래대로 돌아갑니다.",
                  style="Sub.TLabel").pack(side="left")
        ttk.Button(foot, text="기본값으로", command=self.reset_screen).pack(side="right")

        self._title_loading = False
        for var in v.values():
            var.trace_add("write", lambda *a: self.on_title_change())
        self.update_screen_state()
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
                "img_w": num("img_w", "이미지 가로", 16, 400), "img_h": num("img_h", "이미지 세로", 16, 300),
                "keep_ratio": bool(v["keep_ratio"].get()),
                "img_align": v["img_align"].get(),
                "img_x": num("img_x", "이미지 가로 간격", -1000, 2000),
                "img_y": num("img_y", "이미지 위쪽 간격", 0, 300),
                "follow": bool(v["follow"].get()),
                "font": fam, "size": size, "color": col.lower(),
                "align": v["align"].get(),
                "x": num("x", "글씨 가로 간격", -1000, 2000), "y": num("y", "글씨 위쪽 간격", 0, 300)}

    def update_screen_state(self):
        keep = bool(self.tvars["keep_ratio"].get())
        self.sp_img_w.configure(state="disabled" if keep else "normal")
        st = "disabled" if self.tvars["follow"].get() else "normal"
        for w in self.text_pos_widgets:
            w.configure(state=st)

    def refresh_title_swatch(self):
        col = self.tvars["color"].get().strip()
        if not HEX_RE.match(col):
            col = self.app.theme.get("tab", "#888888")
        self.title_swatch.configure(bg=col)

    def on_title_change(self):
        if self._title_loading:
            return
        self.update_screen_state()
        self.refresh_title_swatch()
        try:
            st = self.read_screen()
        except ValueError:
            self.draw_title_preview(None)
            return
        self.app.set_title_style(st)
        self.draw_title_preview(st)

    def _on_preview_configure(self, e):
        if e.width != self._pv_w:
            self._pv_w = e.width
            self.draw_title_preview()

    def draw_title_preview(self, st="auto"):
        c = self.pv_canvas
        app = self.app
        c.delete("all")
        c.configure(bg=app.theme["win_bg"], highlightbackground=app.theme.get("line", "#999999"))
        if st == "auto":
            try:
                st = self.read_screen()
            except ValueError:
                st = None
        cw = max(200, c.winfo_width())
        if st is None:
            c.create_text(10, 10, anchor="nw", fill=app.theme["win_fg"], text="입력값을 확인하세요.")
            return
        s = cw / max(600, app.winfo_width())
        iw = ih = 0
        p = None
        if st["use_image"]:
            p = logo_path(st["image"])
            dims = logo_dims(self, p, st["img_w"], st["img_h"], st["keep_ratio"]) if p else None
            if dims:
                iw, ih = dims
        fam = st["font"] or app.font["family"]
        size = st["size"] or (int(app.font["size"]) + 6)
        real = tkfont.Font(root=self, family=fam, size=size, weight="bold")
        tw, th = real.measure(APP_TITLE), real.metrics("linespace")
        (ix, iy), (tx, ty), H = compute_title_layout(st, max(600, app.winfo_width()), iw, ih, tw, th)
        c.configure(height=max(50, int(H * s) + 6))
        if iw:
            self._pv_img = make_logo(self, p, max(1, int(iw * s)), max(1, int(ih * s)))
            if self._pv_img is not None:
                c.create_image(int(ix * s), int(iy * s), anchor="nw", image=self._pv_img)
        pvf = tkfont.Font(root=self, family=fam, size=max(6, int(round(size * s))), weight="bold")
        c.create_text(int(tx * s), int(ty * s), anchor="nw", text=APP_TITLE, font=pvf,
                      fill=st["color"] or app.theme["tab"])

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
        if pil_ok():
            types = [("그림 파일", "*.png *.jpg *.jpeg *.gif *.bmp *.webp *.ico"), ("모든 파일", "*.*")]
        else:
            types = [("그림 파일 (PNG, GIF)", "*.png *.gif"), ("모든 파일", "*.*")]
        path = filedialog.askopenfilename(parent=self, initialdir=init, title="메인 화면 이미지 선택", filetypes=types)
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
        for k in ("use_image", "keep_ratio", "follow"):
            v[k].set(d[k])
        for k in ("img_w", "img_h", "img_x", "img_y", "x", "y"):
            v[k].set(str(d[k]))
        v["image"].set("")
        v["img_align"].set(d["img_align"])
        v["align"].set(d["align"])
        v["font"].set(TITLE_AUTO)
        v["size"].set(TITLE_AUTO)
        v["color"].set(TITLE_AUTO)
        self._title_loading = False
        self.on_title_change()

    def on_cancel(self):
        self.app.set_title_style(self.orig_title)
        self.app.apply_font(self.orig_font)
        self.app.apply_theme(self.orig_theme)
        if self.app.win_auto:
            self.app.remember_size("settings", self)
        self.destroy()

    def on_save(self):
        y = self.year_var.get().strip()
        if not (y.isdigit() and len(y) == 4 and YEAR_MIN <= int(y) <= YEAR_MAX):
            self.tv.select(self.tab_basic)
            messagebox.showerror("오류", f"연도는 {YEAR_MIN}~{YEAR_MAX} 사이의 4자리 숫자여야 합니다.", parent=self)
            self.cb_year.focus_set()
            return
        paths = {k: v.get().strip() for k, v in self.pvars.items()}
        if any(not v for v in paths.values()):
            self.tv.select(self.tab_basic)
            messagebox.showerror("오류", "비어 있는 경로가 있습니다.", parent=self)
            return
        try:
            for v in paths.values():
                resolve(v.replace("{gis_dst}", "x"), 2000)
        except (KeyError, IndexError, ValueError) as e:
            self.tv.select(self.tab_basic)
            messagebox.showerror(
                "오류", f"자리표시자가 잘못되었습니다: {e}\n{{year}}, {{prev_year}}만 사용하세요.", parent=self)
            return
        for key, label in THEME_KEYS + BOX_KEYS:
            if not HEX_RE.match(self.cvars[key].get().strip()):
                self.tv.select(self.tab_color)
                messagebox.showerror("오류", f"'{label}' 값이 올바르지 않습니다.\n#rrggbb 형식으로 입력하세요. 예: #1a2b3c",
                                     parent=self)
                return
        try:
            sizes = self.read_sizes()
        except ValueError as e:
            self.tv.select(self.tab_size)
            messagebox.showerror("오류", str(e), parent=self)
            return
        if not self.validate_screen():
            return
        self.app.apply_all(int(y), paths, int(self.buf_var.get()), self.work, self.work_font,
                           sizes, self.auto_var.get(), {f: v.get() for f, v in self.fvars.items()})
        self.destroy()


# ---------------- 이전 작업 내역 창 ----------------
def run_label(run):
    c = run.get("counts", {})
    state = "" if run.get("ok", True) else " [오류/중단]"
    return (f"{run.get('start', '?')} · {run.get('year', '?')}년 · {run.get('task', '')} · "
            f"복사 {c.get('복사', 0)} / 생략 {c.get('생략', 0)} / 실패 {c.get('실패', 0)}{state}")


class HistoryDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("이전 작업 내역")
        self.withdraw()
        self.transient(app)
        self.configure(bg=app.theme["win_bg"])
        self.runs = list(reversed(app.history["runs"]))
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        top = ttk.Frame(self, padding=12)
        top.pack(fill="x")
        ttk.Label(top, text="실행 기록").pack(side="left")
        self.sel = tk.StringVar()
        self.cb = ttk.Combobox(top, textvariable=self.sel, state="readonly",
                               values=[run_label(r) for r in self.runs])
        self.cb.pack(side="left", fill="x", expand=True, padx=8)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.show())

        self.info = tk.StringVar()
        ttk.Label(self, textvariable=self.info, style="Sub.TLabel").pack(anchor="w", padx=12)

        frame, self.tree = make_tree(self, app.theme)
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        w, h = app.win_size["history"]
        self.minsize(*WIN_MIN["history"])
        center_on_parent(self, app, w, h)
        self.deiconify()
        if self.runs:
            self.cb.current(0)
            self.show()
        else:
            self.info.set("저장된 작업 내역이 없습니다.")

    def on_close(self):
        if self.app.win_auto:
            self.app.remember_size("history", self)
        self.destroy()

    def show(self):
        i = self.cb.current()
        if i < 0:
            return
        run = self.runs[i]
        clear_tree(self.tree)
        for rec in run.get("files", []):
            insert_rec(self.tree, tuple(rec))
        c = run.get("counts", {})
        self.info.set(f"시작 {run.get('start')} ~ 종료 {run.get('end', '?')} · 소요 {run.get('duration', '?')} · "
                      f"생략 {c.get('생략', 0)}건은 목록에 저장하지 않음")


# ---------------- 메인 창 ----------------
APP_TITLE = "CCTV촬영 일괄처리 / SHP파일 생성"


# ---------------- 창(제목 표시줄) 아이콘 [ICON-PATCH] ----------------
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


# ---------------- 메인 화면 제목 왼쪽 로고 [LOGO-PATCH] ----------------
def load_title_logo(win):
    # cctv_icon_40.png 를 읽어 PhotoImage 로 돌려준다. 파일이 없으면 None(제목만 표시).
    try:
        p = _find_res("cctv_icon_40.png")
        if p:
            return tk.PhotoImage(master=win, file=p)
    except Exception:
        pass
    return None


# ---------------- 메인 화면 제목(이미지+글씨) 설정 [SCREEN-PATCH] v2 ----------------
TITLE_AUTO = "(자동)"
DEFAULT_TITLE_STYLE = {"use_image": True, "image": "", "img_w": 40, "img_h": 212, "keep_ratio": True,
                       "img_align": "left", "img_x": 33, "img_y": 14,
                       "follow": False,
                       "font": "", "size": 26, "color": "",
                       "align": "center", "x": 123, "y": 83}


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

    for k in ("use_image", "keep_ratio", "follow"):
        if k in raw:
            st[k] = bool(raw[k])
    for k in ("image", "font"):
        if isinstance(raw.get(k), str):
            st[k] = raw[k].strip()
    if isinstance(raw.get("color"), str) and HEX_RE.match(raw["color"].strip()):
        st["color"] = raw["color"].strip().lower()
    for k in ("img_align", "align"):
        if raw.get(k) in ("left", "center", "right"):
            st[k] = raw[k]
    _int("img_w", 16, 400)
    _int("img_h", 16, 300)
    _int("size", 0, 72)
    _int("img_x", -1000, 2000)
    _int("img_y", 0, 300)
    _int("x", -1000, 2000)
    _int("y", 0, 300)
    return st


def pil_ok():
    try:
        import PIL.Image
        import PIL.ImageTk
        return True
    except Exception:
        return False


def image_types_text():
    if pil_ok():
        return "PNG, JPG(JPEG), GIF, BMP, WEBP, ICO"
    return "PNG, GIF  (JPG 등은 Pillow 설치 후 사용 가능)"


def logo_path(path):
    if path and os.path.isfile(path):
        return path
    return _find_res("cctv_icon_40.png") or _find_res("cctv_icon.png")


def logo_dims(win, p, w, h, keep):
    # 화면에 표시할 최종 크기 (가로, 세로). 읽을 수 없는 그림이면 None.
    try:
        try:
            from PIL import Image
            with Image.open(p) as im:
                ow, oh = im.size
        except Exception:
            t = tk.PhotoImage(master=win, file=p)
            ow, oh = t.width(), t.height()
        if keep:
            return max(1, round(ow * h / oh)), int(h)
        return int(w), int(h)
    except Exception:
        return None


def make_logo(win, p, fw, fh):
    try:
        from PIL import Image, ImageTk
        im = Image.open(p).convert("RGBA").resize((max(1, int(fw)), max(1, int(fh))), Image.LANCZOS)
        return ImageTk.PhotoImage(im, master=win)
    except Exception:
        try:
            img = tk.PhotoImage(master=win, file=p)
            f = fh / max(1, img.height())
            if f >= 1.5:
                img = img.zoom(round(f))
            elif f <= 0.67:
                img = img.subsample(max(1, round(1 / f)))
            return img
        except Exception:
            return None


def compute_title_layout(st, W, iw, ih, tw, th):
    # 이미지와 글씨의 위치를 각각 계산한다. 반환: (이미지 x,y), (글씨 x,y), 제목줄 높이
    def px(align, off, w):
        if align == "right":
            return W - 16 - w - off
        if align == "center":
            return (W - w) // 2 + off
        return 16 + off

    if iw:
        ix, iy = px(st["img_align"], st["img_x"], iw), st["img_y"]
    else:
        ix = iy = 0
    if st["follow"]:
        if iw:
            if st["img_align"] == "right":
                tx = ix - 10 - tw
            else:
                tx = ix + iw + 10
            ty = max(0, iy + (ih - th) // 2)
        else:
            tx, ty = px("left", 0, tw), st["y"]
    else:
        tx, ty = px(st["align"], st["x"], tw), st["y"]
    H = max((iy + ih) if iw else 0, ty + th) + 8
    return (ix, iy), (tx, ty), H


def _box_frame(parent, text, padding):
    bf = globals().get("BoxFrame")
    if bf:
        return bf(parent, text=text, padding=padding)
    return ttk.LabelFrame(parent, text=text, padding=padding)


class App(tk.Tk):
    # [BUILD-PATCH] 3: 화면 동작 중 예기치 못한 오류를 알리고 기록
    def report_callback_exception(self, exc, val, tb):
        import traceback
        msg = "".join(traceback.format_exception(exc, val, tb))
        try:
            with open(os.path.join(BASE_DIR, "cctv_error.log"), "a", encoding="utf-8") as f:
                f.write(f"[{now_str()}]\n{msg}\n")
        except Exception:
            pass
        try:
            messagebox.showerror("오류", f"예기치 못한 오류가 발생했습니다.\n{val}\n\n자세한 내용: cctv_error.log")
        except Exception:
            pass

    def __init__(self):
        super().__init__()
        apply_window_icon(self)
        self.title(APP_TITLE)
        self.withdraw()
        self.q = queue.Queue()
        self.running = False
        self.shared = {"pct": 0.0}
        self.tabviews = []

        self.cfg = load_config()
        self.cfg.setdefault("history", {})
        last = self.cfg.get("last", {})
        self.settings = {k: last.get(k, v[1]) for k, v in SETTINGS.items()}
        self.settings.update({k: last.get(k, TARGET_DEFAULT) for _, k, _ in COPY_ITEMS})
        self.flags = {f: bool(last.get(f, d)) for f, d in COPY_DEFAULTS.items()}
        self.buffer_mb = int(last.get("buffer", DEFAULT_BUFFER_MB))
        self.year = clamp_year(last.get("year", DEFAULT_YEAR))
        self.theme = sanitize_theme(self.cfg.get("theme"))
        self.win_size = sanitize_win(self.cfg.get("win_size"), self)
        self.win_auto = bool(self.cfg.get("win_auto", True))
        self.title_style = sanitize_title_style(self.cfg.get("title"))

        self.font_choices = installed_families(self)
        self.font = sanitize_font(self.cfg.get("font"), self)
        self.f_bold = tkfont.Font(root=self, name="UIBold", family=self.font["family"],
                                  size=self.font["size"], weight="bold")
        self.f_title = tkfont.Font(root=self, name="UITitle", family=self.font["family"],
                                   size=self.font["size"] + 6, weight="bold")

        self.history = load_history()
        self.records = []
        self.counts = {"복사": 0, "생략": 0, "실패": 0}
        self.run = None

        self.style = ttk.Style(self)
        setup_tree_field(self.style)
        self.apply_font(self.font)

        self.build_title_bar()

        top = ttk.Frame(self, padding=(12, 10, 12, 10))
        top.pack(fill="x")
        top.columnconfigure(4, weight=1)

        self.year_label_var = tk.StringVar()
        ttk.Label(top, textvariable=self.year_label_var, font="UIBold").grid(
            row=0, column=0, padx=(0, 14))
        self.refresh_year_label()

        ttk.Label(top, text="작업").grid(row=0, column=1, sticky="w")
        task0 = last.get("task", list(TASKS)[0])
        self.task_var = tk.StringVar(value=task0 if task0 in TASKS else list(TASKS)[0])
        ttk.Combobox(top, textvariable=self.task_var, width=38,
                     values=list(TASKS), state="readonly").grid(row=0, column=2, padx=6)

        self.run_btn = ttk.Button(top, text="실행", width=9, command=self.on_run)
        self.run_btn.grid(row=0, column=3, padx=3)
        ttk.Button(top, text="이전 내역", width=10, command=self.open_history).grid(
            row=0, column=4, padx=3, sticky="w")
        ttk.Button(top, text="설정", width=9, command=self.open_settings).grid(row=0, column=5, sticky="e")

        self.last_run_var = tk.StringVar()
        ttk.Label(self, textvariable=self.last_run_var, style="Panel.TLabel", anchor="w",
                  padding=(12, 6)).pack(side="bottom", fill="x", padx=12, pady=(0, 10))

        pf = ttk.Frame(self, padding=(12, 0))
        pf.pack(fill="x")
        pf.columnconfigure(0, weight=1)
        self.pbar = ttk.Progressbar(pf, orient="horizontal", mode="determinate", maximum=100)
        self.pbar.grid(row=0, column=0, sticky="ew")
        self.pct_var = tk.StringVar(value="0.0%")
        ttk.Label(pf, textvariable=self.pct_var, width=7, anchor="e", font="UIBold").grid(
            row=0, column=1, padx=(8, 0))

        panel = ttk.Frame(self, style="Panel.TFrame", padding=(12, 6))
        panel.pack(fill="x", padx=12, pady=(6, 0))
        self.status_var = tk.StringVar(value="대기 중")
        ttk.Label(panel, textvariable=self.status_var, style="Panel.TLabel").pack(anchor="w")
        cf = ttk.Frame(panel, style="Panel.TFrame")
        cf.pack(fill="x", pady=(4, 0))
        self.cnt_vars = {k: tk.StringVar() for k in self.counts}
        self.cnt_labels = {}
        for k in ("복사", "생략", "실패"):
            lb = ttk.Label(cf, textvariable=self.cnt_vars[k], style="Panel.TLabel", font="UIBold")
            lb.pack(side="left", padx=(0, 20))
            self.cnt_labels[k] = lb
        self.banner_var = tk.StringVar()
        ttk.Label(cf, textvariable=self.banner_var, style="PanelSub.TLabel").pack(side="right")

        self.main_tabs = TabView(self, self.theme)
        self.main_tabs.pack(fill="both", expand=True, padx=12, pady=(8, 4))
        self.tabviews.append(self.main_tabs)

        tab1 = self.main_tabs.add("작업 현황", padding=8, style="Status.TFrame")
        fbar = ttk.Frame(tab1, style="Status.TFrame")
        fbar.pack(fill="x", pady=(0, 6))
        ttk.Label(fbar, text="보기", style="Status.TLabel").pack(side="left")
        self.filter_var = tk.StringVar(value="전체")
        fcb = ttk.Combobox(fbar, textvariable=self.filter_var, values=FILTERS, width=8, state="readonly")
        fcb.pack(side="left", padx=6)
        fcb.bind("<<ComboboxSelected>>", lambda e: self.rebuild_tree())
        self.autoscroll = tk.BooleanVar(value=True)
        ttk.Checkbutton(fbar, text="자동 스크롤", variable=self.autoscroll,
                        style="Status.TCheckbutton").pack(side="left", padx=12)
        frame, self.tree = make_tree(tab1, self.theme)
        frame.pack(fill="both", expand=True)

        tab2 = self.main_tabs.add("로그", padding=8)
        self.log = tk.Text(tab2, wrap="word", state="disabled", font="TkTextFont", padx=8, pady=6, bd=0)
        self.log.tag_configure("hl", font="UIBold")
        self.log.pack(fill="both", expand=True)

        self.apply_theme(self.theme)
        self.update_counters()
        self.load_last_run()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.poll_queue)

        self.minsize(*WIN_MIN["main"])
        w, h = self.win_size["main"]
        center_on_screen(self, w, h)
        self.deiconify()

    def remember_size(self, key, win):
        win.update_idletasks()
        self.win_size[key] = clamp_size(key, win.winfo_width(), win.winfo_height(), self)
        self.persist()

    def apply_main_size(self):
        w, h = self.win_size["main"]
        self.geometry(f"{w}x{h}")

    def apply_font(self, font):
        global HEADER_H
        fam, size = font["family"], int(font["size"])
        self.font = {"family": fam, "size": size}
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                     "TkCaptionFont", "TkIconFont", "TkTooltipFont"):
            tkfont.nametofont(name).configure(family=fam, size=size)
        self.f_bold.configure(family=fam, size=size, weight="bold")
        self.f_title.configure(family=fam, size=size + 6, weight="bold")
        HEADER_H = max(28, int(size * 2.8))
        if hasattr(self, "tree"):
            self.style.configure("Treeview", rowheight=max(22, int(size * 2.4)))
            self.tree.header.sync()
        restyle_boxes()

    def apply_theme(self, t):
        self.theme = dict(t)
        BOX_STYLE.update(line=t["line"], line_w=int(t["line_w"]), box_fg=t["box_fg"],
                         box_bg=t["box_bg"], win_bg=t["win_bg"])
        st = self.style
        bg, fg = t["win_bg"], t["win_fg"]
        lbg, lfg = t["list_bg"], t["list_fg"]
        sbg, sfg = t["stat_bg"], t["stat_fg"]
        sub = mix(fg, bg, 0.35)
        rowh = max(22, int(self.font["size"] * 2.4))

        self.configure(bg=bg)
        st.configure("TFrame", background=bg)
        st.configure("TLabel", background=bg, foreground=fg)
        st.configure("Sub.TLabel", background=bg, foreground=sub)
        st.configure("Title.TLabel", background=bg, foreground=t["tab"], font="UITitle")
        st.configure("TLabelframe", background=bg)
        st.configure("TLabelframe.Label", background=bg, foreground=fg, font="UIBold")
        st.configure("TCheckbutton", background=bg, foreground=fg)
        st.configure("TSeparator", background=mix(fg, bg, 0.6))

        st.configure("Panel.TFrame", background=sbg)
        st.configure("Panel.TLabel", background=sbg, foreground=sfg)
        st.configure("PanelSub.TLabel", background=sbg, foreground=mix(sfg, sbg, 0.35))

        st.configure("Status.TFrame", background=lbg)
        st.configure("Status.TLabel", background=lbg, foreground=lfg)
        st.configure("Status.TCheckbutton", background=lbg, foreground=lfg)
        st.configure("Treeview", background=lbg, fieldbackground=lbg, foreground=lfg, rowheight=rowh)
        st.map("Treeview", background=[("selected", "#3875d7")], foreground=[("selected", "#ffffff")],
               fieldbackground=[("disabled", lbg), ("!disabled", lbg)])

        self.log.configure(bg=t["log_bg"], fg=t["log_fg"], insertbackground=t["log_fg"])
        self.log.tag_configure("hl", foreground=t["log_hl"])
        self.cnt_labels["복사"].configure(foreground=t["copy"])
        self.cnt_labels["생략"].configure(foreground=t["skip"])
        self.cnt_labels["실패"].configure(foreground=t["fail"])
        for tag, cfg in tag_styles(t).items():
            self.tree.tag_configure(tag, **cfg)
        self.tree.header.restyle(t)

        alive = []
        for tv in self.tabviews:
            try:
                if tv.winfo_exists():
                    tv.restyle(t)
                    alive.append(tv)
            except tk.TclError:
                pass
        self.tabviews = alive
        restyle_boxes()

    def refresh_year_label(self):
        self.year_label_var.set(f"작업 연도: {self.year}년")

    def update_counters(self):
        self.cnt_vars["복사"].set(f"복사 {self.counts['복사']}")
        self.cnt_vars["생략"].set(f"생략 {self.counts['생략']}")
        self.cnt_vars["실패"].set(f"실패 {self.counts['실패']}")

    def rebuild_tree(self):
        clear_tree(self.tree)
        flt = self.filter_var.get()
        for rec in self.records:
            if match_filter(rec[2], flt):
                insert_rec(self.tree, rec)

    def load_last_run(self):
        runs = self.history["runs"]
        if not runs:
            self.last_run_var.set("마지막 실행 : 기록 없음")
            self.banner_var.set("")
            return
        run = runs[-1]
        self.records = [tuple(r) for r in run.get("files", [])]
        c = run.get("counts", {})
        self.counts = {k: c.get(k, 0) for k in self.counts}
        self.update_counters()
        self.rebuild_tree()
        self.banner_var.set(f"이전 실행 결과 표시 중 (생략 {self.counts['생략']}건은 목록에 저장되지 않음)")
        self.last_run_var.set(
            f"마지막 실행 : {run.get('end', run.get('start'))} · {run.get('year')}년 · {run.get('task')} · "
            f"소요 {run.get('duration', '?')}{'' if run.get('ok', True) else ' · 오류/중단'}")

    def open_settings(self):
        SettingsDialog(self)

    def open_history(self):
        HistoryDialog(self)

    def set_progress(self, pct, text=None):
        pct = max(0.0, min(100.0, pct))
        self.pbar["value"] = pct
        self.pct_var.set(f"{pct:.1f}%")
        if text is not None:
            self.status_var.set(text)

    def make_output_dirs(self, when):
        created, failed = ensure_output_dirs(self.year, {**self.settings, **self.flags})
        for name, path in created:
            self.append(f"[폴더 생성] ({when}) {name}: {path}\n")
        for name, path, why in failed:
            self.append(f"[경고] ({when}) {name} 폴더를 만들지 못했습니다: {path} ({why})\n")
        return created, failed

    def apply_all(self, year, paths, buffer_mb, theme, font, sizes, auto, flags):
        global BUFFER_MB
        self.year = year
        self.settings = paths
        self.flags = {f: bool(flags.get(f, COPY_DEFAULTS[f])) for f in COPY_DEFAULTS}
        self.buffer_mb = buffer_mb
        BUFFER_MB = buffer_mb
        for k, val in paths.items():
            h = self.cfg["history"].setdefault(k, [])
            if val in h:
                h.remove(val)
            h.insert(0, val)
            del h[MAX_HISTORY:]
        self.win_auto = bool(auto)
        main_changed = tuple(sizes["main"]) != tuple(self.win_size["main"])
        self.win_size = {k: tuple(v) for k, v in sizes.items()}
        self.apply_font(font)
        self.apply_theme(theme)
        self.refresh_year_label()
        if main_changed:
            self.apply_main_size()
        self.persist()
        self.append(f"[설정 저장 완료] 작업 연도 {year}년 / 복사 버퍼 {buffer_mb}MB / "
                    f"경로·GIS 복사·색상·글꼴·창 크기 적용\n")
        self.make_output_dirs("저장 시")

    # ----- [SCREEN-PATCH] 메인 화면 제목줄(이미지 + 글씨) v2
    def build_title_bar(self):
        self.title_row = ttk.Frame(self, height=60)
        self.title_row.pack(fill="x")
        self.title_logo_lbl = ttk.Label(self.title_row)
        self.title_text_lbl = ttk.Label(self.title_row, text=APP_TITLE, style="Title.TLabel")
        self.title_font = None
        self._title_img = None
        self._img_wh = (0, 0)
        self._title_W = 0
        self.title_row.bind("<Configure>", self._on_title_row_configure)
        self.apply_title_style()

    def _on_title_row_configure(self, e):
        if e.width != self._title_W:
            self._title_W = e.width
            self.layout_title()

    def set_title_style(self, st):
        self.title_style = sanitize_title_style(st)
        self.apply_title_style()

    def apply_title_style(self):
        st = self.title_style
        self._title_img = None
        self._img_wh = (0, 0)
        if st["use_image"]:
            p = logo_path(st["image"])
            dims = logo_dims(self, p, st["img_w"], st["img_h"], st["keep_ratio"]) if p else None
            if dims:
                img = make_logo(self, p, dims[0], dims[1])
                if img is not None:
                    self._title_img = img
                    self._img_wh = dims
        if self._title_img is not None:
            self.title_logo_lbl.configure(image=self._title_img)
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
        self.layout_title()

    def layout_title(self):
        st = self.title_style
        W = self._title_W or max(self.winfo_width(), 600)
        iw, ih = self._img_wh if self._title_img is not None else (0, 0)
        if (st["font"] or st["size"]) and self.title_font is not None:
            f = self.title_font
        else:
            f = tkfont.nametofont("UITitle")
        tw, th = f.measure(APP_TITLE), f.metrics("linespace")
        (ix, iy), (tx, ty), H = compute_title_layout(st, W, iw, ih, tw, th)
        if iw:
            self.title_logo_lbl.place(x=ix, y=iy)
        else:
            self.title_logo_lbl.place_forget()
        self.title_text_lbl.place(x=tx, y=ty)
        self.title_row.configure(height=H)

    def persist(self):
        self.cfg["last"] = {**self.settings, **self.flags, "task": self.task_var.get(),
                            "buffer": self.buffer_mb, "year": self.year}
        self.cfg["theme"] = dict(self.theme)
        self.cfg["font"] = dict(self.font)
        self.cfg["win_size"] = {k: list(v) for k, v in self.win_size.items()}
        self.cfg["win_auto"] = self.win_auto
        self.cfg["title"] = dict(self.title_style)
        try:
            save_config(self.cfg)
        except Exception as e:
            self.append(f"[경고] 설정 저장 실패: {e}\n")

    def on_close(self):
        if self.running and self.run:
            if not messagebox.askyesno("확인", "작업이 진행 중입니다. 종료하면 중단됩니다.\n종료할까요?"):
                return
            self.finalize_run(ok=False)
        if self.win_auto:
            self.update_idletasks()
            self.win_size["main"] = clamp_size("main", self.winfo_width(), self.winfo_height(), self)
        self.persist()
        self.destroy()

    def append(self, text):
        self.log.configure(state="normal")
        for line in text.splitlines(True):
            if LOG_HL_RE.match(line):
                self.log.insert("end", line, ("hl",))
            else:
                self.log.insert("end", line)
        self.log.see("end")
        self.log.configure(state="disabled")

    def handle_rec(self, rec):
        self.records.append(rec)
        status = rec[2]
        key = "복사" if status in ("복사", "생성") else status
        if key in self.counts:
            self.counts[key] += 1
        if self.run is not None and status != "생략":
            if len(self.run["files"]) < MAX_FILES_PER_RUN:
                self.run["files"].append(list(rec))
        if match_filter(status, self.filter_var.get()):
            insert_rec(self.tree, rec, see=self.autoscroll.get())

    def finalize_run(self, ok):
        run = self.run
        if run is None:
            return
        end = datetime.datetime.now()
        start = datetime.datetime.strptime(run["start"], "%Y-%m-%d %H:%M:%S")
        run["end"] = end.strftime("%Y-%m-%d %H:%M:%S")
        run["duration"] = fmt_duration((end - start).total_seconds())
        run["ok"] = ok
        run["counts"] = dict(self.counts)
        self.history["runs"].append(run)
        del self.history["runs"][:-MAX_RUNS]
        try:
            save_history(self.history)
        except Exception as e:
            self.append(f"[경고] 작업 내역 저장 실패: {e}\n")
        self.last_run_var.set(
            f"마지막 실행 : {run['end']} · {run['year']}년 · {run['task']} · 소요 {run['duration']}"
            f"{'' if ok else ' · 오류/중단'}")
        self.banner_var.set("현재 실행 결과 (생략 파일은 건수만 저장)")
        self.run = None

    def poll_queue(self):
        last_prog = None
        n = 0
        try:
            while n < 1500:
                item = self.q.get_nowait()
                n += 1
                if isinstance(item, tuple):
                    kind = item[0]
                    if kind == "progress":
                        last_prog = item
                    elif kind == "rec":
                        self.handle_rec(item[1])
                    elif kind == "finished":
                        _, ok, pct, text = item
                        last_prog = None
                        self.set_progress(pct, text)
                        self.finalize_run(ok)
                        self.running = False
                        self.run_btn.configure(state="normal")
                else:
                    self.append(item)
        except queue.Empty:
            pass
        if last_prog:
            self.set_progress(last_prog[1], last_prog[2])
        self.update_counters()
        self.after(100, self.poll_queue)

    def on_run(self):
        global BUFFER_MB
        BUFFER_MB = self.buffer_mb
        self.persist()
        self.make_output_dirs("실행 직전")
        funcs = TASKS[self.task_var.get()]

        self.records = []
        self.counts = {"복사": 0, "생략": 0, "실패": 0}
        clear_tree(self.tree)
        self.update_counters()
        self.banner_var.set("현재 실행 중")
        self.run = {"start": now_str(), "year": self.year, "task": self.task_var.get(), "files": []}
        self.last_run_var.set(f"실행 시작 : {self.run['start']}")
        self.set_progress(0, "시작 중")
        self.run_btn.configure(state="disabled")
        self.running = True
        threading.Thread(target=self.worker,
                         args=(funcs, self.year, {**self.settings, **self.flags}), daemon=True).start()

    def worker(self, funcs, year, s):
        old_stdout = sys.stdout
        sys.stdout = QueueWriter(self.q)
        n = len(funcs)
        ok = True
        self.shared["pct"] = 0.0
        try:
            print(f"작업 연도: {year}년 / 복사 버퍼: {BUFFER_MB}MB")
            for i, fn in enumerate(funcs):
                ctx = Ctx(self.q, i, n, TASK_NAMES[fn], self.shared)
                try:
                    fn(year, s, ctx)
                except Exception as e:
                    ok = False
                    ctx.rec("실패", fn.__name__, 0, str(e))
                    print(f"[오류] {fn.__name__}: {e}")
                    break
            print('\n' + '-' * 20, '마지막 실행 :', now_str(), '-' * 20)
        finally:
            sys.stdout = old_stdout
            if ok:
                self.q.put(("finished", True, 100.0, "모든 작업 완료"))
            else:
                self.q.put(("finished", False, self.shared["pct"], "오류로 중단됨 (로그 확인)"))


if __name__ == "__main__":
    App().mainloop()
