param(
    [string]$Server = ".\SQLEXPRESS",
    [switch]$Regenerate
)

$ErrorActionPreference = "Stop"
$argsList = @("run_pipeline.py", "--server", $Server)
if ($Regenerate) { $argsList += "--regenerate" }
python @argsList
