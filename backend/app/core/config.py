"""Environment-driven configuration. No secret has a usable default."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STARR_", env_file=str(ROOT / ".env"), extra="ignore")

    env: str = "development"
    database_url: str = f"sqlite:///{(ROOT / 'data' / 'starr.db').as_posix()}"
    data_dir: Path = ROOT / "data"
    dataset_dir: Path = ROOT / "dataset"
    policy_dir: Path = ROOT / "dataset" / "policies"
    frontend_dir: Path = ROOT / "frontend" / "dist"

    secret_key: str = ""
    bootstrap_users: str = ""
    demo_login: str = ""  # user:password of a look-only account. It is shown to everybody on the sign-in page
    session_hours: int = 10
    cors_origins: str = "http://localhost:5173"

    soap_url: str = "https://d1zpa9eaxy19y4.cloudfront.net/core"
    soap_username: str = ""
    soap_password: str = ""
    soap_timeout: float = 20
    soap_max_attempts: int = 6

    eval_api_enabled: bool = True
    # Only tests set this: lets the downloader reach a local HTTP server.
    eval_allow_private_hosts: bool = False

    worker_threads: int = 1
    ocr_threads: int = 2
    max_file_mb: int = 20
    max_files_per_claim: int = 25
    max_pages_per_file: int = 30
    max_job_attempts: int = 3

    llm_base_url: str = ""
    llm_model: str = ""
    llm_timeout: float = 90
    llm_rewrite_answers: bool = False  # let the model reword assistant answers; needs a larger model than 1.5B

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def render_dir(self) -> Path:
        return self.data_dir / "render"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.data_dir, s.files_dir, s.render_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s
