# AWS judging environment

## Outcome and architecture

The judging environment runs the existing single-worker application without a
database or event-system rewrite:

```text
Browser
  -> HTTPS on <elastic-ip>.sslip.io
  -> Caddy on one t3a.nano EC2 instance
  -> application container on port 8080
       -> Nginx static Next.js export
       -> /api, /health, /ready -> one FastAPI worker
       -> SQLite in the negotiation-ai-state Docker volume on encrypted gp3 EBS
```

The stack also creates an ECR repository, an instance role, a narrowly scoped
GitHub Actions OIDC deployment role, a public subnet, and an Elastic IP. It has
no NAT Gateway, load balancer, RDS database, bastion, or inbound SSH rule.
Systems Manager is the administrative channel. Standard Parameter Store holds
the Anthropic key as a `SecureString` and the instance reads it only at deploy
time. The key is never included in the image, CloudFormation template, browser
bundle, GitHub secret, or application logs.

The deployment role trusts GitHub's immutable OIDC subject, including the
numeric owner and repository IDs. The bootstrap script reads those IDs from the
GitHub API so repository or organization renames cannot transfer deployment
access to a different repository.

The public hostname uses the free third-party `sslip.io` DNS service and Caddy
obtains and renews its public TLS certificate. Keep the Elastic IP attached. If
that DNS dependency is undesirable, point a controlled Route 53 name at the
Elastic IP and replace `PUBLIC_DOMAIN` and the Caddyfile on the instance.

## Expected monthly cost

This is a judging environment for light traffic in `us-east-1`, not a highly
available production service. The estimate uses 730 hours per month:

| Resource | Assumption | Approximate monthly cost |
| --- | --- | ---: |
| EC2 `t3a.nano` | $0.0047/hour, low CPU use | $3.43 |
| Public IPv4 | $0.005/hour | $3.65 |
| 8 GB gp3 EBS | $0.08/GB-month | $0.64 |
| ECR | Up to 0.5 GB after lifecycle cleanup | $0.05 |
| SSM Parameter Store | One standard parameter, standard throughput | $0.00 |
| Data transfer and DNS | Light demo usage | Usually $0.00-$0.50 |
| **Expected total** | Excludes Anthropic API usage | **About $7.77-$8.27** |

T3 unlimited-mode CPU credits, EBS snapshots, high data transfer, Anthropic API
calls, taxes, and an account that is already consuming free allowances can add
cost. Do not change to a larger instance or add managed networking without
recalculating the estimate. Create an AWS Budget alert at USD 10 for this account
or project tag before the demo. Current reference pricing:

- [EC2 On-Demand pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- [EBS gp3 pricing](https://aws.amazon.com/ebs/general-purpose/)
- [VPC public IPv4 pricing](https://aws.amazon.com/vpc/pricing/)
- [Systems Manager Parameter Store pricing](https://aws.amazon.com/systems-manager/pricing/)

## Prerequisites

1. Install AWS CLI v2 and GitHub CLI.
2. Authenticate the AWS CLI to the intended hackathon account with permission
   for CloudFormation, IAM, EC2, ECR, VPC, and SSM in `us-east-1`.
3. Authenticate `gh` to `SimplifyNext-2026/Negotiation_AI`.
4. In AWS Systems Manager Parameter Store, create
   `/negotiation-ai/judging/anthropic-api-key` as a **Standard SecureString**
   using the account's default `alias/aws/ssm` key. Enter the key in the AWS
   console so it does not enter shell history.
5. Check whether the account already has the GitHub OIDC provider
   `token.actions.githubusercontent.com`. If it does, copy its ARN for the
   bootstrap command. An IAM OIDC provider is account-wide, so creating a
   duplicate fails safely.

## Create or update the infrastructure

From a clean checkout of `main` in PowerShell:

```powershell
./scripts/deploy-aws.ps1 -Region us-east-1 -EnvironmentName judging
```

If the account already has the GitHub provider:

```powershell
./scripts/deploy-aws.ps1 `
  -Region us-east-1 `
  -EnvironmentName judging `
  -ExistingGitHubOidcProviderArn arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com
```

If AWS credentials are stored under a named profile, add it to either command:

```powershell
./scripts/deploy-aws.ps1 `
  -Region us-east-1 `
  -EnvironmentName judging `
  -Profile hackathon-profile
```

The script validates AWS authentication and the existence of the SecureString,
deploys `infrastructure/aws/cloudformation.yml`, and sets these non-secret
repository variables:

- `AWS_DEPLOY_ROLE_ARN`
- `AWS_REGION`
- `AWS_ENVIRONMENT`

The first instance bootstrap can report an image-pull failure because the ECR
repository is initially empty. This is expected. The instance and SSM agent stay
available, and the first deployment workflow supplies the image.

## Deploy and verify

After the workflow is present on `main`, run:

```powershell
gh workflow run deploy-aws.yml --ref main
gh run watch
```

Every subsequent merge to `main` that changes application or container files
also deploys automatically. The workflow:

1. assumes the AWS role with short-lived GitHub OIDC credentials;
2. builds an immutable Linux/amd64 image and pushes both the commit SHA and
   `latest` tags to ECR;
3. deploys the SHA-tagged image through Systems Manager;
4. verifies public HTTPS health and SQLite readiness;
5. runs a real Claude-backed requirement parse and one canonical negotiation;
6. restarts the application container; and
7. confirms that the saved search and negotiation survive the restart.

The CloudFormation outputs contain the exact URLs. They have this form:

```text
https://203.0.113.10.sslip.io
https://203.0.113.10.sslip.io/health
https://203.0.113.10.sslip.io/ready
```

`/health` proves that FastAPI is responding. `/ready` also performs a SQLite
query. The frontend uses relative `/api` URLs, so browser requests are same-origin
and no public backend URL or credential is embedded in the bundle. SSE buffering
is disabled in Nginx so realtime events stream through Caddy without refreshes.

There is no external messaging webhook in the deterministic simulator. If a
provider webhook is enabled later, add only its exact `/api/...` route and test
its signature validation before exposing live messaging.

## Operational checks

Use Systems Manager Fleet Manager or Session Manager; port 22 is intentionally
closed. Useful commands on the instance are:

```bash
docker ps
docker logs negotiation-ai-app --tail 100
docker logs negotiation-ai-caddy --tail 100
curl --fail http://127.0.0.1:8080/ready
sudo /opt/negotiation-ai/deploy.sh
```

The deploy script replaces containers but does not delete
`negotiation-ai-state`, so SQLite survives updates and reboots. The ECR lifecycle
policy keeps only the ten newest images.

## Rollback

Choose a previous SHA tag from ECR, then use Session Manager:

```bash
printf '%s\n' '123456789012.dkr.ecr.us-east-1.amazonaws.com/negotiation-ai-judging:PREVIOUS_SHA' \
  | sudo tee /opt/negotiation-ai/image-uri >/dev/null
sudo /opt/negotiation-ai/deploy.sh
curl --fail https://PUBLIC_IP.sslip.io/ready
```

This preserves the SQLite volume. If a schema change is ever introduced, take
an EBS snapshot first and document its restore pairing with the image SHA.
CloudFormation automatically rolls back failed infrastructure updates; inspect
stack events before retrying.

## Stop costs or remove everything

Stopping EC2 removes compute charges but the EBS volume and public IPv4 can still
incur charges. For a complete removal:

```powershell
aws cloudformation delete-stack --region us-east-1 --stack-name negotiation-ai-judging
aws cloudformation wait stack-delete-complete --region us-east-1 --stack-name negotiation-ai-judging
aws ssm delete-parameter --region us-east-1 --name /negotiation-ai/judging/anthropic-api-key
```

Stack deletion removes the instance, its Docker/SQLite data, EBS volume, Elastic
IP, network, roles, and all ECR images. It cannot be recovered unless an EBS
snapshot was created first. If this stack created the account-wide GitHub OIDC
provider, confirm that no other repository uses it before deleting the stack;
otherwise supply an existing provider ARN during bootstrap so the stack does not
own it.
