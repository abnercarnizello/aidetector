@echo off
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || (echo Instale o Python 3.11 ou mais novo em python.org e tente de novo. & pause & exit /b 1)
  .venv\Scripts\python -m pip install -q -r requirements.txt || (echo A instalacao falhou. Veja a mensagem acima. & rmdir /s /q .venv & pause & exit /b 1)
)
.venv\Scripts\python -m aidetector --rede
pause
