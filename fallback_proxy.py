"""Proxy local OpenAI-compatible com fallback automático entre APIs DeepSeek.

- Zero dependências externas (usa apenas biblioteca padrão do Python 3).
- Recarrega providers.json a cada requisição (troque a ordem sem reiniciar).
- Cooldown automático quando um provedor retorna HTTP 429 (rate limit).
- Suporte completo a streaming (SSE) para OpenCode, Cline, Roo Code e outros.

Uso:
    python fallback_proxy.py

Endpoint local:
    http://127.0.0.1:8080/v1
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HOST = os.environ.get("FALLBACK_HOST", "127.0.0.1")
PORT = int(os.environ.get("FALLBACK_PORT", "8080"))
VIRTUAL_MODEL = "deepseek-fallback"
TIMEOUT_SECONDS = 90
RATE_LIMIT_COOLDOWN = 45  # segundos para pular temporariamente um provedor após 429

_cooldown_lock = threading.Lock()
_cooldowns: dict[str, float] = {}


def load_dotenv(path: str) -> None:
    """Lê variáveis KEY=VALUE de um arquivo .env sem precisar de python-dotenv."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and not os.environ.get(key):
                os.environ[key] = val


def load_providers() -> list[dict]:
    """Carrega providers.json mantendo apenas provedores que possuem chave no .env."""
    path = os.path.join(BASE_DIR, "providers.json")
    with open(path, "r", encoding="utf-8") as f:
        items = json.load(f)
    active = []
    for item in items:
        key_env = item.get("api_key_env", "")
        api_key = os.environ.get(key_env, "").strip()
        if api_key:
            active.append({**item, "api_key": api_key})
    return active


def mark_cooldown(provider_name: str, seconds: int = RATE_LIMIT_COOLDOWN) -> None:
    with _cooldown_lock:
        _cooldowns[provider_name] = time.monotonic() + seconds


def sort_by_cooldown(providers: list[dict]) -> list[dict]:
    """Mantém a ordem do providers.json, empurrando provedores em cooldown para o fim."""
    now = time.monotonic()
    with _cooldown_lock:
        ready = [p for p in providers if _cooldowns.get(p["name"], 0) <= now]
        cooling = [p for p in providers if _cooldowns.get(p["name"], 0) > now]
    return ready + cooling


class FallbackHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_json(self, code: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        route = self.path.rstrip("/")
        if route in ("/v1/models", "/models"):
            self._send_json(
                200,
                {
                    "object": "list",
                    "data": [
                        {
                            "id": VIRTUAL_MODEL,
                            "object": "model",
                            "owned_by": "local-fallback",
                        }
                    ],
                },
            )
            return

        if route in ("/health", ""):
            active = [p["name"] for p in load_providers()]
            now = time.monotonic()
            with _cooldown_lock:
                cooling = {
                    name: round(until - now, 1)
                    for name, until in _cooldowns.items()
                    if until > now
                }
            self._send_json(
                200,
                {
                    "status": "ok",
                    "active_providers": active,
                    "cooldown_seconds": cooling,
                },
            )
            return

        self._send_json(404, {"error": {"message": f"Rota não encontrada: {self.path}"}})

    def do_POST(self) -> None:
        route = self.path.rstrip("/")
        if route not in ("/v1/chat/completions", "/chat/completions"):
            self._send_json(404, {"error": {"message": f"Rota não encontrada: {self.path}"}})
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except Exception as e:
            self._send_json(400, {"error": {"message": f"JSON inválido: {e}"}})
            return

        providers = sort_by_cooldown(load_providers())
        if not providers:
            self._send_json(
                503,
                {
                    "error": {
                        "message": (
                            "Nenhum provedor configurado. Copie .env.example para .env, "
                            "preencha pelo menos uma chave de API e reinicie o proxy."
                        )
                    }
                },
            )
            return

        is_stream = bool(body.get("stream", False))
        errors = []

        for p in providers:
            req_body = dict(body)
            req_body["model"] = p["model"]
            url = p["base_url"].rstrip("/") + "/chat/completions"
            data = json.dumps(req_body).encode("utf-8")

            req = urllib.request.Request(
                url,
                data=data,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {p['api_key']}",
                    "Accept": "text/event-stream" if is_stream else "application/json",
                    "User-Agent": "deepseek-fallback-proxy/1.0",
                },
            )

            try:
                resp = urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS)
            except urllib.error.HTTPError as e:
                err_text = e.read().decode("utf-8", errors="ignore")[:300]
                if e.code == 429:
                    mark_cooldown(p["name"])
                    msg = f"{p['name']} HTTP 429 (cooldown {RATE_LIMIT_COOLDOWN}s): {err_text}"
                else:
                    msg = f"{p['name']} HTTP {e.code}: {err_text}"
                print(f"[FALLBACK] {msg}", flush=True)
                errors.append(msg)
                continue
            except Exception as e:
                msg = f"{p['name']} erro: {e}"
                print(f"[FALLBACK] {msg}", flush=True)
                errors.append(msg)
                continue

            print(f"[OK] {p['name']} ({p['model']}) stream={is_stream}", flush=True)
            with resp:
                if is_stream:
                    self.send_response(200)
                    self.send_header(
                        "Content-Type",
                        resp.headers.get("Content-Type", "text/event-stream"),
                    )
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "close")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    try:
                        while True:
                            chunk = resp.read(4096)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    self.close_connection = True
                    return

                resp_bytes = resp.read()
                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    resp.headers.get("Content-Type", "application/json"),
                )
                self.send_header("Content-Length", str(len(resp_bytes)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(resp_bytes)
                return

        self._send_json(
            502,
            {
                "error": {
                    "message": "Todos os provedores DeepSeek falharam.",
                    "details": errors,
                }
            },
        )


def main() -> None:
    load_dotenv(os.path.join(BASE_DIR, ".env"))
    active = load_providers()
    print("=" * 60)
    print(f"DeepSeek Fallback Proxy em http://{HOST}:{PORT}/v1")
    print(f"Health check:              http://{HOST}:{PORT}/health")
    print(f"Provedores ativos ({len(active)}):")
    if not active:
        print("  (nenhum!)")
        print("  Copie .env.example para .env e preencha pelo menos uma chave.")
    for idx, p in enumerate(active, start=1):
        print(f"  {idx}. {p['name']} -> {p['model']}")
    print("=" * 60, flush=True)

    server = ThreadingHTTPServer((HOST, PORT), FallbackHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando proxy...")
        server.server_close()


if __name__ == "__main__":
    sys.exit(main() or 0)
