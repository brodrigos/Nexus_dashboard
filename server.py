from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, quote, unquote, urlparse

HOST = "127.0.0.1"
PORT = 8765
LOCAL_FILE_ROUTE = "/local-file"
BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "nexus-hub-data.json"


def find_hub_html() -> Path | None:
    """Localiza o arquivo HTML principal (nexus-hub.html, nexus_hub.html ou outro .html na pasta)."""
    for candidate_name in ("nexus-hub.html", "nexus_hub.html", "index.html"):
        candidate = BASE_DIR / candidate_name
        if candidate.exists() and candidate.is_file():
            return candidate
    html_files = sorted(BASE_DIR.glob("*.html"))
    return html_files[0] if html_files else None


def resolve_local_file(raw_path: str, base_dir: Path | None = None):
    if not raw_path or not isinstance(raw_path, str):
        return None
    cleaned = unquote(raw_path.strip())
    if not cleaned:
        return None

    if cleaned.lower().startswith("file:///"):
        cleaned = cleaned[8:]
        if not (len(cleaned) >= 2 and cleaned[1] == ":"):
            cleaned = "/" + cleaned
    elif cleaned.lower().startswith("file://"):
        cleaned = cleaned[7:]

    cleaned = cleaned.replace("/", os.sep)

    try:
        candidate = Path(cleaned).expanduser()
        if not candidate.is_absolute() and not re.match(r"^[a-zA-Z]:", cleaned) and base_dir is not None:
            candidate = base_dir / candidate
        target = candidate.resolve()
    except OSError:
        return None

    if not target.exists() or not target.is_file():
        return None
    return target


def _rewrite_local_html_assets(html_text: str, html_file: Path) -> str:
    """Reescreve atributos src/href relativos no HTML local para passarem por /local-file?path=..."""
    html_dir = html_file.parent

    def _replace_attr(match: re.Match) -> str:
        attr_name = match.group(1)
        quote_char = match.group(2)
        raw_ref = match.group(3).strip()

        if (
            not raw_ref
            or raw_ref.startswith("#")
            or raw_ref.startswith("data:")
            or raw_ref.startswith("blob:")
            or raw_ref.startswith("javascript:")
            or raw_ref.startswith("mailto:")
            or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw_ref)
            or raw_ref.startswith("/api/")
            or raw_ref.startswith("/local-file")
        ):
            return match.group(0)

        ref_without_frag = raw_ref.split("#", 1)[0]
        ref_path_part = ref_without_frag.split("?", 1)[0]
        if not ref_path_part:
            return match.group(0)

        resolved_asset = resolve_local_file(ref_path_part, base_dir=html_dir)
        if not resolved_asset:
            return match.group(0)

        proxied_url = f"{LOCAL_FILE_ROUTE}?path={quote(str(resolved_asset), safe='')}"
        return f"{attr_name}={quote_char}{proxied_url}{quote_char}"

    return re.sub(
        r'\b(href|src)\s*=\s*(["\'])([^"\']+)\2',
        _replace_attr,
        html_text,
        flags=re.IGNORECASE,
    )


def load_stored_shortcuts() -> list:
    if not DATA_FILE.exists():
        return []
    try:
        raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict) and isinstance(raw.get("shortcuts"), list):
            return raw["shortcuts"]
    except Exception:
        pass
    return []


def save_stored_shortcuts(shortcuts: list):
    payload = {
        "app": "Nexus Hub",
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "shortcuts": shortcuts,
    }
    DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class NexusHubHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def _send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _handle_local_file(self, query_string: str):
        try:
            params = parse_qs(query_string)
            raw_path = (params.get("path") or [""])[0]
            raw_base = (params.get("base") or [""])[0]
            base_path = Path(unquote(raw_base)).resolve() if raw_base.strip() else None
            target = resolve_local_file(raw_path, base_dir=base_path)

            if not target:
                self._send_json(
                    404,
                    {
                        "ok": False,
                        "error": "Arquivo local não encontrado ou caminho inválido",
                        "path": raw_path,
                    },
                )
                return

            content_type, _ = mimetypes.guess_type(str(target))
            if not content_type:
                content_type = "application/octet-stream"
            if content_type.startswith("text/") or content_type in {
                "application/javascript",
                "application/json",
                "application/xml",
            }:
                content_type = f"{content_type}; charset=utf-8"

            if target.suffix.lower() in {".html", ".htm"}:
                html_raw = target.read_text(encoding="utf-8", errors="replace")
                rewritten = _rewrite_local_html_assets(html_raw, target)
                data = rewritten.encode("utf-8")
                content_type = "text/html; charset=utf-8"
            else:
                data = target.read_bytes()

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/storage":
            self._send_json(200, {"ok": True, "shortcuts": load_stored_shortcuts()})
            return
        if parsed.path == LOCAL_FILE_ROUTE:
            self._handle_local_file(parsed.query)
            return
        if parsed.path in {"", "/"}:
            hub_html = find_hub_html()
            self.path = f"/{hub_html.name}" if hub_html else "/nexus-hub.html"
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/storage":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                data = json.loads(raw_body)
                shortcuts = data if isinstance(data, list) else data.get("shortcuts", [])
                if not isinstance(shortcuts, list):
                    self._send_json(400, {"ok": False, "error": "Formato inválido de shortcuts"})
                    return
                save_stored_shortcuts(shortcuts)
                self._send_json(200, {"ok": True, "count": len(shortcuts)})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return

        if parsed.path == "/api/launch-local":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                data = json.loads(raw_body)
                raw_path = data.get("path", "")
                target = resolve_local_file(raw_path)
                if target and os.name == "nt":
                    os.startfile(str(target))
                    self._send_json(200, {"ok": True, "opened": str(target)})
                    return
                self._send_json(404, {"ok": False, "error": "Arquivo não encontrado"})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return

        if parsed.path == "/api/run-command":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                data = json.loads(raw_body)
                command = str(data.get("command") or "").strip()
                working_dir = str(data.get("workingDir") or "").strip()

                if not command:
                    self._send_json(400, {"ok": False, "error": "Comando vazio"})
                    return

                cwd_path = BASE_DIR
                if working_dir:
                    cleaned_dir = unquote(working_dir).replace("/", os.sep)
                    candidate_dir = Path(cleaned_dir).expanduser()
                    if candidate_dir.exists() and candidate_dir.is_dir():
                        cwd_path = candidate_dir.resolve()
                    else:
                        self._send_json(404, {"ok": False, "error": f"Diretório não encontrado: {working_dir}"})
                        return

                if os.name == "nt":
                    # Executa o comando em segundo plano sem abrir janela de console
                    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                    subprocess.Popen(
                        command,
                        shell=True,
                        cwd=str(cwd_path),
                        creationflags=creation_flags,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                else:
                    subprocess.Popen(
                        command,
                        shell=True,
                        cwd=str(cwd_path),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )

                self._send_json(200, {"ok": True, "command": command, "cwd": str(cwd_path)})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return

        self._send_json(404, {"ok": False, "error": "Rota não encontrada"})

    def log_message(self, format, *args):
        print(f"[Nexus Hub] {self.address_string()} - {format % args}")


def _is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def _find_available_port(host: str, preferred_port: int) -> int:
    for candidate in range(preferred_port, preferred_port + 20):
        if not _is_port_in_use(host, candidate):
            return candidate
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def start_background_server():
    chosen_port = _find_available_port(HOST, PORT)
    server = ThreadingHTTPServer((HOST, chosen_port), NexusHubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    for _ in range(30):
        if _is_port_in_use(HOST, chosen_port):
            break
        time.sleep(0.05)

    return server, chosen_port


def ensure_pywebview():
    try:
        import webview  # type: ignore
        return webview
    except ImportError:
        print("Instalando pywebview para abrir como aplicativo desktop nativo...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pywebview"])
            import webview  # type: ignore
            return webview
        except Exception as exc:
            print(f"[AVISO] Não foi possível instalar/carregar pywebview automaticamente: {exc}")
            return None


def main():
    html_file = find_hub_html()
    if html_file is None:
        print(f"[ERRO] Nenhum arquivo HTML do Nexus Hub encontrado em: {BASE_DIR}")
        return

    server, active_port = start_background_server()
    app_url = f"http://{HOST}:{active_port}/{html_file.name}"
    print(f"Nexus Hub ativo em {app_url}")
    print(f"Arquivo HTML carregado: {html_file.name}")
    print(f"Armazenamento JSON em: {DATA_FILE}")

    webview = ensure_pywebview()
    if webview is not None:
        window = webview.create_window(
            title="Nexus Hub",
            url=app_url,
            width=1280,
            height=820,
            min_size=(900, 620),
            background_color="#060913",
        )

        def _on_loaded():
            print("[Nexus Hub] Interface carregada na janela nativa.")

        window.events.loaded += _on_loaded

        # Inicia janela nativa (usa Edge WebView2 no Windows, sem abrir navegador externo)
        webview.start(debug=False)
        if server is not None:
            server.shutdown()
            server.server_close()
        return

    print("Executando em modo servidor local (sem janela nativa). Pressione Ctrl+C para encerrar.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nEncerrando Nexus Hub...")
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()