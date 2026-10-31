# ADR-003: AWS VPS First

**Status:** Accepted

## Decision

Run V1 as Docker containers on an AWS VPS, initially preferring Lightsail for simplicity unless implementation requirements point to EC2.

Use S3 and AWS secret management externally.

## Rationale

This keeps cost and operational complexity low while retaining a clean migration path to RDS/Aurora and other managed services.

## Not Chosen Initially

- EKS/Kubernetes
- ECS microservice decomposition
- Aurora/RDS before operational need is established

## Revisit When

- availability requirements increase;
- resource limits appear;
- database maintenance becomes burdensome;
- measured load justifies managed services.
