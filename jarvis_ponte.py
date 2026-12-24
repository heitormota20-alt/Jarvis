"""Ponte Jarvis <-> Lume (assistente pessoal do Heitor).

Opcional e desligada por padrao ("ponte_lume": true no jarvis_config.json,
ou Central > Conexoes > Lume (ponte)). Quando ligada, sobe um servidor HTTP
local na porta 8766 que so responde a IPs da tailnet (100.64.0.0/10, faixa
do Tailscale) ou localhost; qualquer outro IP recebe 403.

A Lume PUXA a fila (ela so faz conexoes de saida): comandos de tarefa,
lembrete, nota e atas de reuniao entram na fila persistida em
jarvis_ponte_fila.json (ao lado do config) e ela confirma o que pegou.
Ela tambem pode deixar avisos pra ilha mostrar (POST /avisos).

Endpoints:
  GET  /ping           -> {"ok": true, "app": "jarvis-ponte"}
  GET  /fila           -> {"itens": [{id, tipo, texto, criado_em, extra}]}
  POST /fila/confirmar -> {"ids": [...]} remove os itens confirmados
  POST /avisos         -> {"titulo": ..., "texto": ...} mostra na ilha
"""
from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_FILA = os.path.join(PASTA, "jarvis_ponte_fila.json")
PORTA = 8766

_TRAVA = threading.Lock()
_SERVIDOR = [None]          # ThreadingHTTPServer rodando, ou None
AVISO_CB = [None]           # jarvis_voz preenche: funcao(titulo, texto) -> ilha
AVISOS: list = []           # ultimos avisos recebidos (a ilha pode ler daqui)


def ip_permitido(ip: str) -> bool:
    """So tailnet (100.64.0.0/10) ou localhost. O resto nem conversa."""
    try:
        addr = ipaddress.ip_address(str(ip).strip())
    except ValueError:
        return False
    if addr.is_loopback:
        return True
    return addr in ipaddress.ip_network("100.64.0.0/10")


def _ler_fila() -> list:
    try:
        with open(ARQ_FILA, encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, list) else []
    except (OSError, ValueError):
        return []


def _gravar_fila(itens: list) -> None:
    tmp = ARQ_FILA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(itens, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ARQ_FILA)      # escrita atomica: nunca deixa arquivo cortado


def enfileirar(tipo: str, texto: str, extra: dict | None = None) -> dict:
    item = {"id": uuid.uuid4().hex, "tipo": str(tipo), "texto": str(texto or ""),
            "criado_em": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "extra": extra or {}}
    with _TRAVA:
        itens = _ler_fila()
        itens.append(item)
        _gravar_fila(itens)
    return item


def pendentes() -> list:
    with _TRAVA:
        return _ler_fila()


def confirmar(ids) -> int:
    quer = {str(i) for i in (ids or [])}
    with _TRAVA:
        itens = _ler_fila()
        restam = [i for i in itens if str(i.get("id")) not in quer]
        _gravar_fila(restam)
    return len(itens) - len(restam)


def receber_aviso(titulo: str, texto: str) -> None:
    aviso = {"titulo": str(titulo or "Lume"), "texto": str(texto or ""),
             "criado_em": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    AVISOS.append(aviso)
    del AVISOS[:-20]
    if AVISO_CB[0] is not None:
        try:
            AVISO_CB[0](aviso["titulo"], aviso["texto"])
        except Exception:  # noqa: BLE001
            pass


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):   # sem poluir o log do Jarvis
        pass

    def _responder(self, codigo: int, corpo: dict) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _autorizado(self) -> bool:
        if ip_permitido(self.client_address[0]):
            return True
        self._responder(403, {"ok": False, "erro": "fora da tailnet"})
        return False

    def _corpo_json(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, OSError):
            return {}

    def do_GET(self):
        if not self._autorizado():
            return
        if self.path.rstrip("/") in ("", "/ping"):
            self._responder(200, {"ok": True, "app": "jarvis-ponte"})
        elif self.path.rstrip("/") == "/fila":
            self._responder(200, {"ok": True, "itens": pendentes()})
        else:
            self._responder(404, {"ok": False, "erro": "rota desconhecida"})

    def do_POST(self):
        if not self._autorizado():
            return
        rota = self.path.rstrip("/")
        if rota == "/fila/confirmar":
            removidos = confirmar(self._corpo_json().get("ids"))
            self._responder(200, {"ok": True, "removidos": removidos})
        elif rota == "/avisos":
            corpo = self._corpo_json()
            receber_aviso(corpo.get("titulo", "Lume"), corpo.get("texto", ""))
            self._responder(200, {"ok": True})
        else:
            self._responder(404, {"ok": False, "erro": "rota desconhecida"})


def iniciar(porta: int = PORTA) -> bool:
    """Sobe o servidor (thread daemon). True se esta no ar."""
    if _SERVIDOR[0] is not None:
        return True
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", porta), _Handler)
    except OSError as e:
        print("Ponte Lume nao subiu:", e)
        return False
    _SERVIDOR[0] = srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Ponte Lume ligada na porta {srv.server_address[1]} (so tailnet/localhost).")
    return True


def parar() -> None:
    srv, _SERVIDOR[0] = _SERVIDOR[0], None
    if srv is not None:
        srv.shutdown()
        srv.server_close()


def ligada(cfg: dict) -> bool:
    return bool((cfg or {}).get("ponte_lume", False))


def iniciar_se_ligado(cfg: dict) -> bool:
    return iniciar() if ligada(cfg) else False


def _autoteste() -> int:
    import tempfile
    import urllib.request

    global ARQ_FILA
    ARQ_FILA = os.path.join(tempfile.mkdtemp(), "jarvis_ponte_fila.json")
    assert ip_permitido("100.101.2.3") and ip_permitido("127.0.0.1")
    assert not ip_permitido("192.168.0.10") and not ip_permitido("8.8.8.8")
    assert not ip_permitido("100.128.0.1") and not ip_permitido("lixo")
    item = enfileirar("tarefa", "pagar o boleto amanha", {"prazo": "amanha"})
    assert iniciar(0)                       # porta efemera
    porta = _SERVIDOR[0].server_address[1]
    base = f"http://127.0.0.1:{porta}"
    with urllib.request.urlopen(base + "/ping", timeout=5) as r:
        assert json.load(r) == {"ok": True, "app": "jarvis-ponte"}
    with urllib.request.urlopen(base + "/fila", timeout=5) as r:
        itens = json.load(r)["itens"]
    assert len(itens) == 1 and itens[0]["id"] == item["id"] and itens[0]["tipo"] == "tarefa"
    req = urllib.request.Request(base + "/avisos", method="POST",
                                 data=json.dumps({"titulo": "Lume", "texto": "oi"}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert json.load(r)["ok"]
    assert AVISOS and AVISOS[-1]["texto"] == "oi"
    req = urllib.request.Request(base + "/fila/confirmar", method="POST",
                                 data=json.dumps({"ids": [item["id"]]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert json.load(r)["removidos"] == 1
    assert pendentes() == []
    parar()
    print("autoteste jarvis_ponte: OK")
    return 0


if __name__ == "__main__":
    import sys
    if "--autoteste" in sys.argv:
        raise SystemExit(_autoteste())
    iniciar()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        parar()
