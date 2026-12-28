@echo off
chcp 65001 >nul
title ProxySurf PC - установка
echo.
echo  ============================================
echo   ProxySurf для ПК - автоматическая установка
echo  ============================================
echo.
echo  Сейчас скачается установщик и всё поставится сам:
echo  Python, Chromium, программа и ярлык на рабочем столе.
echo  Время установки: 3-10 минут (зависит от интернета).
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}; $ProgressPreference='SilentlyContinue'; Invoke-Expression ((Invoke-WebRequest -UseBasicParsing ('https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/install_pc.ps1?t=' + [DateTime]::UtcNow.Ticks)).Content)"
echo.
echo  Установка завершена. Нажмите любую клавишу, чтобы закрыть окно...
pause >nul
