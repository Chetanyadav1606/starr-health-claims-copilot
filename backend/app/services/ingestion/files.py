"""Safe intake of claim files: SSRF-guarded download, type sniffing, size limits, content-addressed storage."""
import hashlib
import io
import ipaddress
import re
import socket
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

import pymupdf
import urllib3
from PIL import Image

from ...core.config import get_settings

MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
MAX_REDIRECTS = 3
Image.MAX_IMAGE_PIXELS = 60_000_000


class FileRejected(ValueError):
    """Carries a message that is safe to show to the caller."""


def sniff(data: bytes) -> str:
    """Decide the type from the bytes; the name and Content-Type header are not trusted."""
    if data[:1024].lstrip()[:5] == b"%PDF-":
        return "pdf"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    raise FileRejected("Unsupported file type: only PDF, JPG and PNG are accepted")


def validate(data: bytes) -> tuple[str, int]:
    """Returns (type, page count) or raises FileRejected."""
    s = get_settings()
    if not data:
        raise FileRejected("File is empty")
    if len(data) > s.max_file_mb * 1024 * 1024:
        raise FileRejected(f"File is larger than {s.max_file_mb} MB")
    kind = sniff(data)
    try:
        if kind == "pdf":
            with pymupdf.open(stream=data, filetype="pdf") as d:
                if d.needs_pass:
                    raise FileRejected("PDF is password protected")
                pages = d.page_count
            if not pages:
                raise FileRejected("PDF has no pages")
            if pages > s.max_pages_per_file:
                raise FileRejected(f"PDF has {pages} pages; the limit is {s.max_pages_per_file}")
        else:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            pages = 1
    except FileRejected:
        raise
    except Exception:
        raise FileRejected("File is damaged and cannot be opened")
    return kind, pages


def safe_name(name: str) -> str:
    base = PurePosixPath(name.replace("\\", "/")).name
    return re.sub(r"[^A-Za-z0-9._\-]", "_", base).lstrip(".")[:120] or "document"


def store(data: bytes, kind: str) -> tuple[str, Path]:
    """Content-addressed: the original bytes are written once and never modified. Returns (sha256, relative path)."""
    sha = hashlib.sha256(data).hexdigest()
    rel = Path(sha[:2]) / f"{sha}.{kind}"
    full = get_settings().files_dir / rel
    if not full.exists():
        full.parent.mkdir(parents=True, exist_ok=True)
        tmp = full.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(full)
    return sha, rel


def _public_ip(host: str, port: int) -> str:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise FileRejected(f"Cannot resolve host {host}")
    ips = [ipaddress.ip_address(i[4][0]) for i in infos]
    if not get_settings().eval_allow_private_hosts:
        for ip in ips:
            ip = getattr(ip, "ipv4_mapped", None) or ip
            if not ip.is_global or ip.is_multicast:
                raise FileRejected("URL points to a non-public address")
    return str(ips[0])


def download(url: str) -> tuple[str, bytes]:
    """Fetch one file. DNS is resolved once, checked, and the connection is pinned to that address,
    so a second lookup cannot swap in an internal host (DNS rebinding). Redirects are re-checked."""
    s = get_settings()
    limit = s.max_file_mb * 1024 * 1024
    for _ in range(MAX_REDIRECTS + 1):
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            raise FileRejected("Only plain http(s) URLs are accepted")
        port = u.port or (443 if u.scheme == "https" else 80)
        if port not in (80, 443) and not s.eval_allow_private_hosts:
            raise FileRejected("Only ports 80 and 443 are allowed")
        ip = _public_ip(u.hostname, port)
        kw = dict(timeout=urllib3.Timeout(connect=8, read=30), retries=urllib3.Retry(2, redirect=0, backoff_factor=0.5, raise_on_redirect=False))
        pool = (urllib3.HTTPSConnectionPool(ip, port, server_hostname=u.hostname, assert_hostname=u.hostname, **kw)
                if u.scheme == "https" else urllib3.HTTPConnectionPool(ip, port, **kw))
        target = (u.path or "/") + (f"?{u.query}" if u.query else "")
        try:
            r = pool.request("GET", target, headers={"Host": u.netloc, "User-Agent": "claims-intake/1.0"}, preload_content=False, redirect=False)
            if r.status in (301, 302, 303, 307, 308):
                url = urljoin(url, r.headers.get("Location", ""))
                r.release_conn()
                continue
            if r.status != 200:
                raise FileRejected(f"Download failed with HTTP {r.status}")
            data = r.read(limit + 1, decode_content=True)
            r.release_conn()
        except urllib3.exceptions.HTTPError as e:
            raise FileRejected(f"Download failed: {type(e).__name__}")
        finally:
            pool.close()
        if len(data) > limit:
            raise FileRejected(f"File is larger than {s.max_file_mb} MB")
        return safe_name(unquote(u.path) or "document"), data
    raise FileRejected("Too many redirects")
