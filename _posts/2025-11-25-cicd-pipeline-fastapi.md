---
title: "Building a CI/CD Pipeline for FastAPI Application with GitHub Actions and AWS EC2"
description: "Building an automated CI/CD pipeline that deploys a FastAPI app to AWS EC2 with GitHub Actions and Docker."
date: 2025-11-25 00:00:00 +0900
categories: [DevOps, CI/CD]
tags: [fastapi, github-actions, aws-ec2, docker]
author: seoultech
image:
  path: assets/img/posts/cicd-pipeline/cicd_architecture_1764065137677.webp
  alt: CI/CD Architecture Diagram
---

## Introduction

This post documents my experience building an automated CI/CD pipeline for a FastAPI application. The goal was simple: push code to GitHub, and it automatically deploys to AWS EC2. What seemed straightforward turned into a multi-hour debugging session that taught me valuable lessons about Docker, async/sync database drivers, and SSH authentication. After the observed issues were resolved, the deployment completed and the application responded, with an observed end-to-end time of under 4 minutes for this small image and host.

> **Historical scope (2025-11-25):** The examples below reconstruct the first working deployment, where MySQL ran in the same Compose project and the app was exposed on port 8000. Wapang (the seminar project this pipeline deploys) later moved to an external MySQL RDS database and an nginx/certbot HTTPS stack on ports 80/443. Treat this post as a troubleshooting record; continue with [the HTTPS deployment post]({% post_url 2025-12-02-secure-https-cicd-fastapi %}) for the later topology.
{: .prompt-warning }

> **Update (2026-12).** The workflow examples did not check the server's host key; they now pass `fingerprint`. The database health check could pass while MySQL was still on its temporary first-start server; it now needs TCP. The `mysql` image and the actions are updated; the commit-SHA tag is no longer called immutable, and the pruning note now says dangling images, not dangling layers.
{: .prompt-info }

## Architecture Overview

The pipeline architecture follows a standard CI/CD flow:

![CI/CD Architecture](/assets/img/posts/cicd-pipeline/cicd_architecture_1764065137677.webp)

**Tech Stack:**
- **Application**: FastAPI + MySQL (Docker Compose)
- **CI/CD**: GitHub Actions
- **Container Registry**: Docker Hub
- **Deployment Target**: AWS EC2 (Ubuntu)

**Workflow:**
1. Developer pushes code to `main` branch
2. GitHub Actions triggers automatically
3. Docker image is built and pushed to Docker Hub
4. GitHub Actions SSHs into EC2
5. EC2 pulls the image tagged with that commit SHA and converges the Compose stack

## Implementation

### Docker Compose Configuration

The application uses two containers orchestrated by Docker Compose:

```yaml
services:
  db:
    image: mysql:8.4
    container_name: app_db
    environment:
      MYSQL_ROOT_PASSWORD: ${DB_ROOT_PASSWORD:?DB_ROOT_PASSWORD is required}
      MYSQL_DATABASE: appdb
      MYSQL_USER: appuser
      MYSQL_PASSWORD: ${DB_PASSWORD:?DB_PASSWORD is required}
    volumes:
      - db_data:/var/lib/mysql
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "127.0.0.1"]
      timeout: 20s
      retries: 10
      start_period: 30s   # failures ignored until first success or end of start period

  app:
    image: ${APP_IMAGE:-your-dockerhub-user/myapp:latest}
    container_name: app
    env_file:
      - .env.prod
    ports:
      - "8000:8080"
    command: sh -c "uv run alembic upgrade head && uv run uvicorn app.main:app --host 0.0.0.0 --port 8080"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/docs')"]
      interval: 5s
      timeout: 3s
      retries: 20
      start_period: 20s
    depends_on:
      db:
        condition: service_healthy

volumes:
  db_data:
```

The `mysql:8.4` tag here is meant for a new volume. If `db_data` was created by MySQL 8.0, [back it up](https://dev.mysql.com/doc/refman/8.4/en/upgrade-before-you-begin.html) and read MySQL's [upgrade paths](https://dev.mysql.com/doc/refman/8.4/en/upgrade-paths.html) before you change the tag.

**Key Design Choice:** With `depends_on` and `service_healthy`, Compose waits until the database health check passes before it starts the application. The check pings `127.0.0.1` so that it needs TCP. On first start, the MySQL image runs a [temporary server without networking](https://github.com/docker-library/mysql/blob/4fc9c40422deb8748321f1a84ed1482881e681f6/8.4/docker-entrypoint.sh#L122-L129), and a ping to `localhost` [uses the Unix socket](https://dev.mysql.com/doc/refman/8.4/en/connecting.html). The check needs no password, because `mysqladmin ping` [also succeeds when access is denied](https://dev.mysql.com/doc/refman/8.4/en/mysqladmin.html).

The `/docs` probe is suitable only if Swagger UI remains enabled. A production application should expose a lightweight readiness endpoint and point both the container health check and deployment verification at that endpoint.

Compose interpolation happens before `env_file` is passed into the app container. Keep a server-only `.env.compose` containing `DB_ROOT_PASSWORD` and `DB_PASSWORD`, while `.env.prod` contains only the app's runtime variables (including its non-root `DB_PASSWORD`). Restrict both with `chmod 600` and invoke Compose with `--env-file .env.compose`. This keeps the MySQL root password out of the app container; the `:?` expressions above also fail fast instead of initializing MySQL with an empty secret. Do not commit either file.

> **Note:** Modern Docker invokes Compose through the `docker compose` (v2 plugin) command rather than the legacy standalone `docker-compose` binary, and the top-level `version` key is now obsolete (Compose v2 ignores it and emits a warning).
{: .prompt-tip }

### GitHub Actions Workflow

{% raw %}
```yaml
name: CI/CD Pipeline

on:
  push:
    branches: [main]

env:
  IMAGE: ${{ secrets.DOCKER_HUB_USERNAME }}/myapp

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      
      - name: Login to Docker Hub
        uses: docker/login-action@8aa5831fb8d48d8f76594c7ddde61ae58019f550 # v4.8.0
        with:
          username: ${{ secrets.DOCKER_HUB_USERNAME }}
          password: ${{ secrets.DOCKER_HUB_ACCESS_TOKEN }}
      
      - name: Build and Push
        run: |
          set -eu
          docker build -t "$IMAGE:$GITHUB_SHA" -t "$IMAGE:latest" .
          docker push "$IMAGE:$GITHUB_SHA"
          docker push "$IMAGE:latest"

  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to EC2
        uses: appleboy/ssh-action@0ff4204d59e8e51228ff73bce53f80d53301dee2 # v1.2.5
        env:
          IMAGE_TAG: ${{ github.sha }}
        with:
          host: ${{ secrets.EC2_HOST }}
          username: ${{ secrets.EC2_USER }}
          key: ${{ secrets.EC2_SSH_KEY }}
          fingerprint: ${{ secrets.EC2_HOST_FINGERPRINT }}
          envs: IMAGE,IMAGE_TAG
          script: |
            set -eu
            cd ~/app
            sudo docker pull "$IMAGE:$IMAGE_TAG"
            sudo env APP_IMAGE="$IMAGE:$IMAGE_TAG" \
              docker compose --env-file .env.compose \
              up -d --wait --wait-timeout 120
            curl --fail --silent --show-error \
              --retry 10 --retry-all-errors --retry-delay 3 \
              http://127.0.0.1:8000/docs >/dev/null
            sudo docker image prune -f
```
{% endraw %}

These versions were checked in December 2026. The 2025 deployment used `mysql:8.0`, `actions/checkout@v4`, `docker/login-action@v3` and `appleboy/ssh-action@v1.0.3`. Each action is now [pinned to a full commit ID](https://docs.github.com/en/actions/reference/security/secure-use), with its version in the comment. The `ssh-action` pin does not cover the `drone-ssh` binary that the action downloads from a GitHub release when the job runs ([version 1.8.2 at that commit](https://github.com/appleboy/ssh-action/blob/0ff4204d59e8e51228ff73bce53f80d53301dee2/entrypoint.sh#L9)).

Set `fingerprint`: without it, the action [accepts any host key](https://github.com/appleboy/easyssh-proxy/blob/v1.5.0/easyssh.go#L178-L186). The check is also off, silently, when the `EC2_HOST_FINGERPRINT` secret is missing: GitHub [returns an empty string for an unset secret](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets), and an empty fingerprint means no check. Read the value on the server:

```bash
ssh-keygen -l -f /etc/ssh/ssh_host_ecdsa_key.pub | cut -d ' ' -f2
```

This command is correct when sshd offers no host certificate and the key in this file is the only ECDSA host key it offers: among plain ECDSA, RSA and Ed25519 keys, the SSH client in these versions [prefers them in that order](https://github.com/golang/crypto/blob/v0.45.0/ssh/common.go#L179-L196). Without a host certificate, use the `rsa` file when sshd offers no ECDSA key, and the `ed25519` file only when it offers neither. To see what sshd offers, run `ssh-keyscan localhost` (plain keys) and `ssh-keyscan -c localhost` (host certificates) on the server. The plain scan prints one line per key type, so it does not show whether sshd also offers a second ECDSA key. Both scans also print comment lines that start with `#`.

The workflow uses a commit-SHA tag, explicitly forwards `IMAGE` and `IMAGE_TAG` through `ssh-action`'s `envs` input, and stops on the first failed command. Compose-time database values remain in the pre-provisioned `.env.compose`; app runtime values remain in `.env.prod`. `docker compose up --wait` and the HTTP probe prevent a merely-started but unhealthy container from being reported as a successful deployment. It does not implement automatic rollback; keep a known-good tag and add a rollback step before using this as a production template.

The remote `docker pull` also assumes that the image is public or that EC2 already has a scoped registry credential. Logging in on the GitHub-hosted build runner does not authenticate the separate EC2 Docker daemon.

## Problem 1: Missing Database Container

### Symptom
```text
sqlalchemy.exc.OperationalError: (MySQLdb.OperationalError) 
(2003, "Can't connect to MySQL server on 'db'")
```

### Root Cause
My initial `docker-compose.yaml` only defined the application service. I assumed the database would be handled separately, but the application expected a container named `db` on the same Docker network.

### Solution
Added MySQL service to `docker-compose.yaml` with:
- A health check that passes once the database server answers over TCP
- Named volumes for data persistence
- `depends_on` with health check condition

**Lesson:** Model the deployment that actually exists. A Compose-managed database must be declared with readiness and persistent storage. An external database must **not** be added as a fake local service; instead, inject its endpoint and restrict database ingress to the application host or security group. Current Wapang uses the latter RDS topology.

## Problem 2: Alembic Async Driver Issue

### Symptom
```text
sqlalchemy.exc.MissingGreenlet: greenlet_spawn has not been called; 
can't call await_only() here
```

### Root Cause
The application correctly uses `aiomysql` (async driver) for runtime database operations. My Alembic `env.py`, however, was the default **synchronous** template, which calls `connectable.connect()` directly and therefore cannot drive an async (`+aiomysql`) URL. SQLAlchemy raises [`MissingGreenlet`](https://docs.sqlalchemy.org/en/20/errors.html#missinggreenlet) when a call to an async driver starts outside the greenlet context that its asyncio classes usually set up. (Alembic *can* run migrations asynchronously — see its [asyncio cookbook recipe](https://alembic.sqlalchemy.org/en/latest/cookbook.html#using-asyncio-with-alembic) — but that requires an async-aware `env.py`, which I did not have here.)

### Analysis
Looking at the error stack trace:
```text
File "/app/wapang/database/alembic/env.py", line 72, in run_migrations_online
    with connectable.connect() as connection:
```

Alembic's `env.py` was trying to create a synchronous connection using an async driver URL.

### Solution
Modified `alembic/env.py` to force synchronous driver during migrations:

```python
from alembic import context
from sqlalchemy import create_engine, pool
from wapang.database.settings import DB_SETTINGS

config = context.config
# This excerpt assumes target_metadata is already defined in env.py.

# Force sync driver for Alembic
sync_url = DB_SETTINGS.url.replace("+aiomysql", "+pymysql")
config.set_main_option("sqlalchemy.url", sync_url)

def run_migrations_online() -> None:
    connectable = create_engine(sync_url, poolclass=pool.NullPool)
    
    with connectable.connect() as connection:
        context.configure(
            connection=connection, 
            target_metadata=target_metadata
        )
        with context.begin_transaction():
            context.run_migrations()
        # end with
    # end with
# end def
```

**Lesson:** Async and sync contexts require different database drivers. With this sync `env.py` setup, a sync URL (`+pymysql`) was needed even though the app runs on async (`+aiomysql`). If you instead adopt Alembic's [async `env.py` template](https://alembic.sqlalchemy.org/en/latest/cookbook.html#using-asyncio-with-alembic), you can keep the async driver for migrations too.

## Problem 3: Missing Authentication Secrets

### Symptom
```text
pydantic_core._pydantic_core.ValidationError: 2 validation errors for AuthSettings
ACCESS_TOKEN_SECRET: Field required
REFRESH_TOKEN_SECRET: Field required
```

### Root Cause
The `.env.prod` file on EC2 was missing the authentication-related environment variables `ACCESS_TOKEN_SECRET` and `REFRESH_TOKEN_SECRET`, which the application validates on startup using Pydantic.

### Solution
Added to `.env.prod`:
```bash
ACCESS_TOKEN_SECRET=your-access-token-secret-here
REFRESH_TOKEN_SECRET=your-refresh-token-secret-here
```

Created `env.prod.example` in the repository to document all required variables:
```bash
# Database
DB_DIALECT=mysql
DB_DRIVER=aiomysql
DB_HOST=db
DB_PORT=3306
DB_USER=appuser
DB_PASSWORD=secure_password
DB_DATABASE=appdb

# Application
DEBUG=False
SECRET_KEY=your-secret-key

# Authentication
ACCESS_TOKEN_SECRET=your-access-token-secret
REFRESH_TOKEN_SECRET=your-refresh-token-secret
```

**Lesson:** Always maintain an example environment file in version control to document required configuration variables.

## Problem 4: SSH Key Authentication Failure

### Symptom
```text
ssh: handshake failed: ssh: unable to authenticate, 
attempted methods [none], no supported methods remain
```

### Root Cause
The value in `EC2_SSH_KEY` was not a usable private key for the target account. The secret must contain the complete multiline private key whose public counterpart is authorized for `EC2_USER`; a public key, a `.ppk` file, a truncated PEM/OpenSSH key, or a key for a different EC2 user will all fail authentication. The words `attempted methods [none]` say that no key was tried: the client [starts with the method `none`](https://github.com/golang/crypto/blob/v0.17.0/ssh/client_auth.go#L65-L66), and the action [leaves out a key that it cannot parse](https://github.com/appleboy/easyssh-proxy/blob/v1.5.0/easyssh.go#L143-L157). In a test with the client of `appleboy/ssh-action@v1.0.3`, a readable key that the server did not accept gave `[none publickey]` instead.

### Solution
I re-entered the full private-key text in GitHub Secrets, preserving its line breaks, and verified that the matching public key was present in the deployment user's `~/.ssh/authorized_keys`. Modern keys may use `OPENSSH PRIVATE KEY`; RSA keys may use `RSA PRIVATE KEY` or the generic PKCS#8 `PRIVATE KEY` envelope, so do not rewrite the header to match this example.

Redacted RSA example:
```text
-----BEGIN RSA PRIVATE KEY-----
MIIEpAIBAAKCAQEAx...
(multiple lines)
...ending_characters
-----END RSA PRIVATE KEY-----
```

For a real pipeline, use a dedicated deployment key with the minimum required account permissions, store only the private half in GitHub Secrets, and rotate it if its value is ever printed or copied into a tracked file.

**Lesson:** Preserve the complete private-key format, but also verify the key-to-user mapping; formatting is only one possible cause of an SSH authentication failure.

## Problem 5: Docker Permission Denied in CI/CD

### Symptom
```text
permission denied while trying to connect to the Docker daemon socket 
at unix:///var/run/docker.sock
```

### Root Cause
The deployment session could not access `/var/run/docker.sock`. By default that socket [belongs to `root` and is accessible to the members of the `docker` group](https://docs.docker.com/engine/install/linux-postinstall/). SSH does not inherently discard supplementary groups: a **new** SSH login receives the groups configured for that user. The common failure is adding the user with `usermod -aG docker ...` and testing from a session that predates the change, using a different `EC2_USER`, or never confirming that the group update succeeded. `newgrp docker` changes only the current shell and is not a persistent CI configuration step.

### Solution
First diagnose the account on EC2, then disconnect and reconnect after any group change:

```bash
id
getent group docker
sudo usermod -aG docker "$USER"
# Log out completely, reconnect, then verify:
docker info
```

For this small deployment I deliberately kept privileged Docker commands behind `sudo`. Pass environment variables with `sudo env`; a plain assignment before `sudo` is not reliably preserved:

{% raw %}
```yaml
- name: Deploy to EC2
  uses: appleboy/ssh-action@0ff4204d59e8e51228ff73bce53f80d53301dee2 # v1.2.5
  env:
    IMAGE: ${{ secrets.DOCKER_HUB_USERNAME }}/myapp
    IMAGE_TAG: ${{ github.sha }}
  with:
    host: ${{ secrets.EC2_HOST }}
    username: ${{ secrets.EC2_USER }}
    key: ${{ secrets.EC2_SSH_KEY }}
    fingerprint: ${{ secrets.EC2_HOST_FINGERPRINT }}
    envs: IMAGE,IMAGE_TAG
    script: |
      set -eu
      cd ~/app
      sudo docker pull "$IMAGE:$IMAGE_TAG"
      sudo env APP_IMAGE="$IMAGE:$IMAGE_TAG" \
        docker compose --env-file .env.compose up -d --wait
```
{% endraw %}

Membership in the `docker` group is effectively root-equivalent because it grants control of the Docker daemon. Choose one reviewed model—restricted `sudo` or intentional Docker-group access—rather than treating the group as a harmless workaround.

**Lesson:** Verify the identity and supplementary groups of the actual deployment session. Use `sudo env NAME=value command` when a privileged command needs selected variables.

## Results

After resolving the observed issues, the deployment completed and the application responded successfully:

![Successful Deployment](/assets/img/posts/cicd-pipeline/swagger_ui_final_1764058511733.webp)

The application is now accessible at the deployed endpoint, with Swagger UI showing all available API routes.

**Deployment Metrics:**
- Observed build time: ~2-3 minutes
- Observed deployment time: ~30 seconds before the explicit wait/probe was added
- Observed end-to-end time: under 4 minutes for this small image and host
- These are one-environment observations, not latency or availability guarantees

## Security Considerations

1. **Secrets Management:** Keep secret values out of the repository and logs; GitHub Secrets injects them but does not prevent a script from printing them
2. **Environment Separation:** Compose-only database bootstrap values live in `.env.compose`; application runtime values live in `.env.prod`, both server-side with restrictive permissions
3. **SSH Key Security:** Use a dedicated, rotatable deployment key; keep its private half only in GitHub Secrets, and set the host `fingerprint` so that the action checks which server receives the connection
4. **Network Rules:** The initial direct deployment needed application port 8000, ideally restricted to trusted sources. The current HTTPS topology exposes 80/443 through nginx, restricts SSH, and allows RDS port 3306 only from the application security group—never from the public internet

## Operational Notes

A few properties of the corrected example are deliberate:

- **Commit-SHA tags:** The build pushes the commit SHA as well as `latest`, and deployment pulls the SHA. Record the last known-good tag for rollback.
- **Conservative pruning:** `docker image prune -f` removes only dangling images, which have no tag. The more aggressive `-af` can delete an unused rollback image.
- **No blanket `compose down`:** `docker compose up` converges the project without first stopping the database. On a stack with an external RDS database, there is no DB container to manage at all.
- **Failure propagation:** `set -eu`, `docker compose up --wait`, and the HTTP probe make command, health, and reachability failures fail the Actions step.

For a Compose-managed database, target only `app` during routine application rollouts once the stack exists. For the current Wapang RDS topology, keep the external database out of Compose and validate EC2-to-RDS connectivity before migration and startup.

## What Didn't Work / Limitations

Despite the historical "CI/CD" name, the original workflow only built and deployed. A complete pipeline should run the test suite in a separate job and make `build` depend on it. Current Wapang later added that pytest gate; it is intentionally not back-projected into this dated troubleshooting snapshot.

- This is still a single-instance learning deployment: production readiness additionally requires rollback, monitoring, least-privilege access, backups, and a tested recovery procedure.
- **Remaining gap:** A failed rollout still needs an explicit rollback command and alerting; health checking alone does not restore the old container.

> **Note:** `docker compose up` may recreate the running app container, so this single-instance deployment can still have a brief interruption. Waiting for health prevents a false success report but does not create zero-downtime. That requires blue-green or rolling deployment with a reverse proxy switching upstreams only after the new instance passes readiness checks.
{: .prompt-info }

## Conclusion

Building this CI/CD pipeline took significantly longer than expected due to the various issues encountered. However, each problem taught valuable lessons about Docker containerization, database driver compatibility, and deployment automation.

1. Wait until a dependency is ready before starting the service that needs it: a Compose-managed database needs persistent storage and a health check that the application waits for. An external database must not be added as a fake local service.
2. A sync Alembic `env.py` needs a sync driver even when the application uses an async one. Document the variables that the application requires in an example environment file in version control.
3. Verify the identity and groups of the actual deployment session, and that the complete private key matches that user. Choose an explicit Docker privilege model.

The end result automates the repeated deployment steps and reduces manual error.

## Resources

- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [Docker Compose Documentation](https://docs.docker.com/compose/)
- [FastAPI Deployment Guide](https://fastapi.tiangolo.com/deployment/)
- [Alembic Documentation](https://alembic.sqlalchemy.org/)
