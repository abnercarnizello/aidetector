@echo off
cd /d "%~dp0"
if not exist .venv\pronto (
  if exist .venv rmdir /s /q .venv
  for %%v in (3.14 3.13 3.12 3.11) do if not exist .venv\Scripts\python.exe py -%%v -m venv .venv 2>nul
  if not exist .venv\Scripts\python.exe (
    echo Falta o Python 3.11, 3.12, 3.13 ou 3.14. O 3.15 ainda nao serve.
    echo Abra o Terminal, rode o comando abaixo e abra este arquivo de novo:
    echo   winget install Python.Python.3.14
    pause
    exit /b 1
  )
  echo Instalando as bibliotecas, uma vez so...
  .venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || (
    echo A instalacao falhou. Veja a mensagem acima e tente de novo.
    pause
    exit /b 1
  )
  echo ok> .venv\pronto
)
.venv\Scripts\python -m aidetector --rede
pause
