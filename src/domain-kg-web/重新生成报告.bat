@echo off
chcp 65001 >nul
title 重新生成报告与 PPT
cd /d "%~dp0"
echo ============================================================
echo   重新生成 Word 报告 / PPT / 图表
echo ============================================================
where node >nul 2>nul
if errorlevel 1 ( echo [错误] 未检测到 Node.js & pause & exit /b 1 )
echo [1/4] 运行测试集 ...
node src\evaluate.js > results\eval-report.txt 2>&1
echo [2/4] 生成图表 ...
node tools\make-charts.js
echo [3/4] 生成 Word 报告 ...
node tools\build-docx.js
echo [4/4] 生成 PPT ...
node tools\build-pptx.js
echo.
echo 全部完成，产物位于上级目录。
pause
