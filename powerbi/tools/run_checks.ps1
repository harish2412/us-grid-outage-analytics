# Runs every DAX query in powerbi/measure_checks against the model open in Power BI Desktop and writes
# each result as a CSV of the same name, which compare_checks.py then checks (D-164).
param(
    [string]$ChecksDir = (Join-Path $PSScriptRoot '..\measure_checks'),
    [string]$OutDir = (Join-Path $PSScriptRoot '..\..\build\pbi_checks')
)
$ErrorActionPreference = 'Stop'

# Desktop runs its own Analysis Services engine on a port that changes every time it opens
$engines = @(Get-Process -Name msmdsrv -ErrorAction SilentlyContinue)
if ($engines.Count -eq 0) {
    throw 'Power BI Desktop has no model open. Open powerbi/us_grid_outages.pbip first.'
}
if ($engines.Count -gt 1) {
    throw "Power BI Desktop has $($engines.Count) models open. Keep only powerbi/us_grid_outages.pbip open."
}
$engine = $engines[0]
$port = (Get-NetTCPConnection -OwningProcess $engine.Id -State Listen |
    Where-Object { $_.LocalAddress -in @('127.0.0.1', '::1', '0.0.0.0', '::') } |
    Select-Object -First 1).LocalPort

# Desktop ships the query client next to its engine, so nothing needs installing
$dll = Join-Path (Split-Path $engine.Path) 'Microsoft.PowerBI.AdomdClient.dll'
if (-not (Test-Path $dll)) { throw "The query client is not next to the Desktop engine: $dll" }
[void][System.Reflection.Assembly]::LoadFrom($dll)

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$quote = { param($value) '"' + ([string]$value).Replace('"', '""') + '"' }
$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$port")
$conn.Open()
try {
    foreach ($file in Get-ChildItem -Path $ChecksDir -Filter '*.dax' | Sort-Object Name) {
        $cmd = $conn.CreateCommand()
        $cmd.CommandText = Get-Content -Raw -Encoding UTF8 $file.FullName
        $reader = $cmd.ExecuteReader()
        $lines = New-Object System.Collections.Generic.List[string]
        $names = 0..($reader.FieldCount - 1) | ForEach-Object { & $quote $reader.GetName($_) }
        $lines.Add($names -join ',')
        while ($reader.Read()) {
            $cells = 0..($reader.FieldCount - 1) | ForEach-Object {
                $value = $reader.GetValue($_)
                # Numbers and dates are written the same way on any Windows locale
                if ($value -is [double] -or $value -is [decimal]) {
                    $value = $value.ToString([Globalization.CultureInfo]::InvariantCulture)
                }
                if ($value -is [datetime]) { $value = $value.ToString('yyyy-MM-dd HH:mm:ss') }
                & $quote $value
            }
            $lines.Add($cells -join ',')
        }
        $reader.Close()
        $target = Join-Path $OutDir ($file.BaseName + '.csv')
        [IO.File]::WriteAllLines($target, $lines, (New-Object Text.UTF8Encoding($false)))
        Write-Output "$($file.BaseName): $($lines.Count - 1) rows"
    }
}
finally {
    $conn.Close()
}
