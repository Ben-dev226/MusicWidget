# Lance l'autotest d'un MusicWidget.exe et affiche son compte rendu.
param([Parameter(Mandatory)][string]$Exe)

$log = Join-Path $env:RUNNER_TEMP "smoke.log"
if (Test-Path $log) { Remove-Item $log }
$process = Start-Process -FilePath (Resolve-Path $Exe) -ArgumentList "--smoke-test", "--smoke-log", "`"$log`"" -PassThru
$null = $process.Handle   # nécessaire pour lire ExitCode ensuite
if (-not $process.WaitForExit(120000)) {
    $process.Kill()
    if (Test-Path $log) { Get-Content $log -Encoding utf8 }
    throw "Autotest bloqué (plus de 2 minutes)"
}
if (Test-Path $log) { Get-Content $log -Encoding utf8 }
if ($process.ExitCode -ne 0) { throw "Autotest en échec (code $($process.ExitCode))" }
