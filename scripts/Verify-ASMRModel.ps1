param(
    [Parameter(Mandatory = $true)]
    [string]$ModelPath
)

$ErrorActionPreference = 'Stop'
$expected = 'cd47513515766d57f740e3094440dbbca9ab87e026b9cf21540d7ad588c0e047'
if (-not (Test-Path -LiteralPath $ModelPath -PathType Leaf)) {
    throw "找不到 ASMR VAD 模型：$ModelPath"
}
$actual = (Get-FileHash -LiteralPath $ModelPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected) {
    throw "ASMR VAD 模型 SHA-256 不符。預期：$expected；實際：$actual"
}
Write-Host 'ASMR VAD model SHA-256 verified.'
