$ErrorActionPreference = 'Stop'
$manifest = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'parts.json') | ConvertFrom-Json
$target = Join-Path $PSScriptRoot $manifest.original
if (Test-Path -LiteralPath $target) { throw "File already exists: $target" }
$temporary = "$target.$([Guid]::NewGuid().ToString('N')).tmp"
try {
    $destination = [System.IO.File]::Open($temporary, [System.IO.FileMode]::CreateNew)
    try {
        foreach ($part in $manifest.parts) {
            $path = Join-Path $PSScriptRoot $part.name
            $file = Get-Item -LiteralPath $path
            if (($file.Length -ne $part.bytes) -or ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $part.sha256)) {
                throw "Invalid part: $path"
            }
            $source = [System.IO.File]::OpenRead($path)
            try { $source.CopyTo($destination) } finally { $source.Dispose() }
        }
    } finally { $destination.Dispose() }
    if (((Get-Item -LiteralPath $temporary).Length -ne $manifest.bytes) -or ((Get-FileHash -LiteralPath $temporary -Algorithm SHA256).Hash -ne $manifest.sha256)) {
        throw 'Combined file verification failed.'
    }
    [System.IO.File]::Move($temporary, $target)
    Write-Output "Verified: $target"
} finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
}
