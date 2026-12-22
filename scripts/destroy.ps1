# Removes every AWS resource of this project. Terraform asks for confirmation before each step.
$ErrorActionPreference = "Stop"
$infra = Join-Path $PSScriptRoot "..\infra"

terraform "-chdir=$infra" destroy
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# The state bucket goes last, because the step above needs it.
terraform "-chdir=$infra/bootstrap" destroy
exit $LASTEXITCODE
