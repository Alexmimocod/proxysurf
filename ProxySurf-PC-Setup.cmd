@echo off
chcp 65001 >nul
title ProxySurf PC Setup
echo.
echo  ==============================================
echo   ProxySurf for PC - automatic installation
echo  ==============================================
echo.
echo  The installer will download and set up:
echo   - Python (with Tkinter) if not present
echo   - Playwright + Chromium browser
echo   - ProxySurf program files + desktop shortcut
echo.
echo  Old version files will be removed automatically
echo  (profiles and proxies are kept).
echo  Installation takes 3-10 minutes.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Continue'; try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}; try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}; $ProgressPreference='SilentlyContinue'; $code=$null; try { $r=Invoke-WebRequest -UseBasicParsing -Headers @{'User-Agent'='ProxySurf';'Accept'='application/vnd.github.raw'} 'https://api.github.com/repos/Alexmimocod/proxysurf/contents/pc/install_pc.ps1'; $code=$r.Content; if ($code -is [byte[]]) { $code=[System.Text.Encoding]::UTF8.GetString($code) } else { $code=[string]$code } } catch {}; if (-not $code) { try { $r=Invoke-WebRequest -UseBasicParsing ('https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/install_pc.ps1?t=' + [DateTime]::UtcNow.Ticks); $code=$r.Content; if ($code -is [byte[]]) { $code=[System.Text.Encoding]::UTF8.GetString($code) } else { $code=[string]$code } } catch {} }; $code = $code.TrimStart([char]0xFEFF); if ($code) { Invoke-Expression $code } else { Write-Host 'ERROR: cannot download installer. Check internet connection.' }"
echo.
echo  Finished. Press any key to close this window...
pause >nul
if exist "%LOCALAPPDATA%\ProxySurfPC_install_ok.flag" (
  for %%F in ("%~dp0ProxySurf-PC-Setup*.cmd") do (
    if /I not "%%~fF"=="%~f0" del /f /q "%%~fF" >nul 2>&1
  )
  (goto) 2>nul & del /f /q "%~f0" >nul 2>&1
)
