@echo off
setlocal

set "HUB_DIR=%~dp0"
if "%HUB_DIR:~-1%"=="" set "HUB_DIR=%HUB_DIR:~0,-1%"
set "SERVER_SCRIPT=%HUB_DIR%\server.py"

if not exist "%SERVER_SCRIPT%" exit /b 1

rem Prioriza pythonw.exe (executa sem janela de console)
where pythonw >nul 2>&1
if %errorlevel% equ 0 (
start "" /d "%HUB_DIR%" pythonw "%SERVER_SCRIPT%"
exit /b 0
)

rem Fallback silencioso via VBScript caso pythonw.exe nao esteja no PATH
where python >nul 2>&1
if %errorlevel% equ 0 (
set "VBS_RUNNER=%TEMP%\nexus_hub_headless.vbs"
> "%VBS_RUNNER%" echo Set sh = CreateObject("WScript.Shell")
>> "%VBS_RUNNER%" echo sh.CurrentDirectory = "%HUB_DIR%"
>> "%VBS_RUNNER%" echo sh.Run "python """ ^& "%SERVER_SCRIPT%" ^& """", 0, False
wscript.exe //nologo "%VBS_RUNNER%"
exit /b 0
)

exit /b 1