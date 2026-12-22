# Restore the vendor (EzCad) driver for the BJJCZ LMC board, removing the WinUSB driver
# installed by Zadig. Must run as administrator.
#
# The vendor driver is not shipped with ProtPCBMaker. Windows keeps it in its driver store after
# Zadig, so removing WinUSB is usually enough. If it is gone, pass (or type) the folder with
# Lmcv2u.inf from the driver package that came with your laser / EzCad.
#Requires -RunAsAdministrator
param([string]$DriverDir = "")

$ErrorActionPreference = "Continue"
$hwid = "VID_9588&PID_9899"
Write-Host "Restoring the EzCad driver for USB $hwid" -ForegroundColor Cyan

$devices = Get-PnpDevice | Where-Object { $_.InstanceId -like "*$hwid*" }
if (-not $devices) { Write-Host "Board not found - connect the laser via USB and power it on." -ForegroundColor Yellow }

foreach ($d in $devices) {
    $inf = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName "DEVPKEY_Device_DriverInfPath" -ErrorAction SilentlyContinue).Data
    $prov = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName "DEVPKEY_Device_DriverProvider" -ErrorAction SilentlyContinue).Data
    Write-Host "Device: $($d.FriendlyName)  driver: $inf  provider: $prov"
    if ($inf -like "oem*.inf" -and $prov -notmatch "JCZ|JinChengZi|BJJCZ") {
        Write-Host "Removing WinUSB driver package $inf ..."
        pnputil /delete-driver $inf /uninstall /force
    }
}

# The vendor package still in the driver store?
$stored = Get-WindowsDriver -Online -ErrorAction SilentlyContinue |
    Where-Object { $_.OriginalFileName -match "lmcv2u\.inf$" }
if ($stored) {
    Write-Host "The original driver is in the Windows driver store: $($stored[0].Driver)"
} else {
    if (-not $DriverDir) {
        Write-Host "The original driver is not in the Windows driver store." -ForegroundColor Yellow
        Write-Host "Give the folder with Lmcv2u.inf from the driver package of your laser / EzCad"
        $DriverDir = Read-Host "(e.g. C:\EzCad2\Driver\X64AMD_LmcV2u)"
    }
    $inf = Join-Path $DriverDir.Trim('"') "Lmcv2u.inf"
    if (-not (Test-Path $inf)) { Write-Host "Not found: $inf" -ForegroundColor Red; return }
    Write-Host "Installing the original driver from $inf ..."
    pnputil /add-driver $inf /install
}
pnputil /scan-devices | Out-Null
Start-Sleep -Seconds 2

foreach ($d in Get-PnpDevice | Where-Object { $_.InstanceId -like "*$hwid*" }) {
    $prov = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName "DEVPKEY_Device_DriverProvider" -ErrorAction SilentlyContinue).Data
    Write-Host "Now: $($d.FriendlyName)  status: $($d.Status)  provider: $prov" -ForegroundColor Green
}
Write-Host "Done. If EzCad still cannot see the board, unplug and reconnect the USB cable."
