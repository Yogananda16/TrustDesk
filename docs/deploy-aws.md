# Deploy on one AWS EC2 server (HTTPS, Docker Compose)

A copy-and-paste runbook for one small server that serves TrustDesk over HTTPS.
Written for Amazon Linux 2023, x86, `t3.medium`, in us-east-1.

**What was and was not tested.** The compose files were checked with
`docker compose config`. Nothing below was run on AWS or on Amazon Linux 2023;
the install commands come from the sources linked in each step. If a step fails,
the error text is the thing to look at first.

**Sign-in.** The server runs as `production`, so visitors first type a shared
access code (`TRUSTDESK_DEMO_ACCESS_CODE`), then pick one of the four people.
Without a code in `.env`, nobody can sign in. Ask is limited to 6 questions a
minute per visitor and 200 model requests a day for the whole server
(decision 0028).

## The pieces, in one line each

- **Image:** a packaged, read-only copy of the app and its libraries. **Container:** a running copy of an image.
- **Compose:** one file that describes several containers and how they connect. Here, two files are layered: `compose.yml` (app + database) and `compose.prod.yml` (adds HTTPS, closes ports).
- **Volume:** a folder Docker keeps outside the container, so data survives rebuilds. Postgres data and Caddy certificates live in volumes.
- **Healthcheck:** a small command Docker runs to ask "are you working?". Caddy waits for the backend's check to pass.
- **Reverse proxy (Caddy):** the only container open to the internet. It handles HTTPS, then passes requests to the backend, which cannot be reached directly.

## 1. Connect from Windows

In PowerShell, with the `.pem` key you downloaded when creating the instance. SSH refuses a key other users can read, so lock it down first ([Microsoft: OpenSSH key permissions](https://learn.microsoft.com/windows-server/administration/openssh/openssh_keymanagement)):

```powershell
$key = "C:\Users\YOU\Downloads\trustdesk.pem"
icacls $key /inheritance:r
icacls $key /grant:r "$($env:USERNAME):(R)"
ssh -i $key ec2-user@ELASTIC_IP
```

## 2. Install Docker, Compose, Buildx and git

Docker from the Amazon Linux repo ([AWS docs](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html)):

```bash
sudo dnf update -y
sudo dnf install -y docker git
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user
exit            # log in again so the group applies
```

Reconnect with ssh. Amazon's `docker` package does not include Compose or Buildx, so add them as Docker CLI plugins from their GitHub releases ([Docker: install the Compose plugin manually](https://docs.docker.com/compose/install/linux/#install-the-plugin-manually), [Buildx releases](https://github.com/docker/buildx/releases)). The `build` step needs Buildx 0.17 or newer, so use the latest:

```bash
sudo mkdir -p /usr/local/lib/docker/cli-plugins
C=$(curl -s https://api.github.com/repos/docker/compose/releases/latest | grep tag_name | cut -d '"' -f4)
B=$(curl -s https://api.github.com/repos/docker/buildx/releases/latest | grep tag_name | cut -d '"' -f4)
sudo curl -SL "https://github.com/docker/compose/releases/download/$C/docker-compose-linux-x86_64" -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo curl -SL "https://github.com/docker/buildx/releases/download/$B/buildx-$B.linux-amd64" -o /usr/local/lib/docker/cli-plugins/docker-buildx
sudo chmod +x /usr/local/lib/docker/cli-plugins/*
docker compose version && docker buildx version
```

## 3. Add a 2 GB swap file

The image build installs large libraries and can run out of memory on 4 GB. Swap is disk used as spare memory ([AWS: allocate swap](https://repost.aws/knowledge-center/ec2-memory-swap-file)):

```bash
sudo dd if=/dev/zero of=/swapfile bs=128M count=16
sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h
```

## 4. Get the code and make the server's `.env`

```bash
git clone https://github.com/yogananda16/trustdesk.git && cd trustdesk
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # use as JWT secret
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # use as DB password
python3 -c "import secrets; print(secrets.token_urlsafe(9))"    # use as the access code
nano .env
```

Your hostname is the Elastic IP with dashes plus `.sslip.io` (a free service that
resolves `203-0-113-10.sslip.io` to `203.0.113.10`). Set these, replacing the
placeholders; keep keys only in this file on the server:

```ini
TRUSTDESK_ENVIRONMENT=production
TRUSTDESK_JWT_SECRET=<generated above>
POSTGRES_USER=trustdesk
POSTGRES_PASSWORD=<generated above>
POSTGRES_DB=trustdesk
TRUSTDESK_LLM_PROVIDER=groq
TRUSTDESK_LLM_MODEL=openai/gpt-oss-20b
GROQ_API_KEY=<your key>
SITE_ADDRESS=<ip-with-dashes>.sslip.io
TRUSTDESK_DEMO_ACCESS_CODE=<generated above>
# Optional, these are the defaults:
# TRUSTDESK_LLM_DAILY_CALL_CAP=200
# TRUSTDESK_ASK_PER_MINUTE=6
```

`TRUSTDESK_DATABASE_URL` in the file is for your laptop; Compose sets its own inside Docker. Using your own domain later is one change: point its DNS A record at the Elastic IP and set `SITE_ADDRESS=demo.example.com`.

## 5. Start

Short alias for the long command (used from here on):

```bash
echo "alias td='docker compose -f docker/compose.yml -f docker/compose.prod.yml --env-file .env'" >> ~/.bashrc && source ~/.bashrc
td up -d --build        # first build takes several minutes
td ps                   # all three should say "healthy"
```

## 6. Create the tables and load the synthetic data

The app image holds only the app, so the data generator runs in a one-off container with the repo folder mounted, as root so it can install Faker for that single run:

```bash
td run --rm backend alembic -c src/backend/db/alembic.ini upgrade head
td run --rm --no-deps -u root -v "$PWD":/work -w /work backend sh -c \
  "pip install -q 'faker==40.83.0' && python -m data.generators --load --replace --out /tmp/gen"
td run --rm -v "$PWD":/work -w /work backend python -m backend.rag.ingest
td run --rm -v "$PWD":/work -w /work backend python scripts/seed_demo_duplicates.py
```

The generator runs with its defaults (seed 42, 5000 alumni) on purpose: `seed_demo_duplicates.py` uses fixed record ids that only exist in that data. It gives the gift officer five duplicates and suggests three merges, so the review queue has work in it.

The last line loads the policy documents for the Ask page. (`--no-deps` is only on the generator step because the database is already up from step 5; the other two start it if needed.)

## 7. Check HTTPS

Allow a minute for the certificate. Security group ports 80 and 443 must be open.

```bash
curl -i https://<ip-with-dashes>.sslip.io/health
```

Then open `https://<ip-with-dashes>.sslip.io/app/` in a browser, type the access
code, and pick a person. A wrong code shows "That code didn't work". If the certificate is not issued, read `td logs caddy`. Let's Encrypt limits repeated failed attempts, so fix the cause before retrying.

## 8. Share or change the access code

Send visitors the link and the code separately. To change the code, edit
`TRUSTDESK_DEMO_ACCESS_CODE` in `.env`, then `td up -d` (people already signed in
keep their session until it expires). Remove the line to close sign-in entirely.

## 9. Update the app

```bash
cd ~/trustdesk && git pull && td up -d --build
td run --rm backend alembic -c src/backend/db/alembic.ini upgrade head   # only if a change added tables
```

## 10. Save money: stop and start

Stopping the instance in the EC2 console stops compute charges; disk and the Elastic IP are still billed (an unattached or idle-instance Elastic IP is billed too, [pricing](https://aws.amazon.com/vpc/pricing/)). On start, `restart: unless-stopped` and Docker's boot service bring the containers back, and the Elastic IP keeps the hostname. If it did not: `cd ~/trustdesk && td up -d`.

## 11. Back up the database

```bash
td exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > ~/trustdesk-$(date +%F).sql.gz
```

Copy it to your PC (PowerShell): `scp -i $key ec2-user@ELASTIC_IP:trustdesk-*.sql.gz .`
All data here is synthetic, so a backup is a convenience, not a necessity.
