$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$base = Join-Path $env:LOCALAPPDATA 'ProxySurfPC'
$raw  = 'https://raw.githubusercontent.com/Alexmimocod/proxysurf/main/pc/'

function Say($m) { Write-Host ("[ProxySurf] " + $m) -ForegroundColor Cyan }

Say ("Папка установки: " + $base)
New-Item -ItemType Directory -Force -Path $base | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $base 'assets') | Out-Null

$pyDir = Join-Path $base 'python'
$py    = Join-Path $pyDir 'python.exe'
$pyw   = Join-Path $pyDir 'pythonw.exe'

function Test-Tkinter {
    if (-not (Test-Path $py)) { return $false }
    & $py -c "import tkinter" 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

if (-not (Test-Tkinter)) {
    # убираем старый/неполный Python (например, embeddable без tkinter)
    if (Test-Path $pyDir) { Remove-Item -Recurse -Force $pyDir -ErrorAction SilentlyContinue }
    Say 'Скачиваю Python 3.12 (полный, с Tkinter)...'
    $exe = Join-Path $base 'python-setup.exe'
    Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $exe
    Say 'Устанавливаю Python (тихо, без прав администратора)...'
    $argLine = '/quiet InstallAllUsers=0 PrependPath=0 Include_pip=1 Include_tcltk=1 Include_test=0 Shortcuts=0 Include_launcher=0 TargetDir="' + $pyDir + '"'
    Start-Process -FilePath $exe -ArgumentList $argLine -Wait
    Remove-Item $exe -Force
    if (-not (Test-Path $py)) { throw 'Python не установился — запустите установщик ещё раз' }
    if (-not (Test-Tkinter)) { throw 'В установленном Python нет tkinter' }
    Say 'Python с Tkinter установлен.'
} else {
    Say 'Python с Tkinter уже на месте.'
}

Say 'Ставлю зависимости (playwright, pillow, psutil)...'
& $py -m pip install --disable-pip-version-check --no-warn-script-location playwright pillow psutil

Say 'Скачиваю Chromium для антидетект-браузера (~130 МБ, один раз)...'
& $py -m playwright install chromium

Say 'Скачиваю файлы программы...'
$ts = [DateTime]::UtcNow.Ticks
foreach ($f in @('browser_app.py', 'anti_engine.py', 'assets/home.html', 'icon.ico')) {
    $url = $raw + $f + '?t=' + $ts
    $dst = Join-Path $base ($f -replace '/', '\')
    Invoke-WebRequest -UseBasicParsing $url -OutFile $dst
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
