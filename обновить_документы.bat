@echo off
chcp 65001 >nul
cd /d "%~dp0"
title TestVision AI: обновление документов
set PYTHONUTF8=1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Сначала запустите start.bat: он установит библиотеки.
    pause
    exit /b 1
)
echo Курсовая, отчёт, презентация и руководство будут собраны заново.
echo Правки, внесённые в эти файлы вручную, пропадут. Закройте Word и PowerPoint.
choice /c YN /m "Продолжить (Y - да, N - нет)"
if errorlevel 2 exit /b 0

echo.
echo 1. Тесты клиента нейросети. Настоящая нейросеть здесь не вызывается.
"%PY%" -m pytest tests/test_ai_service.py --junitxml=reports/tests/ai.xml
if errorlevel 1 goto failed
echo 2. Скриншоты. Не трогайте мышь около минуты. Если ключ есть в .env, уйдёт три запроса.
"%PY%" tools\make_screenshots.py
if errorlevel 1 goto failed
echo 3. Документы.
"%PY%" tools\build_report.py
if errorlevel 1 goto failed
"%PY%" tools\build_kursovaya.py
if errorlevel 1 goto failed
"%PY%" tools\build_guide.py
if errorlevel 1 goto failed
"%PY%" tools\build_presentation.py
if errorlevel 1 goto failed
powershell -NoProfile -ExecutionPolicy Bypass -File tools\finalize_docx.ps1 -Path "reports\Отчёт_TestVision_AI.docx"
powershell -NoProfile -ExecutionPolicy Bypass -File tools\finalize_docx.ps1 -Path "reports\Курсовая_TestVision_AI.docx"
powershell -NoProfile -ExecutionPolicy Bypass -File tools\finalize_docx.ps1 -Path "DEFENSE_GUIDE.docx"
echo Готово.
pause
exit /b 0

:failed
echo.
echo Остановлено из-за ошибки выше. Следующие шаги не выполнялись.
pause
exit /b 1
