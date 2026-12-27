<#
.SYNOPSIS
  Executes Milestone 20-22 SQL migrations (011-014), grants (06-09), and ML model activation as MySQL root/admin.
#>
param(
  [string]$MysqlHost = "localhost",
  [int]$MysqlPort = 3306,
  [string]$MysqlUser = "root"
)

$ErrorActionPreference = "Stop"
$sec = Read-Host "Enter MySQL password for $MysqlUser" -AsSecureString
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
$plainPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)

$files = @(
  "sql/migrations/011_admin_user_360_telemetry.sql",
  "sql/provisioning/06_grant_admin_user_360_telemetry.sql",
  "sql/migrations/012_admin_access_grants.sql",
  "sql/provisioning/07_grant_admin_access_grants.sql",
  "sql/migrations/013_enterprise_admin_operations.sql",
  "sql/provisioning/08_grant_enterprise_admin_operations.sql",
  "sql/migrations/014_scheduled_digests.sql",
  "sql/provisioning/09_grant_scheduled_digests.sql",
  "scripts/activate_m12_ml_models.sql"
)

foreach ($f in $files) {
  Write-Host "Applying $f ..."
  Get-Content $f -Raw | mysql -h $MysqlHost -P $MysqlPort -u $MysqlUser "-p$plainPass" retail_sales_db
  if ($LASTEXITCODE -ne 0) { throw "Failed applying $f" }
}
Write-Host "All Milestone 20-22 SQL scripts applied successfully."
