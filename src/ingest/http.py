"""HTTP comum aos coletores: retry com espera crescente, intervalo mínimo por host e User-Agent genérico.

O cache é por arquivo: ``fetch_cached`` só vai à rede se o arquivo de destino
não existir. O conteúdo gravado é o corpo exato devolvido pela fonte.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

USER_AGENT = "Mozilla/5.0 (compatible; porto-maua-hydro/0.2)"
MIN_INTERVAL_S = 1.0
RETRIES = 5
BACKOFF_BASE_S = 2.0
BACKOFF_MAX_S = 300.0

_last_call: dict[str, float] = {}
_turn_lock = threading.Lock()


class FetchError(RuntimeError):
    pass


def _wait_turn(host: str, min_interval: float, clock=time.monotonic, sleep=time.sleep) -> None:
    """Reserva a vez sob trava: com várias threads, o host continua recebendo no máximo um pedido por intervalo."""
    with _turn_lock:
        now = clock()
        last = _last_call.get(host)
        start = now if last is None else max(now, last + min_interval)
        _last_call[host] = start
    if start > now:
        sleep(start - now)


def backoff_seconds(attempt: int, retry_after: str | None = None) -> float:
    if retry_after:
        try:
            return min(float(retry_after), BACKOFF_MAX_S)
        except ValueError:
            pass
    return min(BACKOFF_BASE_S * 2**attempt, BACKOFF_MAX_S)


def fetch(
    url: str,
    *,
    timeout: float = 120,
    retries: int = RETRIES,
    min_interval: float = MIN_INTERVAL_S,
    opener=urlopen,
    sleep=time.sleep,
    data: bytes | None = None,
    content_type: str = "text/plain",
    extra_headers: dict[str, str] | None = None,
) -> bytes:
    """Baixa ``url`` (POST se ``data`` vier). Erros 4xx que não sejam 408/429 não são repetidos.

    ``extra_headers`` leva credencial e token. Eles nunca vão na URL, que aparece nas mensagens de erro.
    """
    host = urlparse(url).netloc
    headers = {"User-Agent": USER_AGENT, **(extra_headers or {})}
    if data is not None:
        headers["Content-Type"] = content_type
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        _wait_turn(host, min_interval, sleep=sleep)
        try:
            with opener(Request(url, data=data, headers=headers), timeout=timeout) as response:
                return response.read()
        except HTTPError as error:
            last_error = error
            if 400 <= error.code < 500 and error.code not in (408, 429):
                raise FetchError(f"HTTP {error.code} em {url}") from error
            wait = backoff_seconds(attempt, error.headers.get("Retry-After") if error.headers else None)
        except (URLError, TimeoutError, ConnectionError, OSError) as error:
            last_error = error
            wait = backoff_seconds(attempt)
        if attempt < retries:
            sleep(wait)
    raise FetchError(f"falhou após {retries + 1} tentativas: {url}: {last_error!r}")


def fetch_cached(url: str, path: Path, **kwargs) -> tuple[bytes, bool]:
    """Devolve (conteúdo, veio_do_cache). Grava em arquivo temporário e renomeia, para não deixar arquivo pela metade."""
    if path.exists():
        return path.read_bytes(), True
    payload = fetch(url, **kwargs)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(payload)
    tmp.replace(path)
    return payload, False
