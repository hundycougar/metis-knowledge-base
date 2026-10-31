# AWS Deployment

## V1 Target

Single AWS VPS using either Lightsail or EC2.

Initial recommendation: AWS Lightsail for operational simplicity unless EC2-specific requirements emerge.

Deploy application services with Docker Compose.

## Suggested Services on VPS

```text
caddy
web
api
hermes
assistant-mcp
worker
ingestion-worker
postgres
neo4j
```

Redis is optional and should be introduced only when a clear queue/cache need exists.

## External AWS Services

### S3

Use for:

- binary/original source artifacts;
- exports;
- encrypted backups;
- database backup files;
- generated artifact retention if desired.

### Route 53

Optional DNS hosting.

### Secrets Manager or SSM Parameter Store

Store application/provider secrets outside source code and normal DB tables.

For cost-sensitive V1, choose the simplest secure option.

### CloudWatch

Use for instance/system/application visibility where useful.

## Network Exposure

Public:

- 443 HTTPS
- optionally 80 only for HTTPS redirect/certificate automation

Avoid publicly exposing:

- PostgreSQL;
- Neo4j;
- MCP write endpoint;
- internal worker endpoints.

Administrative access should use a hardened mechanism such as SSM Session Manager where practical or tightly restricted SSH.

## Reverse Proxy

Caddy is preferred for simple automatic HTTPS.

Example logical routing:

```text
assistant.example.com       -> web/api
assistant.example.com/api   -> FastAPI
```

Hermes/MCP internal services should normally remain on a private Docker network.

## Backups

Minimum:

- nightly PostgreSQL logical backup;
- S3 versioning for source objects where appropriate;
- regular Neo4j backup optional because graph is rebuildable;
- encrypted configuration/secrets references;
- infrastructure definitions in source control.

Because Neo4j and embeddings are derived, disaster recovery should prioritize:

1. PostgreSQL;
2. original S3 files;
3. configuration;
4. rebuilding vectors/graph.

## Infrastructure as Code

Use AWS CDK with TypeScript unless implementation constraints suggest Python.

Keep V1 infrastructure understandable.

Avoid Kubernetes.

## Future Migration

Design so PostgreSQL can later move to RDS/Aurora PostgreSQL.

Application code must read the DB connection string from configuration.

Neo4j may later move independently.

## Cost Discipline

Before adding a managed AWS service, document:

- purpose;
- expected monthly cost;
- operational benefit;
- simpler alternative.

This is a personal system, so enterprise complexity requires evidence.
