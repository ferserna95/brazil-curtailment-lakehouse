# Same checks as CI. No AWS credentials needed.
$ErrorActionPreference = "Stop"
$infra = Join-Path $PSScriptRoot "..\infra"

function Invoke-Terraform {
    terraform @args
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Invoke-Terraform "-chdir=$infra" fmt -check -recursive
Invoke-Terraform "-chdir=$infra/bootstrap" init -backend=false -input=false
Invoke-Terraform "-chdir=$infra/bootstrap" validate
Invoke-Terraform "-chdir=$infra" init -backend=false -input=false
Invoke-Terraform "-chdir=$infra" validate
Invoke-Terraform "-chdir=$infra" test
