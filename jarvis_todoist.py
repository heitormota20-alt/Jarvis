"""Conectar com Todoist: um clique, sem copiar token da API.

O Jarvis abre a pagina de autorizacao do Todoist no navegador. A pessoa entra como ja entra no Todoist (inclusive
"Continuar com Google") e clica em Permitir; o Todoist devolve um codigo para uma pagina local (127.0.0.1) e o
Jarvis troca o codigo pelo acesso. O login do Google do Jarvis nao serve para o Todoist: sao contas separadas.

Apps novos do Todoist dao um acesso que vence em 1 hora e um refresh token que gira a cada renovacao
(o antigo deixa de valer; reusar um antigo fora de 60 s derruba todos os acessos). Por isso a renovacao e
feita num lugar so (token_valido), com trava. O resto do Jarvis continua lendo "todoist_token" como antes.

Cliente (app registrado no App Management Console do Todoist): _CLIENTE_EMBUTIDO, ou um
jarvis_todoist_cliente.json na pasta ({"client_id": ..., "client_secret": ..., "redirect_uri": ...}).
Sem cliente, o cartao do Todoist continua pedindo o token da API (jeito antigo).

Teste offline: python jarvis_todoist.py --autoteste
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "jarvis_config.json")
ARQ_CLIENTE = os.path.join(PASTA, "jarvis_todoist_cliente.json")

# (client_id, client_secret, redirect_uri) do app "Jarvis para Todoist" (App Management Console, conta do dono).
# Vai dentro do app como o cliente do Google: serve para todos os usuarios; cada um so clica em Permitir.
_CLIENTE_EMBUTIDO = ("fe81f89e06a2442bb18bf302ca17d401", "31ffc33c970c48cd88a61cce388cb032", "http://127.0.0.1:53789/todoist")
ESCOPOS = "data:read_write,data:delete"
URL_AUTORIZAR = "https://app.todoist.com/oauth/authorize"
URL_TOKEN = "https://api.todoist.com/oauth/access_token"

ESTADO = ["", ""]          # (fase, mensagem) para a janela: conectando | ok | erro
_TRAVA = threading.Lock()  # um "Conectar" por vez
_TRAVA_RENOVA = threading.Lock()


def _cliente() -> tuple[str, str, str]:
    try:
        with open(ARQ_CLIENTE, encoding="utf-8-sig") as f:
            d = json.load(f)
        cid, seg = str(d.get("client_id", "")).strip(), str(d.get("client_secret", "")).strip()
        if cid and seg:
            return cid, seg, str(d.get("redirect_uri") or _CLIENTE_EMBUTIDO[2]).strip()
    except (OSError, ValueError, AttributeError):
        pass
    return _CLIENTE_EMBUTIDO


def disponivel() -> bool:
    """Esta instalacao tem o app do Todoist registrado (o botao Conectar com Todoist funciona)."""
    cid, seg, _ = _cliente()
    return bool(cid and seg)


def _ler() -> dict:
    try:
        with open(ARQ_CONFIG, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gravar(novos: dict, tirar: tuple = ()) -> None:
    c = _ler()
    c.update(novos)
    for k in tirar:
        c.pop(k, None)
    tmp = ARQ_CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ARQ_CONFIG)


def _post(url: str, dados: dict, postar=None) -> dict:
    if postar is not None:
        return postar(url, dados)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(dados).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "Jarvis"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8") or "{}") or {"error": f"http {e.code}"}
        except ValueError:
            return {"error": f"http {e.code}"}


def endereco_autorizacao(estado: str) -> str:
    cid, _, retorno = _cliente()
    return URL_AUTORIZAR + "?" + urllib.parse.urlencode(
        {"client_id": cid, "scope": ESCOPOS, "state": estado, "response_type": "code", "redirect_uri": retorno})


def _guardar(tok: dict) -> tuple[bool, str]:
    if not tok.get("access_token"):
        return False, "O Todoist não devolveu o acesso (" + str(tok.get("error_description") or tok.get("error", "?"))[:60] + ")."
    novos = {"todoist_token": tok["access_token"], "todoist_oauth": True}
    tirar: tuple = ("todoist_ics",)
    if tok.get("refresh_token"):
        novos["todoist_refresh"] = tok["refresh_token"]
        novos["todoist_expira"] = time.time() + float(tok.get("expires_in") or 3600)
    else:                                   # app antigo: acesso de longa duracao, sem renovar
        tirar += ("todoist_refresh", "todoist_expira")
    _gravar(novos, tirar)
    return True, "Todoist conectado."


_PAGINA = ("<html><head><meta charset='utf-8'><title>Jarvis</title></head><body style='font-family:Segoe UI,Arial;"
           "background:#0E1014;color:#F2F4F8;display:flex;align-items:center;justify-content:center;height:100vh;margin:0'>"
           "<div style='text-align:center'><h1>{t}</h1><p>{s}</p></div></body></html>")


def conectar(espera: float = 300.0, abrir=None) -> tuple[bool, str]:
    """Abre o navegador na tela do Todoist e espera a pessoa permitir. Devolve (ok, mensagem)."""
    import http.server
    import webbrowser

    if not disponivel():
        return False, "O Conectar com Todoist ainda não está disponível nesta instalação."
    if not _TRAVA.acquire(blocking=False):
        return False, "A conexão com o Todoist já está aberta no navegador."
    try:
        ESTADO[:] = ["conectando", "Aguardando você permitir no navegador…"]
        cid, seg, retorno = _cliente()
        alvo = urllib.parse.urlparse(retorno)
        estado = secrets.token_urlsafe(16)
        res: dict = {}

        class Volta(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                if u.path.rstrip("/") == (alvo.path or "/").rstrip("/") and ("code" in q or "error" in q):
                    res.update({k: v[0] for k, v in q.items()})
                    ok = "code" in q
                    corpo = _PAGINA.format(t="Pronto!" if ok else "Não foi dessa vez",
                                           s="O Jarvis já pode ver, criar e concluir suas tarefas. Pode fechar esta aba."
                                           if ok else "Você não permitiu. Pode fechar esta aba e tentar de novo no Jarvis."
                                           ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(corpo)))
                    self.end_headers()
                    self.wfile.write(corpo)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *_a):
                pass

        try:
            srv = http.server.HTTPServer(("127.0.0.1", alvo.port or 80), Volta)
        except OSError as e:
            ESTADO[:] = ["erro", f"Não consegui abrir a porta local {alvo.port} ({str(e)[:50]})."]
            return False, ESTADO[1]
        srv.timeout = 1.0
        threading.Thread(target=abrir or webbrowser.open, args=(endereco_autorizacao(estado),), daemon=True).start()
        fim = time.time() + espera
        try:
            while time.time() < fim and not res:
                srv.handle_request()
        finally:
            srv.server_close()
        if not res:
            ESTADO[:] = ["erro", "O tempo acabou antes de você permitir. Tente de novo."]
            return False, ESTADO[1]
        if res.get("state") != estado or not res.get("code"):
            msg = ("Você não permitiu o acesso." if res.get("error") == "access_denied"
                   else "O Todoist não autorizou (" + str(res.get("error", "?"))[:40] + ").")
            ESTADO[:] = ["erro", msg]
            return False, msg
        tok = _post(URL_TOKEN, {"client_id": cid, "client_secret": seg, "code": res["code"], "redirect_uri": retorno})
        ok, msg = _guardar(tok)
        ESTADO[:] = ["ok" if ok else "erro", msg]
        return ok, msg
    finally:
        _TRAVA.release()


def token_valido(postar=None) -> str:
    """O token para usar agora. Se for do Conectar com Todoist e estiver vencendo, renova antes (com trava:
    o refresh token gira e reusar um antigo derruba o acesso)."""
    c = _ler()
    tok = str(c.get("todoist_token", "")).strip()
    if not c.get("todoist_refresh") or time.time() < float(c.get("todoist_expira") or 0) - 120:
        return tok
    with _TRAVA_RENOVA:
        c = _ler()                                    # outra thread pode ter renovado enquanto esperava
        if time.time() < float(c.get("todoist_expira") or 0) - 120:
            return str(c.get("todoist_token", "")).strip()
        cid, seg, _ = _cliente()
        r = _post(URL_TOKEN, {"client_id": cid, "client_secret": seg, "grant_type": "refresh_token",
                              "refresh_token": c["todoist_refresh"]}, postar)
        if r.get("access_token"):
            novos = {"todoist_token": r["access_token"], "todoist_expira": time.time() + float(r.get("expires_in") or 3600)}
            if r.get("refresh_token"):
                novos["todoist_refresh"] = r["refresh_token"]
            _gravar(novos)
            return r["access_token"]
        print("[todoist] não consegui renovar o acesso:", str(r.get("error", "?"))[:60])
        if r.get("error") in ("invalid_grant", "bad_refresh_token"):
            _gravar({}, ("todoist_token", "todoist_refresh", "todoist_expira", "todoist_oauth"))   # pede para conectar de novo
            return ""
        return tok


def forcar_renovacao() -> str:
    """O Todoist recusou o token (401): renova na hora."""
    if _ler().get("todoist_refresh"):
        _gravar({"todoist_expira": 0})
    return token_valido()


# ------------------------------------------------------------------ janela
def dialogo(pai=None, escuro: bool = False, manual=None) -> bool:
    """Janela "Conectar com Todoist": um botao que abre o navegador. manual(): abre o jeito antigo (token da API)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton, QVBoxLayout

    QApplication.instance() or QApplication(sys.argv)
    d = QDialog(pai)
    d.setWindowTitle("Conectar com Todoist")
    d.setMinimumWidth(460)
    fundo, texto, sutil, borda = (("#171A22", "#F2F4F8", "#A4ABBE", "#2C3142") if escuro
                                  else ("#FAFAF8", "#121712", "#5E635A", "#DCDDD6"))
    d.setStyleSheet(
        f"QDialog{{background:{fundo};}} QLabel{{color:{texto};background:transparent;}} QLabel#sutil{{color:{sutil};}}"
        "QLabel#ok{color:#4E7A12;} QLabel#erro{color:#C0392B;}"
        "QPushButton{border-radius:9px;min-height:42px;padding:0 18px;font-weight:600;}"
        "QPushButton#prim{background:#E44332;color:#FFFFFF;border:none;}"
        "QPushButton#prim:disabled{background:#E9B3AC;color:#FFFFFF;}"
        f"QPushButton#sec{{background:transparent;color:{texto};border:1px solid {borda};}}"
        f"QPushButton#link{{background:transparent;color:{sutil};border:none;min-height:24px;text-decoration:underline;}}")
    v = QVBoxLayout(d)
    v.setContentsMargins(26, 22, 26, 22)
    v.setSpacing(10)
    t = QLabel("Conectar com Todoist")
    ft = QFont()
    ft.setFamilies(["Manrope", "Segoe UI", "Arial"])
    ft.setPointSizeF(15)
    ft.setBold(True)
    t.setFont(ft)
    v.addWidget(t)
    exp = QLabel("O navegador abre a página do Todoist. Entre como você já entra (pode ser com \"Continuar com Google\") "
                 "e clique em Permitir. O Jarvis passa a ver, criar e concluir suas tarefas. Sem copiar token.")
    exp.setObjectName("sutil")
    exp.setWordWrap(True)
    v.addWidget(exp)
    status = QLabel("")
    status.setWordWrap(True)
    v.addWidget(status)
    bt = QPushButton("Conectar com Todoist")
    bt.setObjectName("prim")
    bt.setCursor(Qt.PointingHandCursor)
    v.addWidget(bt)
    if manual is not None:
        bm = QPushButton("Prefiro colar o token da API")
        bm.setObjectName("link")
        bm.setCursor(Qt.PointingHandCursor)
        v.addWidget(bm, 0, Qt.AlignLeft)
        bm.clicked.connect(lambda: (d.done(2)))
    res = {"ok": False}

    def iniciar():
        bt.setEnabled(False)
        bt.setText("Aguardando no navegador…")
        status.setObjectName("sutil")
        status.setStyleSheet("")
        status.setText("Permita o acesso na página do Todoist que abriu.")
        threading.Thread(target=lambda: res.update(fim=conectar()), daemon=True).start()
        relogio.start(400)

    def checar():
        if "fim" not in res:
            return
        relogio.stop()
        ok, msg = res.pop("fim")
        status.setObjectName("ok" if ok else "erro")
        status.setStyleSheet(f"color:{'#4E7A12' if ok else '#C0392B'};")
        status.setText(msg)
        if ok:
            res["ok"] = True
            QTimer.singleShot(1200, d.accept)
        else:
            bt.setEnabled(True)
            bt.setText("Tentar de novo")

    relogio = QTimer(d)
    relogio.timeout.connect(checar)
    bt.clicked.connect(iniciar)
    r = d.exec()
    if r == 2 and manual is not None:
        return bool(manual())
    return res["ok"]


# ------------------------------------------------------------------ autoteste
def _autoteste() -> None:
    import tempfile
    global ARQ_CONFIG, ARQ_CLIENTE, _CLIENTE_EMBUTIDO
    pasta = tempfile.mkdtemp()
    ARQ_CONFIG = os.path.join(pasta, "c.json")
    ARQ_CLIENTE = os.path.join(pasta, "cli.json")
    _CLIENTE_EMBUTIDO = ("", "", "http://127.0.0.1:53789/todoist")
    assert not disponivel()
    with open(ARQ_CLIENTE, "w", encoding="utf-8") as f:
        json.dump({"client_id": "cid", "client_secret": "seg"}, f)
    assert disponivel()
    url = endereco_autorizacao("xyz")
    assert url.startswith(URL_AUTORIZAR) and "client_id=cid" in url and "state=xyz" in url and "data%3Aread_write" in url, url
    _gravar({"usuario_nome": "Teste", "todoist_ics": "https://x/ical"})
    ok, _ = _guardar({"access_token": "A1", "refresh_token": "R1", "expires_in": 3600})
    c = _ler()
    assert ok and c["todoist_token"] == "A1" and c["todoist_refresh"] == "R1" and "todoist_ics" not in c and c["usuario_nome"] == "Teste"
    chamadas = []

    def falso(url, dados):
        chamadas.append(dados)
        return {"access_token": "A2", "refresh_token": "R2", "expires_in": 3600}
    assert token_valido(falso) == "A1" and not chamadas            # ainda valido: nao renova
    _gravar({"todoist_expira": time.time() + 30})                    # vence em 30 s: renova antes
    assert token_valido(falso) == "A2" and chamadas[0]["refresh_token"] == "R1" and chamadas[0]["grant_type"] == "refresh_token"
    assert _ler()["todoist_refresh"] == "R2"
    _gravar({"todoist_expira": 0})
    assert token_valido(lambda u, d: {"error": "invalid_grant"}) == ""   # refresh recusado: pede para conectar de novo
    assert "todoist_token" not in _ler()
    _gravar({"todoist_token": "TOKEN_DA_API"})                       # token colado a mao: nunca renova
    assert token_valido(lambda u, d: 1 / 0) == "TOKEN_DA_API"
    ok, msg = _guardar({"error": "bad_authorization_code"})
    assert not ok and "bad_authorization_code" in msg
    print("jarvis_todoist: autoteste ok")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
    elif "--conectar" in sys.argv:
        print(conectar()[1])
