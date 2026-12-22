<#
Bộ cài máy H3: MiniMax H3 chạy ngay trên máy này, dùng với app NTSVideoMaker.

Cách chạy: mở PowerShell trong thư mục này rồi gõ
    powershell -ExecutionPolicy Bypass -File .\cai-dat.ps1

Tùy chọn:
    -Models D:\h3-models     để model ở thư mục khác (mặc định comfy\models trong thư mục này)
    -CoSan E:\models-cu      thư mục models đã có sẵn; tệp đúng cỡ ở đó thì không tải lại (nhiều thư mục: cách nhau bằng dấu phẩy)
    -ChiTiet                 tải thêm model chế độ Chi tiết cao (PRISM, 20,3 GB)
    -SingularityV3           tải thêm model chế độ Singularity V3 (21 GB)

Chạy lại bao nhiêu lần cũng được: phần đã xong được bỏ qua, phần tải dở được tải tiếp.
#>
param(
    [string]$Models = "",
    [string[]]$CoSan = @(),
    [switch]$ChiTiet,
    [switch]$SingularityV3
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
# Chạy bằng «powershell -File» thì «-CoSan a,b» đến đây thành một chuỗi «a,b»: tách lại theo dấu phẩy.
$CoSan = @($CoSan | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Goc = $PSScriptRoot
# uv: chương trình cài Python và thư viện (github.com/astral-sh/uv), đúng bản, kiểm mã.
$UvBan = "0.11.7"
$UvSha = "fe0c7815acf4fc45f8a5eff58ed3cf7ae2e15c3cf1dceadbd10c816ec1690cc1"

function Dung([string]$chu) {
    Write-Host ""
    Write-Host "CÀI CHƯA XONG: $chu" -ForegroundColor Red
    exit 1
}

if ($Goc -match '[^\x20-\x7E]') {
    Dung "Đường dẫn thư mục cài có chữ có dấu hoặc ký tự lạ: $Goc. Chép cả thư mục sang chỗ không dấu, ví dụ D:\nts-h3, rồi chạy lại."
}
if (-not (Test-Path (Join-Path $Goc "chay.py"))) {
    Dung "Không thấy chay.py cạnh tệp cài. Giải nén lại cả gói rồi chạy lại."
}
if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    Dung "Không thấy card NVIDIA hoặc chưa cài driver NVIDIA."
}
$o = Get-PSDrive -Name $Goc.Substring(0, 1)
if ($o.Free -lt 15GB) {
    Dung ("Ổ {0}: còn {1:N0} GB, cần ít nhất 15 GB cho Python, ComfyUI và thư viện (model tính riêng)." -f $o.Name, ($o.Free / 1GB))
}

# Mọi thứ nằm trong thư mục cài: xóa thư mục là gỡ sạch.
$CongCu = Join-Path $Goc "cong-cu"
$env:UV_CACHE_DIR = Join-Path $CongCu "uv-cache"
$env:UV_PYTHON_INSTALL_DIR = Join-Path $CongCu "python"
$env:UV_PYTHON_PREFERENCE = "only-managed"
foreach ($b in "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX") { Remove-Item "Env:$b" -ErrorAction SilentlyContinue }

$uv = Join-Path $CongCu "uv\uv.exe"
if (-not (Test-Path $uv)) {
    Write-Host "== Tải uv $UvBan (khoảng 20 MB)"
    New-Item -ItemType Directory -Force (Join-Path $CongCu "uv") | Out-Null
    $zip = Join-Path $CongCu "uv.zip"
    # curl của Windows dùng kho chứng chỉ của máy, chạy được cả khi phần mềm diệt virus soi HTTPS.
    & curl.exe -sSfL --retry 5 -o $zip "https://github.com/astral-sh/uv/releases/download/$UvBan/uv-x86_64-pc-windows-msvc.zip"
    if ($LASTEXITCODE -ne 0) { Dung "Không tải được uv. Kiểm mạng rồi chạy lại." }
    if ((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne $UvSha) {
        Remove-Item $zip
        Dung "uv tải về sai mã kiểm."
    }
    Expand-Archive $zip -DestinationPath (Join-Path $CongCu "uv") -Force
    Remove-Item $zip
}

Write-Host "== Cài Python 3.12"
# --no-bin, --no-registry: không đặt python3.12.exe vào thư mục chung của người dùng, không ghi registry Windows;
# Python chỉ nằm trong cong-cu\python của thư mục cài.
& $uv python install 3.12 --no-bin --no-registry
if ($LASTEXITCODE -ne 0) { Dung "Không cài được Python 3.12. Kiểm mạng rồi chạy lại." }
$py = Join-Path $Goc ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    & $uv venv (Join-Path $Goc ".venv") --python 3.12
    if ($LASTEXITCODE -ne 0) { Dung "Không tạo được môi trường Python." }
}

$doi = @("chay.py", "cai", "--uv", $uv)
if ($Models) { $doi += @("--models", $Models) }
if ($CoSan.Count -gt 0) { $doi += "--co-san"; $doi += $CoSan }
if ($ChiTiet) { $doi += "--chi-tiet" }
if ($SingularityV3) { $doi += "--singularity-v3" }
Push-Location $Goc
try {
    & $py @doi
    $ma = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $ma
