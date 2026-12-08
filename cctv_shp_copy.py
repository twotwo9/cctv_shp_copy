import geopandas as gpd
import pandas as pd
import datetime
import shutil
import os
import re
import sys
import json
import queue
import threading
import tkinter as tk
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
YEAR_MIN = 2025
YEAR_MAX = 2100
YEAR_CHOICES = [str(y) for y in range(YEAR_MIN, YEAR_MAX + 1)]


def clamp_year(y):
    return max(YEAR_MIN, min(YEAR_MAX, int(y)))


# ---------------- 색상 테마 (버튼/진행 바는 기본 모양 유지) ----------------
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

# 화면 색상 탭 표시 순서: 항상 '글자색 -> 배경색' (왼쪽 열 8개 / 오른쪽 열 8개)
THEME_KEYS = [
    ("win_fg", "창 글자색"),
    ("win_bg", "창 배경색"),
    ("table_fg", "작업 현황 글자색"),
    ("table_bg", "작업 현황 배경색"),
    ("list_fg", "항목 영역 글자색"),
    ("list_bg", "항목 영역 배경색"),
    ("head_fg", "제목줄 글자색"),
    ("head_bg", "제목줄 배경색"),
    ("tab", "선택 탭 색"),
    ("log_fg", "로그 글자색"),
    ("log_bg", "로그 배경색"),
    ("copy", "복사 글자색"),
    ("create", "생성 글자색"),
    ("skip", "생략 글자색"),
    ("fail", "실패 글자색"),
    ("fail_bg", "실패 배경색"),
]

PRESETS = {
    "기본(밝게)": {
        "win_fg": "#1a1a1a", "win_bg": "#f0f0f0", "table_fg": "#1a1a1a", "table_bg": "#ffffff",
        "list_fg": "#1a1a1a", "list_bg": "#ffffff", "head_fg": "#1a1a1a", "head_bg": "#e3e6ea",
        "tab": "#2563eb", "log_fg": "#1a1a1a", "log_bg": "#ffffff", "copy": "#0a7a2f",
        "create": "#0b5ed7", "skip": "#8a8a8a", "fail": "#c62828", "fail_bg": "#fdecea",
        "status_color": "on"},
    "다크": {
        "win_fg": "#e6e6e6", "win_bg": "#2b2b2b", "table_fg": "#e6e6e6", "table_bg": "#1e1e1e",
        "list_fg": "#e6e6e6", "list_bg": "#1e1e1e", "head_fg": "#f2f2f2", "head_bg": "#3d3d3d",
        "tab": "#3b82f6", "log_fg": "#d4d4d4", "log_bg": "#1e1e1e", "copy": "#4ade80",
        "create": "#60a5fa", "skip": "#9ca3af", "fail": "#ff6b6b", "fail_bg": "#4a1f1f",
        "status_color": "on"},
    "고대비": {
        "win_fg": "#000000", "win_bg": "#ffffff", "table_fg": "#000000", "table_bg": "#ffffff",
        "list_fg": "#000000", "list_bg": "#ffffff", "head_fg": "#ffffff", "head_bg": "#000000",
        "tab": "#000000", "log_fg": "#ffffff", "log_bg": "#000000", "copy": "#006400",
        "create": "#0000cd", "skip": "#555555", "fail": "#b00000", "fail_bg": "#ffd6d6",
        "status_color": "on"},
    "눈이 편한 베이지": {
        "win_fg": "#3b3226", "win_bg": "#f4efe6", "table_fg": "#3b3226", "table_bg": "#fbf8f1",
        "list_fg": "#3b3226", "list_bg": "#fbf8f1", "head_fg": "#3b3226", "head_bg": "#e8dfcf",
        "tab": "#b07a2a", "log_fg": "#3b3226", "log_bg": "#fbf8f1", "copy": "#2f7d4f",
        "create": "#2a6fb0", "skip": "#9a8f80", "fail": "#b3382c", "fail_bg": "#f6dcd6",
        "status_color": "on"},
}
CUSTOM_PRESET = "사용자 지정"
DEFAULT_THEME = PRESETS["기본(밝게)"]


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
        for k in t:
            v = raw.get(k)
            if k == "status_color":
                if v in ("on", "off"):
                    t[k] = v
            elif isinstance(v, str) and HEX_RE.match(v):
                t[k] = v.lower()
        # 예전 설정에 없는 항목은 기존 색에서 자연스럽게 이어받음
        for new, old in (("list_fg", "table_fg"), ("list_bg", "table_bg")):
            if new not in raw:
                t[new] = t[old]
        if "head_fg" not in raw:
            t["head_fg"] = t["list_fg"]
        if "head_bg" not in raw:
            t["head_bg"] = mix(t["list_bg"], t["list_fg"], 0.12)
    return t


def guess_preset(theme):
    for name, p in PRESETS.items():
        if all(str(p[k]).lower() == str(theme.get(k)).lower() for k in p):
            return name
    return CUSTOM_PRESET


def tag_styles(t):
    """작업 현황 항목(행) 스타일. 모든 행에 배경/글자색을 직접 지정해 확실히 반영되게 함."""
    bg = t["list_bg"]
    if t.get("status_color", "on") == "on":
        fg = {"복사": t["copy"], "생성": t["create"], "생략": t["skip"], "실패": t["fail"]}
    else:
        fg = {k: t["list_fg"] for k in ("복사", "생성", "생략", "실패")}
    return {
        "복사": {"foreground": fg["복사"], "background": bg},
        "생성": {"foreground": fg["생성"], "background": bg},
        "생략": {"foreground": fg["생략"], "background": bg},
        "실패": {"foreground": fg["실패"], "background": t["fail_bg"]},
    }


# ---------------- 구분이 뚜렷한 탭 위젯 ----------------
class TabView(tk.Frame):
    """선택된 탭은 강조색 배경 + 흰/검정 굵은 글자, 나머지는 회색 배경. 내용 영역에 강조색 테두리.
    모든 탭 내용을 같은 자리에 겹쳐 두고(grid) 선택한 것만 위로 올리는 방식이라,
    처음 열 때부터 모든 탭이 완전히 그려져 있다 (첫 선택 때 배경이 비는 현상 방지)."""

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
        lbl = tk.Label(self.bar, text=text, font=("", 10, "bold"), padx=20, pady=7, cursor="hand2")
        lbl.pack(side="left", padx=(0, 4))
        lbl.bind("<Button-1>", lambda e, f=frame: self.select(f))
        self.tabs.append((lbl, frame))
        if self.current is None:
            self.select(frame)
        else:
            self.current.tkraise()      # 새로 추가된 탭이 위로 올라오지 않게 현재 탭 유지
        return frame

    def select(self, frame):
        frame.tkraise()
        self.current = frame
        self.restyle(self.theme)
        self.update_idletasks()

    def restyle(self, theme):
        self.theme = dict(theme)
        accent = theme["tab"]
        idle = mix(theme["win_bg"], theme["win_fg"], 0.12)
        self.configure(bg=theme["win_bg"])
        self.bar.configure(bg=theme["win_bg"])
        self.body.configure(bg=theme["win_bg"], highlightbackground=accent, highlightcolor=accent)
        for lbl, f in self.tabs:
            if f is self.current:
                lbl.configure(bg=accent, fg=contrast_fg(accent))
            else:
                lbl.configure(bg=idle, fg=theme["win_fg"])


# ---------------- 공통 헬퍼 ----------------
def center_on_screen(win, w, h):
    win.update_idletasks()
    x = (win.winfo_screenwidth() - w) // 2
    y = (win.winfo_screenheight() - h) // 2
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
    """on_progress(done_bytes, total_bytes, done_files, total_files)
       on_file(status, rel, size, note)  status: copying / copied / skipped / failed"""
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
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "cctv_backup_config.json")
HISTORY_FILE = os.path.join(BASE_DIR, "cctv_backup_history.json")
MAX_HISTORY = 10
MAX_RUNS = 30
MAX_FILES_PER_RUN = 20000

GIS = r"D:\hasu-pc\02-GIS 관련 자료\02-동대문구 하수도 GIS (SHP) 파일\1-추가사항\CCTV촬영구간"
SETTINGS = {
    "cur_gpkg": ("금년 기동반 촬영 gpkg", GIS + r"\00-기동반 촬영\CCTV촬영구간 {year}년.gpkg", "file"),
    "prev_gpkg": ("이전 통합본 gpkg", GIS + r"\CCTV촬영_통합_{prev_year}년등록(서울시_2018년누락).gpkg", "file"),
    "out_gpkg": ("병합 결과 gpkg (출력)", GIS + r"\CCTV촬영_통합_{year}년등록(서울시_2018년누락).gpkg", "file"),
    "video_src": ("CCTV 영상 원본 폴더", r"Z:\01-CCTV촬영\01-기동반\{year}년", "dir"),
    "video_dst": ("CCTV 영상 대상 폴더(구글드라이브)", r"G:\내 드라이브\01-출장소 공유폴더\03-CCTV영상\{year}년", "dir"),
    "log_dir": ("복사이력 로그 폴더", r"Z:\01-CCTV촬영\01-기동반\00-복사이력_log파일", "dir"),
    "gis_dst": ("GIS자료 대상 폴더(구글드라이브)", r"G:\내 드라이브\01-출장소 공유폴더\06-GIS자료", "dir"),
    "shp_src": ("빗물받이 준설 SHP 원본 폴더", r"\\출장소3\d\02-GIS 관련 자료(2024-09-23)\SHP 구글 업로드 파일\{year}년", "dir"),
}
BUFFER_CHOICES = ["1", "4", "8", "16", "32"]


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


def check_exists(path, label, is_dir=False):
    ok = os.path.isdir(path) if is_dir else os.path.isfile(path)
    if not ok:
        raise FileNotFoundError(f"{label} 경로가 없습니다: {path}")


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
    cur_path = resolve(s["cur_gpkg"], year)
    prev_path = resolve(s["prev_gpkg"], year)
    out_path = resolve(s["out_gpkg"], year)
    check_exists(cur_path, "금년 기동반 gpkg")
    check_exists(prev_path, "이전 통합본 gpkg")

    ctx.prog(0.0, "금년 기동반 gpkg 읽는 중")
    cur = gpd.read_file(cur_path)
    cur = cur[['geometry', '민원번호', '주소', '촬영내용', '촬영자', '촬영일',
               '관로상태', '관로상태A', '관로상태B', '관로상태C', '비고', 'CCTV파일']].copy()
    cur['촬영처'] = '기동반'
    cur['촬영일'] = cur['촬영일'].astype(str)
    cur['촬영년도'] = cur['촬영일'].str.slice(stop=4)

    ctx.prog(0.15, "이전 통합본 gpkg 읽는 중")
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


def task_shp(year, s, ctx):
    print(f"\n===== [3] SHP(GPKG) 파일 복사 ({year}년) =====")
    dest = resolve(s["gis_dst"], year)
    os.makedirs(dest, exist_ok=True)
    ctx.prog(0.0, "통합 gpkg 복사 중")
    out_path = resolve(s["out_gpkg"], year)
    try:
        shutil.copy2(out_path, dest)
        ctx.rec("복사", os.path.basename(out_path), os.path.getsize(out_path), "→ " + dest)
        print("CCTV촬영 통합 파일 복사 완료")
    except Exception as e:
        ctx.rec("실패", os.path.basename(out_path), 0, str(e))
        print(f"CCTV촬영 통합 파일 복사 오류: {e}")
    ctx.prog(0.1, "빗물받이 SHP 파일 목록 확인 중")

    src2 = resolve(s["shp_src"], year)
    log2 = os.path.join(resolve(s["log_dir"], year), f'{year}년_SHP복사_목록(로그파일).txt')

    def on_p(db, tb, df, tf):
        frac = db / tb if tb else (df / tf if tf else 1.0)
        ctx.prog(0.1 + 0.9 * frac, f"SHP 파일 {df}/{tf} · {fmt_size(db)}/{fmt_size(tb)}")

    try:
        c, sk, f = incremental_copy(src2, dest, log2, on_p, ctx.file_cb())
        print(f"빗물받이 준설 SHP: 복사 {len(c)} / 생략 {len(sk)} / 실패 {len(f)}")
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


# ---------------- 현황 표 (Treeview + 색 지정 가능한 제목줄) ----------------
FILTERS = ["전체", "복사", "생략", "실패"]
HEADER_H = 26
TREE_COLS = [("time", "시각", 70, "center"), ("task", "작업", 80, "center"),
             ("status", "상태", 60, "center"), ("file", "파일", 420, "w"),
             ("size", "크기", 80, "e"), ("note", "비고", 220, "w")]
ANCHOR_MAP = {"center": "center", "w": "w", "e": "e"}


def match_filter(status, flt):
    if flt == "전체":
        return True
    if flt == "복사":
        return status in ("복사", "생성")
    return status == flt


class TreeHeader(tk.Frame):
    """표 위의 제목줄(시각/작업/상태/파일...). 기본 표 머리글은 색을 바꿀 수 없어 직접 그린다.
    표 열 너비와 가로 스크롤 위치를 따라가며 정렬된다."""

    def __init__(self, parent, tree, theme):
        super().__init__(parent, height=HEADER_H)
        self.tree = tree
        self.labels = []
        for col, text, _, anchor in TREE_COLS:
            lbl = tk.Label(self, text=text, font=("", 9, "bold"), anchor=ANCHOR_MAP[anchor],
                           padx=6, bd=0)
            self.labels.append((col, lbl))
        self.restyle(theme)

    def sync(self):
        widths = [int(self.tree.column(c, "width")) for c, _ in self.labels]
        total = sum(widths)
        try:
            off = int(self.tree.xview()[0] * total) if total else 0
        except Exception:
            off = 0
        x = -off
        for (_, lbl), w in zip(self.labels, widths):
            lbl.place(x=x, y=0, width=max(w - 1, 1), height=HEADER_H)
            x += w

    def restyle(self, theme):
        self.configure(bg=mix(theme["head_bg"], theme["head_fg"], 0.3))   # 칸 사이 구분선 색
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


def insert_rec(tree, rec, see=False):
    t, task, status, rel, size, note = rec
    iid = tree.insert("", "end", values=(t, task, status, rel, fmt_size(size) if size else "", note),
                      tags=(status,))
    if see:
        tree.see(iid)


# ---------------- 설정 창 (기본 설정 / 화면 색상 탭) ----------------
class SettingsDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("설정")
        self.withdraw()
        self.transient(app)
        self.orig_theme = dict(app.theme)
        self.work = dict(app.theme)
        self.configure(bg=self.work["win_bg"])
        self._loading = False

        self.tv = TabView(self, self.work)
        self.tv.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        app.tabviews.append(self.tv)
        self.tab_basic = self.tv.add("기본 설정", padding=12)
        self.tab_color = self.tv.add("화면 색상", padding=12)

        self.build_basic()
        self.build_color()

        btns = ttk.Frame(self, padding=(10, 4, 10, 10))
        btns.pack(fill="x")
        ttk.Button(btns, text="저장", command=self.on_save).pack(side="right", padx=4)
        ttk.Button(btns, text="취소", command=self.on_cancel).pack(side="right")

        self.bind("<Escape>", lambda e: self.on_cancel())
        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

        self.tv.select(self.tab_basic)
        self.update_idletasks()          # 두 탭 모두 표시 전에 레이아웃/배경을 미리 완성
        center_on_parent(self, app, 980, 680)
        self.deiconify()
        self.grab_set()

    # ----- 기본 설정 탭: 작업 연도 -> 경로 설정 -> 복사 설정
    def build_basic(self):
        ybox = ttk.LabelFrame(self.tab_basic, text="작업 연도", padding=10)
        ybox.pack(fill="x")
        ttk.Label(ybox, text="연도").grid(row=0, column=0, sticky="w")
        self.year_var = tk.StringVar(value=str(self.app.year))
        self.cb_year = ttk.Combobox(ybox, textvariable=self.year_var, values=YEAR_CHOICES, width=8)
        self.cb_year.grid(row=0, column=1, padx=8)
        ttk.Label(ybox, text="년").grid(row=0, column=2, sticky="w")
        ttk.Label(ybox, text=f"{YEAR_MIN}~{YEAR_MAX} 사이 선택 또는 직접 입력",
                  style="Sub.TLabel").grid(row=0, column=3, sticky="w", padx=(14, 0))

        box = ttk.LabelFrame(self.tab_basic, text="경로 설정  ( {year}=선택 연도, {prev_year}=전년도 )", padding=8)
        box.pack(fill="x", pady=(10, 0))
        box.columnconfigure(1, weight=1)
        self.pvars = {}
        self.pcombos = {}
        for r, (key, (label, default, kind)) in enumerate(SETTINGS.items()):
            ttk.Label(box, text=label).grid(row=r, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=self.app.settings[key])
            hist = self.app.cfg["history"].get(key, [])
            cb = ttk.Combobox(box, textvariable=var,
                              values=list(dict.fromkeys([var.get(), default] + hist)))
            cb.grid(row=r, column=1, sticky="ew", padx=6, pady=2)
            ttk.Button(box, text="찾아보기", width=9,
                       command=lambda k=key, kd=kind: self.browse(k, kd)).grid(row=r, column=2)
            ttk.Button(box, text="기본값", width=7,
                       command=lambda k=key, d=default: self.pvars[k].set(d)).grid(row=r, column=3, padx=(4, 0))
            self.pvars[key] = var
            self.pcombos[key] = cb

        buf = ttk.LabelFrame(self.tab_basic, text="복사 설정", padding=8)
        buf.pack(fill="x", pady=(10, 0))
        ttk.Label(buf, text="복사 버퍼(MB)").grid(row=0, column=0, sticky="w")
        self.buf_var = tk.StringVar(value=str(self.app.buffer_mb))
        ttk.Combobox(buf, textvariable=self.buf_var, values=BUFFER_CHOICES,
                     width=6, state="readonly").grid(row=0, column=1, padx=8)
        ttk.Label(buf, text="네트워크 드라이브는 4~16MB 권장", style="Sub.TLabel").grid(
            row=0, column=2, sticky="w")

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

    # ----- 화면 색상 탭 (항상 글자색 -> 배경색 순서)
    def build_color(self):
        cbox = ttk.LabelFrame(self.tab_color, text="화면 색상  (#rrggbb 직접 입력 또는 [선택] 버튼)", padding=12)
        cbox.pack(fill="x")

        ttk.Label(cbox, text="프리셋").grid(row=0, column=0, sticky="w")
        self.preset_var = tk.StringVar(value=guess_preset(self.work))
        pcb = ttk.Combobox(cbox, textvariable=self.preset_var, state="readonly", width=18,
                           values=list(PRESETS) + [CUSTOM_PRESET])
        pcb.grid(row=0, column=1, columnspan=2, sticky="w", padx=8, pady=(0, 8))
        pcb.bind("<<ComboboxSelected>>", lambda e: self.on_preset())
        ttk.Button(cbox, text="색상 기본값", command=lambda: self.set_preset("기본(밝게)")).grid(
            row=0, column=3, sticky="w", pady=(0, 8))

        self.cvars = {}
        self.swatches = {}
        half = (len(THEME_KEYS) + 1) // 2
        for idx, (key, label) in enumerate(THEME_KEYS):
            r = idx % half + 1
            c = (idx // half) * 5
            ttk.Label(cbox, text=label).grid(row=r, column=c, sticky="w", pady=3, padx=(0, 6))
            sw = tk.Label(cbox, width=3, bg=self.work[key], relief="solid", bd=1)
            sw.grid(row=r, column=c + 1, padx=4)
            var = tk.StringVar(value=self.work[key])
            ttk.Entry(cbox, textvariable=var, width=9).grid(row=r, column=c + 2, padx=4)
            ttk.Button(cbox, text="선택", width=5,
                       command=lambda k=key: self.choose(k)).grid(row=r, column=c + 3, padx=(0, 28))
            var.trace_add("write", lambda *a, k=key: self.on_color_change(k))
            self.cvars[key] = var
            self.swatches[key] = sw

        obox = ttk.LabelFrame(self.tab_color, text="작업 현황 항목 옵션", padding=10)
        obox.pack(fill="x", pady=(10, 0))
        self.sc_var = tk.BooleanVar(value=(self.work.get("status_color", "on") == "on"))
        ttk.Checkbutton(obox, text="상태별 글자색 사용 (복사·생성·생략·실패 색으로 표시)",
                        variable=self.sc_var, command=self.on_status_color).pack(anchor="w")
        ttk.Label(obox, text="끄면 모든 항목이 '항목 영역 글자색' 하나로 표시됩니다. 실패 항목은 배경색으로만 구분됩니다.",
                  style="Sub.TLabel").pack(anchor="w", pady=(4, 0))

        ttk.Label(self.tab_color,
                  text="※ 제목줄 = 표 맨 위의 시각·작업·상태·파일·크기·비고 줄 / 항목 영역 = 파일 목록이 보이는 곳\n"
                       "※ 작업 현황 = 표 바깥의 탭 바탕·보기 줄 / 버튼과 진행 바는 기본 모양 유지(색상 대상 아님)",
                  style="Sub.TLabel", justify="left").pack(anchor="w", pady=(10, 0))

    def choose(self, key):
        res = colorchooser.askcolor(color=self.work[key], parent=self, title="색상 선택")
        if res and res[1]:
            self.cvars[key].set(res[1].lower())

    def on_status_color(self):
        self.work["status_color"] = "on" if self.sc_var.get() else "off"
        self.preset_var.set(guess_preset(self.work))
        self.preview()

    def set_preset(self, name):
        self._loading = True
        for k, v in PRESETS[name].items():
            if k in self.cvars:
                self.cvars[k].set(v)
                self.swatches[k].configure(bg=v)
            self.work[k] = v
        self.sc_var.set(self.work.get("status_color", "on") == "on")
        self._loading = False
        self.preset_var.set(name)
        self.preview()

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
            self.preset_var.set(guess_preset(self.work))
            self.preview()

    def preview(self):
        self.configure(bg=self.work["win_bg"])
        self.app.apply_theme(self.work)

    # ----- 저장 / 취소
    def on_cancel(self):
        self.app.apply_theme(self.orig_theme)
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
                resolve(v, 2000)
        except (KeyError, IndexError, ValueError) as e:
            self.tv.select(self.tab_basic)
            messagebox.showerror(
                "오류", f"자리표시자가 잘못되었습니다: {e}\n{{year}}, {{prev_year}}만 사용하세요.", parent=self)
            return
        for key, label in THEME_KEYS:
            if not HEX_RE.match(self.cvars[key].get().strip()):
                self.tv.select(self.tab_color)
                messagebox.showerror("오류", f"'{label}' 값이 올바르지 않습니다.\n#rrggbb 형식으로 입력하세요. 예: #1a2b3c",
                                     parent=self)
                return
        self.app.apply_all(int(y), paths, int(self.buf_var.get()), self.work)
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

        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="실행 기록").pack(side="left")
        self.sel = tk.StringVar()
        self.cb = ttk.Combobox(top, textvariable=self.sel, state="readonly",
                               values=[run_label(r) for r in self.runs])
        self.cb.pack(side="left", fill="x", expand=True, padx=8)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.show())

        self.info = tk.StringVar()
        ttk.Label(self, textvariable=self.info, style="Sub.TLabel").pack(anchor="w", padx=10)

        frame, self.tree = make_tree(self, app.theme)
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        center_on_parent(self, app, 980, 540)
        self.deiconify()
        if self.runs:
            self.cb.current(0)
            self.show()
        else:
            self.info.set("저장된 작업 내역이 없습니다.")

    def show(self):
        i = self.cb.current()
        if i < 0:
            return
        run = self.runs[i]
        self.tree.delete(*self.tree.get_children())
        for rec in run.get("files", []):
            insert_rec(self.tree, tuple(rec))
        c = run.get("counts", {})
        self.info.set(f"시작 {run.get('start')} ~ 종료 {run.get('end', '?')} · 소요 {run.get('duration', '?')} · "
                      f"생략 {c.get('생략', 0)}건은 목록에 저장하지 않음")


# ---------------- 메인 창 ----------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("CCTV촬영 일괄처리 / SHP파일 생성")
        self.withdraw()
        self.q = queue.Queue()
        self.running = False
        self.shared = {"pct": 0.0}
        self.tabviews = []

        self.cfg = load_config()
        self.cfg.setdefault("history", {})
        last = self.cfg.get("last", {})
        self.settings = {k: last.get(k, v[1]) for k, v in SETTINGS.items()}
        self.buffer_mb = int(last.get("buffer", 16))
        self.year = clamp_year(last.get("year", datetime.date.today().year))
        self.theme = sanitize_theme(self.cfg.get("theme"))

        self.history = load_history()
        self.records = []
        self.counts = {"복사": 0, "생략": 0, "실패": 0}
        self.run = None

        self.style = ttk.Style(self)   # 기본 테마 유지 (버튼/진행 바 모양 변경 없음)

        # --- 상단 바 (설정 버튼은 맨 오른쪽)
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        top.columnconfigure(4, weight=1)

        self.year_label_var = tk.StringVar()
        ttk.Label(top, textvariable=self.year_label_var, font=("", 10, "bold")).grid(
            row=0, column=0, padx=(0, 12))
        self.refresh_year_label()

        ttk.Label(top, text="작업").grid(row=0, column=1, sticky="w")
        task0 = last.get("task", list(TASKS)[0])
        self.task_var = tk.StringVar(value=task0 if task0 in TASKS else list(TASKS)[0])
        ttk.Combobox(top, textvariable=self.task_var, width=38,
                     values=list(TASKS), state="readonly").grid(row=0, column=2, padx=6)

        self.run_btn = ttk.Button(top, text="실행", width=8, command=self.on_run)
        self.run_btn.grid(row=0, column=3, padx=3)
        ttk.Button(top, text="이전 내역", width=9, command=self.open_history).grid(
            row=0, column=4, padx=3, sticky="w")
        ttk.Button(top, text="설정", width=8, command=self.open_settings).grid(row=0, column=5, sticky="e")

        # --- 진행 바
        pf = ttk.Frame(self, padding=(10, 0))
        pf.pack(fill="x")
        pf.columnconfigure(0, weight=1)
        self.pbar = ttk.Progressbar(pf, orient="horizontal", mode="determinate", maximum=100)
        self.pbar.grid(row=0, column=0, sticky="ew")
        self.pct_var = tk.StringVar(value="0.0%")
        ttk.Label(pf, textvariable=self.pct_var, width=7, anchor="e").grid(row=0, column=1, padx=(8, 0))
        self.status_var = tk.StringVar(value="대기 중")
        ttk.Label(pf, textvariable=self.status_var, style="Sub.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 4))

        # --- 요약 카운터
        cf = ttk.Frame(self, padding=(10, 0))
        cf.pack(fill="x")
        self.cnt_vars = {k: tk.StringVar() for k in self.counts}
        self.cnt_labels = {}
        for k in ("복사", "생략", "실패"):
            lb = ttk.Label(cf, textvariable=self.cnt_vars[k], font=("", 10, "bold"))
            lb.pack(side="left", padx=(0, 18))
            self.cnt_labels[k] = lb
        self.banner_var = tk.StringVar()
        ttk.Label(cf, textvariable=self.banner_var, style="Sub.TLabel").pack(side="right")

        # --- 탭: 작업 현황 / 로그
        self.main_tabs = TabView(self, self.theme)
        self.main_tabs.pack(fill="both", expand=True, padx=10, pady=(8, 4))
        self.tabviews.append(self.main_tabs)

        tab1 = self.main_tabs.add("작업 현황", padding=6, style="Status.TFrame")
        fbar = ttk.Frame(tab1, style="Status.TFrame")
        fbar.pack(fill="x", pady=(0, 4))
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

        tab2 = self.main_tabs.add("로그", padding=6)
        self.log = tk.Text(tab2, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)

        # --- 하단: 마지막 실행 일시
        self.last_run_var = tk.StringVar()
        ttk.Label(self, textvariable=self.last_run_var, anchor="w", padding=(10, 0, 10, 8)).pack(fill="x")

        self.apply_theme(self.theme)
        self.update_counters()
        self.load_last_run()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.poll_queue)

        center_on_screen(self, 1000, 720)
        self.deiconify()

    # ----- 테마 적용 (버튼, 콤보 박스, 진행 바는 건드리지 않음)
    def apply_theme(self, t):
        self.theme = dict(t)
        st = self.style
        bg, fg = t["win_bg"], t["win_fg"]
        tbg, tfg = t["table_bg"], t["table_fg"]
        lbg, lfg = t["list_bg"], t["list_fg"]
        sub = mix(fg, bg, 0.35)

        self.configure(bg=bg)
        st.configure("TFrame", background=bg)
        st.configure("TLabel", background=bg, foreground=fg)
        st.configure("Sub.TLabel", background=bg, foreground=sub)
        st.configure("TLabelframe", background=bg)
        st.configure("TLabelframe.Label", background=bg, foreground=fg)
        st.configure("TCheckbutton", background=bg, foreground=fg)

        # 작업 현황 바탕 (탭 안쪽, 보기/자동 스크롤 줄)
        st.configure("Status.TFrame", background=tbg)
        st.configure("Status.TLabel", background=tbg, foreground=tfg)
        st.configure("Status.TCheckbutton", background=tbg, foreground=tfg)
        # 항목 영역 (파일 목록이 보이는 표)
        st.configure("Treeview", background=lbg, fieldbackground=lbg, foreground=lfg, rowheight=22)
        st.map("Treeview", background=[("selected", "#3875d7")], foreground=[("selected", "#ffffff")])

        self.log.configure(bg=t["log_bg"], fg=t["log_fg"], insertbackground=t["log_fg"])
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

    # ----- 표시 갱신
    def refresh_year_label(self):
        self.year_label_var.set(f"작업 연도: {self.year}년")

    def update_counters(self):
        self.cnt_vars["복사"].set(f"복사 {self.counts['복사']}")
        self.cnt_vars["생략"].set(f"생략 {self.counts['생략']}")
        self.cnt_vars["실패"].set(f"실패 {self.counts['실패']}")

    def rebuild_tree(self):
        self.tree.delete(*self.tree.get_children())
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

    # ----- 창 열기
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

    # ----- 설정 적용
    def apply_all(self, year, paths, buffer_mb, theme):
        global BUFFER_MB
        self.year = year
        self.settings = paths
        self.buffer_mb = buffer_mb
        BUFFER_MB = buffer_mb
        for k, val in paths.items():
            h = self.cfg["history"].setdefault(k, [])
            if val in h:
                h.remove(val)
            h.insert(0, val)
            del h[MAX_HISTORY:]
        self.apply_theme(theme)
        self.refresh_year_label()
        self.persist()
        self.append(f"[설정 저장 완료] 작업 연도 {year}년 / 복사 버퍼 {buffer_mb}MB / 경로·색상 적용\n")

    def persist(self):
        self.cfg["last"] = {**self.settings, "task": self.task_var.get(),
                            "buffer": self.buffer_mb, "year": self.year}
        self.cfg["theme"] = dict(self.theme)
        try:
            save_config(self.cfg)
        except Exception as e:
            self.append(f"[경고] 설정 저장 실패: {e}\n")

    def on_close(self):
        if self.running and self.run:
            if not messagebox.askyesno("확인", "작업이 진행 중입니다. 종료하면 중단됩니다.\n종료할까요?"):
                return
            self.finalize_run(ok=False)
        self.persist()
        self.destroy()

    def append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    # ----- 실행 결과 기록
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

    # ----- 실행
    def on_run(self):
        global BUFFER_MB
        BUFFER_MB = self.buffer_mb
        self.persist()
        funcs = TASKS[self.task_var.get()]

        self.records = []
        self.counts = {"복사": 0, "생략": 0, "실패": 0}
        self.tree.delete(*self.tree.get_children())
        self.update_counters()
        self.banner_var.set("현재 실행 중")
        self.run = {"start": now_str(), "year": self.year, "task": self.task_var.get(), "files": []}
        self.last_run_var.set(f"실행 시작 : {self.run['start']}")
        self.set_progress(0, "시작 중")
        self.run_btn.configure(state="disabled")
        self.running = True
        threading.Thread(target=self.worker,
                         args=(funcs, self.year, dict(self.settings)), daemon=True).start()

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
