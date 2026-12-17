# -*- coding: utf-8 -*-
"""Ponte entre o Claude Code (hooks) e a ilha do Jarvis.

O Claude Code chama jarvis_hook.py a cada passo; ele repassa para este servidor local (so 127.0.0.1).
Aqui guardamos o estado das sessoes e os pedidos de permissao, que a ilha mostra e que voce responde
clicando em Permitir/Negar (ou por voz).
"""
import json
import os
import secrets
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "jarvis_config.json")
PORTA = 47832
ESPERA_PADRAO = 25.0          # quanto tempo o Claude Code espera a sua resposta antes de perguntar no terminal

_TRAVA = threading.Lock()
SESSOES = {}                  # session_id -> dict
PERMISSOES = {}               # id -> dict (evento, decisao, info)
_OUVINTES = []                # funcoes chamadas quando algo muda
_servidor = None


def token() -> str:
    """Segredo compartilhado com o hook, guardado no jarvis_config.json."""
    try:
        with open(ARQ_CONFIG, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    t = cfg.get("claude_hook_token")
    if not t:
        t = secrets.token_hex(16)
        cfg["claude_hook_token"] = t
        with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    return t


def ouvir(funcao) -> None:
    _OUVINTES.append(funcao)


def _avisar() -> None:
    snap = snapshot()
    for f in list(_OUVINTES):
        try:
            f(snap)
        except Exception:  # noqa: BLE001
            pass


def _nome(caminho: str) -> str:
    return os.path.basename(str(caminho or "").replace("\\", "/").rstrip("/")) or str(caminho or "")


def rotulo_ferramenta(nome: str, entrada: dict) -> str:
    entrada = entrada or {}
    arq = entrada.get("file_path") or entrada.get("path") or entrada.get("notebook_path") or ""
    if nome == "Read":
        return f"Lê {_nome(arq)}"
    if nome in ("Edit", "MultiEdit", "NotebookEdit"):
        return f"Edita {_nome(arq)}"
    if nome == "Write":
        return f"Escreve {_nome(arq)}"
    if nome in ("Bash", "PowerShell"):
        cmd = " ".join(str(entrada.get("command", "")).split())
        return "Executa " + (cmd[:46] + "..." if len(cmd) > 46 else cmd)
    if nome in ("Grep", "Glob"):
        return f"Busca {str(entrada.get('pattern', ''))[:30]}"
    if nome in ("WebFetch", "WebSearch"):
        return "Pesquisa na web"
    if nome in ("Task", "Agent"):
        return "Chama um subagente"
    if nome == "TodoWrite":
        return "Atualiza a lista de tarefas"
    return nome or "Trabalhando"


def detalhe_ferramenta(nome: str, entrada: dict) -> str:
    entrada = entrada or {}
    if nome in ("Bash", "PowerShell"):
        return " ".join(str(entrada.get("command", "")).split())
    arq = entrada.get("file_path") or entrada.get("path") or entrada.get("notebook_path") or ""
    if arq:
        return str(arq)
    return json.dumps(entrada, ensure_ascii=False)[:160] if entrada else ""


def tratar_evento(d: dict) -> None:
    ev = d.get("evento", "")
    sid = d.get("session_id") or "?"
    agora = time.time()
    with _TRAVA:
        if ev == "SessionEnd":
            SESSOES.pop(sid, None)
        else:
            s = SESSOES.setdefault(sid, {"projeto": _nome(d.get("cwd", "")) or "Claude Code", "estado": "ocioso",
                                         "passos": [], "n": 0, "t": agora, "fim": 0.0, "visto": False})
            if d.get("cwd"):
                s["projeto"] = _nome(d["cwd"])
            s["t"] = agora
            if ev == "UserPromptSubmit":
                s.update(estado="trabalhando", passos=[], n=0, fim=0.0, visto=False)
            elif ev == "PreToolUse":
                s["estado"] = "trabalhando"
                s["n"] += 1
                s["passos"] = (s["passos"] + [rotulo_ferramenta(d.get("tool_name", ""), d.get("tool_input") or {})])[-4:]
            elif ev == "PostToolUse":
                s["estado"] = "trabalhando"
            elif ev == "Stop":
                s.update(estado="terminou", fim=agora, visto=False)
    _avisar()


def pedir_permissao(d: dict, espera: float = ESPERA_PADRAO) -> str:
    """Bloqueia ate a ilha responder. Devolve 'allow', 'deny' ou 'nada' (cai no dialogo normal do terminal)."""
    pid = uuid.uuid4().hex[:8]
    sid = d.get("session_id") or "?"
    nome = d.get("tool_name", "")
    entrada = d.get("tool_input") or {}
    item = {"id": pid, "evento": threading.Event(), "decisao": None, "sessao": sid,
            "projeto": _nome(d.get("cwd", "")) or "Claude Code", "ferramenta": nome,
            "rotulo": rotulo_ferramenta(nome, entrada), "detalhe": detalhe_ferramenta(nome, entrada), "t": time.time()}
    with _TRAVA:
        PERMISSOES[pid] = item
    _avisar()
    item["evento"].wait(max(1.0, espera))
    with _TRAVA:
        PERMISSOES.pop(pid, None)
        res = item["decisao"] or "nada"
    _avisar()
    return res


def pendente():
    """Pedido de permissao mais antigo ainda sem resposta (ou None)."""
    with _TRAVA:
        itens = [p for p in PERMISSOES.values() if p["decisao"] is None]
    return min(itens, key=lambda p: p["t"]) if itens else None


def responder(decisao: str, pid: str = "") -> bool:
    """decisao: 'allow' ou 'deny'. Sem id, responde o pedido mais antigo."""
    with _TRAVA:
        if pid:
            item = PERMISSOES.get(pid)
        else:
            itens = [p for p in PERMISSOES.values() if p["decisao"] is None]
            item = min(itens, key=lambda p: p["t"]) if itens else None
        if not item or item["decisao"] is not None:
            return False
        item["decisao"] = decisao
        item["evento"].set()
    return True


def marcar_visto(sid: str) -> None:
    with _TRAVA:
        if sid in SESSOES:
            SESSOES[sid]["visto"] = True
    _avisar()


def snapshot() -> dict:
    with _TRAVA:
        sess = {k: {**s, "sid": k} for k, s in SESSOES.items()}
        perm = [{k: v for k, v in p.items() if k != "evento"} for p in PERMISSOES.values() if p["decisao"] is None]
    return {"sessoes": sess, "permissoes": sorted(perm, key=lambda p: p["t"])}


class _H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silencio
        pass

    def _resp(self, codigo: int, corpo: dict) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_POST(self):  # noqa: N802
        if self.headers.get("X-Jarvis-Token") != self.server.segredo:
            return self._resp(403, {"erro": "token"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            d = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:  # noqa: BLE001
            return self._resp(400, {"erro": "json"})
        if self.path == "/evento":
            tratar_evento(d)
            return self._resp(200, {"ok": True})
        if self.path == "/permissao":
            return self._resp(200, {"decisao": pedir_permissao(d, float(d.get("espera", ESPERA_PADRAO)))})
        self._resp(404, {"erro": "rota"})


def iniciar_servidor() -> bool:
    global _servidor
    if _servidor is not None:
        return True
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORTA), _H)
    except OSError:
        return False
    srv.daemon_threads = True
    srv.segredo = token()
    _servidor = srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # limpeza: sessao "terminou" some da lista depois de um tempo; trabalhando sem sinal por 3 min tambem
    def faxina():
        while True:
            time.sleep(5)
            mudou = False
            agora = time.time()
            with _TRAVA:
                for sid in list(SESSOES):
                    s = SESSOES[sid]
                    if s["estado"] == "terminou" and agora - s["fim"] > 600:
                        SESSOES.pop(sid)
                        mudou = True
                    elif s["estado"] == "trabalhando" and agora - s["t"] > 180:
                        s["estado"] = "ocioso"
                        mudou = True
            if mudou:
                _avisar()
    threading.Thread(target=faxina, daemon=True).start()
    return True
