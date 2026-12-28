"""Tocar no Deezer pelo nome, usando o programa do Deezer que ja esta no PC e a conta em que a pessoa ja entrou nele.

O Deezer nao aceita mais apps novos na API dele, entao o Jarvis faz o que a pessoa faria: abre a busca do proprio
programa (link deezer://) e aperta o botao Tocar pela acessibilidade do Windows, a mesma que os leitores de tela usam.
Nao ha senha, cookie nem chave aqui. Teste rapido, sem Windows: python jarvis_deezer.py --autoteste
"""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.parse

OPCAO = "--force-renderer-accessibility"      # sem ela, o Deezer nao mostra os botoes para a acessibilidade
BOTAO, LINK, CAMPO, DOCUMENTO = 43, 30, 42, 15        # papeis da acessibilidade do Windows (MSAA)
# "Tocar Rebirth por Angra": o botao de cada musica. O programa pode estar em outro idioma.
_RE_FAIXA = re.compile(r"^(?:Tocar|Ouvir|Reproduzir|Play|Reproducir|Escuchar|Lire|Écouter)\s+(.+)\s+(?:por|de|by|par)\s+(.+)$", re.I)
_RE_ENTRAR = re.compile(r"^(?:Entrar|Login|Log in|Iniciar sess[aã]o|Fazer login|Iniciar sesión|Se connecter)$", re.I)
_RE_FAVORITAS = re.compile(r"^(?:Mais queridas|M[uú]sicas favoritas|Favoritos|Favoritas|Meus favoritos|Favorite tracks|Favorites|"
                           r"Loved tracks)$", re.I)
_VAZIAS = set("o a os as um uma de do da dos das e no na the of and musica cancao playlist album banda cantor cantora artista".split())


def _norm(t: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def nota(pedido: str, achado: str) -> float:
    """Quanto do pedido aparece no resultado, de 0 a 1 ("rebirth do angra" x "Rebirth Angra" = 1)."""
    p = [w for w in _norm(pedido).split() if w not in _VAZIAS] or _norm(pedido).split()
    a = _norm(achado).split()
    certas = sum(w in a or bool(difflib.get_close_matches(w, a, 1, 0.8)) for w in p) / len(p) if p else 0.0
    # nome ouvido junto ou torto ("draftpunk" = Daft Punk): compara tudo sem os espacos
    return max(certas, difflib.SequenceMatcher(None, "".join(p), "".join(a)).ratio() if len("".join(p)) >= 5 else 0.0)


def melhor(pedido: str, opcoes: list):
    """opcoes = [(texto, valor)] na ordem do Deezer. A mais parecida com o pedido; no empate, a que veio primeiro."""
    return max(opcoes, key=lambda o: nota(pedido, o[0]))[1] if opcoes else None


def endereco(busca: str, consulta: str) -> str:
    aba = {"musica": "track", "artista": "artist", "album": "album", "playlist": "playlist"}.get(busca, "track")
    return f"deezer://www.deezer.com/search/{urllib.parse.quote(consulta, safe='')}/{aba}"


# ------------------------------------------------------------------ o programa
def executavel() -> str:
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        for sub in (r"Programs\deezer-desktop\Deezer.exe", r"Deezer\Deezer.exe", r"deezer-desktop\Deezer.exe"):
            c = os.path.join(base, sub)
            if base and os.path.exists(c):
                return c
    for p in _processos():
        try:
            return p.exe()
        except Exception:  # noqa: BLE001
            continue
    return ""


def _processos() -> list:
    import psutil
    return [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "deezer.exe"]


def _janelas() -> list:
    """As areas de pagina (Chromium) dentro das janelas do Deezer."""
    import ctypes
    from ctypes import wintypes as wt
    u = ctypes.windll.user32
    pids = {p.pid for p in _processos()}
    achadas = []
    CB = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def filha(h, _l):
        nome = ctypes.create_unicode_buffer(80)
        u.GetClassNameW(h, nome, 80)
        if nome.value.startswith("Chrome_RenderWidgetHost"):
            achadas.append(h)
        return True

    def janela(h, _l):
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids:
            u.EnumChildWindows(h, cb_filha, 0)
        return True
    cb_filha, cb_janela = CB(filha), CB(janela)
    u.EnumWindows(cb_janela, 0)
    return achadas


def _ler() -> list:
    """O que esta na tela do Deezer: [(papel, nome, endereco do link, objeto)], na ordem da pagina."""
    import ctypes
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    comtypes.client.GetModule("oleacc.dll")
    from comtypes.automation import VARIANT, VT_DISPATCH
    from comtypes.gen.Accessibility import IAccessible
    ole = ctypes.oledll.oleacc
    itens = []

    def andar(a, fundo):
        if len(itens) > 4000 or fundo > 80:
            return
        try:
            papel = a.accRole(0)
        except Exception:  # noqa: BLE001
            papel = 0
        if papel in (BOTAO, LINK, CAMPO, DOCUMENTO):
            nome = valor = ""
            try:
                nome = (a.accName(0) or "").strip()
                valor = (a.accValue(0) or "") if papel in (LINK, CAMPO) else ""
            except Exception:  # noqa: BLE001
                pass
            itens.append((papel, nome, valor, a))
        try:
            n = a.accChildCount
        except Exception:  # noqa: BLE001
            return
        if n <= 0:
            return
        filhos, obtidos = (VARIANT * n)(), ctypes.c_long()
        try:
            ole.AccessibleChildren(a, 0, n, filhos, ctypes.byref(obtidos))
        except OSError:
            return
        for v in filhos[:obtidos.value]:
            if v.vt == VT_DISPATCH and v.value:
                try:
                    andar(v.value.QueryInterface(IAccessible), fundo + 1)
                except Exception:  # noqa: BLE001
                    continue

    for h in _janelas():
        raiz = ctypes.POINTER(IAccessible)()
        try:
            ole.AccessibleObjectFromWindow(h, 0xFFFFFFFC, ctypes.byref(IAccessible._iid_), ctypes.byref(raiz))
            andar(raiz, 0)
        except Exception:  # noqa: BLE001
            continue
    return itens


def abrir_programa() -> bool:
    """Abre o Deezer ja com os botoes visiveis para o Jarvis. False se ele nao esta instalado ou ja esta aberto."""
    exe = executavel()
    if not exe or _processos():
        return False
    subprocess.Popen([exe, OPCAO], close_fds=True, cwd=os.path.dirname(exe))
    return True


def _abrir(link: str) -> None:
    exe = executavel()
    subprocess.Popen([exe, OPCAO, link], close_fds=True, cwd=os.path.dirname(exe))


def _faixas(itens: list) -> list:
    r = []
    for papel, nome, _v, obj in itens:
        m = _RE_FAIXA.match(nome) if papel == BOTAO else None
        if m:
            r.append((f"{m.group(1)} {m.group(2)}", (m.group(1), m.group(2), obj)))
    return r


def _esperar(pronto, limite: float):
    """Rele a tela ate pronto(itens) devolver algo duas vezes seguidas (a lista parou de mudar)."""
    fim, antes = time.time() + limite, None
    itens = []
    while time.time() < fim:
        itens = _ler()
        agora = pronto(itens)
        chave = [x[0] for x in agora] if agora else None
        if agora and chave == antes:
            return agora, itens
        antes = chave
        time.sleep(0.35)
    return (pronto(itens) or None), itens


def _apertar(obj) -> None:
    obj.accDoDefaultAction(0)


def pedir(busca: str, consulta: str, reabrir: bool = False):
    """O mesmo que tocar(), num processo a parte: se a acessibilidade do Windows falhar, o Jarvis nao cai junto."""
    cmd = [sys.executable, os.path.abspath(__file__), "--tocar", busca, consulta] + (["--reabrir"] if reabrir else [])
    r = subprocess.run(cmd, capture_output=True, timeout=110, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    saida = r.stdout.decode("utf-8", "replace").strip().splitlines()
    for linha in saida:
        if linha.startswith("[deezer]"):
            print("   " + linha[:1500], flush=True)
    for linha in reversed(saida):
        if linha.startswith("RESULTADO "):
            return tuple(json.loads(linha[10:]))
    print("   [deezer] sem resposta:", r.returncode, r.stderr.decode("utf-8", "replace")[-600:], flush=True)
    return False, "Nao consegui falar com o programa do Deezer agora. Tente de novo.", False


SEM_PROGRAMA = "Nao achei o programa do Deezer neste PC. Instale em deezer.com/download, entre na sua conta e peça de novo."
SEM_LOGIN = "O Deezer abriu, mas ainda nao tem conta. Entre na sua conta nele e peça de novo."
REABRIR = "Para eu apertar o play, o Deezer precisa abrir por mim. Posso fechar e abrir de novo?"


def tocar(busca: str, consulta: str, reabrir: bool = False):
    """(ok, texto, precisa_reabrir). busca: musica, artista, album, playlist, favoritas ou flow."""
    exe = executavel()
    if not exe:
        return False, SEM_PROGRAMA, False
    aberto = bool(_processos())
    if aberto and not any(p == DOCUMENTO for p, *_ in _ler()):
        if not reabrir:
            return False, REABRIR, True
        for p in _processos():
            try:
                p.terminate()
            except Exception:  # noqa: BLE001
                pass
        time.sleep(2)
        aberto = False
    if not aberto:           # com o programa fechado, o link chega antes de a pagina carregar e se perde
        subprocess.Popen([exe, OPCAO], close_fds=True, cwd=os.path.dirname(exe))
        if not _esperar(lambda it: [(n,) for p, n, *_ in it if p in (BOTAO, LINK) and n], 40)[0]:
            return False, "O Deezer demorou para abrir. Tente de novo daqui a pouco.", False
    def erro(itens):
        if any(p in (LINK, BOTAO) and _RE_ENTRAR.match(n) for p, n, *_ in itens):
            return False, SEM_LOGIN, False
        print("[deezer] nao achei o botao. Na tela:", [f"{p}:{n}"[:60] for p, n, *_ in itens][:60], flush=True)
        return False, f"Abri o Deezer, mas nao achei {consulta or 'suas favoritas'} para tocar.", False

    tela = _ler()
    if any(p in (LINK, BOTAO) and _RE_ENTRAR.match(n) for p, n, *_ in tela):
        return erro(tela)
    antes = {t for t, _ in _faixas(tela)}
    if busca == "flow":           # o unico endereco que o Deezer ja abre tocando
        _abrir("deezer://www.deezer.com/user/me/flow?autoplay=true")
        return True, "seu Flow no Deezer", False
    if busca in ("favoritas", "curtidas"):
        links, itens = _esperar(lambda it: [(n, o) for p, n, _v, o in it if p == LINK and _RE_FAVORITAS.match(n)], 12)
        alvo = links[0][1] if links else None
    else:
        _abrir(endereco(busca, consulta))
        if busca == "musica":
            alvo = itens = None
        else:
            tipo = {"artista": "artist", "album": "album", "playlist": "playlist"}[busca]
            velhos = {v for p, _n, v, _o in tela if p == LINK}       # a barra lateral tem as playlists da pessoa
            t0 = time.time()
            links, itens = _esperar(lambda it: _resultados(it, tipo, consulta, velhos if time.time() - t0 < 6 else set()), 15)
            alvo = melhor(consulta, links or [])
    if busca != "musica":
        if alvo is None:
            return erro(itens)
        _apertar(alvo)

    t1 = time.time()

    def novas(it):               # as musicas da pagina anterior ainda aparecem por um instante
        f = _faixas(it)
        return f if not antes or {t for t, _ in f} != antes or time.time() - t1 > 6 else []
    faixas, itens = _esperar(novas, 15)
    if not faixas:
        return erro(itens)
    titulo, artista, botao = melhor(consulta, faixas) if busca == "musica" else faixas[0][1]
    _apertar(botao)
    return True, f"{titulo}, de {artista}, no Deezer", False


def _resultados(itens: list, tipo: str, consulta: str, velhos: set) -> list:
    """Links de artista, album ou playlist que a busca trouxe; dos que ja estavam na tela, so os que batem com o pedido."""
    achou = [(n, v, o) for p, n, v, o in itens if p == LINK and n and re.search(rf"/{tipo}/\d+", v)]
    return ([(n, o) for n, v, o in achou if nota(consulta, n) >= 0.6]
            or [(n, o) for n, v, o in achou if v not in velhos])


def _autoteste() -> None:
    assert _RE_FAIXA.match("Tocar Rebirth por Angra").groups() == ("Rebirth", "Angra")
    assert _RE_FAIXA.match("Play Stand by Me by Ben E. King").groups() == ("Stand by Me", "Ben E. King")
    assert not _RE_FAIXA.match("Tocar com as letras") and not _RE_FAIXA.match("Tocar")
    assert endereco("musica", "Rebirth do Angra") == "deezer://www.deezer.com/search/Rebirth%20do%20Angra/track"
    assert endereco("playlist", "AC/DC").endswith("/AC%2FDC/playlist")
    tela = [(BOTAO, "Tocar Nova Era por Angra", "", 1), (BOTAO, "Tocar com as letras", "", 2), (BOTAO, "Tocar Rebirth por Angra", "", 3)]
    assert melhor("rebirth do angra", _faixas(tela))[2] == 3
    assert melhor("angra", _faixas(tela))[2] == 1
    links = [(LINK, "Minha lista", "https://www.deezer.com/br/playlist/1", 1), (LINK, "Metal Brasil", "https://www.deezer.com/br/playlist/22", 2)]
    assert _resultados(links, "playlist", "metal brasil", set()) == [("Metal Brasil", 2)]
    assert _resultados(links, "playlist", "rock", {links[0][2]}) == [("Metal Brasil", 2)]
    assert nota("draftpunk", "Daft Punk") > 0.8 and nota("angra", "Viper") < 0.5 and nota("rebir de do angua", "Rebirth Angra") > 0.6
    print("autoteste do Deezer OK")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
    elif "--tocar" in sys.argv:
        i = sys.argv.index("--tocar")
        print("RESULTADO " + json.dumps(tocar(sys.argv[i + 1], sys.argv[i + 2], "--reabrir" in sys.argv)), flush=True)
        os._exit(0)          # sem esperar o Windows soltar os objetos de uma pagina que ja mudou
