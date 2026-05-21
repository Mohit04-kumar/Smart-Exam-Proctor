$url = 'https://aka.ms/vs/17/release/vs_BuildTools.exe'
$output = Join-Path $PSScriptRoot 'vs_BuildTools.exe'
Write-Host "Downloading Build Tools to $output"
Invoke-WebRequest -Uri $url -OutFile $output
Write-Host 'Download complete.'
