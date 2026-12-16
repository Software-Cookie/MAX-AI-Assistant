# Builds the MAX Android app and puts it at dist\MAX-Android.apk.
# The laptop then serves it at  <your MAX address>/download  so the phone can install it.
#
# Needs: JDK 17+ (JAVA_HOME) and the Android SDK (platform 35 + build-tools).
# Usage:  powershell -ExecutionPolicy Bypass -File setup\build_android.ps1 [-Sdk D:\Android\Sdk] [-Debug]
param(
    [string]$Sdk = "",
    [switch]$Debug
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$proj = Join-Path $root "apps\android"

# 1. Find the Android SDK.
$candidates = @($Sdk, $env:ANDROID_HOME, $env:ANDROID_SDK_ROOT,
    "$env:LOCALAPPDATA\Android\Sdk", "D:\Android\Sdk", "C:\Android\Sdk") | Where-Object { $_ }
$sdkDir = $candidates | Where-Object { Test-Path (Join-Path $_ "platforms") } | Select-Object -First 1
if (-not $sdkDir) {
    Write-Host "Android SDK not found. Install Android Studio (or the command-line tools), then run:" -ForegroundColor Red
    Write-Host "  setup\build_android.ps1 -Sdk <path to Android\Sdk>"
    exit 1
}
"sdk.dir=" + ($sdkDir -replace '\\', '\\' -replace ':', '\:') | Set-Content -Encoding ascii (Join-Path $proj "local.properties")
Write-Host "Android SDK: $sdkDir"

# 2. Check Java.
if (-not (Get-Command java -ErrorAction SilentlyContinue) -and -not $env:JAVA_HOME) {
    Write-Host "Java not found. Install a JDK 17 or newer (for example Eclipse Temurin) and try again." -ForegroundColor Red
    exit 1
}

# 3. Build.
$task = if ($Debug) { "assembleDebug" } else { "assembleRelease" }
Push-Location $proj
try {
    & .\gradlew.bat $task --console=plain
    if ($LASTEXITCODE -ne 0) { throw "Gradle build failed (exit $LASTEXITCODE)." }
} finally { Pop-Location }

# 4. Copy to dist\.
$kind = if ($Debug) { "debug" } else { "release" }
$apk = Join-Path $proj "app\build\outputs\apk\$kind\app-$kind.apk"
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force $dist | Out-Null
Copy-Item $apk (Join-Path $dist "MAX-Android.apk") -Force
$size = [math]::Round((Get-Item (Join-Path $dist "MAX-Android.apk")).Length / 1KB)
Write-Host ""
Write-Host "Built dist\MAX-Android.apk ($size KB)." -ForegroundColor Green
Write-Host "On your phone, open  <your MAX address>/download  and install it."
