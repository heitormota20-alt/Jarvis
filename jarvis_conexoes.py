"""Conectar ferramentas sem terminal: Todoist, Google Agenda, Gmail, Spotify e Trello.

Cada uma abre uma janela com o passo a passo, um botao que abre a pagina certa, o campo para colar e um teste na hora.
So salva no jarvis_config.json depois que o teste passar. Usado no primeiro uso (jarvis_setup) e nos Ajustes da ilha.

Teste offline: python jarvis_conexoes.py --autoteste
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

import jarvis_rede

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "jarvis_config.json")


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


def _google():
    import jarvis_google
    return jarvis_google


def conectado(tipo: str, cfg: dict | None = None) -> bool:
    c = _ler() if cfg is None else cfg
    if tipo == "todoist":
        return bool(str(c.get("todoist_token", "")).strip() or str(c.get("todoist_ics", "")).strip())
    if tipo == "agenda":
        return bool(str(c.get("agenda_ics", "")).strip()) or _google().tem_agenda(c)
    if tipo == "gmail":
        return bool(c.get("gmail_user") and (c.get("gmail_senha") or c.get("gmail_refresh")))
    if tipo == "google":
        return _google().conectado(c)
    if tipo == "trello":
        return bool(c.get("trello_key") and c.get("trello_token"))
    if tipo == "spotify":
        return bool(str(c.get("spotify_client_id", "")).strip()) and os.path.exists(os.path.join(PASTA, ".spotify_cache"))
    if tipo == "whatsapp":
        return bool(c.get("waha_ativo") and c.get("waha_chave"))
    return False


# ------------------------------------------------------------------ testes (sem interface)
def _baixar(url: str, cab: dict | None = None, tempo: float = 15.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis", **(cab or {})})
    with urllib.request.urlopen(req, timeout=tempo) as r:
        return r.read()


def testar_todoist(valor: str, baixar=_baixar):
    """(ok, mensagem, dados para salvar). Aceita o token da API ou o link iCal do Todoist."""
    valor = valor.strip().strip("\"'")
    if not valor:
        return False, "Cole o token do Todoist.", {}
    if valor.startswith("https://") and "ical" in valor.lower():
        try:
            txt = baixar(valor).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            return False, f"Não consegui abrir esse link ({str(e)[:60]}).", {}
        if "BEGIN:VCALENDAR" not in txt:
            return False, "Esse link não parece o calendário do Todoist.", {}
        return True, "Conectado (só leitura das tarefas com data).", {"todoist_ics": valor}
    if len(valor) < 20 or " " in valor:
        return False, "Isso não parece o token (é uma sequência longa de letras e números).", {}
    url = "https://api.todoist.com/api/v1/tasks/filter?" + urllib.parse.urlencode({"query": "today | overdue", "limit": 50})
    try:
        d = json.loads(baixar(url, {"Authorization": "Bearer " + valor}).decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return False, f"O Todoist recusou o token (erro {e.code}). Confira se copiou ele inteiro.", {}
    except Exception as e:  # noqa: BLE001
        return False, f"Não consegui falar com o Todoist ({str(e)[:60]}).", {}
    n = len(d.get("results", [])) if isinstance(d, dict) else len(d or [])
    return True, f"Conectado! Você tem {n} tarefa(s) para hoje ou atrasada(s).", {"todoist_token": valor}


def testar_agenda(url: str, baixar=_baixar):
    url = url.strip().strip("\"'")
    if not url.startswith("https://") or ".ics" not in url:
        return False, "Isso não parece o endereço iCal (começa com https:// e termina em .ics).", {}
    try:
        txt = baixar(url).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        dica = " Use o endereço SECRETO, não o público." if "/public/" in url else ""
        return False, f"O Google recusou o endereço (erro {e.code}).{dica}", {}
    except Exception as e:  # noqa: BLE001
        return False, f"Não consegui abrir o endereço ({str(e)[:60]}).", {}
    if "BEGIN:VCALENDAR" not in txt:
        return False, "Esse endereço não devolveu uma agenda.", {}
    n = txt.count("BEGIN:VEVENT")
    return True, f"Agenda conectada ({n} evento(s) encontrados).", {"agenda_ics": url}


def testar_gmail(usuario: str, senha: str, entrar=None):
    usuario, senha = usuario.strip(), senha.strip().replace(" ", "")
    if "@" not in usuario:
        return False, "Digite o seu endereço do Gmail.", {}
    if len(senha) != 16:
        return False, "A senha de app tem 16 letras (não é a sua senha normal).", {}
    if entrar is None:
        def entrar(u, s):
            import imaplib
            m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=25)
            m.login(u, s)
            m.select("INBOX", readonly=True)
            _t, d = m.search(None, "UNSEEN")
            m.logout()
            return len((d[0] or b"").split())
    try:
        n = entrar(usuario, senha)
    except Exception as e:  # noqa: BLE001
        if "AUTHENTICATIONFAILED" in str(e).upper() or "credentials" in str(e).lower() or type(e).__name__ == "error":
            return False, "O Gmail recusou. Confira se é a senha de APP (16 letras), não a senha normal.", {}
        return False, f"Não consegui falar com o Gmail ({str(e)[:60]}).", {}
    return True, f"Conectado! Você tem {n} e-mail(s) não lido(s).", {"gmail_user": usuario, "gmail_senha": senha}


SPOTIFY_REDIRECT = "http://127.0.0.1:8888/callback"
SPOTIFY_ESCOPO = ("user-modify-playback-state user-read-playback-state user-read-currently-playing "
                  "playlist-read-private playlist-read-collaborative user-library-read")


def testar_spotify(cid: str, autorizar=None):
    """Confere o Client ID e abre o navegador para a pessoa autorizar (espera ate 3 minutos)."""
    import re
    cid = re.sub(r"\s+", "", cid.strip().strip("\"'"))
    if not re.fullmatch(r"[0-9a-fA-F]{32}", cid):
        return False, "O Client ID tem 32 letras e números. Use o botão de copiar do painel do Spotify.", {}
    if autorizar is None:
        def autorizar(c):
            import spotipy
            from spotipy.oauth2 import SpotifyPKCE
            cache = os.path.join(PASTA, ".spotify_cache")
            try:
                os.remove(cache)
            except OSError:
                pass
            auth = SpotifyPKCE(client_id=c, redirect_uri=SPOTIFY_REDIRECT, scope=SPOTIFY_ESCOPO,
                               cache_path=cache, open_browser=True)
            auth.get_access_token()
            return spotipy.Spotify(auth_manager=auth).current_user().get("display_name") or "sua conta"
    try:
        nome = autorizar(cid)
    except Exception as e:  # noqa: BLE001
        txt = str(e)
        if "INVALID_CLIENT" in txt.upper() or "redirect" in txt.lower():
            return False, "O Spotify recusou. Confira o Client ID e se o endereço de retorno foi colado certinho no app.", {}
        return False, f"Não deu para autorizar ({txt[:70]}).", {}
    return True, f"Conectado ao Spotify como {nome}!", {"spotify_client_id": cid}


def trello_link_token(chave: str) -> str:
    return "https://trello.com/1/authorize?" + urllib.parse.urlencode({
        "expiration": "never", "name": "Jarvis", "scope": "read,write", "response_type": "token", "key": chave.strip()})


def testar_trello(chave: str, token: str, baixar=_baixar):
    chave, token = chave.strip().strip("\"'"), token.strip().strip("\"'")
    if len(chave) < 20:
        return False, "Cole a API key (passo 1).", {}
    if len(token) < 30:
        return False, "Clique em Gerar o token, autorize e cole o token que aparecer.", {}
    q = urllib.parse.urlencode({"key": chave, "token": token})
    try:
        eu = json.loads(baixar(f"https://api.trello.com/1/members/me?fields=fullName&{q}").decode("utf-8"))
        quadros = json.loads(baixar(f"https://api.trello.com/1/members/me/boards?filter=open&fields=name&{q}").decode("utf-8"))
    except urllib.error.HTTPError as e:
        return False, f"O Trello recusou (erro {e.code}). Confira a API key e o token.", {}
    except Exception as e:  # noqa: BLE001
        return False, f"Não consegui falar com o Trello ({str(e)[:60]}).", {}
    if not quadros:
        return False, "Conectou, mas você não tem nenhum quadro aberto no Trello.", {}
    nomes = ", ".join(b["name"] for b in quadros[:4]) + ("…" if len(quadros) > 4 else "")
    return (True, f"Conectado como {eu.get('fullName', 'você')}. Quadros: {nomes}. Cartões novos vão para: {quadros[0]['name']}.",
            {"trello_key": chave, "trello_token": token, "trello_quadros": [b["id"] for b in quadros], "trello_padrao": quadros[0]["id"]})


# ------------------------------------------------------------------ cerebro (IA): sem ele o Jarvis nao responde nada
CEREBROS = {
    "gemini": {"nome": "Gemini", "chave": "gemini_api_key", "prefixo": ("AIza", "AQ."), "url": "https://aistudio.google.com/apikey"},
    "openai": {"nome": "ChatGPT", "chave": "openai_api_key", "prefixo": ("sk-",), "url": "https://platform.openai.com/api-keys"},
    "claude": {"nome": "Claude", "chave": "anthropic_api_key", "prefixo": ("sk-ant-",),
               "url": "https://console.anthropic.com/settings/keys"},
    "groq": {"nome": "Groq", "chave": "groq_api_key", "prefixo": ("gsk_",), "url": "https://console.groq.com/keys"},
}
MODELO_LOCAL = "gemma4:e4b"              # o mesmo MODELO_LLM do jarvis_voz
MODELO_CLAUDE = "claude-haiku-5-5"       # o mesmo MODELO_CLAUDE_PADRAO do jarvis_voz


def _postar(url: str, corpo: dict, cab: dict | None = None, tempo: float = 30.0) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"),
                                 headers={"User-Agent": "Jarvis", "Content-Type": "application/json", **(cab or {})})
    with urllib.request.urlopen(req, timeout=tempo) as r:
        return r.read()


def _versao(txt: str) -> tuple:
    try:
        return tuple(int(x) for x in txt.split("."))
    except ValueError:
        return (0,)


def testar_cerebro(prov: str, chave: str, baixar=_baixar, postar=_postar):
    """Testa a chave de verdade: pede uma resposta curtinha (assim pega chave errada E conta sem saldo ou cota).

    Leve de proposito (so urllib): roda no primeiro uso, antes do download grande. Devolve (ok, mensagem, dados).
    """
    import re
    info = CEREBROS.get(prov)
    chave = (chave or "").strip().strip("\"'")
    if not info:
        return False, "Escolha um cérebro.", {}
    nome = info["nome"]
    if not chave:
        return False, f"Cole a chave do {nome}. Sem cérebro, eu não consigo responder.", {}
    if not chave.startswith(info["prefixo"]) or len(chave) < 20:
        return False, f"Essa chave não parece do {nome} (começa com {' ou '.join(info['prefixo'])}…). Copie inteira.", {}
    pergunta = "Responda apenas: ok"
    modelo = ""
    try:
        if prov == "gemini":
            cab = {"x-goog-api-key": chave}
            d = json.loads(baixar("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", cab).decode("utf-8"))
            cand = []
            for m in d.get("models", []):
                mm = re.match(r"^models/gemini-(\d+(?:\.\d+)?)-flash$", m.get("name", ""))
                if mm and "generateContent" in m.get("supportedGenerationMethods", []):
                    cand.append((_versao(mm.group(1)), "gemini-" + mm.group(1) + "-flash"))
            modelo = max(cand)[1] if cand else "gemini-flash-latest"
            postar(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                   {"contents": [{"role": "user", "parts": [{"text": pergunta}]}], "generationConfig": {"maxOutputTokens": 64}}, cab)
        elif prov == "groq":
            cab = {"Authorization": "Bearer " + chave}
            d = json.loads(baixar("https://api.groq.com/openai/v1/models", cab).decode("utf-8"))
            ids = [m.get("id", "") for m in d.get("data", [])]
            modelo = next((m for m in ("llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama-3.1-8b-instant") if m in ids),
                          "llama-3.3-70b-versatile")
            postar("https://api.groq.com/openai/v1/chat/completions",
                   {"model": modelo, "messages": [{"role": "user", "content": pergunta}], "max_tokens": 64}, cab)
        elif prov == "openai":
            cab = {"Authorization": "Bearer " + chave}
            d = json.loads(baixar("https://api.openai.com/v1/models", cab).decode("utf-8"))
            cand = []
            for m in d.get("data", []):
                mm = re.match(r"^gpt-(\d+(?:\.\d+)?)-mini$", m.get("id", ""))
                if mm:
                    cand.append((_versao(mm.group(1)), m["id"]))
            modelo = max(cand)[1] if cand else "gpt-4o-mini"
            postar("https://api.openai.com/v1/chat/completions",
                   {"model": modelo, "messages": [{"role": "user", "content": pergunta}], "max_completion_tokens": 64}, cab)
        else:
            postar("https://api.anthropic.com/v1/messages",
                   {"model": MODELO_CLAUDE, "max_tokens": 16, "messages": [{"role": "user", "content": pergunta}]},
                   {"x-api-key": chave, "anthropic-version": "2023-06-01"})
    except urllib.error.HTTPError as e:
        detalhe = ""
        try:
            corpo = json.loads(e.read().decode("utf-8", "replace"))
            err = corpo.get("error")
            detalhe = (err.get("message", "") if isinstance(err, dict) else str(err or "")).lower()
        except Exception:  # noqa: BLE001
            pass
        if e.code == 429 or any(p in detalhe for p in ("quota", "billing", "credit", "balance", "exceeded")):
            return False, f"A chave é válida, mas a conta do {nome} está sem saldo ou cota. Veja o plano na página da chave.", {}
        if e.code in (400, 401, 403):
            return False, f"O {nome} recusou a chave. Confira se copiou inteira e se ela está ativa.", {}
        return False, f"O {nome} respondeu com erro ({e.code}). Tente de novo em instantes.", {}
    except Exception as e:  # noqa: BLE001
        if jarvis_rede.erro_certificado(e):
            print(f"[rede] certificado recusado ({nome}):", e)
            return False, jarvis_rede.aviso_certificado("o " + nome), {}
        return False, f"Não consegui falar com o {nome}. Confira a internet. ({str(e)[:50]})", {}
    dados = {info["chave"]: chave, "cerebro": prov}
    if modelo:
        dados["modelo_" + prov] = modelo
    return True, f"Chave do {nome} conectada.", dados


OLLAMA_PORTATIL = os.path.join(PASTA, "ollama", "ollama.exe")     # versao sem instalar, dentro da pasta do Jarvis
OLLAMA_ZIP_URL = "https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip"
# modelos do portatil tambem ficam na pasta do Jarvis: desinstalar o Jarvis devolve os ~10 GB do Gemma
OLLAMA_MODELOS_PORTATIL = os.path.join(PASTA, "ollama", "models")


def ollama_exe() -> str:
    """O Ollama ja instalado no PC (se a pessoa tiver) ou o portatil do Jarvis."""
    import shutil
    c = shutil.which("ollama")
    if c:
        return c
    for cand in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"), OLLAMA_PORTATIL):
        if os.path.exists(cand):
            return cand
    return ""


# Cerebro no PC baixado pela Central (fora do primeiro uso): msg = andamento ("" = parado), ok = resultado
LOCAL_ESTADO = {"msg": "", "ok": None}
_LOCAL_TRAVA = threading.Lock()


def _baixar_ollama_portatil(progresso) -> bool:
    """Baixa o zip oficial do Ollama (~1,8 GB) e extrai em <Jarvis>/ollama. Nada vai para Programas, nem bandeja,
    nem inicio com o Windows: o Jarvis liga o "ollama serve" so quando o cerebro local e usado."""
    import zipfile
    destino = os.path.dirname(OLLAMA_PORTATIL)
    arq = destino + ".zip.parcial"
    try:
        req = urllib.request.Request(OLLAMA_ZIP_URL, headers={"User-Agent": "jarvis-desktop"})
        with urllib.request.urlopen(req, timeout=60) as r, open(arq, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            feito = 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                feito += len(b)
                if total:
                    progresso(f"Baixando o Ollama… {feito * 100 // total}% de {total // 2**20} MB")
        progresso("Extraindo o Ollama…")
        with zipfile.ZipFile(arq) as z:
            base = os.path.realpath(destino)
            for n in z.namelist():
                if not os.path.realpath(os.path.join(destino, n)).startswith(base + os.sep):
                    raise RuntimeError("arquivo inesperado no zip: " + n)
            z.extractall(destino)
        return os.path.exists(OLLAMA_PORTATIL)
    except Exception as e:  # noqa: BLE001
        print("Ollama portatil:", str(e)[:160])
        return False
    finally:
        try:
            os.remove(arq)
        except OSError:
            pass


def _ollama_vivo() -> bool:
    try:
        _baixar("http://127.0.0.1:11434/api/version", tempo=2.0)
        return True
    except Exception:  # noqa: BLE001
        return False


def _ligar_ollama(exe: str) -> bool:
    import subprocess
    if _ollama_vivo():
        return True
    env = {**os.environ, "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NUM_PARALLEL": "1"}
    if os.path.normcase(exe) == os.path.normcase(OLLAMA_PORTATIL):
        env["OLLAMA_MODELS"] = OLLAMA_MODELOS_PORTATIL
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env,
                     creationflags=0x08000000 | 0x00000200 | 0x00004000)
    fim = time.time() + 40
    while time.time() < fim:
        if _ollama_vivo():
            return True
        time.sleep(1)
    return False


def _puxar_modelo(progresso, modelo: str = MODELO_LOCAL) -> bool:
    """POST /api/pull com andamento (o Ollama manda uma linha JSON por passo)."""
    req = urllib.request.Request("http://127.0.0.1:11434/api/pull", data=json.dumps({"model": modelo}).encode("utf-8"),
                                 headers={"content-type": "application/json"})
    ok = False
    with urllib.request.urlopen(req, timeout=120) as r:
        for linha in r:
            try:
                d = json.loads(linha.decode("utf-8"))
            except ValueError:
                continue
            if d.get("error"):
                raise RuntimeError(d["error"])
            tot, feito = d.get("total") or 0, d.get("completed") or 0
            if tot:
                progresso(f"Baixando o Gemma… {feito * 100 // tot}% de {tot // 2**20} MB")
            if d.get("status") == "success":
                ok = True
    return ok


def preparar_local_fundo(ao_terminar=None) -> None:
    """Cerebro no PC sob demanda: Ollama portatil (se nao houver um no PC) + Gemma, em segundo plano.
    LOCAL_ESTADO["msg"] mostra o andamento; ao_terminar(ok) roda no fim."""
    def progresso(txt):
        LOCAL_ESTADO["msg"] = txt

    def run():
        if not _LOCAL_TRAVA.acquire(blocking=False):
            return
        ok = False
        try:
            LOCAL_ESTADO.update(msg="Preparando o cérebro no PC…", ok=None)
            exe = ollama_exe()
            if not exe:
                if not _baixar_ollama_portatil(progresso):
                    LOCAL_ESTADO["msg"] = "Não consegui baixar o Ollama. Confira a internet e tente de novo."
                    return
                exe = OLLAMA_PORTATIL
            progresso("Ligando o Ollama…")
            if not _ligar_ollama(exe):
                LOCAL_ESTADO["msg"] = "O Ollama não ligou. Tente de novo."
                return
            ok = ollama_pronto() or _puxar_modelo(progresso)
            LOCAL_ESTADO["msg"] = "" if ok else "O Gemma não terminou de baixar. Tente de novo."
        except Exception as e:  # noqa: BLE001
            LOCAL_ESTADO["msg"] = f"O cérebro no PC falhou: {str(e)[:80]}"
        finally:
            LOCAL_ESTADO["ok"] = ok
            _LOCAL_TRAVA.release()
            if ao_terminar:
                try:
                    ao_terminar(ok)
                except Exception:  # noqa: BLE001
                    pass
    threading.Thread(target=run, daemon=True).start()


def ollama_pronto(modelo: str = MODELO_LOCAL) -> bool:
    """O cerebro local esta instalado: Ollama + o modelo baixado (confere o arquivo; nao precisa do Ollama ligado)."""
    if not ollama_exe():
        return False
    nome, _, tag = modelo.partition(":")
    base = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
    if ollama_exe() == OLLAMA_PORTATIL:
        base = OLLAMA_MODELOS_PORTATIL
    if os.path.isfile(os.path.join(base, "manifests", "registry.ollama.ai", "library", nome, tag or "latest")):
        return True
    try:                                  # pasta de modelos fora do padrao: pergunta ao Ollama, se ele estiver ligado
        d = json.loads(_baixar("http://127.0.0.1:11434/api/tags", tempo=2.0).decode("utf-8"))
        return any(str(m.get("name", "")).startswith(nome) for m in d.get("models", []))
    except Exception:  # noqa: BLE001
        return False


def cerebro_pronto(cfg: dict | None = None) -> bool:
    """O Jarvis tem algum cerebro para responder? A chave do cerebro escolhido na nuvem, ou o Gemma local instalado.

    Segue o jarvis_voz.cerebro_atual: nuvem sem chave cai para o local; sem escolha salva, chave da Anthropic = Claude.
    """
    c = _ler() if cfg is None else cfg
    cer = str(c.get("cerebro") or "")
    # IA do Jarvis (sem chave): vale para quem entrou na conta do Jarvis
    if c.get("ia_jarvis", True) is not False and (cer == "jarvis" or not c.get("ia_jarvis_escolha")):
        try:
            import jarvis_conta
            if jarvis_conta.logado():
                return True
        except Exception:  # noqa: BLE001
            pass
    if cer == "auto":                     # Automatico gratis: basta uma das chaves gratis (Groq ou Gemini)
        if any(str(c.get(CEREBROS[p]["chave"], "")).strip() for p in ("groq", "gemini")):
            return True
    campo = (CEREBROS.get(cer) or {}).get("chave") or ("groq_api_key" if cer == "groq" else "")
    if campo and str(c.get(campo, "")).strip():
        return True
    if cer in ("", "claude") and (str(c.get("anthropic_api_key", "")).strip() or os.environ.get("ANTHROPIC_API_KEY", "").strip()):
        return True
    return ollama_pronto()


FERRAMENTAS = {
    "todoist": {
        "nome": "Todoist", "desc": "Ver, criar e concluir tarefas",
        "passos": ["Clique em Abrir o Todoist (abre as Integrações).", "Na aba Desenvolvedor, copie o Token da API.",
                   "Cole aqui embaixo e clique em Conectar."],
        "url": "https://app.todoist.com/app/settings/integrations/developer",
        "campos": [("Token da API", True)], "teste": lambda v: testar_todoist(v[0]),
    },
    "agenda": {
        "nome": "Google Agenda", "desc": "Compromissos de hoje e amanhã",
        "passos": ["Clique em Abrir o Google Agenda (abre as configurações).",
                   "À esquerda, em 'Configurações das minhas agendas', clique na sua agenda.",
                   "Em 'Integrar agenda', copie o 'Endereço secreto no formato iCal' e cole aqui."],
        "url": "https://calendar.google.com/calendar/r/settings",
        "campos": [("Endereço secreto no formato iCal", False)], "teste": lambda v: testar_agenda(v[0]),
    },
    "gmail": {
        "nome": "Gmail", "desc": "Avisar e ler e-mails novos",
        "passos": ["A verificação em duas etapas da sua conta Google precisa estar ligada.",
                   "Clique em Abrir o Google e crie uma senha de app com o nome Jarvis.",
                   "Cole o seu Gmail e a senha de 16 letras aqui."],
        "url": "https://myaccount.google.com/apppasswords",
        "campos": [("Seu Gmail", False), ("Senha de app (16 letras)", True)], "teste": lambda v: testar_gmail(v[0], v[1]),
    },
    "spotify": {
        "nome": "Spotify", "desc": "Tocar músicas e playlists",
        "passos": ["Clique em Abrir o Spotify, entre com sua conta e clique em Create app (nome: Jarvis).",
                   "Em Redirect URIs, cole o endereço de retorno (botão Copiar abaixo), marque Web API e salve.",
                   "Abra o app criado, copie o Client ID, cole aqui e clique em Conectar: o navegador abre para você autorizar."],
        "url": "https://developer.spotify.com/dashboard",
        "copiar": ("Copiar o endereço de retorno", SPOTIFY_REDIRECT),
        "campos": [("Client ID", False)], "teste": lambda v: testar_spotify(v[0]),
    },
    "trello": {
        "nome": "Trello", "desc": "Cartões com prazo, nos seus quadros",
        "passos": ["Clique em Abrir o Trello, crie uma Power-Up chamada Jarvis (qualquer área de trabalho) e abra 'Chave de API'.",
                   "Gere a chave, copie a API key e cole no primeiro campo.",
                   "Clique em Gerar o token, clique em Permitir e cole o token no segundo campo."],
        "url": "https://trello.com/power-ups/admin",
        "link_campo": ("Gerar o token", trello_link_token),
        "campos": [("API key", False), ("Token", True)], "teste": lambda v: testar_trello(v[0], v[1]),
    },
}


# ------------------------------------------------------------------ janela
def dialogo(tipo: str, pai=None, escuro: bool = False, manual: bool = False) -> bool:
    """Abre a janela de conexao. True se conectou (e salvou).
    Agenda e Gmail abrem o "Conectar com Google" (um clique); manual=True abre o jeito antigo (iCal / senha de app)."""
    if tipo == "google" and not _google().disponivel():
        tipo, manual = "agenda", True
    if tipo in ("google", "agenda", "gmail") and not manual and _google().disponivel():
        volta = None if tipo == "google" else (lambda: dialogo(tipo, pai, escuro, manual=True))
        return _google().dialogo(pai, escuro=escuro, manual=volta)
    if tipo == "todoist" and not manual:          # um clique (OAuth do Todoist), se o app do Jarvis estiver registrado
        try:
            import jarvis_todoist
            if jarvis_todoist.disponivel():
                return jarvis_todoist.dialogo(pai, escuro=escuro, manual=lambda: dialogo("todoist", pai, escuro, manual=True))
        except ImportError:
            pass
    if tipo == "whatsapp":                      # WAHA: janela propria (Docker + QR), em jarvis_waha.py
        import jarvis_waha
        return jarvis_waha.dialogo(pai, escuro=escuro)
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)

    QApplication.instance() or QApplication(sys.argv)
    f = FERRAMENTAS[tipo]
    d = QDialog(pai)
    d.setWindowTitle(f"Conectar {f['nome']}")
    d.setMinimumWidth(500)
    fundo, texto, sutil, borda, campo = (("#171A22", "#F2F4F8", "#A4ABBE", "#2C3142", "#1F2330") if escuro
                                         else ("#FAFAF8", "#121712", "#5E635A", "#DCDDD6", "#FFFFFF"))
    d.setStyleSheet(
        f"QDialog{{background:{fundo};}} QLabel{{color:{texto};background:transparent;}} QLabel#sutil{{color:{sutil};}}"
        f"QLabel#ok{{color:#4E7A12;}} QLabel#erro{{color:#C0392B;}}"
        f"QLineEdit{{background:{campo};border:1px solid {borda};border-radius:9px;padding:0 12px;min-height:40px;color:{texto};}}"
        "QLineEdit:focus{border:1px solid #729224;}"
        "QPushButton{border-radius:9px;min-height:40px;padding:0 18px;font-weight:600;}"
        "QPushButton#prim{background:#C5F832;color:#111812;border:none;}"
        "QPushButton#prim:disabled{background:#DFE1DC;color:#7E837A;}"
        f"QPushButton#sec{{background:transparent;color:{texto};border:1px solid {borda};}}")
    v = QVBoxLayout(d)
    v.setContentsMargins(26, 22, 26, 22)
    v.setSpacing(8)
    t = QLabel(f"Conectar {f['nome']}")
    ft = QFont()
    ft.setFamilies(["Manrope", "Segoe UI", "Arial"])
    ft.setPointSizeF(15)
    ft.setBold(True)
    t.setFont(ft)
    v.addWidget(t)
    for i, passo in enumerate(f["passos"], 1):
        l = QLabel(f"{i}.  {passo}")
        l.setObjectName("sutil")
        l.setWordWrap(True)
        v.addWidget(l)
    abrir = QPushButton(f"Abrir o {f['nome'].split()[0] if tipo != 'agenda' else 'Google Agenda'}  ↗")
    abrir.setObjectName("sec")
    abrir.setCursor(Qt.PointingHandCursor)
    abrir.clicked.connect(lambda: webbrowser.open(f["url"]))
    h0 = QHBoxLayout()
    h0.addWidget(abrir)
    if f.get("copiar"):
        rot, txt_c = f["copiar"]
        cop = QPushButton(rot)
        cop.setObjectName("sec")
        cop.setCursor(Qt.PointingHandCursor)

        def copiar():
            QApplication.clipboard().setText(txt_c)
            cop.setText("Copiado \u2713")
        cop.clicked.connect(copiar)
        h0.addWidget(cop)
    h0.addStretch(1)
    v.addSpacing(4)
    v.addLayout(h0)
    v.addSpacing(6)
    entradas = []
    atual = _ler()
    for rotulo, segredo in f["campos"]:
        r = QLabel(rotulo)
        v.addWidget(r)
        e = QLineEdit()
        if segredo:
            e.setEchoMode(QLineEdit.Password)
        if tipo == "gmail" and not segredo:
            e.setText(str(atual.get("gmail_user", "")))
        v.addWidget(e)
        entradas.append(e)
    st = QLabel("")
    st.setWordWrap(True)
    if f.get("link_campo"):
        rot_l, fazer = f["link_campo"]
        gl = QPushButton(rot_l + "  \u2197")
        gl.setObjectName("sec")
        gl.setCursor(Qt.PointingHandCursor)

        def gerar():
            if len(entradas[0].text().strip()) < 20:
                st.setObjectName("erro")
                st.setStyleSheet("")
                st.setText("Cole a API key primeiro.")
                return
            webbrowser.open(fazer(entradas[0].text()))
        gl.clicked.connect(gerar)
        hl = QHBoxLayout()
        hl.addWidget(gl)
        hl.addStretch(1)
        v.insertLayout(v.count() - 2, hl)       # entre a API key e o token
    v.addWidget(st)
    h = QHBoxLayout()
    h.addStretch(1)
    cancelar = QPushButton("Agora não")
    cancelar.setObjectName("sec")
    cancelar.clicked.connect(d.reject)
    conectar = QPushButton("Conectar")
    conectar.setObjectName("prim")
    conectar.setDefault(True)
    h.addWidget(cancelar)
    h.addWidget(conectar)
    v.addSpacing(6)
    v.addLayout(h)
    res = {"fim": None}

    def checar():
        if res["fim"] is None:
            return
        ok, msg, dados = res["fim"]
        res["fim"] = None
        timer.stop()
        conectar.setEnabled(True)
        conectar.setText("Conectar")
        st.setObjectName("ok" if ok else "erro")
        st.setStyleSheet("")
        st.setText(msg)
        if ok:
            _gravar(dados, ("todoist_ics",) if "todoist_token" in dados else ())
            conectar.setText("Pronto")
            conectar.clicked.disconnect()
            conectar.clicked.connect(d.accept)
    timer = QTimer(d)
    timer.timeout.connect(checar)

    def tentar():
        valores = [e.text() for e in entradas]
        conectar.setEnabled(False)
        conectar.setText("Testando…")
        st.setObjectName("sutil")
        st.setStyleSheet("")
        st.setText("Autorize no navegador que abriu…" if tipo == "spotify" else "Testando a conexão…")

        def run():
            try:
                res["fim"] = f["teste"](valores)
            except Exception as e:  # noqa: BLE001
                res["fim"] = (False, f"Algo deu errado: {str(e)[:80]}", {})
        threading.Thread(target=run, daemon=True).start()
        timer.start(120)
    conectar.clicked.connect(tentar)
    return d.exec() == QDialog.Accepted


def _autoteste() -> None:
    import tempfile
    global ARQ_CONFIG
    ARQ_CONFIG = os.path.join(tempfile.mkdtemp(), "c.json")
    _gravar({"usuario_nome": "Teste"})

    def falso(resp):
        def b(url, cab=None, tempo=15):
            if isinstance(resp, Exception):
                raise resp
            return resp
        return b
    ok, msg, dados = testar_todoist("x" * 40, baixar=falso(b'{"results":[{"id":1},{"id":2}]}'))
    assert ok and "2 tarefa" in msg and dados == {"todoist_token": "x" * 40}, msg
    erro = urllib.error.HTTPError("u", 401, "no", {}, None)
    assert testar_todoist("y" * 40, baixar=falso(erro))[0] is False
    assert testar_todoist("curto")[0] is False
    assert testar_todoist("https://todoist.com/ical/abc", baixar=falso(b"BEGIN:VCALENDAR\nEND:VCALENDAR"))[2] == {"todoist_ics": "https://todoist.com/ical/abc"}
    ok, msg, dados = testar_agenda("https://calendar.google.com/calendar/ical/x/private-1/basic.ics",
                                   baixar=falso(b"BEGIN:VCALENDAR\nBEGIN:VEVENT\nEND:VEVENT\nEND:VCALENDAR"))
    assert ok and "1 evento" in msg and "agenda_ics" in dados
    assert testar_agenda("http://nada")[0] is False
    ok, msg, dados = testar_gmail("eu@gmail.com", "abcd efgh ijkl mnop", entrar=lambda u, s: 3)
    assert ok and dados["gmail_senha"] == "abcdefghijklmnop" and "3 e-mail" in msg
    assert testar_gmail("eu@gmail.com", "curta")[0] is False
    def trello_falso(url, cab=None, tempo=15):
        return b'{"fullName":"Heitor"}' if "/members/me?" in url else b'[{"id":"q1","name":"Jarvis"},{"id":"q2","name":"Casa"}]'
    ok, msg, dados = testar_trello("k" * 32, "t" * 64, baixar=trello_falso)
    assert ok and dados["trello_quadros"] == ["q1", "q2"] and dados["trello_padrao"] == "q1" and "Heitor" in msg, msg
    assert testar_trello("k" * 32, "")[0] is False and "key=" + "k" * 32 in trello_link_token("k" * 32)
    ok, msg, dados = testar_spotify("a" * 32, autorizar=lambda c: "Heitor")
    assert ok and dados == {"spotify_client_id": "a" * 32} and "Heitor" in msg
    assert testar_spotify("123")[0] is False
    _gravar({"todoist_token": "z" * 40}, ("todoist_ics",))
    assert conectado("todoist") and not conectado("agenda") and _ler()["usuario_nome"] == "Teste"

    # cerebro: testa de verdade (lista modelos + resposta curtinha); sem chave ou chave ruim nao passa
    pedidos = []
    modelos_g = json.dumps({"models": [
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.1-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.1-pro", "supportedGenerationMethods": ["generateContent"]}]}).encode()

    def postou(url, corpo, cab=None, tempo=30):
        pedidos.append((url, corpo, cab))
        return b"{}"
    ok, msg, dados = testar_cerebro("gemini", " AIza" + "x" * 35 + " ", baixar=falso(modelos_g), postar=postou)
    assert ok and dados == {"gemini_api_key": "AIza" + "x" * 35, "cerebro": "gemini", "modelo_gemini": "gemini-3.1-flash"}, dados
    assert pedidos[-1][0].endswith("/gemini-3.1-flash:generateContent") and pedidos[-1][2]["x-goog-api-key"].startswith("AIza")
    ok, msg, dados = testar_cerebro("openai", "sk-" + "y" * 40, baixar=falso(b'{"data":[{"id":"gpt-5-mini"},{"id":"gpt-4o-mini"}]}'),
                                    postar=postou)
    assert ok and dados["modelo_openai"] == "gpt-5-mini" and pedidos[-1][1]["model"] == "gpt-5-mini"
    ok, msg, dados = testar_cerebro("claude", "sk-ant-" + "z" * 40, postar=postou)
    assert ok and dados == {"anthropic_api_key": "sk-ant-" + "z" * 40, "cerebro": "claude"} and pedidos[-1][2]["anthropic-version"]
    assert testar_cerebro("gemini", "")[0] is False and "Cole a chave do Gemini" in testar_cerebro("gemini", "")[1]
    assert "não parece do ChatGPT" in testar_cerebro("openai", "AIza" + "x" * 35)[1]
    import io

    def recusa(codigo, texto):
        def p(url, corpo, cab=None, tempo=30):
            raise urllib.error.HTTPError(url, codigo, "x", {}, io.BytesIO(json.dumps({"error": {"message": texto}}).encode()))
        return p
    assert "sem saldo ou cota" in testar_cerebro("claude", "sk-ant-" + "z" * 40, postar=recusa(400, "Your credit balance is too low"))[1]
    assert "recusou a chave" in testar_cerebro("claude", "sk-ant-" + "z" * 40, postar=recusa(401, "invalid x-api-key"))[1]
    assert "sem saldo ou cota" in testar_cerebro("gemini", "AIza" + "x" * 35, baixar=falso(modelos_g), postar=recusa(429, "rate"))[1]
    assert "Confira a internet" in testar_cerebro("gemini", "AIza" + "x" * 35, baixar=falso(urllib.error.URLError("sem rede")))[1]
    global ollama_pronto
    real = ollama_pronto
    try:
        ollama_pronto = lambda modelo=MODELO_LOCAL: False                      # noqa: E731
        assert cerebro_pronto({"cerebro": "gemini", "gemini_api_key": "AIza..."})
        assert not cerebro_pronto({"cerebro": "gemini"}), "nuvem sem chave e sem Ollama: sem cerebro (o caso do bug)"
        assert not cerebro_pronto({"cerebro": "local"})
        assert not cerebro_pronto({"cerebro": "gemini", "anthropic_api_key": "sk-ant-x"}), "chave de outro cerebro nao vale"
        assert cerebro_pronto({"anthropic_api_key": "sk-ant-x"}), "sem escolha + chave da Anthropic = Claude"
        ollama_pronto = lambda modelo=MODELO_LOCAL: True                       # noqa: E731
        assert cerebro_pronto({"cerebro": "local"}) and cerebro_pronto({"cerebro": "gemini"}), "nuvem sem chave cai para o local"
    finally:
        ollama_pronto = real
    print("autoteste OK: Todoist (token e iCal), Google Agenda, Gmail, Spotify, Trello, cérebro (Gemini, ChatGPT, Claude e local); "
          "so salva o que passou no teste e preserva o resto")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
    elif len(sys.argv) > 1 and sys.argv[1] in FERRAMENTAS:
        print("conectado" if dialogo(sys.argv[1]) else "cancelado")
