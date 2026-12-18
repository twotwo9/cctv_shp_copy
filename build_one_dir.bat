@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem ===== CCTV 프로그램 폴더형(one-dir) 빌드 =====
rem 필요한 파일(같은 폴더): cctv_shp_copy.py, build_cctv.py  (소스에 빌드용 수정이 아직 없을 때만 make_buildable.py 도 필요)
rem 추가 옵션 예: build_one_dir.bat --debug   (콘솔 창이 보이는 시험용 빌드)

set "SRC=cctv_shp_copy.py"
set "NAME=cctv"
set "OUT=C:\CCTV_Build"

rem ----- 실제로 동작하는 파이썬 찾기 (Microsoft Store 안내용 가짜 python.exe 는 제외) -----
set "PY="
python -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    echo [중단] 동작하는 파이썬을 찾지 못했습니다.
    echo python.org 에서 파이썬을 설치하고 설치 화면의 Add python.exe to PATH 를 체크하세요.
    echo 이미 설치했다면 설정의 앱 실행 별칭에서 python.exe 항목을 끄세요.
    pause
    exit /b 1
)

if not exist "%SRC%" (
    echo [중단] %SRC% 파일이 이 폴더에 없습니다.
    pause
    exit /b 1
)
if not exist "build_cctv.py" (
    echo [중단] build_cctv.py 파일이 이 폴더에 없습니다.
    pause
    exit /b 1
)

echo 사용하는 파이썬:
%PY% -c "import sys; print(sys.executable)"
%PY% -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo PyInstaller 가 없어 설치합니다...
    %PY% -m pip install pyinstaller
    if errorlevel 1 (
        echo [중단] PyInstaller 설치에 실패했습니다. 위의 pip 오류 메시지를 확인하세요.
        pause
        exit /b 1
    )
    %PY% -c "import PyInstaller" >nul 2>nul
    if errorlevel 1 (
        echo [중단] 설치 후에도 위의 파이썬에서 PyInstaller 를 불러오지 못합니다.
        pause
        exit /b 1
    )
)

if not exist "cctv.ico" (
    echo [알림] cctv.ico 가 이 폴더에 없어 exe 아이콘이 기본값으로 만들어집니다.
)
if exist "add_icon.py" (
    findstr /c:"[ICON-PATCH]" "%SRC%" >nul 2>nul
    if errorlevel 1 (
        echo 창 아이콘 코드를 적용합니다. 원본은 .icon.bak 으로 백업됩니다.
        %PY% add_icon.py "%SRC%"
    )
)

findstr /c:"[BUILD-PATCH]" "%SRC%" >nul 2>nul
if errorlevel 1 (
    if not exist "make_buildable.py" (
        echo [중단] 소스에 빌드용 수정이 아직 없고 make_buildable.py 도 이 폴더에 없습니다.
        pause
        exit /b 1
    )
    echo 빌드용 수정을 적용합니다. 원본은 .bak 으로 백업됩니다.
    %PY% make_buildable.py "%SRC%"
    if errorlevel 1 (
        echo [중단] 빌드용 수정에 실패했습니다. 위 메시지를 확인하세요.
        pause
        exit /b 1
    )
)

echo.
echo 빌드를 시작합니다. 몇 분 걸릴 수 있습니다...
%PY% build_cctv.py --src "%SRC%" --name %NAME% --out "%OUT%" %*
if errorlevel 1 (
    echo.
    echo [실패] 빌드 중 오류가 났습니다. 위 메시지를 확인하세요.
    pause
    exit /b 1
)

echo.
echo [완료] %OUT%\%NAME% 폴더를 통째로 복사해서 배포하세요.
echo 실행 파일: %OUT%\%NAME%\%NAME%.exe
pause
endlocal
