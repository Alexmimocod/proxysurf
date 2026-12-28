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
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}; $ProgressPreference='SilentlyContinue'; $code=$null; try { $r=Invoke-WebRequest -UseBasicParsing -Headers @{'User-Agent'='ProxySurf';'Accept'='application/vnd.github.raw'} 'https://api.github.com/repos/Alexmimocod/proxysurf/contents/pc/install_pc.ps1'; $code=$r.Content; if ($code -is [byte[]]) { $code=[System.Text.Encoding]::UTF8.GetString($code) } else { $code=[string]$code } } catch {}; if (-not $code) { try { $r=Invoke-WebRequest -UseBasicParsing ('https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/install_pc.ps1?t=' + [DateTime]::UtcNow.Ticks + $RANDOM); $code=$r.Content; if ($code -is [byte[]]) { $code=[System.Text.Encoding]::UTF8.GetString($code) } else { $code=[string]$code } } catch {} }; if ($code) { Invoke-Expression $code } else { Write-Host 'Не удалось скачать установщик. Проверьте интернет.' }"
echo.
echo  Установка завершена. Нажмите любую клавишу, чтобы закрыть окно...
pause >nul
