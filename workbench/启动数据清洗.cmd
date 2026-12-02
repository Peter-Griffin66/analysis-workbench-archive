@echo off
chcp 65001 >nul
cd /d "%~dp0"
start "" "%~dp0通联资金分析工作台.exe" --cleaning
