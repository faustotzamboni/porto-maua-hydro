@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else (
  set "PY=python"
)

echo Conectando às APIs da ANA e ONS...
"%PY%" legacy\forecast.py
if errorlevel 1 (
  echo A previsão terminou com erro.
  pause
  exit /b 1
)

echo Compilando o painel...
"%PY%" legacy\service\build_site.py
if errorlevel 1 (
  echo A compilação do site terminou com erro.
  pause
  exit /b 1
)

start "" "%~dp0dist\index.html"
echo Painel aberto no navegador. Pressione qualquer tecla para encerrar.
pause
endlocal
