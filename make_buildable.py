# -*- coding: utf-8 -*-
"""make_buildable.py : cctv_shp_copy.py 를 PyInstaller로 빌드할 수 있게 3곳만 고친다.

사용법:  python make_buildable.py [cctv_shp_copy.py 경로]
 - 원본은 .bak 로 백업된다. 이미 적용했다면 아무것도 하지 않는다.
 - 찾으려는 줄이 없거나 2번 이상 나오면 파일을 건드리지 않고 멈춘다.
고치는 곳
 1) 맨 위: 콘솔 없는 exe(--windowed)에서 sys.stdout/stderr 가 None 이어도 죽지 않게 함
 2) BASE_DIR: exe로 실행하면 exe가 있는 폴더를 기준으로 설정/이력 파일을 저장
 3) App.report_callback_exception: 화면 동작 중 오류가 나면 창으로 알리고 cctv_error.log 에 기록
"""
import os
import shutil
import sys
import datetime

MARK = "# [BUILD-PATCH]"
path = sys.argv[1] if len(sys.argv) > 1 else "cctv_shp_copy.py"

TOP = MARK + ''' 1: 콘솔 없는 exe 대응
import sys as _sys
import os as _os
if _sys.stdout is None:
    _sys.stdout = open(_os.devnull, "w", encoding="utf-8")
if _sys.stderr is None:
    _sys.stderr = open(_os.devnull, "w", encoding="utf-8")

'''

BASE_OLD = "BASE_DIR = os.path.dirname(os.path.abspath(__file__))\n"
BASE_NEW = (MARK + " 2: exe로 실행하면 exe가 있는 폴더를 기준으로 한다\n"
            "if getattr(sys, \"frozen\", False):\n"
            "    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))\n"
            "else:\n"
            "    BASE_DIR = os.path.dirname(os.path.abspath(__file__))\n")

CLS_OLD = "class App(tk.Tk):\n"
CLS_NEW = CLS_OLD + (
    "    " + MARK + " 3: 화면 동작 중 예기치 못한 오류를 알리고 기록\n"
    "    def report_callback_exception(self, exc, val, tb):\n"
    "        import traceback\n"
    "        msg = \"\".join(traceback.format_exception(exc, val, tb))\n"
    "        try:\n"
    "            with open(os.path.join(BASE_DIR, \"cctv_error.log\"), \"a\", encoding=\"utf-8\") as f:\n"
    "                f.write(f\"[{now_str()}]\\n{msg}\\n\")\n"
    "        except Exception:\n"
    "            pass\n"
    "        try:\n"
    "            messagebox.showerror(\"오류\", f\"예기치 못한 오류가 발생했습니다.\\n{val}\\n\\n"
    "자세한 내용: cctv_error.log\")\n"
    "        except Exception:\n"
    "            pass\n\n")


def main():
    if not os.path.isfile(path):
        sys.exit(f"[중단] 파일이 없습니다: {path}")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if MARK in text:
        print("이미 적용되어 있습니다. 변경하지 않았습니다.")
        return
    for label, old in (("BASE_DIR 줄", BASE_OLD), ("class App(tk.Tk): 줄", CLS_OLD)):
        n = text.count(old)
        if n != 1:
            sys.exit(f"[중단] {label}을(를) 정확히 1번 찾아야 하는데 {n}번 찾았습니다. 파일을 바꾸지 않았습니다.")
    text = TOP + text.replace(BASE_OLD, BASE_NEW).replace(CLS_OLD, CLS_NEW)
    bak = path + "." + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".bak"
    shutil.copy2(path, bak)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"적용 완료: {path}\n백업: {bak}")


if __name__ == "__main__":
    main()
