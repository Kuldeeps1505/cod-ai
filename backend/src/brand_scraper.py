import hashlib
import http.client
import ipaddress
import logging
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from redis.exceptions import RedisError

from .limits import redis_client

logger = logging.getLogger(__name__)
MAX_BYTES = 512 * 1024
DEADLINE_SECONDS = 8
REDIRECTS = {301, 302, 303, 307, 308}
_scrape_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="brand-fetch")
_scrape_slots = threading.BoundedSemaphore(4)


def extract_urls(text: str) -> list[str]:
    return [url.rstrip(".,);]") for url in re.findall(r"https?://\S+", text, flags=re.IGNORECASE)]


def _destination(url: str) -> tuple[str, str, int, str, str]:
    if len(url) > 2048 or any(character.isspace() or ord(character) < 32 for character in url):
        raise ValueError("Invalid brand URL.")
    parsed = urlsplit(url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username is not None:
        raise ValueError("Invalid brand URL.")
    port = 443 if parsed.scheme == "https" else 80
    if parsed.port not in {None, port} or "\\" in parsed.netloc or "%" in parsed.hostname:
        raise ValueError("Invalid brand URL.")
    host = parsed.hostname.rstrip(".").encode("idna").decode("ascii")
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or getattr(ip, "ipv4_mapped", None):
            raise ValueError("Brand URL must resolve to public addresses.")
    if not addresses:
        raise ValueError("Brand URL did not resolve.")
    target = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    return parsed.scheme, host, port, str(addresses[0][4][0]), target


class _PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, hostname: str, port: int, address: str, secure: bool, timeout: float):
        super().__init__(hostname, port, timeout=timeout, context=ssl.create_default_context())
        self.address = address
        self.secure = secure

    def connect(self):
        connection = socket.create_connection((self.address, self.port), timeout=self.timeout)
        try:
            self.sock = (
                self._context.wrap_socket(connection, server_hostname=self.host)
                if self.secure
                else connection
            )
        except BaseException:
            connection.close()
            raise


def _download(url: str) -> bytes:
    deadline = time.monotonic() + DEADLINE_SECONDS
    for _ in range(4):
        scheme, host, port, address, target = _destination(url)
        timeout = min(3.0, deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError("Brand URL deadline exceeded.")
        connection = _PinnedConnection(host, port, address, scheme == "https", timeout)
        try:
            connection.request(
                "GET", target, headers={"User-Agent": "CoDAI Brand Metadata/1.0", "Accept": "text/html"}
            )
            response = connection.getresponse()
            if response.status in REDIRECTS:
                location = response.getheader("Location")
                if not location:
                    raise ValueError("Brand redirect lacks a destination.")
                url = urljoin(url, location)
                continue
            if response.status != 200 or not (response.getheader("Content-Type") or "").lower().startswith(
                "text/html"
            ):
                raise ValueError("Brand URL did not return HTML.")
            if int(response.getheader("Content-Length", "0")) > MAX_BYTES:
                raise ValueError("Brand page is too large.")
            result = bytearray()
            while time.monotonic() < deadline:
                chunk = response.read1(min(16384, MAX_BYTES + 1 - len(result)))
                if not chunk:
                    return bytes(result)
                result.extend(chunk)
                if len(result) > MAX_BYTES:
                    raise ValueError("Brand page is too large.")
            raise TimeoutError("Brand URL deadline exceeded.")
        finally:
            connection.close()
    raise ValueError("Too many brand redirects.")


def scrape_brand_context(url: str) -> dict[str, str] | None:
    cached_key = f"codai:brand:v1:{hashlib.sha256(url.encode()).hexdigest()}"
    client = redis_client()
    if client:
        try:
            cached = client.get(cached_key)
            if isinstance(cached, bytes) and re.fullmatch(rb"#[a-f0-9]{6}", cached):
                return {"theme_color": cached.decode()}
        except RedisError:
            logger.info("brand_cache_read_unavailable")
    if not _scrape_slots.acquire(blocking=False):
        return None
    try:
        future = _scrape_pool.submit(_download, url)
    except RuntimeError:
        _scrape_slots.release()
        return None
    future.add_done_callback(lambda _: _scrape_slots.release())
    try:
        soup = BeautifulSoup(future.result(timeout=DEADLINE_SECONDS), "html.parser")
    except (OSError, ValueError, http.client.HTTPException, FutureTimeout) as exc:
        logger.info("brand_scrape_failed type=%s", type(exc).__name__)
        return None
    colors = soup.find("meta", attrs={"name": "theme-color"})
    color = colors.get("content") if colors else None
    # Only validated color metadata can cross into model prompts.
    if not isinstance(color, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", color):
        return None
    if client:
        try:
            client.setex(cached_key, 600, color.lower())
        except RedisError:
            logger.info("brand_cache_write_unavailable")
    return {"theme_color": color.lower()}
