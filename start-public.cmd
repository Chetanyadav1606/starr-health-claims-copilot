@echo off
title Starr Intelligence - keep this window open
cd /d "%~dp0"
.venv\Scripts\python.exe scripts\serve_public.py
pause
