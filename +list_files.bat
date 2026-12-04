@echo off
chcp 65001 >nul
set "target_dir=wiki_original_images"
if not exist "%target_dir%" (
    echo 目录 %target_dir% 不存在
    pause
    exit /b
)
dir /b "%target_dir%" > +filelist.txt
echo 已生成 filelist.txt，包含所有文件名。
pause