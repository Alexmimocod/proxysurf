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

if (-not (Test-Path $py)) {
    Say 'Скачиваю Python (portable, без прав администратора)...'
    $zip = Join-Path $base 'python.zip'
    Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile $zip
    Expand-Archive -Force $zip $pyDir
    Remove-Item $zip -Force

    # включаем site-packages в портативном Python
    $pth = Get-ChildItem $pyDir -Filter 'python*._pth' | Select-Object -First 1
    if ($pth) {
        $t = Get-Content $pth.FullName -Raw
        $t = $t -replace '#import site', 'import site'
        if ($t -notmatch 'Lib\\site-packages') { $t = $t + "`r`nLib\site-packages`r`n" }
        Set-Content -Path $pth.FullName -Value $t -Encoding ASCII
    }

    Say 'Ставлю pip...'
    $gp = Join-Path $base 'get-pip.py'
    Invoke-WebRequest -UseBasicParsing 'https://bootstrap.pypa.io/get-pip.py' -OutFile $gp
    & $py $gp --no-warn-script-location
    Remove-Item $gp -Force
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
