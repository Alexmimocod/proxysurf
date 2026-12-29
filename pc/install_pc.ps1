$ProgressPreference = 'SilentlyContinue'

$ErrorActionPreference = 'Continue'

try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}

try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}



$base = Join-Path $env:LOCALAPPDATA 'ProxySurfPC'

$raw  = 'https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/'

$log  = Join-Path $env:LOCALAPPDATA 'ProxySurfPC_install.log'

$flag = Join-Path $env:LOCALAPPDATA 'ProxySurfPC_install_ok.flag'



function Log($m) {

    $line = ("[ProxySurf] " + $m)

    try { Add-Content -Path $log -Value ((Get-Date -Format 'HH:mm:ss') + ' ' + $line) -Encoding UTF8 -ErrorAction SilentlyContinue } catch {}

    try { Write-Host $line -ForegroundColor Cyan } catch {}

}

function Say($m) { Log $m }

function Get-File($url, $out) {

    $ProgressPreference = 'SilentlyContinue'

    Invoke-WebRequest -UseBasicParsing $url -OutFile $out -ErrorAction Stop

}



function Test-Py($exe) {

    if (-not $exe -or -not (Test-Path $exe)) { return $false }

    $old = $ErrorActionPreference

    $ErrorActionPreference = 'Continue'

    & $exe -c "import tkinter" *> $null

    $code = $LASTEXITCODE

    $ErrorActionPreference = $old

    return ($code -eq 0)

}



function Find-Py {

    $cands = @(

        (Join-Path $base 'python\python.exe'),

        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),

        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),

        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),

        (Join-Path $env:ProgramFiles 'Python312\python.exe'),

        (Join-Path $env:ProgramFiles 'Python311\python.exe')

    )

    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue

    if ($cmd) { $cands += $cmd.Source }

    $cmd = Get-Command python3.exe -ErrorAction SilentlyContinue

    if ($cmd) { $cands += $cmd.Source }

    foreach ($c in $cands) { if (Test-Py $c) { return $c } }

    return $null

}



Remove-Item $flag -Force -ErrorAction SilentlyContinue

Say ("Папка установки: " + $base)

New-Item -ItemType Directory -Force -Path $base | Out-Null

New-Item -ItemType Directory -Force -Path (Join-Path $base 'assets') | Out-Null



# --- очистка старой версии программы (профили/прокси/настройки НЕ трогаем) ---

Say 'Останавливаю старую версию ProxySurf (если запущена)...'

try {

    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' or Name='python.exe'" |

        Where-Object { $_.CommandLine -like '*ProxySurfPC*' } |

        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

    Start-Sleep -Milliseconds 800

} catch {}

Say 'Удаляю старые файлы программы (профили и прокси сохраняются)...'

foreach ($f in @('browser_app.py', 'anti_engine.py', 'icon.ico')) {

    Remove-Item (Join-Path $base $f) -Force -ErrorAction SilentlyContinue

}

Remove-Item (Join-Path $base 'assets') -Recurse -Force -ErrorAction SilentlyContinue

# старый неполный python внутри папки (без tkinter) — уберём

$localPy = Join-Path $base 'python'

if ((Test-Path $localPy) -and -not (Test-Py (Join-Path $localPy 'python.exe'))) {

    Remove-Item $localPy -Recurse -Force -ErrorAction SilentlyContinue

}



# --- Python с Tkinter ---

$py = Find-Py

if (-not $py) {

    $pyDir = Join-Path $base 'python'

    if (Test-Path $pyDir) { Remove-Item -Recurse -Force $pyDir -ErrorAction SilentlyContinue }

    Say 'Python не найден. Скачиваю Python 3.12 (полный, с Tkinter)...'

    $exe = Join-Path $base 'python-setup.exe'

    $ok = $false

    for ($try = 1; $try -le 2 -and -not $ok; $try++) {

        try { Get-File 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' $exe; $ok = $true }

        catch { Say ('Ошибка скачивания Python (попытка ' + $try + '): ' + $_.Exception.Message) }

    }

    if ($ok) {

        Say 'Устанавливаю Python (тихо, без прав администратора, 1-2 минуты)...'

        $argLine = '/quiet InstallAllUsers=0 PrependPath=0 Include_pip=1 Include_tcltk=1 Include_test=0 Shortcuts=0 Include_launcher=0 InstallLauncherAllUsers=0 TargetDir="' + $pyDir + '"'

        try { Start-Process -FilePath $exe -ArgumentList $argLine -Wait } catch { Say ('Ошибка запуска установщика Python: ' + $_.Exception.Message) }

        Remove-Item $exe -Force -ErrorAction SilentlyContinue

    }

    $py = Find-Py

}

if (-not $py) {

    $wg = Get-Command winget.exe -ErrorAction SilentlyContinue

    if ($wg) {

        Say 'Пробую поставить Python через winget...'

        & winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements *> $null

        $py = Find-Py

    }

}

if (-not $py) {

    Say 'ОШИБКА: не удалось установить Python с Tkinter.'

    Say 'Проверьте интернет, затем запустите установщик ещё раз.'

    Say ('Лог сохранён: ' + $log)

    return

}



$pyDir = Split-Path $py

$pyw   = Join-Path $pyDir 'pythonw.exe'

Say ('Использую Python: ' + $py)



Say 'Ставлю зависимости (playwright, pillow, psutil)...'

& $py -m pip --version *> $null

if ($LASTEXITCODE -ne 0) { Say 'Ставлю pip...'; & $py -m ensurepip --upgrade *> $null }

& $py -m pip install --disable-pip-version-check --no-warn-script-location playwright pillow psutil 2>&1 | Out-Null

$old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'

& $py -c "import playwright, PIL, psutil" *> $null

$depsOk = ($LASTEXITCODE -eq 0)

$ErrorActionPreference = $old

if (-not $depsOk) {

    Say 'ОШИБКА: не установились зависимости (playwright/pillow/psutil).'

    Say 'Проверьте интернет и запустите установщик ещё раз.'

    return

}



Say 'Скачиваю Chromium для браузера (~130 МБ, один раз)...'

& $py -m playwright install chromium *> $null
if ($LASTEXITCODE -ne 0) {
    $chromiumOk = $false
    $oldEA = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    for ($try = 1; $try -le 3 -and -not $chromiumOk; $try++) {
        $dlHost = $null
        if ($try -eq 1) { $dlHost = 'https://cdn.npmmirror.com/binaries/playwright' }
        if ($try -eq 2) { $dlHost = 'https://playwright.azureedge.net' }
        if ($dlHost) { $env:PLAYWRIGHT_DOWNLOAD_HOST = $dlHost } else { Remove-Item Env:\PLAYWRIGHT_DOWNLOAD_HOST -ErrorAction SilentlyContinue }
        Say ('  Chromium, попытка ' + $try + ' (' + $(if ($dlHost) { $dlHost } else { 'основной сервер' }) + ')...')
        & $py -m playwright install chromium 2>&1 | Out-File -FilePath (Join-Path $env:LOCALAPPDATA 'ProxySurfPC_chromium.log') -Append -Encoding UTF8
        if ($LASTEXITCODE -eq 0) { $chromiumOk = $true; break }
    }
    Remove-Item Env:\PLAYWRIGHT_DOWNLOAD_HOST -ErrorAction SilentlyContinue
    $ErrorActionPreference = $oldEA
    if ($chromiumOk) { Say 'Chromium скачан (через зеркало).' }
    else { Say 'ВНИМАНИЕ: Chromium не скачался — будет использован браузер системы (Chrome/Edge/Yandex).' }
} else { Say 'Chromium уже на месте.' }



Say 'Скачиваю файлы программы...'

$ts = [DateTime]::UtcNow.Ticks

foreach ($f in @('browser_app.py', 'anti_engine.py', 'assets/home.html', 'icon.ico')) {

    $done = $false

    for ($try = 1; $try -le 2 -and -not $done; $try++) {

        try { $dst = Join-Path $base ($f -replace '/', '\'); New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null; Get-File ($raw + $f + '?t=' + $ts) $dst; $done = $true }

        catch { Say ('Ошибка скачивания ' + $f + ': ' + $_.Exception.Message) }

    }

    if (-not $done) { Say ('ОШИБКА: файл ' + $f + ' не скачался. Проверьте интернет.'); return }

}



Say 'Создаю ярлык на рабочем столе...'

try {

    $lnkPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ProxySurf.lnk'

    Remove-Item $lnkPath -Force -ErrorAction SilentlyContinue

    $ws = New-Object -ComObject WScript.Shell

    $lnk = $ws.CreateShortcut($lnkPath)

    $lnk.TargetPath = $pyw

    $lnk.Arguments = '"' + (Join-Path $base 'browser_app.py') + '"'

    $lnk.WorkingDirectory = $base

    $lnk.IconLocation = (Join-Path $base 'icon.ico') + ',0'

    $lnk.Description = 'ProxySurf - браузер с прокси'

    $lnk.Save()

} catch { Say ('ОШИБКА создания ярлыка: ' + $_.Exception.Message) }



Say 'Запускаю ProxySurf...'

try { Start-Process -FilePath $pyw -ArgumentList ('"' + (Join-Path $base 'browser_app.py') + '"') -WorkingDirectory $base }

catch { Say ('ОШИБКА запуска: ' + $_.Exception.Message) }



New-Item -ItemType File -Force -Path $flag -ErrorAction SilentlyContinue | Out-Null

Say 'ГОТОВО! Ищите ярлык ProxySurf на рабочем столе.'

