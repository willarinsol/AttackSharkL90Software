import subprocess

cmd = (
    "Get-PnpDevice -PresentOnly | "
    "Where-Object { $_.InstanceId -match 'USB|HID' } | "
    "Select-Object Status, Class, FriendlyName, InstanceId | "
    "Format-Table -AutoSize"
)
result = subprocess.run(["powershell", "-Command", cmd], capture_output=True, text=True)
print(result.stdout)