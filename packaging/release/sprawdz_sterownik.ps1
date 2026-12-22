# Show which driver the BJJCZ LMC board (USB 9588:9899) currently uses.
$hwid = "VID_9588&PID_9899"
$devices = Get-PnpDevice | Where-Object { $_.InstanceId -like "*$hwid*" }
if (-not $devices) {
    Write-Host "Board USB 9588:9899 not found. Is the laser connected and powered on?" -ForegroundColor Yellow
    exit 1
}
foreach ($d in $devices) {
    $get = { param($k) (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName $k -ErrorAction SilentlyContinue).Data }
    $service = & $get "DEVPKEY_Device_Service"
    $prov = & $get "DEVPKEY_Device_DriverProvider"
    $present = if ($d.Present) { "connected" } else { "not connected (remembered)" }
    Write-Host ""
    Write-Host "Device : $($d.FriendlyName) [$present]"
    Write-Host "Status : $($d.Status)"
    Write-Host "Driver : $service ($prov), $(& $get 'DEVPKEY_Device_DriverInfPath')"
    if ($service -match "WinUSB|libusbK|libusb0") {
        Write-Host "=> WinUSB/libusb: ProtPCBMaker can control the laser, EzCad cannot." -ForegroundColor Green
    } elseif ($service -match "Lmc") {
        Write-Host "=> EzCad vendor driver: EzCad works, ProtPCBMaker needs the WinUSB driver (step 1)." -ForegroundColor Cyan
    }
}
