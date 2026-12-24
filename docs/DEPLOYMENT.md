# Deployment

Two packages: Docker Compose on a server in India (below), for real use; and a [Hugging Face Space](#hugging-face-space-demo) for the demo.

One Linux server in an India region, for example AWS Mumbai (`ap-south-1`). 4 vCPU and 8 GB of memory is a sensible start. Confirm that disks and backups are in the same region.

1. Point a domain (or subdomain) at the server. Open ports 80 and 443 only, plus SSH from your own address.
2. Install Docker with the compose plugin, then copy this project to the server.
3. Copy the competition dataset to `dataset/` on the server. It is needed for the policy wordings and for finding duplicate bills. Never put it in Git.
4. Create `.env`:

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # STARR_SECRET_KEY
```

Also set `POSTGRES_PASSWORD` (letters and digits only), `STARR_DOMAIN`, `STARR_BOOTSTRAP_USERS` and the sandbox SOAP credentials. Leave `STARR_EVAL_ALLOW_PRIVATE_HOSTS` off.

5. Start, then load the claims:

```bash
docker compose up -d --build
docker compose exec app python /srv/scripts/import_dataset.py
```

6. Test from another machine. The endpoint must be able to download the files, so `--files` has to be an address the server can reach:

```bash
curl https://YOUR_DOMAIN/api/health
python scripts/contract_check.py https://YOUR_DOMAIN --files FILES_URL --claims CLM001,CLM008
```

## Operating it

| Task | Command |
|---|---|
| Logs | `docker compose logs -f app` |
| Backup | `docker compose exec db pg_dump -U starr starr > backup.sql`, plus the `files` volume |
| Update | `docker compose up -d --build` (migrations run on start) |
| More speed | Raise `STARR_WORKER_THREADS`; about one worker per 2 to 4 cores |

## Hugging Face Space (demo)

Status: prepared, not live yet. For synthetic data only: Hugging Face does not document a server region in India.

Rules read on 24 December 2026: creating a Docker Space needs a [PRO plan](https://huggingface.co/docs/hub/spaces-overview). The basic hardware (2 vCPU, 16 GB) then has no hourly cost. It sleeps after 48 hours without a visit, any visit wakes it, and its disk is wiped at every restart.

```bash
pip install huggingface_hub && hf auth login
python scripts/deploy_hf.py data    # private bucket: policies, gold set, files, database
python scripts/deploy_hf.py app     # creates or updates the Space, secrets from .env
```

`deploy/huggingface/start.py` restores the data at start and saves changes every 15 seconds. If it cannot find the storage or a healthy database with all 60 claims, it refuses to start instead of running empty.
