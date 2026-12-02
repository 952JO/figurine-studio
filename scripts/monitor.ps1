param([int]$TrainingPid,[string]$CsvPath)
$ErrorActionPreference='Stop'
$memoryTotal=(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
$filter="Name LIKE 'pid_"+$TrainingPid+"_%'"
while ($training=Get-Process -Id $TrainingPid -ErrorAction SilentlyContinue) {
 try {
  $eng=Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine -Filter $filter
  $mem=Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory -Filter $filter
  $adapter=Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory
  $osMem=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
  $cpu=Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'"
  [pscustomobject]@{time=(Get-Date -Format o);pid=$TrainingPid;engine=(($eng|ForEach-Object {"$($_.Name)=$($_.UtilizationPercentage)"}) -join ';');dedicated_bytes=($mem|Measure-Object -Property DedicatedUsage -Sum).Sum;adapter_bytes=($adapter|Measure-Object -Property DedicatedUsage -Sum).Sum;process_rss_bytes=$training.WorkingSet64;process_cpu_s=$training.CPU;system_cpu_pct=$cpu.PercentProcessorTime;system_used_bytes=$memoryTotal-$osMem.AvailableBytes;workspace_free_bytes=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($CsvPath)).AvailableFreeSpace} | Export-Csv -NoTypeInformation -Append -Path $CsvPath
 } catch { Write-Output $_ }
 Start-Sleep -Seconds 2
}
