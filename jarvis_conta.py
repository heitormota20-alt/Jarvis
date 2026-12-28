"""Conta do Jarvis (Supabase): cadastro, codigo por e-mail, login, esqueci a senha e perfil.

So usa a biblioteca padrao (urllib). A URL e a chave publica abaixo podem ir no app: a seguranca vem
das regras (RLS) em supabase/schema.sql. Nunca colocar aqui a secret / service_role.
A sessao (refresh token) fica so neste PC, em jarvis_conta.json (no .gitignore).

Autoteste offline: python jarvis_conta.py --autoteste
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone

import jarvis_rede

URL = "https://tsajciqqvpuuejarkiwj.supabase.co"
CHAVE_PUBLICA = "sb_publishable_Sg81ZG6eFZL3EyT4RTP4vQ_RTW3gL60"

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_SESSAO = os.path.join(PASTA, "jarvis_conta.json")


class ErroConta(Exception):
    """Erro com mensagem pronta para mostrar na tela. codigo: 'nao_confirmado', 'cpf_repetido', 'rede'..."""

    def __init__(self, msg, codigo=""):
        super().__init__(msg)
        self.codigo = codigo


# ------------------------------------------------------------------ validacoes (offline)
def so_digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def cpf_valido(cpf: str) -> bool:
    c = so_digitos(cpf)
    if len(c) != 11 or c == c[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(c[i]) * (n + 1 - i) for i in range(n))
        r = (s * 10) % 11 % 10
        if r != int(c[n]):
            return False
    return True


def email_valido(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", (email or "").strip()))


def data_nascimento(txt: str):
    """'31/12/1990' -> date, ou None se invalida / no futuro / antes de 1900."""
    try:
        d = datetime.strptime((txt or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None
    return d if date(1900, 1, 2) <= d < date.today() else None


def problema_senha(senha: str) -> str:
    if len(senha or "") < 8:
        return "A senha precisa ter pelo menos 8 caracteres."
    return ""


# ------------------------------------------------------------------ rede
_TRADUZ = [
    ("email not confirmed", "Seu e-mail ainda não foi confirmado. Digite o código que enviei.", "nao_confirmado"),
    ("invalid login credentials", "E-mail ou senha incorretos.", "credenciais"),
    ("user already registered", "Esse e-mail já tem conta. Use Entrar.", "ja_existe"),
    ("already been registered", "Esse e-mail já tem conta. Use Entrar.", "ja_existe"),
    ("token has expired or is invalid", "Código errado ou vencido. Confira ou peça outro.", "codigo"),
    ("otp_expired", "Código errado ou vencido. Confira ou peça outro.", "codigo"),
    ("rate limit", "Muitas tentativas seguidas. Espere alguns minutos e tente de novo.", "limite"),
    ("security purposes", "Espere um minuto antes de pedir outro código.", "limite"),
    ("perfis_cpf_unico", "Esse CPF já tem uma conta.", "cpf_repetido"),
    ("perfis_cpf_valido", "Esse CPF não é válido.", "cpf"),
    ("password should be", "A senha é fraca demais. Use pelo menos 8 caracteres, com letras e números.", "senha"),
    ("weak password", "A senha é fraca demais. Use pelo menos 8 caracteres, com letras e números.", "senha"),
    ("same_password", "A senha nova precisa ser diferente da antiga.", "senha"),
]


def _req(metodo, caminho, corpo=None, token="", extra=None, timeout=20):
    cab = {"apikey": CHAVE_PUBLICA, "Content-Type": "application/json"}
    cab["Authorization"] = "Bearer " + (token or CHAVE_PUBLICA)
    cab.update(extra or {})
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    r = urllib.request.Request(URL + caminho, data=dados, headers=cab, method=metodo)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            txt = resp.read().decode("utf-8", "replace")
            return json.loads(txt) if txt.strip() else {}
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        baixo = txt.lower()
        for trecho, msg, cod in _TRADUZ:
            if trecho in baixo:
                raise ErroConta(msg, cod) from None
        try:
            j = json.loads(txt)
            det = j.get("msg") or j.get("message") or j.get("error_description") or j.get("error") or txt
        except ValueError:
            det = txt
        raise ErroConta(f"Não deu certo ({e.code}): {str(det)[:120]}", "http") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if jarvis_rede.erro_certificado(e):
            raise ErroConta(jarvis_rede.aviso_certificado("a conta do Jarvis"), "rede") from None
        raise ErroConta("Sem conexão com a internet. Confira e tente de novo.", "rede") from None


# ------------------------------------------------------------------ sessao local
def _salvar_sessao(s: dict) -> dict:
    """Guarda so o necessario para continuar logado. Devolve a sessao."""
    user = s.get("user") or {}
    meta = user.get("user_metadata") or {}
    dados = {"email": user.get("email", ""), "id": user.get("id", ""),
             "nome": str(meta.get("nome") or meta.get("full_name") or meta.get("name") or meta.get("user_name") or ""),
             "refresh_token": s.get("refresh_token", ""), "access_token": s.get("access_token", ""),
             "expira": time.time() + int(s.get("expires_in") or 3600) - 60}
    with open(ARQ_SESSAO, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2)
    return dados


def sessao() -> dict:
    try:
        with open(ARQ_SESSAO, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def logado() -> bool:
    s = sessao()
    return bool(s.get("refresh_token") and s.get("id"))


def sair() -> None:
    try:
        os.remove(ARQ_SESSAO)
    except OSError:
        pass


def token() -> str:
    """Access token valido (renova com o refresh token quando vence)."""
    s = sessao()
    if not s.get("refresh_token"):
        raise ErroConta("Você não está conectado à sua conta.", "sem_sessao")
    if s.get("access_token") and time.time() < float(s.get("expira") or 0):
        return s["access_token"]
    novo = _req("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": s["refresh_token"]})
    return _salvar_sessao(novo)["access_token"]


# ------------------------------------------------------------------ acoes
def cadastrar(email: str, senha: str, nome: str) -> None:
    """Cria a conta e manda o codigo de 6 digitos por e-mail. Os dados do perfil vao depois da confirmacao."""
    r = _req("POST", "/auth/v1/signup", {"email": email.strip().lower(), "password": senha, "data": {"nome": nome.strip()}})
    # e-mail ja cadastrado e confirmado: o Supabase devolve um usuario sem identidades (para nao vazar quem existe)
    user = r.get("user", r)
    if isinstance(user, dict) and user.get("identities") == []:
        raise ErroConta("Esse e-mail já tem conta. Use Entrar.", "ja_existe")
    if r.get("access_token"):          # projeto sem confirmacao de e-mail: ja entra
        _salvar_sessao(r)


def reenviar_codigo(email: str) -> None:
    _req("POST", "/auth/v1/resend", {"type": "signup", "email": email.strip().lower()})


def confirmar_codigo(email: str, codigo: str) -> dict:
    s = _req("POST", "/auth/v1/verify", {"type": "signup", "email": email.strip().lower(), "token": so_digitos(codigo)})
    return _salvar_sessao(s)


def entrar(email: str, senha: str) -> dict:
    s = _req("POST", "/auth/v1/token?grant_type=password", {"email": email.strip().lower(), "password": senha})
    return _salvar_sessao(s)


PORTA_RETORNO = 47832          # o navegador volta para http://localhost:47832/ (liberar em Supabase > Auth > URL Configuration)
PROVEDORES = {"google": "Google", "github": "GitHub"}

_PAGINA_OK = ("<html><head><meta charset='utf-8'><title>Jarvis</title></head>"
              "<body style='font-family:Segoe UI,Arial;background:#C5F832;color:#111812;display:flex;align-items:center;"
              "justify-content:center;height:100vh;margin:0'><div style='text-align:center'><h1>{t}</h1><p>{s}</p></div></body></html>")


def entrar_com(provedor: str, timeout=300) -> dict:
    """Login com Google ou GitHub: abre o navegador e espera ele voltar com o codigo (PKCE). Devolve a sessao."""
    import base64
    import hashlib
    import secrets
    import threading
    import urllib.parse
    import webbrowser
    from http.server import BaseHTTPRequestHandler, HTTPServer

    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    retorno = f"http://localhost:{PORTA_RETORNO}/"
    resultado = {}

    class Volta(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q or "error" in q:
                resultado["code"] = (q.get("code") or [""])[0]
                resultado["erro"] = (q.get("error_description") or q.get("error") or [""])[0]
                ok = bool(resultado["code"])
                html = _PAGINA_OK.format(t="Pronto!" if ok else "Não deu certo",
                                         s="Pode fechar esta aba e voltar ao Jarvis." if ok else "Volte ao Jarvis e tente de novo.")
            else:
                html = _PAGINA_OK.format(t="Jarvis", s="Aguardando o login…")
            corpo = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *_a):
            pass

    try:
        srv = HTTPServer(("127.0.0.1", PORTA_RETORNO), Volta)
    except OSError:
        raise ErroConta("Outro login já está aberto. Termine no navegador ou feche-o e tente de novo.", "porta") from None
    srv.timeout = 1
    url = (f"{URL}/auth/v1/authorize?" + urllib.parse.urlencode({
        "provider": provedor, "redirect_to": retorno, "code_challenge": desafio, "code_challenge_method": "s256"}))
    threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    fim = time.time() + timeout
    try:
        while "code" not in resultado and time.time() < fim:
            srv.handle_request()
    finally:
        srv.server_close()
    if "code" not in resultado:
        raise ErroConta("O login no navegador não terminou. Tente de novo.", "tempo")
    if not resultado["code"]:
        raise ErroConta(f"O {PROVEDORES.get(provedor, provedor)} não autorizou: {resultado['erro'][:100]}", "oauth")
    s = _req("POST", "/auth/v1/token?grant_type=pkce", {"auth_code": resultado["code"], "code_verifier": verificador})
    return _salvar_sessao(s)


def pedir_recuperacao(email: str) -> None:
    _req("POST", "/auth/v1/recover", {"email": email.strip().lower()})


def redefinir_senha(email: str, codigo: str, nova: str) -> dict:
    s = _req("POST", "/auth/v1/verify", {"type": "recovery", "email": email.strip().lower(), "token": so_digitos(codigo)})
    _salvar_sessao(s)
    _req("PUT", "/auth/v1/user", {"password": nova}, token=s["access_token"])
    return sessao()


def perfil() -> dict:
    """Perfil da pessoa logada ({} se ainda nao criou)."""
    s = sessao()
    r = _req("GET", f"/rest/v1/perfis?select=nome,email,data_nascimento,objetivos&id=eq.{s.get('id', '')}", token=token())
    return r[0] if isinstance(r, list) and r else {}


def salvar_perfil(nome: str, nascimento: date, cpf: str, objetivos=None) -> None:
    s = sessao()
    corpo = {"id": s.get("id"), "nome": nome.strip()[:60], "email": s.get("email", ""),
             "data_nascimento": nascimento.isoformat(), "cpf": so_digitos(cpf), "objetivos": list(objetivos or []),
             "aceite_privacidade": datetime.now(timezone.utc).isoformat()}
    _req("POST", "/rest/v1/perfis", corpo, token=token(), extra={"Prefer": "return=minimal"})


def salvar_objetivos(objetivos) -> None:
    s = sessao()
    _req("PATCH", f"/rest/v1/perfis?id=eq.{s.get('id', '')}", {"objetivos": list(objetivos or [])},
         token=token(), extra={"Prefer": "return=minimal"})


# ------------------------------------------------------------------ rotinas na conta (tabela public.rotinas)
def rotinas_baixar():
    """(lista, alterado) das rotinas guardadas na conta, ou None se a conta ainda nao tem rotinas."""
    s = sessao()
    r = _req("GET", f"/rest/v1/rotinas?select=dados,alterado&user_id=eq.{s.get('id', '')}", token=token(), timeout=12)
    if isinstance(r, list) and r and isinstance(r[0].get("dados"), list):
        return r[0]["dados"], float(r[0].get("alterado") or 0)
    return None


def rotinas_enviar(lista: list, alterado: float) -> None:
    """Grava (ou troca) a lista de rotinas da conta."""
    s = sessao()
    corpo = {"user_id": s.get("id"), "dados": list(lista), "alterado": float(alterado)}
    _req("POST", "/rest/v1/rotinas?on_conflict=user_id", corpo, token=token(), timeout=12,
         extra={"Prefer": "resolution=merge-duplicates,return=minimal"})


# ------------------------------------------------------------------ configuracoes na conta (tabela public.configuracoes)
# Entrou em outro PC com a mesma conta: o Jarvis ja vem com nome, voz, cerebro (e as chaves de IA), conexoes e frases.
# Ficam SO no PC: senha de app do Gmail, WhatsApp (WAHA), token do Claude Code, login do Google e caminhos de pastas.
CONFIG_CHAVES = {"usuario_nome", "objetivos", "acento", "voz", "efeito", "tom", "sarcasmo", "cerebro", "cerebro_reserva_local",
                 "gemini_api_key", "groq_api_key", "openai_api_key", "anthropic_api_key", "cidade", "cidade_local", "frases", "contagens",
                 "ditado", "abaixar_musica", "abaixar_musica_nivel", "trocar_ia_sozinho", "trocar_microfone_sozinho",
                 "agenda_ics", "assistente_nome", "nome_assistente", "atualizar_sozinho", "prints_esconder", "vidro"}
CONFIG_PREFIXOS = ("voz_", "velocidade_", "tom_", "modelo_", "alarme_", "trello_", "todoist_", "spotify_", "ilha_", "mascote_")
CONFIG_NUNCA = ("gmail_senha", "waha_", "claude_hook", "google_", "obsidian_vault", "setup_ok", "versao_vista", "config_conta_")


def config_filtrar(cfg: dict) -> dict:
    """So o que pode ir para a conta (ver CONFIG_CHAVES)."""
    saida = {}
    for k, v in (cfg or {}).items():
        if any(k.startswith(n) for n in CONFIG_NUNCA):
            continue
        if k in CONFIG_CHAVES or k.startswith(CONFIG_PREFIXOS):
            saida[k] = v
    return saida


def config_baixar():
    """(dados, alterado) das configuracoes guardadas na conta, ou None se ainda nao tem."""
    s = sessao()
    r = _req("GET", f"/rest/v1/configuracoes?select=dados,alterado&user_id=eq.{s.get('id', '')}", token=token(), timeout=12)
    if isinstance(r, list) and r and isinstance(r[0].get("dados"), dict):
        return r[0]["dados"], float(r[0].get("alterado") or 0)
    return None


def config_enviar(dados: dict, alterado: float) -> None:
    s = sessao()
    corpo = {"user_id": s.get("id"), "dados": config_filtrar(dados), "alterado": float(alterado)}
    _req("POST", "/rest/v1/configuracoes?on_conflict=user_id", corpo, token=token(), timeout=12,
         extra={"Prefer": "resolution=merge-duplicates,return=minimal"})


# ------------------------------------------------------------------ autoteste
def _autoteste() -> int:
    erros = 0

    def ok(cond, txt):
        nonlocal erros
        print(("ok   " if cond else "FALHA ") + txt)
        erros += 0 if cond else 1

    ok(cpf_valido("529.982.247-25"), "CPF valido com pontos")
    ok(cpf_valido("52998224725"), "CPF valido sem pontos")
    ok(not cpf_valido("529.982.247-24"), "CPF com digito errado")
    ok(not cpf_valido("111.111.111-11"), "CPF repetido")
    ok(not cpf_valido("123"), "CPF curto")
    ok(email_valido("ana@exemplo.com.br"), "e-mail valido")
    ok(not email_valido("ana@exemplo"), "e-mail sem dominio")
    ok(data_nascimento("31/12/1990") == date(1990, 12, 31), "data valida")
    ok(data_nascimento("31/02/1990") is None, "data impossivel")
    ok(data_nascimento("01/01/2999") is None, "data no futuro")
    ok(problema_senha("1234567") != "", "senha curta")
    ok(problema_senha("12345678") == "", "senha de 8")
    f = config_filtrar({"gemini_api_key": "x", "gmail_senha": "y", "waha_chave": "z", "voz_edge": "a", "setup_ok": True,
                        "obsidian_vault": "C:/x", "frases": []})
    ok(set(f) == {"gemini_api_key", "voz_edge", "frases"}, "config: so o que pode ir para a conta")
    print("tudo certo" if not erros else f"{erros} falha(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
