$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Continue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$base = Join-Path $env:LOCALAPPDATA 'ProxySurfPC'
$raw  = 'https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/'

function Say($m) { Write-Host ("[ProxySurf] " + $m) -ForegroundColor Cyan }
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
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe')
    )
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) { $cands += $cmd.Source }
    foreach ($c in $cands) { if (Test-Py $c) { return $c } }
    return $null
}

Say ("Папка установки: " + $base)
New-Item -ItemType Directory -Force -Path $base | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $base 'assets') | Out-Null

$py = Find-Py
if (-not $py) {
    $pyDir = Join-Path $base 'python'
    # убираем старый/неполный Python (например, embeddable без tkinter)
    if (Test-Path $pyDir) { Remove-Item -Recurse -Force $pyDir -ErrorAction SilentlyContinue }
    Say 'Скачиваю Python 3.12 (полный, с Tkinter)...'
    $exe = Join-Path $base 'python-setup.exe'
    try { Get-File 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' $exe }
    catch { Say ('ОШИБКА скачивания Python: ' + $_.Exception.Message); return }
    Say 'Устанавливаю Python (тихо, без прав администратора, 1-2 минуты)...'
    $argLine = '/quiet InstallAllUsers=0 PrependPath=0 Include_pip=1 Include_tcltk=1 Include_test=0 Shortcuts=0 Include_launcher=0 InstallLauncherAllUsers=0 TargetDir="' + $pyDir + '"'
    Start-Process -FilePath $exe -ArgumentList $argLine -Wait
    Remove-Item $exe -Force -ErrorAction SilentlyContinue
    $py = Find-Py
}
if (-not $py) { Say 'ОШИБКА: не найден Python с Tkinter — запустите установщик ещё раз'; return }

$pyDir = Split-Path $py
$pyw   = Join-Path $pyDir 'pythonw.exe'
Say ('Использую Python: ' + $py)

Say 'Ставлю зависимости (playwright, pillow, psutil)...'
& $py -m pip --version *> $null
if ($LASTEXITCODE -ne 0) { Say 'Ставлю pip...'; & $py -m ensurepip --upgrade }
& $py -m pip install --disable-pip-version-check --no-warn-script-location playwright pillow psutil *> $null

Say 'Скачиваю Chromium для антидетект-браузера (~130 МБ, один раз)...'
& $py -m playwright install chromium

Say 'Скачиваю файлы программы...'
$ts = [DateTime]::UtcNow.Ticks
foreach ($f in @('browser_app.py', 'anti_engine.py', 'assets/home.html', 'icon.ico')) {
    try { Get-File ($raw + $f + '?t=' + $ts) (Join-Path $base ($f -replace '/', '\')) }
    catch { Say ('ОШИБКА скачивания ' + $f + ': ' + $_.Exception.Message); return }
}

Say 'Создаю ярлык на рабочем столе...'
$lnkPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ProxySurf.lnk'
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut($lnkPath)
$lnk.TargetPath = $pyw
$lnk.Arguments = '"' + (Join-Path $base 'browser_app.py') + '"'
$lnk.WorkingDirectory = $base
$lnk.IconLocation = (Join-Path $base 'icon.ico') + ',0'
$lnk.Description = 'ProxySurf - браузер с прокси'
$lnk.Save()

Say 'Запускаю ProxySurf...'
Start-Process -FilePath $pyw -ArgumentList ('"' + (Join-Path $base 'browser_app.py') + '"') -WorkingDirectory $base
Say 'ГОТОВО! Ищите ярлык ProxySurf на рабочем столе.'
