# -*- coding: utf-8 -*-
r"""build_cctv.py : cctv_shp_copy.py 를 exe(폴더형)로 빌드한다. (Windows, 같은 파이썬 환경에서 실행)

사전 준비:  pip install pyinstaller
사용법:
    python build_cctv.py            # 배포용 (콘솔 창 없음)  -> C:\CCTV_Build\cctv\cctv.exe
    python build_cctv.py --debug    # 시험용 (콘솔 창 표시, 시작 오류를 눈으로 확인)
    python build_cctv.py --dry-run  # 실제 빌드 없이 실행할 명령만 출력
"""
import argparse
import importlib.util
import os
import subprocess
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--src", default="cctv_shp_copy.py", help="빌드할 파이썬 파일")
ap.add_argument("--name", default="cctv", help="exe 이름(영문 권장)")
ap.add_argument("--debug", action="store_true", help="콘솔 창을 표시(시작 오류 확인용)")
ap.add_argument("--onefile", action="store_true", help="파일 1개로 묶기(시작이 느려 권장하지 않음)")
ap.add_argument("--icon", default="cctv.ico", help="exe 아이콘(.ico)")
ap.add_argument("--out", default=r"C:\CCTV_Build", help="빌드 결과를 만들 폴더(기본 C:\\CCTV_Build)")
ap.add_argument("--dry-run", action="store_true", help="명령만 출력하고 끝냄")
a = ap.parse_args()

if not os.path.isfile(a.src):
    sys.exit(f"[중단] 파일이 없습니다: {a.src}")
if not a.dry_run and importlib.util.find_spec("PyInstaller") is None:
    sys.exit("[중단] PyInstaller가 없습니다.  pip install pyinstaller  후 다시 실행하세요.")

with open(a.src, "r", encoding="utf-8") as f:
    if "[BUILD-PATCH]" not in f.read():
        sys.exit("[중단] 먼저 make_buildable.py 를 실행해 소스를 빌드용으로 고치세요.")

# 지리 데이터 라이브러리는 데이터 파일(투영 DB, GDAL 등)이 따로 필요하므로 설치된 것만 통째로 포함한다.
GEO = ["geopandas", "pyogrio", "fiona", "pyproj", "shapely"]
collect = [m for m in GEO if importlib.util.find_spec(m) is not None]

cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--name", a.name,
       "--onefile" if a.onefile else "--onedir",
       "--console" if a.debug else "--windowed"]
for m in collect:
    cmd += ["--collect-all", m]

SEP = os.pathsep  # Windows 에서는 ';'
if os.path.isfile(a.icon):
    cmd += ["--icon", os.path.abspath(a.icon)]
else:
    print(f"[알림] 아이콘 파일이 없어 exe 아이콘을 기본값으로 둡니다: {a.icon}")
# 창(제목 표시줄) 아이콘용 파일을 배포 폴더에 함께 넣는다.
for res in ("cctv.ico", "cctv_icon.png", "cctv_icon_40.png"):
    if os.path.isfile(res):
        cmd += ["--add-data", os.path.abspath(res) + SEP + "."]
    else:
        print(f"[알림] {res} 가 없어 포함하지 않습니다.")
out = os.path.abspath(a.out)
work = os.path.join(out, "_work")
cmd += ["--distpath", out, "--workpath", work, "--specpath", work]
cmd.append(os.path.abspath(a.src))

print("포함할 지리 라이브러리:", ", ".join(collect) or "(없음)")
print("실행 명령:", " ".join(cmd))
if a.dry_run:
    sys.exit(0)

rc = subprocess.call(cmd)
if rc == 0:
    exe = os.path.join(out, a.name, a.name + ".exe") if not a.onefile else os.path.join(out, a.name + ".exe")
    print(f"\n빌드 완료: {exe}")
    print("실행 시 설정/이력 파일(cctv_backup_config.json, cctv_backup_history.json)은 exe와 같은 폴더에 생깁니다.")
sys.exit(rc)
