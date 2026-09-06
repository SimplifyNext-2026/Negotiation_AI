param(
    [string]$Region = "us-east-1",
    [string]$EnvironmentName = "judging",
    [string]$ExistingGitHubOidcProviderArn = "",
    [string]$Profile = ""
)

$ErrorActionPreference = "Stop"
$stackName = "negotiation-ai-$EnvironmentName"
$parameterName = "/negotiation-ai/$EnvironmentName/anthropic-api-key"
$templatePath = Join-Path $PSScriptRoot "..\infrastructure\aws\cloudformation.yml"
$profileArguments = if ($Profile) { @("--profile", $Profile) } else { @() }
$repository = gh api repos/SimplifyNext-2026/Negotiation_AI | ConvertFrom-Json

if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
    throw "AWS CLI v2 is required. Install it, authenticate, and rerun this script."
}
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI is required to configure deployment repository variables."
}

aws sts get-caller-identity @profileArguments --region $Region | Out-Null
aws ssm get-parameter @profileArguments --region $Region --name $parameterName --query "Parameter.Name" --output text | Out-Null

aws cloudformation deploy `
    @profileArguments `
    --region $Region `
    --stack-name $stackName `
    --template-file $templatePath `
    --capabilities CAPABILITY_NAMED_IAM `
    --parameter-overrides `
        "EnvironmentName=$EnvironmentName" `
        "AnthropicParameterName=$parameterName" `
        "GitHubOwnerId=$($repository.owner.id)" `
        "GitHubRepositoryId=$($repository.id)" `
        "ExistingGitHubOidcProviderArn=$ExistingGitHubOidcProviderArn" `
    --tags "Application=negotiation-ai-$EnvironmentName" "Environment=$EnvironmentName"

$outputs = aws cloudformation describe-stacks `
    @profileArguments `
    --region $Region `
    --stack-name $stackName `
    --query "Stacks[0].Outputs" `
    --output json | ConvertFrom-Json
$values = @{}
foreach ($output in $outputs) {
    $values[$output.OutputKey] = $output.OutputValue
}

gh variable set AWS_DEPLOY_ROLE_ARN --body $values.GitHubDeploymentRoleArn
gh variable set AWS_REGION --body $Region
gh variable set AWS_ENVIRONMENT --body $EnvironmentName

Write-Output "Infrastructure is ready. Merge the deployment workflow, then run:"
Write-Output "gh workflow run deploy-aws.yml --ref main"
Write-Output "Expected application URL: $($values.ApplicationUrl)"
Write-Output "Health endpoint: $($values.HealthUrl)"
