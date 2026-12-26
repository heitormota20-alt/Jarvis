"""Conectar com Google: um clique e o Google pergunta se o Jarvis pode ver a agenda e os e-mails.

Usa o cliente OAuth "App para computador" do projeto do Jarvis no Google Cloud (navegador + retorno em
127.0.0.1 + PKCE). O Google diz que o segredo desse tipo de cliente nao e confidencial: ele vai dentro do app,
como a chave publica do Supabase em jarvis_conta.py. O acesso da pessoa (refresh token) fica so no
jarvis_config.json deste PC.

O mesmo acesso serve para a Agenda (Calendar API, so leitura) e para o Gmail (IMAP/SMTP com XOAUTH2).
A pessoa pode desmarcar uma das permissoes na tela do Google: o que foi concedido fica em google_escopos.

Teste offline: python jarvis_google.py --autoteste
"""
from __future__ import annotations

import base64
import datetime as dt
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

# ID e segredo do cliente "App para computador" do projeto do Jarvis (heitor458-efc12). O Google trata o
# segredo desse tipo de cliente como nao confidencial (vai dentro de todo app instalado), entao ele fica no
# codigo, e a atualizacao automatica tambem leva o Google. Para trocar sem mexer no codigo, um
# jarvis_google_cliente.json na pasta (fora do git; o mesmo JSON que o Google Cloud baixa) tem prioridade.
_CLIENTE_EMBUTIDO = ("845117823268-nlq6lmtnk5ephk7flm3njdfk40cj566s.apps.googleusercontent.com",
                     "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")
ARQ_CLIENTE = os.path.join(PASTA, "jarvis_google_cliente.json")


def _cliente() -> tuple[str, str]:
    try:
        with open(ARQ_CLIENTE, encoding="utf-8-sig") as f:
            d = json.load(f)
        d = d.get("installed") or d
        cid, seg = str(d.get("client_id", "")), str(d.get("client_secret", ""))
        if cid and seg:
            return cid, seg
    except (OSError, ValueError, AttributeError):
        pass
    return _CLIENTE_EMBUTIDO


CLIENTE_ID, CLIENTE_SEGREDO = _cliente()


def disponivel() -> bool:
    """Esta instalacao tem o cliente do Google (o botao Conectar com Google funciona)."""
    return bool(CLIENTE_ID and CLIENTE_SEGREDO)

ESC_AGENDA = "https://www.googleapis.com/auth/calendar.readonly"
ESC_GMAIL = "https://mail.google.com/"
ESCOPOS = f"openid email profile {ESC_AGENDA} {ESC_GMAIL}"

ESTADO = ["", ""]           # [fase ("", "conectando", "erro"), mensagem] para a interface
_TOKEN = {"v": "", "ate": 0.0}
_TRAVA = threading.Lock()
_CACHE_EV = {"t": 0.0, "dias": 0, "lista": []}


# ------------------------------------------------------------------ config
def _ler() -> dict:
    try:
        with open(ARQ_CONFIG, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _gravar(novos: dict, tirar: tuple = ()) -> None:
    cfg = _ler()
    cfg.update(novos)
    for k in tirar:
        cfg.pop(k, None)
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def conectado(cfg: dict | None = None) -> bool:
    c = _ler() if cfg is None else cfg
    return bool(c.get("google_refresh"))


def tem_agenda(cfg: dict | None = None) -> bool:
    c = _ler() if cfg is None else cfg
    return conectado(c) and ESC_AGENDA in str(c.get("google_escopos", ""))


def tem_gmail(cfg: dict | None = None) -> bool:
    c = _ler() if cfg is None else cfg
    return conectado(c) and ESC_GMAIL in str(c.get("google_escopos", ""))


def email(cfg: dict | None = None) -> str:
    c = _ler() if cfg is None else cfg
    return str(c.get("google_email", ""))


# ------------------------------------------------------------------ rede
def _post(url: str, dados: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(dados).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {"error": f"http {e.code}"}


def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def _email_do_id_token(id_token: str) -> str:
    """O id_token veio direto do Google pela conexao segura: so le o e-mail de dentro dele."""
    try:
        meio = id_token.split(".")[1]
        meio += "=" * (-len(meio) % 4)
        return str(json.loads(base64.urlsafe_b64decode(meio)).get("email", ""))
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------ conectar
_PAGINA = ("<html><head><meta charset='utf-8'><title>Jarvis</title></head>"
           "<body style='font-family:Segoe UI,Arial;background:#C5F832;color:#111812;display:flex;align-items:center;"
           "justify-content:center;height:100vh;margin:0'><div style='text-align:center'><h1>{t}</h1><p>{s}</p></div></body></html>")


def endereco_autorizacao(retorno: str, desafio: str, estado: str, sugerido: str = "") -> str:
    q = {"client_id": CLIENTE_ID, "redirect_uri": retorno, "response_type": "code", "scope": ESCOPOS,
         "state": estado, "code_challenge": desafio, "code_challenge_method": "S256", "access_type": "offline",
         "prompt": "consent", "include_granted_scopes": "true"}
    if sugerido and "@" in sugerido:
        q["login_hint"] = sugerido
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)


def conectar(sugerido: str = "", espera: float = 300.0, abrir=None) -> tuple[bool, str]:
    """Abre o navegador na tela do Google e espera a pessoa permitir. Devolve (ok, mensagem).
    sugerido: e-mail que ja aparece escolhido (o do "Entrar com Google")."""
    import hashlib
    import http.server
    import webbrowser

    if not disponivel():
        return False, "O Conectar com Google ainda não está disponível nesta instalação."
    if not _TRAVA.acquire(blocking=False):
        return False, "A conexão com o Google já está aberta no navegador."
    try:
        ESTADO[:] = ["conectando", "Aguardando você permitir no navegador…"]
        verif = secrets.token_urlsafe(64)
        desafio = base64.urlsafe_b64encode(hashlib.sha256(verif.encode()).digest()).decode().rstrip("=")
        estado = secrets.token_urlsafe(16)
        res: dict = {}

        class Volta(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if "code" in q or "error" in q:
                    res.update({k: v[0] for k, v in q.items()})
                    ok = "code" in q
                    html = _PAGINA.format(t="Pronto!" if ok else "Não foi dessa vez",
                                          s="O Jarvis já pode ver sua agenda e seus e-mails. Pode fechar esta aba."
                                          if ok else "Você não permitiu. Pode fechar esta aba e tentar de novo no Jarvis.")
                    corpo = html.encode("utf-8")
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
            srv = http.server.HTTPServer(("127.0.0.1", 0), Volta)
        except OSError as e:
            ESTADO[:] = ["erro", f"Não consegui abrir a porta local ({str(e)[:50]})."]
            return False, ESTADO[1]
        srv.timeout = 1.0
        retorno = f"http://127.0.0.1:{srv.server_port}/"
        url = endereco_autorizacao(retorno, desafio, estado, sugerido)
        threading.Thread(target=abrir or webbrowser.open, args=(url,), daemon=True).start()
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
                   else "O Google não autorizou (" + str(res.get("error", "?"))[:40] + ").")
            ESTADO[:] = ["erro", msg]
            return False, msg
        tok = _post("https://oauth2.googleapis.com/token", {
            "code": res["code"], "client_id": CLIENTE_ID, "client_secret": CLIENTE_SEGREDO, "redirect_uri": retorno,
            "grant_type": "authorization_code", "code_verifier": verif})
        if not tok.get("refresh_token"):
            ESTADO[:] = ["erro", "O Google não devolveu o acesso (" + str(tok.get("error_description") or tok.get("error", "?"))[:60] + ")."]
            return False, ESTADO[1]
        return _guardar(tok)
    finally:
        _TRAVA.release()


def _guardar(tok: dict) -> tuple[bool, str]:
    escopos = str(tok.get("scope", ""))
    mail = _email_do_id_token(tok.get("id_token", ""))
    if not mail:
        try:
            mail = str(_get("https://openidconnect.googleapis.com/v1/userinfo", tok["access_token"]).get("email", ""))
        except Exception:  # noqa: BLE001
            mail = ""
    novos = {"google_refresh": tok["refresh_token"], "google_email": mail, "google_escopos": escopos}
    tirar: tuple = ()
    if ESC_GMAIL in escopos:
        # o Gmail do jarvis_voz (IMAP/SMTP com XOAUTH2) usa este mesmo acesso
        novos.update({"gmail_refresh": tok["refresh_token"], "gmail_user": mail, "gmail_via_google": True})
        tirar = ("gmail_senha", "gmail_client_id", "gmail_client_secret")
    _gravar(novos, tirar)
    _TOKEN.update({"v": tok["access_token"], "ate": time.time() + int(tok.get("expires_in", 3000)) - 120})
    _CACHE_EV.update({"t": 0.0, "lista": []})
    ag, gm = ESC_AGENDA in escopos, ESC_GMAIL in escopos
    ESTADO[:] = ["", ""]
    if ag and gm:
        return True, f"Pronto! Agenda e Gmail conectados ({mail})."
    if ag:
        return True, f"Agenda conectada ({mail}). O Gmail ficou de fora porque não foi permitido."
    if gm:
        return True, f"Gmail conectado ({mail}). A Agenda ficou de fora porque não foi permitida."
    return True, f"Conta conectada ({mail}), mas sem a Agenda e o Gmail. Conecte de novo e marque as duas opções."


def token() -> str:
    """Passe de acesso valido (renova sozinho a cada ~1 h com o refresh token)."""
    if _TOKEN["v"] and time.time() < _TOKEN["ate"]:
        return _TOKEN["v"]
    c = _ler()
    if not c.get("google_refresh"):
        raise RuntimeError("O Google ainda não está conectado.")
    r = _post("https://oauth2.googleapis.com/token", {"client_id": CLIENTE_ID, "client_secret": CLIENTE_SEGREDO,
                                                      "refresh_token": c["google_refresh"], "grant_type": "refresh_token"})
    if not r.get("access_token"):
        if r.get("error") == "invalid_grant":
            raise RuntimeError("O acesso ao Google venceu. Conecte de novo em Central > Conexões > Google Agenda.")
        raise RuntimeError("O Google recusou o acesso (" + str(r.get("error", "?")) + ").")
    _TOKEN.update({"v": r["access_token"], "ate": time.time() + int(r.get("expires_in", 3000)) - 120})
    return r["access_token"]


def desconectar() -> str:
    c = _ler()
    tok = c.get("google_refresh")
    if tok:
        try:
            _post("https://oauth2.googleapis.com/revoke", {"token": tok})
        except Exception:  # noqa: BLE001
            pass
    tirar = ["google_refresh", "google_email", "google_escopos"]
    if c.get("gmail_via_google"):
        tirar += ["gmail_refresh", "gmail_user", "gmail_via_google"]
    _gravar({}, tuple(tirar))
    _TOKEN.update({"v": "", "ate": 0.0})
    _CACHE_EV.update({"t": 0.0, "lista": []})
    ESTADO[:] = ["", ""]
    return "Google desconectado."


# ------------------------------------------------------------------ agenda
def _converter(ev: dict, tz) -> dict | None:
    if ev.get("status") == "cancelled":
        return None
    ini, fim = ev.get("start") or {}, ev.get("end") or {}
    if "dateTime" in ini:
        a = dt.datetime.fromisoformat(ini["dateTime"].replace("Z", "+00:00")).astimezone(tz)
        b = dt.datetime.fromisoformat((fim.get("dateTime") or ini["dateTime"]).replace("Z", "+00:00")).astimezone(tz)
        inteiro = False
    elif "date" in ini:
        a = dt.datetime.combine(dt.date.fromisoformat(ini["date"]), dt.time.min, tzinfo=tz)
        b = dt.datetime.combine(dt.date.fromisoformat(fim.get("date") or ini["date"]), dt.time.min, tzinfo=tz)
        inteiro = True
    else:
        return None
    return {"titulo": str(ev.get("summary") or "Sem título"), "inicio": a, "fim": b, "dia_inteiro": inteiro,
            "local": str(ev.get("location") or "")}


def eventos(dias: int = 7, obter=None) -> list:
    """Compromissos de hoje ate 'dias' dias, de todas as agendas marcadas na lista da pessoa (no maximo 10).
    Mesmo formato do jarvis_voz.obter_eventos. Guarda por 4 min para nao chamar o Google toda hora."""
    if obter is None and _CACHE_EV["lista"] is not None and time.time() - _CACHE_EV["t"] < 240 and _CACHE_EV["dias"] >= dias:
        lista = _CACHE_EV["lista"]
    else:
        obter = obter or (lambda u: _get(u, token()))
        tz = dt.datetime.now().astimezone().tzinfo
        agora = dt.datetime.now(tz)
        ini = agora.replace(hour=0, minute=0, second=0, microsecond=0)
        fim = ini + dt.timedelta(days=max(1, dias))
        try:
            cals = obter("https://www.googleapis.com/calendar/v3/users/me/calendarList?minAccessRole=reader&maxResults=50")
            ids = [c["id"] for c in cals.get("items", []) if c.get("selected") or c.get("primary")][:10]
        except urllib.error.HTTPError:
            ids = []
        ids = ids or ["primary"]
        lista = []
        for cid in ids:
            q = urllib.parse.urlencode({"timeMin": ini.isoformat(), "timeMax": fim.isoformat(), "singleEvents": "true",
                                        "orderBy": "startTime", "maxResults": "100"})
            try:
                d = obter(f"https://www.googleapis.com/calendar/v3/calendars/{urllib.parse.quote(cid, safe='')}/events?{q}")
            except urllib.error.HTTPError:
                continue
            for ev in d.get("items", []):
                e = _converter(ev, tz)
                if e:
                    lista.append(e)
        lista.sort(key=lambda e: (e["inicio"], e["titulo"]))
        _CACHE_EV.update({"t": time.time(), "dias": dias, "lista": lista})
    agora = dt.datetime.now().astimezone()
    hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    limite = hoje + dt.timedelta(days=max(1, dias))
    saida = []
    for e in lista:
        if e["inicio"] >= limite:
            continue
        if (not e["dia_inteiro"] and e["fim"] < agora) or (e["dia_inteiro"] and e["fim"] <= hoje):
            continue                                  # ja terminou
        saida.append(e)
    return saida


# ------------------------------------------------------------------ janela
def dialogo(pai=None, escuro: bool = False, manual=None) -> bool:
    """Janela 'Conectar com Google'. True se conectou. manual: abre o jeito antigo (iCal / senha de app)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
    QApplication.instance() or QApplication(sys.argv)
    d = QDialog(pai)
    d.setWindowTitle("Conectar com Google")
    d.setMinimumWidth(500)
    fundo, texto, sutil, borda, verde, vermelho = (("#171A22", "#F2F4F8", "#A4ABBE", "#2C3142", "#8FD94F", "#FF7B6E")
                                                   if escuro else ("#FAFAF8", "#121712", "#5E635A", "#DCDDD6", "#4E7A12", "#C0392B"))
    d.setStyleSheet(
        f"QDialog{{background:{fundo};}} QLabel{{color:{texto};background:transparent;}} QLabel#sutil{{color:{sutil};}}"
        f"QLabel#ok{{color:{verde};}} QLabel#erro{{color:{vermelho};}}"
        "QPushButton{border-radius:9px;min-height:40px;padding:0 18px;font-weight:600;}"
        "QPushButton#prim{background:#C5F832;color:#111812;border:none;}"
        "QPushButton#prim:disabled{background:#DFE1DC;color:#7E837A;}"
        f"QPushButton#sec{{background:transparent;color:{texto};border:1px solid {borda};}}"
        f"QPushButton#link{{background:transparent;color:{sutil};border:none;text-decoration:underline;font-weight:500;padding:0;}}")
    v = QVBoxLayout(d)
    v.setContentsMargins(26, 22, 26, 22)
    v.setSpacing(8)
    t = QLabel("Conectar com Google")
    ft = QFont()
    ft.setFamilies(["Manrope", "Segoe UI", "Arial"])
    ft.setPointSizeF(15)
    ft.setBold(True)
    t.setFont(ft)
    v.addWidget(t)
    c = _ler()
    sugerido = str(c.get("google_email") or c.get("conta_email") or "")
    for txt in ("Um clique só: o navegador abre na tela do Google e você permite que o Jarvis veja a sua agenda "
                "e os seus e-mails.",
                "A agenda é só leitura. E-mails só saem com o seu OK. O acesso fica guardado só neste PC, e você "
                "pode desligar quando quiser."):
        l = QLabel(txt)
        l.setObjectName("sutil")
        l.setWordWrap(True)
        v.addWidget(l)
    st = QLabel("")
    st.setWordWrap(True)
    if conectado(c):
        st.setObjectName("ok")
        st.setText(f"Conectado como {email(c) or 'sua conta'}"
                   f"{'' if tem_agenda(c) and tem_gmail(c) else ' (falta permitir ' + ('a Agenda' if not tem_agenda(c) else 'o Gmail') + ')'}.")
    v.addSpacing(4)
    v.addWidget(st)
    h = QHBoxLayout()
    if manual:
        lk = QPushButton("Prefiro colar o endereço")
        lk.setObjectName("link")
        lk.setCursor(Qt.PointingHandCursor)

        def ir_manual():
            d.done(2)
        lk.clicked.connect(ir_manual)
        h.addWidget(lk)
    h.addStretch(1)
    fechar = QPushButton("Agora não")
    fechar.setObjectName("sec")
    fechar.clicked.connect(d.reject)
    h.addWidget(fechar)
    if conectado(c):
        sair = QPushButton("Desconectar")
        sair.setObjectName("sec")

        def desligar():
            desconectar()
            d.done(0)
        sair.clicked.connect(desligar)
        h.addWidget(sair)
    botao = QPushButton("Conectar com Google" if not conectado(c) else "Conectar de novo")
    botao.setObjectName("prim")
    botao.setDefault(True)
    h.addWidget(botao)
    v.addSpacing(6)
    v.addLayout(h)
    res = {"fim": None}

    def checar():
        if res["fim"] is None:
            return
        ok, msg = res["fim"]
        res["fim"] = None
        timer.stop()
        botao.setEnabled(True)
        st.setObjectName("ok" if ok else "erro")
        st.setStyleSheet("")
        st.setText(msg)
        if ok:
            botao.setText("Pronto")
            botao.clicked.disconnect()
            botao.clicked.connect(d.accept)
        else:
            botao.setText("Tentar de novo")
    timer = QTimer(d)
    timer.timeout.connect(checar)

    def ir():
        botao.setEnabled(False)
        botao.setText("Aguardando o Google…")
        st.setObjectName("sutil")
        st.setStyleSheet("")
        st.setText("Abri o navegador. Escolha a sua conta e clique em Continuar / Permitir.")

        def run():
            try:
                res["fim"] = conectar(sugerido)
            except Exception as e:  # noqa: BLE001
                res["fim"] = (False, f"Algo deu errado: {str(e)[:80]}")
        threading.Thread(target=run, daemon=True).start()
        timer.start(150)
    botao.clicked.connect(ir)
    r = d.exec()
    if r == 2 and manual:
        return bool(manual())
    return r == QDialog.Accepted or conectado()


# ------------------------------------------------------------------ autoteste (sem internet)
def _autoteste() -> None:
    global ARQ_CONFIG, CLIENTE_ID, CLIENTE_SEGREDO
    import tempfile
    CLIENTE_ID, CLIENTE_SEGREDO = CLIENTE_ID or "teste.apps.googleusercontent.com", CLIENTE_SEGREDO or "teste"
    pasta = tempfile.mkdtemp()
    ARQ_CONFIG = os.path.join(pasta, "cfg.json")
    _gravar({"gmail_senha": "x" * 16, "conta_email": "a@b.com"})
    url = endereco_autorizacao("http://127.0.0.1:5/", "d", "e", "pessoa@gmail.com")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["login_hint"] == ["pessoa@gmail.com"] and ESC_AGENDA in q["scope"][0] and ESC_GMAIL in q["scope"][0]
    assert q["access_type"] == ["offline"] and q["code_challenge_method"] == ["S256"]
    corpo = base64.urlsafe_b64encode(json.dumps({"email": "pessoa@gmail.com"}).encode()).decode().rstrip("=")
    ok, msg = _guardar({"refresh_token": "r1", "access_token": "a1", "expires_in": 3600, "id_token": f"x.{corpo}.y",
                        "scope": f"openid {ESC_AGENDA} {ESC_GMAIL}"})
    c = _ler()
    assert ok and "Agenda e Gmail" in msg and tem_agenda(c) and tem_gmail(c) and email(c) == "pessoa@gmail.com"
    assert c["gmail_refresh"] == "r1" and c["gmail_via_google"] and "gmail_senha" not in c
    ok, msg = _guardar({"refresh_token": "r2", "access_token": "a2", "id_token": f"x.{corpo}.y", "scope": ESC_AGENDA})
    assert ok and "Gmail ficou de fora" in msg and tem_agenda() and not tem_gmail()
    tz = dt.datetime.now().astimezone().tzinfo
    hoje = dt.date.today()
    amanha = hoje + dt.timedelta(days=1)
    falso = {
        "calendarList": {"items": [{"id": "eu@gmail.com", "primary": True}, {"id": "outra", "selected": False}]},
        "events": {"items": [
            {"summary": "Reunião", "start": {"dateTime": f"{amanha}T10:00:00-03:00"}, "end": {"dateTime": f"{amanha}T11:00:00-03:00"}},
            {"summary": "Feriado", "start": {"date": str(amanha)}, "end": {"date": str(amanha + dt.timedelta(days=1))}},
            {"summary": "Cancelado", "status": "cancelled", "start": {"date": str(amanha)}, "end": {"date": str(amanha)}}]},
    }
    chamadas = []

    def obter(u):
        chamadas.append(u)
        return falso["calendarList"] if "calendarList" in u else falso["events"]
    ev = eventos(3, obter=obter)
    assert [e["titulo"] for e in ev] == ["Feriado", "Reunião"], ev
    assert ev[0]["dia_inteiro"] and not ev[1]["dia_inteiro"] and ev[1]["inicio"].tzinfo is not None
    assert len(chamadas) == 2 and "eu%40gmail.com" in chamadas[1]          # so a agenda marcada
    assert ev[1]["inicio"].astimezone(tz).date() == amanha
    _gravar({"gmail_via_google": True, "gmail_refresh": "r2", "gmail_user": "pessoa@gmail.com"})
    _post_antigo = globals()["_post"]
    globals()["_post"] = lambda *_a, **_k: {}
    try:
        desconectar()
    finally:
        globals()["_post"] = _post_antigo
    c = _ler()
    assert not conectado(c) and "gmail_refresh" not in c and c.get("conta_email") == "a@b.com"
    print("jarvis_google: autoteste ok")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
    elif "--conectar" in sys.argv:
        print(conectar(_ler().get("conta_email", ""))[1])
    elif "--eventos" in sys.argv:
        sys.stdout.reconfigure(errors="replace")
        for e in eventos(7):
            print(e["inicio"].strftime("%d/%m %H:%M"), "-", e["titulo"], "(dia todo)" if e["dia_inteiro"] else "")
