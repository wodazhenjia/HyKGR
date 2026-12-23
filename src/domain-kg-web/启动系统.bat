@echo off
chcp 65001 >nul
title 变电设备缺陷诊断知识图谱系统
cd /d "%~dp0"
echo ============================================================
echo   变电设备缺陷诊断知识图谱系统 —— 一键启动
echo ============================================================
echo.
where node >nul 2>nul
if errorlevel 1 (
  echo [错误] 未检测到 Node.js，请先安装 Node.js 18 或更高版本：
  echo        https://nodejs.org/
  echo.
  pause
  exit /b 1
)
echo [1/3] 运行测试集，生成最新测试报告 ...
node src\evaluate.js > results\eval-report.txt 2>&1
echo       已完成，报告见 results\eval-report.txt
echo.
echo [2/3] 重新生成报告图表 ...
node tools\make-charts.js >nul 2>&1
echo       已完成，图表见 results\charts\
echo.
echo [3/3] 启动 Web 可视化服务 ...
start "" http://127.0.0.1:3100
node src\server.js
pause
