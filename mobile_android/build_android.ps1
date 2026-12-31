$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $MyInvocation.MyCommand.Path
$Project=Join-Path $Root 'DPN_Aqua_Labs_Mobile'
$Tools=Join-Path $Root '.android-build-tools'
New-Item -ItemType Directory -Force -Path $Tools | Out-Null
Write-Host 'DPN AQUA LABS MOBILE - ANDROID APK BUILDER' -ForegroundColor Red
Write-Host 'This produces a debug-signed APK that can be installed directly on Android.'
if(-not (Get-Command java -ErrorAction SilentlyContinue)){throw 'Java/JDK 17+ is required. Install JDK 17/21, then run this builder again.'}
$Sdk=$env:ANDROID_HOME
if(-not $Sdk){$Sdk=Join-Path $env:LOCALAPPDATA 'Android\Sdk'}
$SdkManager=Join-Path $Sdk 'cmdline-tools\latest\bin\sdkmanager.bat'
if(-not (Test-Path $SdkManager)){
  Write-Host ''
  Write-Host 'Android SDK command-line tools are not installed.' -ForegroundColor Yellow
  Write-Host 'The builder can download the official Google Android command-line tools.'
  Write-Host 'Using/downloading the Android SDK requires accepting the Google Android SDK License Agreement.'
  $accept=Read-Host 'Type ACCEPT to download/install the Android SDK command-line tools'
  if($accept -ne 'ACCEPT'){throw 'Android SDK setup was cancelled.'}
  $CmdZip=Join-Path $Tools 'commandlinetools-win-15859902_latest.zip'
  Write-Host 'Downloading official Android command-line tools...'
  Invoke-WebRequest -UseBasicParsing 'https://dl.google.com/android/repository/commandlinetools-win-15859902_latest.zip' -OutFile $CmdZip
  $expected='90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a'
  $actual=(Get-FileHash $CmdZip -Algorithm SHA256).Hash.ToLowerInvariant()
  if($actual -ne $expected){throw "Android command-line tools checksum mismatch. Expected $expected, got $actual"}
  $TempCmd=Join-Path $Tools 'cmdline-extract';if(Test-Path $TempCmd){Remove-Item -Recurse -Force $TempCmd};Expand-Archive -Force $CmdZip $TempCmd
  $Latest=Join-Path $Sdk 'cmdline-tools\latest';New-Item -ItemType Directory -Force -Path (Split-Path $Latest -Parent) | Out-Null
  if(Test-Path $Latest){Remove-Item -Recurse -Force $Latest};New-Item -ItemType Directory -Force -Path $Latest | Out-Null
  Copy-Item -Recurse -Force (Join-Path $TempCmd 'cmdline-tools\*') $Latest
}
$env:ANDROID_HOME=$Sdk;$env:ANDROID_SDK_ROOT=$Sdk
Write-Host 'Installing/verifying Android SDK Platform 36 and Build Tools 36.0.0...'
$yes = (1..100 | ForEach-Object {'y'}) -join "`n"
$yes | & $SdkManager --licenses | Out-Null
& $SdkManager 'platform-tools' 'platforms;android-36' 'build-tools;36.0.0'
if($LASTEXITCODE -ne 0){throw 'Android SDK package installation failed.'}
$GradleDir=Join-Path $Tools 'gradle-9.6.0'
if(-not (Test-Path (Join-Path $GradleDir 'bin\gradle.bat'))){
  $Zip=Join-Path $Tools 'gradle-9.6.0-bin.zip'
  Write-Host 'Downloading Gradle 9.6.0...'
  Invoke-WebRequest -UseBasicParsing 'https://services.gradle.org/distributions/gradle-9.6.0-bin.zip' -OutFile $Zip
  $expected='bbaeb2fef8710818cf0e261201dab964c572f92b942812df0c3620d62a529a01'
  $actual=(Get-FileHash $Zip -Algorithm SHA256).Hash.ToLowerInvariant()
  if($actual -ne $expected){throw "Gradle distribution checksum mismatch. Expected $expected, got $actual"}
  Expand-Archive -Force $Zip $Tools
}
$Gradle=Join-Path $GradleDir 'bin\gradle.bat'
Push-Location $Project
try{ & $Gradle --no-daemon clean assembleDebug; if($LASTEXITCODE -ne 0){throw 'Gradle Android build failed.'} } finally { Pop-Location }
$Apk=Join-Path $Project 'app\build\outputs\apk\debug\app-debug.apk'
if(-not (Test-Path $Apk)){throw 'APK output was not produced.'}
$Out=Join-Path $Root 'DPN_Aqua_Labs_Mobile_v1.8.3.apk';Copy-Item -Force $Apk $Out
Write-Host ''
Write-Host "SUCCESS: $Out" -ForegroundColor Green
Write-Host 'Copy this APK to the Android device and install it. Android may ask you to allow installs from your file manager/browser.'
