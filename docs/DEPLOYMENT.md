# Deployment

One Linux server with Docker Compose. [The live demo](#the-live-demo) runs this way in Indonesia with synthetic data. **Real claims need the same setup in an India region.** An unused package for [Hugging Face](#hugging-face-space-not-used) also exists.

## Install on a server

One Linux server in an India region, for example AWS Mumbai (`ap-south-1`). 4 vCPU and 8 GB of memory is a sensible start. Confirm that disks and backups are in the same region.

1. Point a domain (or subdomain) at the server. Open ports 80 and 443 only, plus SSH from your own address.
2. Install Docker with the compose plugin, then copy this project to the server.
3. Copy the competition dataset to `dataset/` on the server. It is needed for the policy wordings and for finding duplicate bills. Never put it in Git. The app only reads it, so run `chmod -R a+rX dataset`.
4. Create `.env`, readable only by you (`chmod 600 .env`):

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # STARR_SECRET_KEY
```

Also set `POSTGRES_PASSWORD` (letters and digits only), `STARR_DOMAIN`, `STARR_BOOTSTRAP_USERS` and the sandbox SOAP credentials. Leave `STARR_EVAL_ALLOW_PRIVATE_HOSTS` off. `STARR_DEMO_LOGIN` is optional: it creates a look-only account and **shows its password on the sign-in page**, so leave it empty wherever real claims are stored.

5. Start, then load the claims:

```bash
docker compose up -d --build
docker compose exec app python /srv/scripts/import_dataset.py
```

6. Test from another computer that has the dataset and the same accounts in its `.env`:

```bash
python scripts/contract_check.py https://YOUR_DOMAIN --held --claims CLM001,CLM008,CLM010
python scripts/live_check.py https://YOUR_DOMAIN
cd frontend && node landing-check.mjs https://YOUR_DOMAIN && node ui-check.mjs https://YOUR_DOMAIN
```

`--held` uses the files the server already stores, so no claim document has to be published. To test downloading, send the made-up files in `samples/` by their GitHub address.

## Operating it

| Task | Command |
|---|---|
| Logs | `docker compose logs -f app` |
| Backup | `scripts/vm_backup.sh` from cron: seven nightly database copies in `backups/`, on the same disk. For real use also copy them and the `files` volume elsewhere |
| Restore | Into an empty database: `gunzip -c backups/starr-Mon.sql.gz \| docker compose exec -T db psql -U starr starr` |
| Update | `scripts/vm_release.sh main` (saves the database, builds, and goes back by itself if the new version is not healthy; migrations run on start) |
| Go back | `scripts/vm_release.sh --back` starts the version that ran before, without building |
| More speed | Raise `STARR_WORKER_THREADS`; about one worker per 2 to 4 cores |

## The live demo

| | |
|---|---|
| Address | https://starr-chetan.indonesiacentral.cloudapp.azure.com |
| Server | Azure Standard B2as_v2: 2 CPUs, 8 GB, 64 GB disk, Ubuntu 24.04 |
| Region | Indonesia Central. The student account offers no India region |
| Cost | About 66 US dollars for 24 December to 21 January at list prices: server 57, disk 5, address 3.5 |
| Access | SSH by key only, one user, no root, fail2ban. Firewall opens 22, 80 and 443 |
| Restart | Everything starts by itself. Data is on the server's own disk |

The language model shares the two CPUs with claim processing. It has a sixteenth of the normal processor weight and waits until no claim is queued.

## Hugging Face Space (not used)

Prepared and rehearsed locally, never deployed, because it needs a paid plan. For synthetic data only: Hugging Face does not document a server region in India.

Rules read on 24 December 2026: creating a Docker Space needs a [PRO plan](https://huggingface.co/docs/hub/spaces-overview). The basic hardware (2 vCPU, 16 GB) then has no hourly cost. It sleeps after 48 hours without a visit, any visit wakes it, and its disk is wiped at every restart.

```bash
pip install huggingface_hub && hf auth login
python scripts/deploy_hf.py data    # private bucket: policies, gold set, files, database
python scripts/deploy_hf.py app     # creates or updates the Space, secrets from .env
```

`deploy/huggingface/start.py` restores the data at start and saves changes every 15 seconds. If it cannot find the storage or a healthy database with all 60 claims, it refuses to start instead of running empty.
