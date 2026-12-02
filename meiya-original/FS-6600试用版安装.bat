@echo off
set CURRENT_PATH=%cd%
set BAT_PATH=%~dp0
cd /d %BAT_PATH%

if not exist "可视化智能分析系统 V3.1.03011RTM.exe" (
  rename "可视化智能分析系统 V3.1.03011RTM.dm" "可视化智能分析系统 V3.1.03011RTM.exe"
)

echo "FS-6600试用版安装中......"

start /WAIT "FS-6600试用版安装" "可视化智能分析系统 V3.1.03011RTM.exe" /ProductCode="FS-6600"

rename "可视化智能分析系统 V3.1.03011RTM.exe" "可视化智能分析系统 V3.1.03011RTM.dm"

echo "FS-6600试用版安装完成"

rem pause



