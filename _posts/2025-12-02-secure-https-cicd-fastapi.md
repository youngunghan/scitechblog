---
title: "Building a Secure HTTPS CI/CD Pipeline for FastAPI on AWS EC2"
description: "Deploying a FastAPI app to AWS EC2 with HTTPS via Nginx and Certbot, automated through GitHub Actions."
date: 2025-12-02 00:00:00 +0900
categories: [DevOps, CI/CD]
tags: [fastapi, aws-ec2, docker, github-actions, https, nginx]
author: seoultech
image:
  path: assets/img/posts/fastapi-https/architecture_overview.webp
  alt: Architecture Overview
mermaid: true
---

## Introduction

In this post, I'll share my journey of deploying a FastAPI application to AWS EC2 with full HTTPS support. This was part of a seminar assignment where the goal was to integrate a MySQL RDS database, automate deployment using GitHub Actions, and secure the server using Nginx and Certbot.

The journey wasn't smooth—I encountered rate limits, missing configurations, and environment variable hell. The deployment reached HTTPS, but unattended certificate renewal was not validated and is expected to fail when renewal becomes due.

> **Update (2026-12).** The earlier certificate diagram was wrong: it showed the browser, not Let's Encrypt, requesting the challenge file. The rate limit counts issued certificates, not failed attempts as this post suggested before. The cause given for the missing database variables and Certbot's part in issuing the certificate are corrected too, and a minimal `nginx.conf` example is new.
{: .prompt-info }

## Architecture Overview

The system follows a standard CI/CD and containerized deployment pattern:

![Architecture Overview](/assets/img/posts/fastapi-https/architecture_overview.webp)

The architecture consists of:
-   **FastAPI**: The backend application.
-   **MySQL RDS**: Managed database service on AWS.
-   **Nginx**: Reverse proxy to handle SSL termination and forward traffic to FastAPI.
-   **Certbot**: Obtains the certificate from Let's Encrypt; the historical renewal loop is audited below because it was not actually wired to the running Nginx challenge path.
-   **Docker Compose**: Orchestrates the application, Nginx, and Certbot containers.
-   **GitHub Actions**: CI/CD pipeline to build and deploy on every push to `main`.

## Implementation

### Docker Compose Configuration

The historical `docker-compose.yaml` defined three services. The relevant detail is not just that Nginx and Certbot share volumes; it is which [ACME (Automatic Certificate Management Environment)](https://www.rfc-editor.org/rfc/rfc8555.html) authenticator created the certificate lineage. The deployed file used `nginx:1.25` and an unpinned `certbot/certbot` tag. Both should be replaced with supported, reviewed versions or digests on a regular update cadence.

```yaml
services:
  wapang:
    image: ${DOCKER_HUB_USERNAME}/wapang:latest
    env_file: .env
    # ... (omitted for brevity)

  nginx:
    image: nginx:1.25
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./data/certbot/conf:/etc/letsencrypt
      - ./data/certbot/www:/var/www/certbot
    depends_on:
      - wapang
    command: >-
      /bin/sh -c 'while :; do sleep 6h & wait $${!};
      nginx -s reload; done & nginx -g "daemon off;"'

  certbot:
    image: certbot/certbot
    volumes:
      - ./data/certbot/conf:/etc/letsencrypt
      - ./data/certbot/www:/var/www/certbot
    entrypoint: >-
      /bin/sh -c 'trap exit TERM; while :; do
      certbot renew; sleep 12h & wait $${!}; done;'
```

#### HTTPS & Certbot Workflow: Intended vs. Actual

The intended design was a webroot flow, which uses the [HTTP-01 challenge](https://letsencrypt.org/docs/challenge-types/) and Certbot's [webroot plugin](https://eff-certbot.readthedocs.io/en/stable/using.html#webroot) (see also [How It Works](https://letsencrypt.org/how-it-works/)):

```mermaid
%%{init: {"sequence": {"width": 80, "actorMargin": 16, "noteMargin": 6}}}%%
sequenceDiagram
    participant C as Certbot
    participant W as Webroot
    participant N as Nginx
    participant L as Let's<br/>Encrypt
    C->>L: Request a certificate
    L-->>C: Token
    C->>W: Write token file
    C->>L: File is ready
    L->>N: GET token file<br/>(port 80)
    N->>W: Read file
    N-->>L: Token file
    L-->>C: Certificate
    Note over C: Save in shared<br/>/etc/letsencrypt
```

1.  **Certbot** asks **Let's Encrypt** for a certificate and gets a token.
2.  Certbot writes the token file into the webroot that it shares with **Nginx**, then tells Let's Encrypt that the file is ready.
3.  Let's Encrypt fetches `http://<domain>/.well-known/acme-challenge/<token>` from Nginx on port 80, and Nginx serves the file from the webroot.
4.  Let's Encrypt issues the certificate, and Certbot saves it in the shared `/etc/letsencrypt` volume.

_The diagram shows the intended webroot design. The historical bootstrap command did not configure that design._

The deployment workflow actually did this when no certificate existed:

```bash
docker compose down
docker run --rm -p 80:80 \
  -v "$PWD/data/certbot/conf:/etc/letsencrypt" \
  -v "$PWD/data/certbot/www:/var/www/certbot" \
  certbot/certbot certonly --standalone \
    --non-interactive --agree-tos --email "admin@$DOMAIN_NAME" \
    -d "$DOMAIN_NAME"
docker compose up -d
```

That first issuance works because the stack is down and the one-off container publishes host port 80. It also stores `standalone` as the lineage's authenticator. After the stack starts, host port 80 routes to Nginx, while the long-running Certbot service publishes **no host port**. A due `certbot renew` therefore reuses standalone inside an unreachable container port; ACME requests reach Nginx's webroot instead. The shared `/var/www/certbot` directory and Nginx's ACME location do not switch an existing lineage from standalone to webroot.

Therefore the accurate status is:

- initial HTTPS issuance was automated,
- Nginx periodically reloaded certificates from the shared volume,
- **unattended certificate renewal was not validated and is expected to fail when renewal becomes due**.

A corrected deployment must choose one challenge strategy end to end:

1. **Webroot (preferred for no renewal downtime):** start an HTTP-only bootstrap Nginx, issue with `certbot certonly --webroot -w /var/www/certbot`, then enable the TLS server. Future `certbot renew` reuses webroot while Nginx remains online.
2. **Standalone:** schedule renewal at the host level, stop Nginx, run a one-off Certbot container that explicitly publishes host port 80 and mounts the existing certificate volume, then restart Nginx afterward. This accepts brief downtime and must restore Nginx even when renewal fails.

Whichever design is chosen, verify it with `certbot renew --dry-run` from the deployed environment and alert on renewal failure. A successful first certificate does not test the renewal path.

### GitHub Actions Workflow

This workflow first had one `build-and-deploy` job. A `test` job was added later, so it now has two jobs:

1. `test` runs `uv run pytest -q` on pushes and pull requests.
2. `build-and-deploy` declares `needs: test` and runs only for a push to `main`.
3. The deployment job builds and pushes the image, connects to EC2, writes `.env` from GitHub Secrets, bootstraps the certificate when absent, and recreates the Compose stack.

The [CI/CD post]({% post_url 2025-11-25-cicd-pipeline-fastapi %}) shows the workflow file of the earlier HTTP version: build and deploy jobs, MySQL in Compose, and no certificate step.

## Problem 1: Let's Encrypt Rate Limit

### Symptom
The deployment failed with the following error from Certbot:
```text
An unexpected error occurred:
Error: too many certificates (5) already issued for this exact set of identifiers
```

### Root Cause
I had triggered the deployment pipeline too many times while debugging other issues. The limit in this error [counts issued certificates](https://letsencrypt.org/docs/rate-limits/#new-certificates-per-exact-set-of-identifiers): up to 5 for the exact same set of names every 7 days, with one refilled every 34 hours. Failed validations have a limit of their own. So the error means that five certificates had already been issued for this name.

### Solution
**Keep the stored certificate and reuse it** rather than requesting a new one. While debugging, test against the **staging environment**, which the [Let's Encrypt Rate Limits docs](https://letsencrypt.org/docs/rate-limits/) recommend because its limits are significantly higher. Once the limit is reached, wait for it to refill.

In my case, an assignment deadline meant I couldn't wait for the limit to refill, so as a situational workaround I switched to a new domain. I created a new DuckDNS domain (`youngunghan-wapang-2.duckdns.org`) and updated the `DOMAIN_NAME` secret in GitHub. Changing the domain sidesteps the limit for that exact set of names, but it's a one-off shortcut rather than the general fix.

**Lesson:** Keep the stored certificate and reuse it, and test against the staging environment while debugging.

## Problem 2: Nginx Crash (Missing Config)

### Symptom
After changing the domain, Nginx refused to start, causing `ERR_CONNECTION_REFUSED`.

### Root Cause
The `nginx/nginx.conf` file was accidentally deleted from the repository or not properly copied to the server. Without the configuration file, Nginx couldn't start, which caused the `ERR_CONNECTION_REFUSED`.

### Solution
I restored the `nginx/nginx.conf` file and pushed it to the repository.

Below is a minimal `nginx.conf` for the webroot design. It is an example with placeholder names, not the file of the assignment. Replace `example.com` with your domain and `app:8000` with the service name and port of your application (the Compose file above calls the service `wapang`).

```nginx
events {}

http {
    server {
        listen 80;
        server_name example.com;

        # Certbot writes the challenge files under this directory
        location /.well-known/acme-challenge/ {
            root /var/www/certbot;
        }

        # redirect inside a location: a server-level "return"
        # would also answer the challenge requests
        location / {
            return 301 https://$host$request_uri;
        }
    }

    server {
        listen 443 ssl;
        server_name example.com;

        ssl_certificate     /etc/letsencrypt/live/example.com/fullchain.pem;
        ssl_certificate_key /etc/letsencrypt/live/example.com/privkey.pem;
        ssl_protocols       TLSv1.2 TLSv1.3;

        location / {
            proxy_pass http://app:8000;
            proxy_set_header Host              $host;
            proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }
    }
}
```

Nginx does not start with this file until the certificate files exist: `nginx -t` fails with `cannot load certificate`. That is why the webroot option above starts with an HTTP-only server.

**Lesson:** Without its configuration file Nginx could not start, so `nginx/nginx.conf` has to reach the server.

## Problem 3: Database Connection Failure (502 Bad Gateway)

### Symptom
Nginx started, but accessing the site returned **502 Bad Gateway**.
Checking the logs (`docker logs wapang`) revealed:
```text
pydantic_core._pydantic_core.ValidationError: 3 validation errors for DatabaseSettings
dialect (missing)
driver (missing)
database (missing)
```

### Root Cause
The `wapang` container did not have these three variables: `DB_DIALECT`, `DB_DRIVER` and `DB_DATABASE`. Without them the application crashed, so Nginx could not connect to it and returned `502 Bad Gateway`. The Compose file above has `env_file: .env`, which [passes the variables in `.env`](https://docs.docker.com/reference/compose-file/container-spec/#env_file) to the container under the names written there. A variable that the application reads under another name needs a mapping: `.env` defines `DB_NAME`, but the application reads `DB_DATABASE`.

### Solution
I updated `docker-compose.yaml` to explicitly pass these variables:
```yaml
environment:
  - DB_DIALECT=${DB_DIALECT}
  - DB_DRIVER=${DB_DRIVER}
  - DB_DATABASE=${DB_NAME}
```

**Lesson:** Check the container log (`docker logs`) first, and map a variable when the application reads it under another name than the one in `.env`.

## Problem 4: Auth Secrets Missing

### Symptom
The application crashed again with:
```text
pydantic_core._pydantic_core.ValidationError: 2 validation errors for AuthSettings
ACCESS_TOKEN_SECRET (missing)
REFRESH_TOKEN_SECRET (missing)
```

### Root Cause
Similar to the database issue, the [JWT (JSON Web Token)](https://www.rfc-editor.org/rfc/rfc7519.html) signing secrets `ACCESS_TOKEN_SECRET` and `REFRESH_TOKEN_SECRET` were missing from the environment configuration.

### Solution
I added `ACCESS_TOKEN_SECRET` and `REFRESH_TOKEN_SECRET` to GitHub Secrets and updated both the CD pipeline (to write them to `.env`) and `docker-compose.yaml` (to pass them to the container).

**Lesson:** A secret has to reach the container: the CD pipeline writes it to `.env`, and Compose passes it on.

## Results: Verification

At the time of the assignment, I verified the deployment with a Python script that registered a user through the public HTTPS API (sketch below — the request's JSON payload and headers are elided as `...`):

```python
# verify_deployment.py
import urllib.request
import json

domain = "https://youngunghan-wapang-2.duckdns.org"
# ... (setup code) ...
req = urllib.request.Request(f"{domain}/api/users/", ...)
# ...
```

**Result:**
```text
Status Code: 201
 Signup Successful!
   - HTTPS connection: Verified
   - RDS Database Write: Verified
```

This is a historical result, not an uptime claim. The DuckDNS endpoint was not reachable on July 10, 2026, so readers should not expect the example domain to remain live.

## What Didn't Work / Limitations

This was a seminar assignment, so a few shortcuts are not production-grade:

- **The rate-limit "fix" was situational.** Switching to a new DuckDNS domain only sidestepped Let's Encrypt's limit for that exact set of names to meet a deadline; the real fix is to keep and reuse the stored certificate and to test against the **staging** environment.
- **Certificate renewal was not end-to-end.** Initial standalone issuance published host port 80, but the running Certbot service reused the standalone authenticator without any host port while HTTP traffic went to Nginx's webroot. Migrate the lineage to webroot or use a host-level standalone stop/run/start procedure, then pass `renew --dry-run` and monitor failures.
- **Container versions.** The observed deployment used the old `nginx:1.25` line and an unpinned `certbot/certbot` tag. Move to currently supported, reviewed versions or digests and update them on a security cadence.
- **Not zero-downtime.** Deployment runs `docker compose up -d`, so there is a brief gap while containers recreate; a blue-green or rolling strategy would remove it.
- **Secrets & DB.** Secrets live in `.env` on the host and in GitHub Secrets; RDS credentials and JWT secrets should be rotated and least-privileged for real use.

## Conclusion

Building a CI/CD pipeline is rarely a "set it and forget it" process on the first try.

1. Manage environment variables, secrets, and configuration files carefully, and make sure that local configuration changes are reflected in the deployment pipeline.
2. Check the container logs (`docker logs`) immediately when things go wrong.
3. The assignment reached an HTTPS FastAPI deployment on EC2, but "fully automated" was too strong: the first certificate was automated while renewal still needed an end-to-end fix and monitoring.

The broader lesson is to test lifecycle operations such as renewal and rollback, not just the first successful deployment.

## Resources

- **Let's Encrypt**: [How It Works](https://letsencrypt.org/how-it-works/), [challenge types](https://letsencrypt.org/docs/challenge-types/), [rate limits](https://letsencrypt.org/docs/rate-limits/)
- **Certbot**: [webroot plugin](https://eff-certbot.readthedocs.io/en/stable/using.html#webroot)
- **Docker Compose**: [`env_file` reference](https://docs.docker.com/reference/compose-file/container-spec/#env_file)
- **Companion post**: [Building a CI/CD Pipeline for FastAPI Application with GitHub Actions and AWS EC2]({% post_url 2025-11-25-cicd-pipeline-fastapi %})
