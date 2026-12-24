"""Create or update the Hugging Face Space. Uses the login of `hf auth login` and the values in .env; prints no secret.

  python scripts/deploy_hf.py stage DIR     only prepare the private storage content in DIR (no network)
  python scripts/deploy_hf.py data          upload it to a private Storage Bucket
  python scripts/deploy_hf.py app           create or update the Space (needs a Hugging Face PRO account)

Needs: pip install huggingface_hub"""
import secrets
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE, BUCKET = "starr-intelligence", "starr-intelligence-data"
CODE = ["backend/app/**", "backend/migrations/**", "backend/alembic.ini", "backend/requirements.txt", "frontend/src/**", "frontend/public/**", "frontend/index.html",
        "frontend/package.json", "frontend/package-lock.json", "frontend/tsconfig.json", "frontend/vite.config.ts", "deploy/huggingface/start.py"]


def stage(out: Path):
    """Policies, gold set, the original claim files and a consistent copy of the database."""
    (out / "seed").mkdir(parents=True, exist_ok=True)
    (out / "dataset").mkdir(exist_ok=True)
    for f in ("claims_index.json", "gold_set_20.json"):
        shutil.copyfile(ROOT / "dataset" / f, out / "dataset" / f)
    shutil.copytree(ROOT / "dataset" / "policies", out / "dataset" / "policies", dirs_exist_ok=True)
    shutil.copytree(ROOT / "data" / "files", out / "files", dirs_exist_ok=True)
    src, dst = sqlite3.connect(ROOT / "data" / "starr.db"), sqlite3.connect(out / "seed" / "starr.db")
    src.backup(dst)
    src.close()
    n, missing = dst.execute("SELECT count(*) FROM claims WHERE status='ready' AND source='dataset'").fetchone()[0], [
        p for (p,) in dst.execute("SELECT path FROM documents") if not (out / "files" / p).exists()]
    dst.close()
    if n != 60 or missing:
        sys.exit(f"Not complete: {n} processed claims, {len(missing)} files missing")
    print(f"staged {n} claims and {sum(f.is_file() for f in (out / 'files').rglob('*'))} files")


def env() -> dict:
    lines = (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    return {k: v.strip("'\"") for k, _, v in (ln.partition("=") for ln in lines if "=" in ln and not ln.startswith("#"))}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "stage":
        return stage(Path(sys.argv[2]))
    from huggingface_hub import HfApi, Volume
    api = HfApi()
    me = api.whoami()
    space, bucket = f"{me['name']}/{SPACE}", f"{me['name']}/{BUCKET}"
    if cmd == "data":
        with tempfile.TemporaryDirectory() as t:
            stage(Path(t))
            api.create_bucket(bucket, private=True, exist_ok=True)
            if not api.bucket_info(bucket).private:
                sys.exit("The bucket is not private. Nothing was uploaded.")
            api.sync_bucket(t, f"hf://buckets/{bucket}", quiet=True)
        print("uploaded to the private bucket", bucket)
    elif cmd == "app":
        if not me.get("isPro"):
            sys.exit("Hugging Face needs a PRO plan to create a Docker Space. Nothing was created.")
        e = env()
        if not api.repo_exists(space, repo_type="space"):
            api.create_repo(space, repo_type="space", space_sdk="docker", visibility="protected", space_volumes=[Volume(type="bucket", source=bucket, mount_path="/data")],
                            space_secrets=[{"key": "STARR_SECRET_KEY", "value": secrets.token_urlsafe(48)}])
        for k in ("STARR_BOOTSTRAP_USERS", "STARR_SOAP_USERNAME", "STARR_SOAP_PASSWORD"):
            api.add_space_secret(space, k, e[k])
        for k, v in {"STARR_LLM_BASE_URL": "http://127.0.0.1:11434", "STARR_LLM_MODEL": "qwen2.5:1.5b", "STARR_WORKER_THREADS": "1", "STARR_OCR_THREADS": "2"}.items():
            api.add_space_variable(space, k, v)
        api.upload_folder(repo_id=space, repo_type="space", folder_path=ROOT, allow_patterns=CODE, ignore_patterns=["**/__pycache__/**"], commit_message="Update app")
        for f in ("README.md", "Dockerfile"):
            api.upload_file(repo_id=space, repo_type="space", path_or_fileobj=ROOT / "deploy" / "huggingface" / f, path_in_repo=f, commit_message=f"Update {f}")
        print(f"https://{space.replace('/', '-').lower()}.hf.space")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
