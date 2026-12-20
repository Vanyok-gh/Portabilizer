"""dgVoodoo2 для старых игр на DirectDraw и Direct3D 8: без прав администратора.

dgVoodoo2 с закрытым кодом, права на его распространение принадлежат автору, поэтому в Portabilizer
его файлы не встроены. Вместо этого рядом с результатом создаётся dgVoodoo_fix.bat: он скачивает
последнюю версию с официальной страницы автора на GitHub и кладёт нужные DLL рядом с exe
(ddraw.dll, d3dimm.dll, d3d8.dll). Свои файлы с такими же именами сохраняются как *.orig.
"""
import re
from pathlib import Path

API_URL = "https://api.github.com/repos/dege-diosg/dgVoodoo2/releases/latest"
MIRROR_URL = "http://dege.fw.hu/dgVoodoo2/dgVoodoo2_latest.zip"
PAGE = "https://github.com/dege-diosg/dgVoodoo2/releases"

# Какие обёртки нужны для какой библиотеки, которую просит exe (имена в основном архиве: MS\x86\*).
WRAPPERS = {"ddraw": ("DDraw.dll", "D3DImm.dll"), "d3dim": ("D3DImm.dll",),
            "d3d8": ("D3D8.dll",)}
ALL = ("DDraw.dll", "D3DImm.dll", "D3D8.dll")


def wanted_files(exe, extra_dlls=()) -> list:
    """Имена DLL dgVoodoo для программы. Смотрим сам exe и соседние dll (движок часто подключает
    графику не из exe). Ничего не нашли: берём все три, лишние обёртки старым играм не мешают."""
    found = []
    blobs = []
    try:
        blobs.append(Path(exe).read_bytes())
    except OSError:
        pass
    for d in extra_dlls:
        try:
            blobs.append(Path(d).read_bytes())
        except OSError:
            continue
    for key, files in WRAPPERS.items():
        pat = re.compile(rb"(?i)" + re.escape(key.encode()) + rb"[0-9]*\.dll")
        if any(pat.search(b) for b in blobs):
            for f in files:
                if f not in found:
                    found.append(f)
    return found or list(ALL)


PS1 = r"""$ErrorActionPreference = 'Stop'
$dest = Join-Path $PSScriptRoot '@DEST@'
$files = @(@FILES@)
$tmp = Join-Path $env:TEMP ('dgvoodoo_' + [guid]::NewGuid().ToString('N'))
try {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  New-Item -ItemType Directory -Path $tmp | Out-Null
  $zip = Join-Path $tmp 'dgVoodoo2.zip'
  $ok = $false
  try {
    Write-Host 'Ищу последнюю версию dgVoodoo2 на GitHub...'
    $rel = Invoke-RestMethod -UseBasicParsing -Uri '@API@' -Headers @{ 'User-Agent' = 'Portabilizer' }
    $asset = $rel.assets | Where-Object { $_.name -match '^dgVoodoo2_[0-9_]+\.zip$' } | Select-Object -First 1
    if ($asset) {
      Write-Host ('Скачиваю ' + $asset.name + '...')
      Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile $zip
      $ok = Test-Path $zip
    }
  } catch { Write-Host $_.Exception.Message }
  if (-not $ok) {
    Write-Host 'GitHub недоступен, пробую страницу автора...'
    Invoke-WebRequest -UseBasicParsing -Uri '@MIRROR@' -OutFile $zip
  }
  $x = Join-Path $tmp 'x'
  Expand-Archive -LiteralPath $zip -DestinationPath $x -Force
  $src = Get-ChildItem -LiteralPath $x -Recurse -Directory | Where-Object { $_.Name -eq 'x86' -and $_.Parent.Name -eq 'MS' } | Select-Object -First 1
  if (-not $src) { throw 'В архиве нет папки MS\x86' }
  foreach ($f in $files) {
    $from = Join-Path $src.FullName $f
    if (-not (Test-Path $from)) { throw ('В архиве нет ' + $f) }
    $to = Join-Path $dest $f
    if ((Test-Path $to) -and -not (Test-Path ($to + '.orig'))) { Copy-Item -LiteralPath $to -Destination ($to + '.orig') }
    Copy-Item -LiteralPath $from -Destination $to -Force
    Write-Host ('  ' + $f)
  }
  Write-Host ''
  Write-Host ('Готово: файлы dgVoodoo2 лежат в ' + $dest)
  Write-Host 'Чтобы убрать: удалите их оттуда (свои старые файлы сохранены как *.orig).'
  Write-Host 'Настройки: запустите dgVoodooCpl.exe из архива (скачайте его с @PAGE@) и положите dgVoodoo.conf рядом с exe.'
  exit 0
} catch {
  Write-Host ''
  Write-Host ('Не получилось: ' + $_.Exception.Message)
  Write-Host 'Скачайте архив вручную: @PAGE@'
  Write-Host 'и положите из папки MS\x86 файлы (@LIST@) рядом с exe.'
  exit 1
} finally {
  if (Test-Path $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
}
"""

BAT = """@echo off
chcp 65001 >nul
echo Этот файл кладёт dgVoodoo2 рядом с игрой: старая графика (DirectDraw, Direct3D 8) заработает через Direct3D 11.
echo Права администратора не нужны, система не изменяется. Нужен интернет.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0dgVoodoo_fix.ps1"
echo.
pause
"""


def write_fix(target, launch, log, arch="x86") -> bool:
    """Создаёт dgVoodoo_fix.bat и .ps1 в папке результата. Нужны только 32-разрядные exe:
    в основном архиве dgVoodoo2 для x64 есть лишь D3D9, а старой графики в 64 битах не бывает."""
    target, launch = Path(target), Path(launch)
    if arch != "x86":
        log("dgVoodoo2: exe 64-разрядный, а старая графика (DirectDraw, Direct3D 8) бывает только в "
            "32-разрядных программах. Файлы не создаю.")
        return False
    files = wanted_files(launch, sorted(launch.parent.glob("*.dll"))[:80])
    try:
        dest = str(launch.parent.resolve().relative_to(target.resolve())).replace("/", "\\")
    except ValueError:
        dest = "App"
    ps = (PS1.replace("@DEST@", dest.replace("'", "''")).replace("@API@", API_URL)
          .replace("@MIRROR@", MIRROR_URL).replace("@PAGE@", PAGE)
          .replace("@FILES@", ", ".join("'" + f + "'" for f in files)).replace("@LIST@", ", ".join(files)))
    (target / "dgVoodoo_fix.ps1").write_text("\ufeff" + ps, encoding="utf-8")
    (target / "dgVoodoo_fix.bat").write_text(BAT, encoding="utf-8")
    log("dgVoodoo2: создан dgVoodoo_fix.bat. Запустите его один раз в папке результата: он скачает "
        f"dgVoodoo2 с GitHub и положит {', '.join(files)} рядом с {launch.name} (права администратора не нужны).")
    return True
