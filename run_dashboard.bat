@echo off
cd /d "%~dp0ipl_env"
call "Scripts\python.exe" manage.py migrate --noinput
call "Scripts\python.exe" manage.py runserver 127.0.0.1:8000
