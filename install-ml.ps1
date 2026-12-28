$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'AyuGramML'
$binary = "$PSScriptRoot\out\Debug\AyuGram.exe"
if (!(Test-Path $binary)) {
    throw "Build AyuGram first (docs/building-win.md): $binary"
}
New-Item -ItemType Directory -Force -Path $root | Out-Null
if (!(Test-Path "$root\venv\Scripts\python.exe")) {
    uv venv --python 3.12 "$root\venv"
    if ($LASTEXITCODE) { throw 'uv venv failed' }
}
uv pip install --python "$root\venv\Scripts\python.exe" numpy onnxruntime scikit-learn tokenizers
if ($LASTEXITCODE) { throw 'ML dependencies failed' }
foreach ($file in 'model_optimized.onnx', 'tokenizer.json') {
    if (!(Test-Path "$root\$file")) {
        Invoke-WebRequest "https://huggingface.co/Vuy/rubert-tiny2-onnx/resolve/b30bfc9ab0662a1996b61c89c97e04dd90904d9d/$file" -OutFile "$root\$file.part" -UseBasicParsing
        Move-Item "$root\$file.part" "$root\$file"
    }
}
Copy-Item "$PSScriptRoot\ad_filter.py", $binary -Destination $root -Force
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut(
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'AyuGram ML.lnk'))
$shortcut.TargetPath = "$root\AyuGram.exe"
$shortcut.WorkingDirectory = $root
$shortcut.Arguments = '-noupdate'
$shortcut.Save()
