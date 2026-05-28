@echo off
chcp 65001 >nul
title Wav2Lip 数字人服务

echo 正在启动 Wav2Lip 数字人服务...
echo.

python app.py --model wav2lip --avatar_id famale --listenport 8011 --ice_server "" --offer_timeout 10 --session_pool 1 --session_pool_size 1

echo.
echo 程序已退出
pause
