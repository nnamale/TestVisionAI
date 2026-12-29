@echo off
chcp 65001 >nul
cd /d "%~dp0"
title TestVision AI

rem Проверка нужна, если папку перенесли на другой компьютер: старая .venv там не работает.
if exist ".venv\ready.txt" ".venv\Scripts\python.exe" -c "import customtkinter" >nul 2>&1 && goto run

echo Первый запуск: устанавливаю библиотеки. Нужен интернет, это займёт несколько минут.
set "PY="
for %%V in (3.12 3.13 3.14) do (
    if not defined PY (
        py -%%V -c "import tkinter" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    echo Python 3.12 не найден. Установите его с сайта python.org
    echo и отметьте при установке пункт "Add python.exe to PATH".
    pause
    exit /b 1
)
%PY% -m venv --clear .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
echo ok> ".venv\ready.txt"

:run
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:failed
echo.
echo Не удалось установить библиотеки. Проверьте интернет и запустите файл ещё раз.
pause
exit /b 1
