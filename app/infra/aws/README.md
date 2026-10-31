# AWS Infrastructure

Phase 9 provides a reviewable AWS CDK foundation and an operational handoff. It does not perform a production cutover without an AWS account, a controlled domain, and operator-supplied runtime secrets.

## What the CDK stack creates

`npm run synth` creates a deliberately small single-VPS foundation: an Ubuntu 24.04 Lightsail instance on the `small_3_0` bundle, a separately attached static IP, and an encrypted/versioned/private S3 backup bucket. The Lightsail firewall permits only public TCP 80 and 443 plus the Lightsail browser-console SSH CIDR alias; it deliberately does not open PostgreSQL, Neo4j, API, worker, MCP, or general Internet SSH ports. Lightsail has no EC2 instance profile or SSM integration in this design, so host administration and the narrowly scoped S3 backup credential are explicit runtime/operator concerns. The stack does not create or contain secret values.

## Preconditions and deploy

Install Node/npm, AWS CDK bootstrap the intended account/region, and authenticate AWS CLI with a least-privileged human deployment role. From this directory run:

```bash
npm install
npx cdk bootstrap aws://ACCOUNT/REGION
npm test
npm run synth
npm run diff
npm run deploy
```

Use the Lightsail browser-based SSH console (which is allowed by the `lightsail-connect` firewall alias) to install Docker Compose, transfer or clone this repository, and create an ignored `.env.production` from the repository template. The default Lightsail SSH private key is intentionally not retrievable by this automation, and no broad SSH rule should be added merely for deployment. Obtain runtime secret values from an approved secret manager or a protected operator workflow; do not put them in CDK context, CloudFormation, Git, or the application database.

## Public routing and runtime

Set an A/AAAA DNS record for `ASSISTANT_DOMAIN` to the VPS public address before starting Caddy. Start production services from the repository root:

```bash
set -a; . ./.env.production; set +a
docker compose -f compose.yaml -f infra/docker/compose.production.yaml up -d --build
docker compose exec api uv run --no-sync alembic upgrade head
curl --fail --silent --show-error https://"$ASSISTANT_DOMAIN"/
```

After the additive authentication migration, bootstrap the single owner only from the private interactive host-administration path. `-it` is required because the command refuses non-TTY credential input and accepts its username/passphrase only from prompts:

```bash
docker compose exec -it api uv run python -m personal_assistant_api.auth_admin bootstrap
```

Use this private interactive reset procedure if the owner passphrase must change; it revokes every browser session:

```bash
docker compose exec -it api uv run python -m personal_assistant_api.auth_admin reset-password
```

Then verify HTTPS with a browser login, a protected same-origin application request, logout, and rejection of that protected request after logout. Do not use or configure a legacy application bearer setting, send an `Authorization: Bearer` header for application authentication, or put owner credentials in `.env.production`, commands, source, or deployment records.

The production overlay resets host ports on PostgreSQL, Neo4j, API, and web. Only Caddy has host port mappings (80/443); it terminates TLS and proxies browser `/api/v1/*` requests without stripping the FastAPI prefix across the private Docker network.

## Backup and restore drill

The instance role needs scoped read/write access only to the output backup bucket. Set `BACKUP_S3_URI` to its private prefix, then run `infra/docker/backup-postgres.sh` from the deployed repository. Schedule it by an operator-managed systemd timer or equivalent; do not make backup failures silent.

A restore drill must use a separate stopped/non-production target. Set the same environment, execute `infra/docker/restore-postgres.sh BACKUP_FILENAME`, run Alembic migrations, rebuild Neo4j and vector-derived data from canonical PostgreSQL/source material, and validate `/health`, `/ready`, a canonical task query, and a source-preserving knowledge query. The restore script requires an explicit `RESTORE` confirmation before destructive database replacement.

## External operator handoff

Before production is declared complete, the operator must: select/account-fund an AWS region; deploy the CDK stack; administer the Lightsail host through its browser console or another explicitly provisioned key-management path; set DNS; create runtime secrets; install/configure Docker; restrict S3 credentials to the generated bucket; schedule and monitor backups; perform and record a restore drill; and validate HTTPS from CachyOS, macOS, and Android Fold. These account, DNS, TLS issuance, secret, and live restore steps cannot be truthfully verified from this repository alone.
