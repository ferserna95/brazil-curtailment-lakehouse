# Run a command in the official AWS Glue 6.0 image, for example:
#   ./scripts/spark.ps1 "python3 -m pytest tests/silver"
param([string]$Command = "python3 -m pytest -p no:cacheprovider tests/silver")
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
# Without these two variables the image waits for EC2 metadata, which does not exist here.
docker run --rm --memory 2500m -e AWS_REGION=us-east-1 -e AWS_EC2_METADATA_DISABLED=true `
    -v "${repo}:/repo:ro" -w /repo --entrypoint bash public.ecr.aws/glue/aws-glue-libs:6.0.2-amd64 `
    -lc "export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/repo/src:`$PYTHONPATH; $Command"
exit $LASTEXITCODE
