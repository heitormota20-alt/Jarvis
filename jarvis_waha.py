"""Jarvis: WhatsApp pelo WAHA (WhatsApp HTTP API, https://waha.devlike.pro), rodando neste PC dentro do Docker.

Feito para mensagens pontuais, nunca para disparo em massa. E mais confiavel que apertar teclas no WhatsApp Desktop:
nao rouba o foco, nao mexe na area de transferencia e funciona com o WhatsApp fechado. Se o WAHA estiver fora do ar
ou nao achar o contato, o jarvis_whatsapp volta a usar o WhatsApp Desktop, como antes.

Como roda: um container "jarvis-waha" (imagem devlikeapro/waha:gows, motor GOWS, sem navegador) aberto so para este PC
(127.0.0.1:3790), com chave de API aleatoria. A conexao com o celular fica no volume do Docker "jarvis-waha", entao o
QR so e lido uma vez. Config em jarvis_config.json: waha_ativo, waha_url, waha_chave, waha_sessao.

Conectar: Ajustes > WhatsApp > Conectar, ou jarvis --conectar-whatsapp.
Teste offline: python jarvis_waha.py --autoteste
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

URL_PADRAO = "http://127.0.0.1:3790"      # porta pouco usada (a 3000 costuma estar ocupada por outros programas)
SESSAO_PADRAO = "default"                  # o WAHA gratis (Core) trabalha com uma sessao so, a "default"
CONTAINER = "jarvis-waha"
VOLUME = "jarvis-waha"
IMAGEM = "devlikeapro/waha:gows"
# O Jarvis instala o Docker Desktop so para o usuario (sem administrador), em %LOCALAPPDATA%\Programs\DockerDesktop.
# Quem ja tinha o Docker instalado para todos fica em C:\Program Files\Docker\Docker.
PASTAS_DOCKER = (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "DockerDesktop"),
                 os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Docker", "Docker"))
URL_INSTALADOR_DOCKER = "https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe"
URL_TERMOS_DOCKER = "https://www.docker.com/legal/docker-subscription-service-agreement"
_SEM_JANELA = 0x08000000 if os.name == "nt" else 0       # CREATE_NO_WINDOW: sem piscar terminal


# ------------------------------------------------------------------ config
def _ler_arquivo() -> dict:
    import jarvis_conexoes
    return jarvis_conexoes._ler()


def config(cfg: dict | None = None) -> dict:
    c = _ler_arquivo() if cfg is None else cfg
    return {"ativo": bool(c.get("waha_ativo")), "url": str(c.get("waha_url") or URL_PADRAO).rstrip("/"),
            "chave": str(c.get("waha_chave") or ""), "sessao": str(c.get("waha_sessao") or SESSAO_PADRAO)}


def ativo(cfg: dict | None = None) -> bool:
    c = config(cfg)
    return c["ativo"] and bool(c["chave"])


# ------------------------------------------------------------------ API
class ErroWaha(Exception):
    """status: codigo HTTP; 0 = WAHA fora do ar; -1 = demorou demais (nao da para saber se fez)."""

    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status = status
        self.msg = msg


def _chamar(c: dict, metodo: str, caminho: str, corpo=None, consulta: dict | None = None, tempo: float = 6.0,
            bruto: bool = False):
    url = c["url"] + caminho + ("?" + urllib.parse.urlencode(consulta) if consulta else "")
    cab = {"X-Api-Key": c["chave"], "Accept": "image/png" if bruto else "application/json"}
    dados = None
    if corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        cab["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            conteudo = r.read()
    except urllib.error.HTTPError as e:
        detalhe = ""
        try:
            detalhe = json.loads(e.read().decode("utf-8", "replace")).get("message", "")
        except Exception:  # noqa: BLE001
            pass
        raise ErroWaha(e.code, str(detalhe or e.reason)[:120]) from None
    except urllib.error.URLError:
        # o urllib so embrulha em URLError o que falha ANTES da resposta (conectar/mandar o pedido): nada foi feito
        raise ErroWaha(0, "o WAHA está desligado") from None
    except TimeoutError:
        # pedido entregue, resposta nao veio: pode ter feito (ex.: a mensagem saiu)
        raise ErroWaha(-1, "o WAHA demorou para responder") from None
    except OSError:
        raise ErroWaha(-1, "a conexão com o WAHA caiu") from None
    if bruto:
        return conteudo
    return json.loads(conteudo.decode("utf-8")) if conteudo.strip() else {}


def status_sessao(c: dict) -> str:
    """WORKING, SCAN_QR_CODE, STARTING, STOPPED, FAILED... ou NAO_EXISTE."""
    try:
        return str(_chamar(c, "GET", f"/api/sessions/{c['sessao']}", tempo=4.0).get("status", ""))
    except ErroWaha as e:
        if e.status == 404:
            return "NAO_EXISTE"
        raise


_PRONTO = {"t": 0.0, "ok": False}


def pronto(c: dict) -> bool:
    """A sessao esta conectada (WORKING)? Guarda a resposta por 20 s para nao perguntar a cada mensagem."""
    if time.time() - _PRONTO["t"] < 20.0:
        return _PRONTO["ok"]
    try:
        ok = status_sessao(c) == "WORKING"
    except ErroWaha:
        ok = False
    _PRONTO.update({"t": time.time(), "ok": ok})
    return ok


def garantir_sessao(c: dict) -> str:
    """Cria ou liga a sessao, se preciso. Devolve o status atual."""
    st = status_sessao(c)
    if st == "NAO_EXISTE":
        _chamar(c, "POST", "/api/sessions", {"name": c["sessao"], "start": True})
        return "STARTING"
    if st == "STOPPED":
        _chamar(c, "POST", f"/api/sessions/{c['sessao']}/start")
    elif st == "FAILED":
        _chamar(c, "POST", f"/api/sessions/{c['sessao']}/restart")
    return st


def qr_png(c: dict) -> bytes:
    return _chamar(c, "GET", f"/api/{c['sessao']}/auth/qr", consulta={"format": "image"}, bruto=True)


def eu(c: dict) -> dict:
    try:
        return _chamar(c, "GET", f"/api/sessions/{c['sessao']}/me") or {}
    except ErroWaha:
        return {}


# ------------------------------------------------------------------ achar o contato
def _norm(s: str) -> str:
    s = "".join(ch for ch in unicodedata.normalize("NFD", s or "") if unicodedata.category(ch) != "Mn").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", s)).strip()


def escolher(lista: list, procurado: str):
    """(chat_id, nome) do primeiro da lista que bate com o nome pedido, ou None.

    lista: [(nome, chat_id)] com as conversas mais recentes primeiro. Vale o nome igual; senao, todas as palavras do
    pedido no comeco de palavras do nome ("ze" acha "Zé Angelo"). Na duvida fica a conversa mais recente.
    """
    q = _norm(procurado)
    if not q:
        return None
    candidatos = [(_norm(n), n, cid) for n, cid in lista if n and cid and not cid.endswith(("@newsletter", "@broadcast"))]
    for n, nome, cid in candidatos:
        if n == q:
            return cid, nome
    # "grupo da familia" acha "Família"; "meu chefe" acha "Chefe" (palavras de ligacao nao precisam estar no nome)
    enchimento = {"o", "a", "os", "as", "do", "da", "dos", "das", "de", "meu", "minha", "meus", "minhas", "grupo", "contato"}
    palavras = [p for p in q.split() if p not in enchimento] or q.split()
    for n, nome, cid in candidatos:
        pn = n.split()
        if all(any(w.startswith(p) for w in pn) for p in palavras):
            return cid, nome
    # por ultimo, dentro da palavra ("mae" acha "Mamãe"); o card mostra o nome achado antes de enviar
    if all(len(p) >= 3 for p in palavras):
        for n, nome, cid in candidatos:
            if all(p in n for p in palavras):
                return cid, nome
    return None


_AGENDA = {"t": 0.0, "lista": []}


def _agenda(c: dict) -> list:
    """[(nome, chat_id)]: conversas recentes e depois os contatos salvos. Atualiza no maximo a cada 10 min."""
    if _AGENDA["lista"] and time.time() - _AGENDA["t"] < 600:
        return _AGENDA["lista"]
    lista, vistos = [], set()
    try:
        for ch in _chamar(c, "GET", f"/api/{c['sessao']}/chats/overview", consulta={"limit": 300}, tempo=10.0) or []:
            cid = str(ch.get("id") or "")
            if cid and ch.get("name"):
                lista.append((str(ch["name"]), cid))
                vistos.add(cid)
    except ErroWaha:
        pass
    try:
        contatos = _chamar(c, "GET", "/api/contacts/all", consulta={"session": c["sessao"], "limit": 5000}, tempo=15.0) or []
        for ct in contatos:
            cid = str(ct.get("id") or "")
            if not cid or cid in vistos:
                continue
            nome = ct.get("name") or ct.get("pushname") or ""
            if nome:
                lista.append((str(nome), cid))
    except ErroWaha:
        pass
    if lista:
        _AGENDA.update({"t": time.time(), "lista": lista})
    return lista


_SEM_FOTO: dict = {}      # chat_id -> quando soubemos que nao tem foto (nao pergunta de novo por 6 h)


def foto(chat_id: str, cfg: dict | None = None) -> bytes | None:
    """Foto de perfil do contato (bytes JPG) ou None. Guarda no PC por 1 dia (pasta .fotos_zap, fora do git)."""
    if not chat_id:
        return None
    import hashlib
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".fotos_zap")
    arq = os.path.join(pasta, hashlib.sha1(chat_id.encode("utf-8")).hexdigest()[:16] + ".jpg")
    try:
        if time.time() - os.path.getmtime(arq) < 86400:
            with open(arq, "rb") as f:
                return f.read()
    except OSError:
        pass
    if time.time() - _SEM_FOTO.get(chat_id, 0.0) < 6 * 3600:
        return None
    c = config(cfg)
    if not ativo(cfg) or not pronto(c):
        return None
    try:
        r = _chamar(c, "GET", "/api/contacts/profile-picture", consulta={"contactId": chat_id, "session": c["sessao"]}, tempo=8.0)
        url = str((r or {}).get("profilePictureURL") or "")
        if not url.startswith("https://"):
            _SEM_FOTO[chat_id] = time.time()
            return None
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jarvis"}), timeout=8) as resp:  # noqa: S310
            dados = resp.read(2_000_000)
        if not dados:
            return None
        os.makedirs(pasta, exist_ok=True)
        with open(arq, "wb") as f:
            f.write(dados)
        return dados
    except Exception:  # noqa: BLE001
        return None


def resolver(contato: str, fone: str = "", cfg: dict | None = None):
    """(chat_id, nome) do contato pelo WAHA, ou None. Com telefone (contatos_whatsapp no config), confere o numero."""
    c = config(cfg)
    if not ativo(cfg) or not pronto(c):
        return None
    try:
        if fone:
            r = _chamar(c, "GET", "/api/contacts/check-exists", consulta={"phone": fone, "session": c["sessao"]})
            if r.get("numberExists") and r.get("chatId"):
                return str(r["chatId"]), contato
            return None
        return escolher(_agenda(c), contato)
    except ErroWaha:
        return None


# ------------------------------------------------------------------ enviar
def _digitando(c: dict, chat_id: str, texto: str) -> None:
    """Mostra 'digitando...' por um tempo proporcional ao texto, como uma pessoa (recomendacao do WAHA contra bloqueio)."""
    corpo = {"session": c["sessao"], "chatId": chat_id}
    try:
        _chamar(c, "POST", "/api/startTyping", corpo, tempo=4.0)
        time.sleep(min(4.0, 1.0 + len(texto) / 35.0))
        _chamar(c, "POST", "/api/stopTyping", corpo, tempo=4.0)
    except ErroWaha:
        pass


def enviar(contato: str, texto: str, chat_id: str = "", fone: str = "", cfg: dict | None = None):
    """(enviou, erro, pode_usar_reserva). Reserva = WhatsApp Desktop, so quando com certeza nada saiu por aqui."""
    if not ativo(cfg):
        return False, "", True
    c = config(cfg)
    if not pronto(c):
        return False, "o WhatsApp do Jarvis está desconectado", True
    if not chat_id:
        r = resolver(contato, fone, cfg)
        if not r:     # sem reserva: a busca do WhatsApp Desktop abriria o primeiro resultado (pode ser outra pessoa)
            return False, f"não achei {contato} no WhatsApp", False
        chat_id = r[0]
    _digitando(c, chat_id, texto)
    try:
        _chamar(c, "POST", "/api/sendText", {"session": c["sessao"], "chatId": chat_id, "text": texto}, tempo=25.0)
        return True, "", False
    except ErroWaha as e:
        _PRONTO["t"] = 0.0
        if e.status == 0 or 400 <= e.status < 500:    # recusado ou desligado: nada saiu, pode tentar pelo Desktop
            return False, e.msg, True
        if e.status == -1:
            return False, "não sei se saiu: confira no WhatsApp", False
        return False, f"o WAHA falhou ({e.status})", False


# ------------------------------------------------------------------ Docker
def _docker_desktop() -> str:
    for p in PASTAS_DOCKER:
        exe = os.path.join(p, "Docker Desktop.exe")
        if os.path.exists(exe):
            return exe
    return ""


def _docker_exe() -> str:
    for p in PASTAS_DOCKER:
        exe = os.path.join(p, "resources", "bin", "docker.exe")
        if os.path.exists(exe):
            return exe
    return shutil.which("docker") or ""


def _docker(*args: str, tempo: float = 60.0, env: dict | None = None):
    exe = _docker_exe()
    if not exe:
        return 127, "docker não instalado"
    # a pasta do docker.exe vai no PATH: o "docker pull" chama o docker-credential-desktop.exe que fica ao lado dele
    # (o PATH novo da instalacao so vale para programas abertos depois dela)
    base = env if env is not None else os.environ
    env = {**base, "PATH": os.path.dirname(exe) + os.pathsep + base.get("PATH", "")}
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=tempo, check=False, creationflags=_SEM_JANELA, env=env)
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)[:120]


def docker_instalado() -> bool:
    return bool(_docker_exe())


def docker_ligado() -> bool:
    return _docker("info", "--format", "{{.ServerVersion}}", tempo=15.0)[0] == 0


def ligar_docker(parar=lambda: False, espera: float = 300.0) -> bool:
    """Abre o Docker Desktop (se preciso) e espera ele ficar pronto. A primeira vez demora mais (prepara o WSL)."""
    if docker_ligado():
        return True
    exe = _docker_desktop()
    if exe:
        try:
            subprocess.Popen([exe], creationflags=_SEM_JANELA)  # noqa: S603
        except OSError:
            return False
    fim = time.time() + espera
    while time.time() < fim and not parar():
        time.sleep(3.0)
        if docker_ligado():
            return True
    return False


def estado_container() -> str:
    """running, exited, created... ou "" se nao existe."""
    cod, saida = _docker("ps", "-a", "--filter", f"name=^{CONTAINER}$", "--format", "{{.State}}", tempo=15.0)
    return saida.splitlines()[0].strip() if cod == 0 and saida else ""


def imagem_baixada() -> bool:
    return _docker("image", "inspect", IMAGEM, tempo=15.0)[0] == 0


def baixar_imagem() -> tuple[bool, str]:
    cod, saida = _docker("pull", IMAGEM, tempo=3600.0)
    return cod == 0, saida[-200:]


def subir_container(chave: str, recriar: bool = False) -> tuple[bool, str]:
    """Liga o container do WAHA (cria na primeira vez). A conexao do celular fica no volume, mesmo se recriar."""
    est = estado_container()
    if est and recriar:
        _docker("rm", "-f", CONTAINER, tempo=60.0)
        est = ""
    if est == "running":
        return True, ""
    if est:
        cod, saida = _docker("start", CONTAINER, tempo=60.0)
        return cod == 0, saida[-200:]
    porta = urllib.parse.urlparse(URL_PADRAO).port or 3790
    cod, saida = _docker(
        "run", "-d", "--name", CONTAINER, "--restart", "unless-stopped",
        "-p", f"127.0.0.1:{porta}:3000", "-v", f"{VOLUME}:/app/.sessions",
        "-e", "WAHA_API_KEY", "-e", "WHATSAPP_DEFAULT_ENGINE=GOWS",
        "-e", "WAHA_DASHBOARD_ENABLED=false", "-e", "WHATSAPP_SWAGGER_ENABLED=false",
        IMAGEM, tempo=180.0, env={**os.environ, "WAHA_API_KEY": chave})       # a chave vai pelo ambiente, nao na linha
    return cod == 0, saida[-200:]


def parar_container() -> None:
    _docker("stop", CONTAINER, tempo=60.0)


def manter_ligado() -> None:
    """Ao abrir o Jarvis (em segundo plano): com o WhatsApp pelo WAHA ligado, garante o Docker e o WAHA de pe.
    Sem isso, depois de reiniciar o PC as mensagens voltariam a sair pelo WhatsApp Desktop."""
    try:
        c = config()
        if pronto(c) or not docker_instalado():
            return
        if not ligar_docker():
            print("WhatsApp (WAHA): o Docker não ligou; por enquanto as mensagens saem pelo WhatsApp Desktop")
            return
        if estado_container() != "running":
            subir_container(c["chave"])
        _PRONTO["t"] = 0.0
        print("WhatsApp (WAHA): ligado" if _esperar_api(c, lambda: False, 120.0) == "" else "WhatsApp (WAHA): não respondeu")
    except Exception as e:  # noqa: BLE001
        print("WhatsApp (WAHA):", str(e)[:80])


# ------------------------------------------------------------------ instalar o Docker (e o WSL, se faltar)
def wsl_instalado() -> bool:
    """WSL novo (da Store/GitHub) instalado: 'wsl --version' so funciona nele (o Docker pede 2.1.5 ou mais)."""
    try:
        r = subprocess.run(["wsl.exe", "--version"], capture_output=True, timeout=30, check=False, creationflags=_SEM_JANELA)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _cim(expr: str) -> str:
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", expr], capture_output=True, text=True, timeout=40,
                           check=False, creationflags=_SEM_JANELA)
        return (r.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def hipervisor_ligado() -> bool:
    """A 'Plataforma de Maquina Virtual' do Windows esta ativa (o Docker/WSL 2 precisa dela). Nao pede administrador."""
    return _cim("(Get-CimInstance Win32_ComputerSystem).HypervisorPresent").lower() == "true"


def virtualizacao_bios():
    """True/False: a virtualizacao (Intel VT-x / AMD-V) esta ligada na BIOS. None se nao der para saber.
    So vale com o hipervisor desligado (com ele ligado o Windows informa False)."""
    v = _cim("(Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled").lower()
    return True if v == "true" else False if v == "false" else None


AVISO_BIOS = ("A virtualização está desligada na BIOS deste PC, e o Docker precisa dela. Reinicie, entre na BIOS "
              "(na Dell: aperte F2 quando aparecer o logo) e ligue \"Virtualization Technology\" / \"Intel VT-x\" "
              "(em Advanced ou Virtualization Support). Salve, reinicie e clique em Tentar de novo.")


def _pasta_temp() -> str:
    p = os.path.join(os.environ.get("TEMP") or os.path.expanduser("~"), "jarvis_docker")
    os.makedirs(p, exist_ok=True)
    return p


def _como_admin(script: str, espera: float, janela: int = 0) -> int:
    """Roda o .ps1 como administrador: o Windows mostra 'Deseja permitir...?'. Devolve o codigo de saida;
    1223 = a pessoa clicou em Nao; 259 = ainda rodando quando o tempo acabou."""
    import ctypes
    from ctypes import wintypes

    class _Info(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    ctypes.windll.ole32.CoInitializeEx(None, 2)
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.ShellExecuteExW.argtypes = [ctypes.POINTER(_Info)]
    shell.ShellExecuteExW.restype = wintypes.BOOL
    info = _Info()
    info.cbSize = ctypes.sizeof(_Info)
    info.fMask = 0x40 | 0x100                    # NOCLOSEPROCESS (para esperar) | NOASYNC
    info.hwnd = janela or None                   # com a janela do Jarvis, o pedido de permissao aparece na frente
    info.lpVerb = "runas"
    info.lpFile = "powershell.exe"
    info.lpParameters = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{script}"'
    info.nShow = 0
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        return ctypes.get_last_error() or 1223
    k = ctypes.windll.kernel32
    k.WaitForSingleObject(info.hProcess, int(espera * 1000))
    cod = wintypes.DWORD(0)
    k.GetExitCodeProcess(info.hProcess, ctypes.byref(cod))
    k.CloseHandle(info.hProcess)
    return int(cod.value)


def _baixar_grande(url: str, destino: str, mostrar, parar, nome: str) -> str:
    """Baixa com a porcentagem na tela; se a internet cair, continua de onde parou. Devolve "" ou o erro."""
    if os.path.exists(destino) and os.path.getsize(destino) > 100_000_000:
        return ""
    parcial = destino + ".parcial"
    erro = ""
    for _tentativa in range(5):
        feito = os.path.getsize(parcial) if os.path.exists(parcial) else 0
        cab = {"User-Agent": "Jarvis"}
        if feito:
            cab["Range"] = f"bytes={feito}-"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=30) as r:
                if feito and r.status != 206:          # o servidor nao continuou: comeca de novo
                    feito = 0
                total = feito + int(r.headers.get("Content-Length") or 0)
                ultimo = 0.0
                with open(parcial, "ab" if feito else "wb") as f:
                    while True:
                        if parar():
                            return "parado"
                        bloco = r.read(1 << 20)
                        if not bloco:
                            break
                        f.write(bloco)
                        feito += len(bloco)
                        if time.time() - ultimo > 0.4 and total:
                            ultimo = time.time()
                            mostrar("preparando", f"Baixando {nome}… {feito * 100 // total}%  ({feito >> 20} de {total >> 20} MB)", None)
            if total and feito < total:
                erro = "o download parou no meio"
                continue
            os.replace(parcial, destino)
            return ""
        except (OSError, urllib.error.URLError) as e:
            erro = str(e)[:80]
            time.sleep(3.0)
    return f"Não consegui baixar {nome}. Confira a internet e clique em Tentar de novo. ({erro})"


def instalar_docker(mostrar, parar=lambda: False, janela: int = 0) -> tuple[bool, str, bool]:
    """Instala o que o WAHA precisa: o WSL (pede permissao de administrador uma vez) e o Docker Desktop so para este
    usuario (sem administrador). Devolve (ok, mensagem, precisa_reiniciar)."""
    if os.name != "nt":
        return False, "Só funciona no Windows.", False
    reiniciar = False
    if not hipervisor_ligado() and virtualizacao_bios() is False:
        return False, AVISO_BIOS, False
    if not wsl_instalado() or not hipervisor_ligado():
        mostrar("preparando", "Ligando a Plataforma de Máquina Virtual e o WSL (o Linux do Windows, que o Docker usa). "
                              "O Windows vai pedir permissão: clique em Sim.", None)
        script = os.path.join(_pasta_temp(), "instalar_wsl.ps1")
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write("$c = 0\r\n"
                    "foreach ($r in @('VirtualMachinePlatform', 'Microsoft-Windows-Subsystem-Linux')) {\r\n"
                    "  dism.exe /online /enable-feature /featurename:$r /all /norestart | Out-Null\r\n"
                    "  if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3010) { $c = $LASTEXITCODE }\r\n"
                    "}\r\n"
                    "bcdedit.exe /set '{current}' hypervisorlaunchtype auto | Out-Null\r\n"   # alguns PCs vem com o hipervisor desligado na inicializacao
                    "wsl.exe --version | Out-Null\r\n"
                    "if ($LASTEXITCODE -ne 0) {\r\n"
                    "  wsl.exe --install --no-distribution | Out-Null\r\n"
                    "  if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3010 -and $c -eq 0) { $c = $LASTEXITCODE }\r\n"
                    "}\r\n"
                    "exit $c\r\n")
        cod = _como_admin(script, 30 * 60, janela)
        if cod == 1223:
            return False, "Sem a sua permissão o Windows não deixa instalar o WSL. Clique em Tentar de novo e depois em Sim.", False
        if cod == 259:
            return False, "A instalação do WSL demorou demais. Clique em Tentar de novo.", False
        if cod not in (0, 3010):
            return False, f"O WSL não instalou (código {cod}). Clique em Tentar de novo.", False
        reiniciar = True                       # a plataforma e o WSL so ligam depois de reiniciar o PC
    if parar():
        return False, "", False
    if not _docker_desktop():
        setup = os.path.join(_pasta_temp(), "DockerDesktopInstaller.exe")
        erro = _baixar_grande(URL_INSTALADOR_DOCKER, setup, mostrar, parar, "o Docker")
        if erro:
            return False, ("" if erro == "parado" else erro), False
        mostrar("preparando", "Instalando o Docker (só para você, sem administrador). Leva alguns minutos…", None)
        try:
            r = subprocess.run([setup, "install", "--user", "--quiet", "--accept-license", "--backend=wsl-2"],
                               capture_output=True, timeout=30 * 60, check=False, creationflags=_SEM_JANELA)
            cod = r.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, f"O Docker não instalou: {str(e)[:80]}. Clique em Tentar de novo.", False
        if not _docker_desktop():
            return False, f"O Docker não instalou (código {cod}). Clique em Tentar de novo.", False
        try:
            os.remove(setup)                   # o instalador ocupa uns 600 MB: nao precisa mais
        except OSError:
            pass
    return True, "", reiniciar


# ------------------------------------------------------------------ conectar (passo a passo, sem interface)
def _salvar(c: dict, ligado: bool | None = None) -> None:
    import jarvis_conexoes
    novos = {"waha_url": c["url"], "waha_chave": c["chave"], "waha_sessao": c["sessao"]}
    if ligado is not None:
        novos["waha_ativo"] = ligado
    if ligado:
        novos["waha_pendente"] = False
    jarvis_conexoes._gravar(novos)


def _esperar_api(c: dict, parar, espera: float = 120.0) -> str:
    """"" quando a API responde; "chave" se ela recusou a chave; "tempo" se nao respondeu."""
    fim = time.time() + espera
    while time.time() < fim and not parar():
        try:
            _chamar(c, "GET", "/api/sessions", tempo=4.0)
            return ""
        except ErroWaha as e:
            if e.status == 401:
                return "chave"
        time.sleep(2.0)
    return "tempo"


AVISO_INSTALAR = ("Para isso o Jarvis instala o Docker, que roda o WAHA neste PC: baixa cerca de 600 MB e ocupa uns 3 GB. "
                  "Se faltar o WSL (o Linux do Windows), o Windows pede permissão uma vez e depois é preciso reiniciar o PC. "
                  "O Docker é grátis para uso pessoal e para empresas com menos de 250 pessoas.")


def pendente(cfg: dict | None = None) -> bool:
    """A conexao parou no meio para reiniciar o PC: ao abrir, o Jarvis continua sozinho."""
    c = cfg if cfg is not None else _ler_arquivo()
    return bool(c.get("waha_pendente")) and not ativo(c)


def _marcar_pendente(valor: bool) -> None:
    import jarvis_conexoes
    jarvis_conexoes._gravar({"waha_pendente": valor})


def conectar(mostrar, parar=lambda: False, espera_qr: float = 300.0, instalar: bool = False,
             janela: int = 0) -> tuple[bool, str]:
    """Faz tudo: Docker (instala se preciso), container, sessao e QR. mostrar(etapa, texto, qr_png) recebe o andamento.

    Etapas: "docker" (falta instalar: espera o OK da pessoa), "preparando", "qr". Mensagem "reiniciar": falta
    reiniciar o PC para terminar a instalacao (o Jarvis continua sozinho depois).
    """
    if not docker_instalado() or not wsl_instalado() or not hipervisor_ligado():
        if not instalar:
            mostrar("docker", AVISO_INSTALAR, None)
            return False, "sem docker"
        ok, msg, reiniciar = instalar_docker(mostrar, parar, janela)
        if not ok:
            return False, msg
        if reiniciar:
            _marcar_pendente(True)
            return False, "reiniciar"
    mostrar("preparando", "Ligando o Docker… (na primeira vez leva uns minutos)", None)
    if not ligar_docker(parar):
        if parar():
            return False, ""
        _marcar_pendente(True)
        return False, ("O Docker não ligou. Se ele acabou de ser instalado, reinicie o PC: depois o Jarvis continua "
                       "sozinho. Se não, abra o Docker Desktop, espere carregar e clique em Tentar de novo.")
    c = config()
    if not c["chave"]:
        c["chave"] = secrets.token_urlsafe(32)
    c["url"] = c["url"] or URL_PADRAO
    _salvar(c)                                  # a chave fica guardada ja: o container e criado com ela
    if not imagem_baixada():
        mostrar("preparando", "Baixando o WAHA (cerca de 750 MB, só na primeira vez)…", None)
        ok, saida = baixar_imagem()
        if not ok:
            return False, f"Não consegui baixar o WAHA. Confira a internet e tente de novo. ({saida[-80:]})"
    mostrar("preparando", "Ligando o WAHA…", None)
    for recriar in (False, True):
        ok, saida = subir_container(c["chave"], recriar=recriar)
        if not ok:
            return False, f"Não consegui ligar o WAHA: {saida[-100:]}"
        r = _esperar_api(c, parar)
        if r == "":
            break
        if r == "tempo":
            return False, "O WAHA não respondeu. Clique em Tentar de novo."
        # "chave": o container antigo foi criado com outra chave; recria (a conexao do celular fica no volume)
    else:
        return False, "O WAHA recusou a chave do Jarvis. Clique em Tentar de novo."
    fim = time.time() + espera_qr
    ultimo_qr = 0.0
    while time.time() < fim and not parar():
        try:
            st = garantir_sessao(c)
            if st == "WORKING":
                quem = eu(c)
                _salvar(c, ligado=True)
                _PRONTO.update({"t": time.time(), "ok": True})
                _AGENDA.update({"t": 0.0, "lista": []})
                nome = quem.get("pushName") or str(quem.get("id", "")).split("@")[0]
                return True, f"Conectado{' como ' + nome if nome else ''}. As mensagens agora saem por aqui."
            if st == "SCAN_QR_CODE" and time.time() - ultimo_qr > 8.0:
                mostrar("qr", "No celular: WhatsApp > Dispositivos conectados > Conectar dispositivo. Aponte a câmera para o código.",
                        qr_png(c))
                ultimo_qr = time.time()
        except ErroWaha as e:
            if e.status == 0:
                return False, "O WAHA desligou no meio do caminho. Clique em Tentar de novo."
        time.sleep(2.0)
    if parar():
        return False, ""
    return False, "O código expirou. Clique em Tentar de novo."


def desconectar() -> None:
    """Tira o dispositivo conectado do WhatsApp do celular, desliga o envio pelo WAHA e para o container (libera memoria)."""
    c = config()
    try:
        _chamar(c, "POST", f"/api/sessions/{c['sessao']}/logout", tempo=15.0)
    except ErroWaha:
        pass
    _salvar(c, ligado=False)
    _PRONTO.update({"t": 0.0, "ok": False})
    _AGENDA.update({"t": 0.0, "lista": []})
    parar_container()


# ------------------------------------------------------------------ janela
def dialogo(pai=None, escuro: bool = False, iniciar: bool = False) -> bool:
    """Janela 'Conectar WhatsApp' com o QR. True se conectou. iniciar: ja comeca (volta depois de reiniciar o PC)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QFont, QPixmap
    from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
    QApplication.instance() or QApplication(sys.argv)
    d = QDialog(pai)
    d.setWindowTitle("Conectar WhatsApp")
    d.setMinimumWidth(500)
    fundo, texto, sutil, borda, verde, vermelho = (("#171A22", "#F2F4F8", "#A4ABBE", "#2C3142", "#8FD94F", "#FF7B6E")
                                                   if escuro else ("#FAFAF8", "#121712", "#5E635A", "#DCDDD6", "#4E7A12", "#C0392B"))
    d.setStyleSheet(
        f"QDialog{{background:{fundo};}} QLabel{{color:{texto};background:transparent;}} QLabel#sutil{{color:{sutil};}}"
        f"QLabel#ok{{color:{verde};}} QLabel#erro{{color:{vermelho};}}"
        "QPushButton{border-radius:9px;min-height:40px;padding:0 18px;font-weight:600;}"
        "QPushButton#prim{background:#C5F832;color:#111812;border:none;}"
        "QPushButton#prim:disabled{background:#DFE1DC;color:#7E837A;}"
        f"QPushButton#sec{{background:transparent;color:{texto};border:1px solid {borda};}}")
    v = QVBoxLayout(d)
    v.setContentsMargins(26, 22, 26, 22)
    v.setSpacing(8)
    t = QLabel("Conectar WhatsApp")
    ft = QFont()
    ft.setFamilies(["Manrope", "Segoe UI", "Arial"])
    ft.setPointSizeF(15)
    ft.setBold(True)
    t.setFont(ft)
    v.addWidget(t)
    intro = QLabel("Para mensagens pontuais. O Jarvis envia pelo WAHA, que roda neste PC dentro do Docker, "
                   "sem abrir o WhatsApp nem mexer no teclado. Ele sempre pergunta antes de mandar.")
    intro.setObjectName("sutil")
    intro.setWordWrap(True)
    v.addWidget(intro)
    qr = QLabel()
    qr.setAlignment(Qt.AlignCenter)
    qr.setContentsMargins(0, 10, 0, 6)
    qr.hide()
    v.addWidget(qr)
    st = QLabel("")
    st.setWordWrap(True)
    v.addWidget(st)
    h = QHBoxLayout()
    sair = QPushButton("Desconectar")
    sair.setObjectName("sec")
    sair.hide()
    h.addWidget(sair)
    h.addStretch(1)
    fechar = QPushButton("Agora não")
    fechar.setObjectName("sec")
    principal = QPushButton("Conectar")
    principal.setObjectName("prim")
    principal.setDefault(True)
    h.addWidget(fechar)
    h.addWidget(principal)
    v.addSpacing(6)
    v.addLayout(h)

    vivo = {"parar": False, "rodando": False, "fim": None, "andamento": None, "ok": False, "instalar": iniciar,
            "reiniciar": False}

    def mostrar(etapa, txt, png):            # chamada pela thread: so guarda; o QTimer desenha
        vivo["andamento"] = (etapa, txt, png)

    def status(txt, tipo="sutil"):
        st.setObjectName(tipo)
        st.setStyleSheet("")
        st.setText(txt)

    def tick():
        mudou = False
        if vivo["andamento"]:
            etapa, txt, png = vivo["andamento"]
            vivo["andamento"] = None
            mudou = True
            status(txt)
            if png:
                pm = QPixmap()
                if pm.loadFromData(png):
                    qr.setPixmap(pm.scaled(260, 260, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    qr.show()
            if etapa == "docker":
                principal.setEnabled(True)
                principal.setText("Instalar e conectar")
        if vivo["fim"] is not None:
            ok, msg = vivo["fim"]
            vivo["fim"] = None
            vivo["rodando"] = False
            mudou = True
            timer.stop()
            qr.hide()
            principal.setEnabled(True)
            if ok:
                vivo["ok"] = True
                status(msg, "ok")
                principal.setText("Pronto")
                fechar.hide()
                sair.show()
            elif ok is None:                     # desconectou (pedido seu): aviso neutro
                status(msg)
                principal.setText("Conectar")
                fechar.show()
            elif msg == "sem docker":
                pass
            elif msg == "reiniciar":
                vivo["reiniciar"] = True
                status("Tudo instalado. Falta reiniciar o PC para o WSL ligar. Depois, abra o Jarvis: a conexão do "
                       "WhatsApp continua sozinha e mostra o código para o celular.", "ok")
                principal.setText("Reiniciar agora")
                fechar.setText("Reiniciar depois")
            elif msg:
                status(msg, "erro")
                principal.setText("Tentar de novo")
        if mudou:
            d.adjustSize()

    timer = QTimer(d)
    timer.timeout.connect(tick)

    def comecar():
        if vivo["ok"]:
            d.accept()
            return
        if vivo["reiniciar"]:                    # a pessoa clicou em "Reiniciar agora": avisa e reinicia em 15 s
            subprocess.Popen(["shutdown.exe", "/r", "/t", "15", "/c", "Reiniciando para terminar a instalação do WhatsApp do Jarvis."],
                             creationflags=_SEM_JANELA)  # noqa: S603
            d.reject()
            return
        if principal.text().startswith("Instalar"):
            vivo["instalar"] = True
        if vivo["rodando"]:
            return
        vivo.update({"rodando": True, "parar": False})
        principal.setEnabled(False)
        principal.setText("Conectando…")
        sair.hide()
        status("Preparando…")
        janela = int(d.winId())                 # o pedido de permissao do Windows aparece na frente desta janela

        def run():
            try:
                vivo["fim"] = conectar(mostrar, parar=lambda: vivo["parar"], instalar=vivo["instalar"], janela=janela)
            except Exception as e:  # noqa: BLE001
                vivo["fim"] = (False, f"Algo deu errado: {str(e)[:80]}")
        threading.Thread(target=run, daemon=True).start()
        timer.start(150)

    def tirar():
        sair.hide()
        principal.setEnabled(False)
        status("Desconectando…")
        vivo["ok"] = False

        def run():
            desconectar()
            vivo["fim"] = (None, "Desconectado. O Jarvis volta a usar o WhatsApp Desktop.")
        threading.Thread(target=run, daemon=True).start()
        timer.start(150)

    principal.clicked.connect(comecar)
    fechar.clicked.connect(d.reject)
    sair.clicked.connect(tirar)
    d.finished.connect(lambda *_: vivo.update({"parar": True}))

    if ativo() and pronto(config()):         # ja conectado: mostra e oferece Desconectar
        quem = eu(config())
        nome = quem.get("pushName") or ""
        vivo["ok"] = True
        status(f"Conectado{' como ' + nome if nome else ''}.", "ok")
        principal.setText("Pronto")
        fechar.hide()
        sair.show()
    elif iniciar:
        QTimer.singleShot(400, comecar)
    ok = d.exec() == QDialog.Accepted
    vivo["parar"] = True
    return ok and vivo["ok"]


# ------------------------------------------------------------------ autoteste (sem rede, sem Docker)
def _autoteste() -> None:
    lista = [("Zé Angelo", "111@c.us"), ("Maria Clara", "222@c.us"), ("Família 🏠", "333@g.us"),
             ("Maria", "444@c.us"), ("Canal", "555@newsletter")]
    assert escolher(lista, "maria") == ("444@c.us", "Maria"), "nome igual vence"
    assert escolher(lista, "maria clara") == ("222@c.us", "Maria Clara")
    assert escolher(lista, "ze") == ("111@c.us", "Zé Angelo"), "sem acento e comeco de palavra"
    assert escolher(lista, "familia") == ("333@g.us", "Família 🏠"), "grupo pelo nome"
    assert escolher(lista, "canal") is None, "canais ficam de fora"
    assert escolher(lista, "joao") is None and escolher(lista, "") is None
    assert escolher(lista, "grupo da familia") == ("333@g.us", "Família 🏠"), "palavras de ligacao nao contam"
    assert escolher([("Mamãe ❤️", "777@c.us")], "mae") == ("777@c.us", "Mamãe ❤️"), "dentro da palavra"
    assert escolher([("Chefe Ricardo", "888@c.us")], "meu chefe") == ("888@c.us", "Chefe Ricardo")
    assert escolher([("Mariana", "1@c.us")], "an") is None, "pedaco curto demais nao vale"

    cfg = {"waha_ativo": True, "waha_chave": "k"}
    assert config(cfg)["url"] == URL_PADRAO and config(cfg)["sessao"] == "default"
    assert ativo(cfg) and not ativo({"waha_ativo": True}) and not ativo({})
    assert enviar("Zé", "oi", cfg={}) == (False, "", True), "desligado: usa a reserva"

    global _chamar, _digitando
    original, dig = _chamar, _digitando
    chamadas = []

    def falso(c, metodo, caminho, corpo=None, consulta=None, tempo=6.0, bruto=False):
        chamadas.append((metodo, caminho, corpo))
        if caminho.startswith("/api/sessions/"):
            return {"status": "WORKING"}
        if caminho.endswith("/chats/overview"):
            return [{"id": "111@c.us", "name": "Zé Angelo"}]
        if caminho == "/api/contacts/all":
            return [{"id": "999@c.us", "name": "Zé Outro"}]
        if caminho == "/api/sendText":
            if corpo["text"] == "falha":
                raise ErroWaha(-1, "demorou")
            if corpo["text"] == "recusa":
                raise ErroWaha(422, "recusado")
            return {"id": "m1"}
        return {}
    _chamar, _digitando = falso, lambda c, chat, txt: None
    try:
        _PRONTO["t"] = 0.0
        _AGENDA.update({"t": 0.0, "lista": []})
        assert resolver("ze", cfg=cfg) == ("111@c.us", "Zé Angelo"), "conversa recente antes dos contatos"
        assert enviar("ze", "oi", cfg=cfg) == (True, "", False)
        assert chamadas[-1] == ("POST", "/api/sendText", {"session": "default", "chatId": "111@c.us", "text": "oi"})
        assert enviar("ninguem", "oi", cfg=cfg) == (False, "não achei ninguem no WhatsApp", False), \
            "conectado e nao achou: nao usa a busca as cegas do Desktop (pessoa errada)"
        assert enviar("ze", "falha", chat_id="111@c.us", cfg=cfg) == (False, "não sei se saiu: confira no WhatsApp", False), \
            "demorou: nao reenvia pelo Desktop (podia duplicar)"
        _PRONTO.update({"t": time.time(), "ok": True})
        assert enviar("ze", "recusa", chat_id="111@c.us", cfg=cfg) == (False, "recusado", True), "recusado: pode usar a reserva"
    finally:
        _chamar, _digitando = original, dig
        _PRONTO.update({"t": 0.0, "ok": False})
        _AGENDA.update({"t": 0.0, "lista": []})
    print("jarvis_waha: autoteste ok")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
    else:
        print("Conectado." if dialogo() else "Não conectado.")
