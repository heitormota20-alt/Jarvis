"""Atalhos de teclado por voz e "fecha o programa" com confirmacao.

Atalhos: a frase inteira tem que bater (ex.: "copia", "nova aba", "tira um print"), para nao roubar outros comandos.
Tambem: "aperta control shift n" (qualquer combinacao) e atalhos seus no config:
    "atalhos_voz": {"modo escuro": "ctrl+shift+d", "salva tudo": "ctrl+k s"}   (espaco = uma tecla depois da outra)

Fechar programa: "fecha o Chrome" so prepara; fecha apenas depois do Sim (botao na ilha ou "sim" por voz).
Fecha do jeito normal (como clicar no X): o programa ainda pode perguntar se quer salvar. Nunca forca.

Teste offline: python jarvis_teclas.py --autoteste
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
import unicodedata

VK = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B, "tab": 0x09,
      "enter": 0x0D, "esc": 0x1B, "espaco": 0x20, "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
      "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "cima": 0x26, "baixo": 0x28, "esquerda": 0x25,
      "direita": 0x27, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "plus": 0xBB, "mais": 0xBB,
      "minus": 0xBD, "menos": 0xBD, "ponto": 0xBE, "virgula": 0xBC, "printscreen": 0x2C}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
VK.update({chr(c): c for c in range(ord("0"), ord("9") + 1)})
VK.update({chr(c): c - 32 for c in range(ord("a"), ord("z") + 1)})
_ESTENDIDAS = {0x5B, 0x2E, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27}

# frase (sem acento, minuscula) -> combinacao
PADRAO = {
    "copia": "ctrl+c", "copiar": "ctrl+c", "cola": "ctrl+v", "colar": "ctrl+v", "recorta": "ctrl+x", "recortar": "ctrl+x",
    "desfaz": "ctrl+z", "desfazer": "ctrl+z", "refaz": "ctrl+y", "refazer": "ctrl+y", "salva": "ctrl+s", "salvar": "ctrl+s",
    "salva o arquivo": "ctrl+s", "seleciona tudo": "ctrl+a", "selecionar tudo": "ctrl+a",
    "nova aba": "ctrl+t", "abre uma nova aba": "ctrl+t", "fecha a aba": "ctrl+w", "fecha essa aba": "ctrl+w",
    "reabre a aba": "ctrl+shift+t", "proxima aba": "ctrl+tab", "aba anterior": "ctrl+shift+tab",
    "atualiza a pagina": "f5", "recarrega a pagina": "f5", "procura na pagina": "ctrl+f", "busca na pagina": "ctrl+f",
    "aumenta o zoom": "ctrl+plus", "diminui o zoom": "ctrl+minus", "zoom normal": "ctrl+0",
    "tira um print": "win+shift+s", "print da tela": "win+shift+s", "recorte de tela": "win+shift+s",
    "mostra a area de trabalho": "win+d", "minimiza tudo": "win+d", "troca de janela": "alt+tab",
    "abre o explorador": "win+e", "gerenciador de tarefas": "ctrl+shift+esc", "abre o gerenciador de tarefas": "ctrl+shift+esc",
    "historico da area de transferencia": "win+v", "emojis": "win+ponto", "abre os emojis": "win+ponto",
    "bloqueia o pc": "win+l", "bloqueia o computador": "win+l",
}

PROCESSOS = {   # como a pessoa fala -> executavel
    "chrome": "chrome.exe", "google chrome": "chrome.exe", "spotify": "Spotify.exe", "discord": "Discord.exe",
    "edge": "msedge.exe", "firefox": "firefox.exe", "brave": "brave.exe", "opera": "opera.exe", "steam": "steam.exe",
    "word": "WINWORD.EXE", "excel": "EXCEL.EXE", "powerpoint": "POWERPNT.EXE", "outlook": "OUTLOOK.EXE",
    "photoshop": "Photoshop.exe", "illustrator": "Illustrator.exe", "after effects": "AfterFX.exe",
    "premiere": "Adobe Premiere Pro.exe", "indesign": "InDesign.exe", "figma": "Figma.exe", "obs": "obs64.exe",
    "whatsapp": "WhatsApp.exe", "telegram": "Telegram.exe", "teams": "ms-teams.exe", "zoom": "Zoom.exe",
    "vscode": "Code.exe", "vs code": "Code.exe", "visual studio code": "Code.exe", "bloco de notas": "notepad.exe",
    "notepad": "notepad.exe", "calculadora": "CalculatorApp.exe", "vlc": "vlc.exe", "obsidian": "Obsidian.exe",
    "epic": "EpicGamesLauncher.exe", "clickup": "ClickUp.exe", "notion": "Notion.exe", "slack": "slack.exe",
}
PROTEGIDOS = {"explorer.exe", "jarvis.exe", "python.exe", "pythonw.exe", "py.exe", "uv.exe", "svchost.exe", "csrss.exe", "winlogon.exe",
              "dwm.exe", "lsass.exe", "services.exe", "smss.exe", "wininit.exe", "system", "ollama.exe", "ollama app.exe"}

PENDENTE: dict = {"exe": None, "nome": "", "ate": 0.0}


def _sa(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


_POLIDEZ = r"(?:jarvis[, ]+)?(?:por favor )?(?:da um |da |faz um |faz )?"


def _combo_valida(combo: str) -> bool:
    for passo in combo.split():
        for k in passo.split("+"):
            if k not in VK:
                return False
    return bool(combo.strip())


def interpretar_atalho(t: str, extras: dict | None = None):
    """Devolve a combinacao (ex.: 'ctrl+shift+t') se a frase for um atalho, senao None."""
    t = _sa(t).strip(" .!?,;")
    t = re.sub(r"\s+(?:por favor|pfv|ai|jarvis)$", "", t)
    t = re.sub(r"^" + _POLIDEZ, "", t).strip()
    tabela = dict(PADRAO)
    for frase, combo in (extras or {}).items():
        c = _sa(str(combo)).replace(" + ", "+").strip()
        if _combo_valida(c):
            tabela[_sa(str(frase)).strip(" .!?")] = c
    if t in tabela:
        return tabela[t]
    m = re.fullmatch(r"(?:aperta|aperte|pressiona|pressione|clica|tecla|teclas)\s+(?:o |a |as |os )?(.+)", t)
    if m:
        partes = [p for p in re.split(r"\s*(?:\+|\bmais\b(?=\s+\w)|\be\b|\s)\s*", m.group(1).replace("control", "ctrl")) if p]
        partes = [{"esc": "esc", "escape": "esc", "espaco": "espaco", "deletar": "delete"}.get(p, p) for p in partes]
        combo = "+".join(partes)
        if partes and _combo_valida(combo) and len(partes) <= 4:
            return combo
    return None


def apertar(combo: str) -> bool:
    """Aperta a combinacao na janela que esta em foco (Windows)."""
    if sys.platform != "win32" or not _combo_valida(combo):
        return False
    import ctypes
    u = ctypes.windll.user32
    for passo in combo.split():
        teclas = [VK[k] for k in passo.split("+")]
        for vk in teclas:
            u.keybd_event(vk, 0, 1 if vk in _ESTENDIDAS else 0, 0)
            time.sleep(0.015)
        for vk in reversed(teclas):
            u.keybd_event(vk, 0, (1 if vk in _ESTENDIDAS else 0) | 2, 0)
            time.sleep(0.015)
        time.sleep(0.05)
    return True


# ------------------------------------------------------------------ fechar programa (com confirmacao)
_NAO_E_PROGRAMA = r"(aba|abas|noticia|noticias|chat|conversa|painel|ilha|leitura|cortina|janela|porta|olho|olhos|boca)"


def interpretar_fechar(t: str):
    """'fecha o chrome' -> ('Chrome', 'chrome.exe'). Programa desconhecido -> None (deixa para o modelo)."""
    t = _sa(t).strip(" .!?,;")
    m = re.fullmatch(_POLIDEZ + r"(?:fecha|fechar|feche|fecha ai|encerra|encerrar|encerre|finaliza|finalizar|sai do|sair do)"
                     r"\s+(?:o |a |os |as )?(?:programa |app |aplicativo )?(.+?)(?: pra mim| ai| por favor| jarvis)?", t)
    if not m:
        return None
    alvo = m.group(1).strip()
    if re.fullmatch(_NAO_E_PROGRAMA + r"(?: .*)?", alvo):
        return None
    if alvo in PROCESSOS:
        return alvo.title() if len(alvo) > 3 else alvo.upper(), PROCESSOS[alvo]
    return None


def abertos() -> set:
    """Nomes (minusculos) dos executaveis abertos."""
    if sys.platform != "win32":
        return set()
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=6,
                             creationflags=0x08000000).stdout
    except Exception:  # noqa: BLE001
        return set()
    return {ln.split('","')[0].strip('"').lower() for ln in out.splitlines() if ln.startswith('"')}


def preparar_fechar(nome: str, exe: str, rodando: set | None = None):
    """Guarda o pedido e devolve a pergunta (ou o motivo de nao poder)."""
    if exe.lower() in PROTEGIDOS:
        return False, f"O {nome} eu não fecho, é do sistema."
    rodando = abertos() if rodando is None else rodando
    if exe.lower() not in rodando:
        return False, f"O {nome} não está aberto."
    PENDENTE.update(exe=exe, nome=nome, ate=time.time() + 30)
    return True, f"Fecho o {nome}? Diz sim ou não."


def pendente() -> bool:
    return bool(PENDENTE["exe"]) and time.time() < PENDENTE["ate"]


def cancelar() -> str:
    nome = PENDENTE["nome"]
    PENDENTE.update(exe=None, nome="", ate=0.0)
    return f"Beleza, deixei o {nome} aberto." if nome else "Beleza."


def confirmar(executar=None) -> tuple:
    """Fecha o programa pendente do jeito normal (sem /F). Devolve (ok, frase)."""
    if not pendente():
        return False, "Não tinha nada para fechar."
    exe, nome = PENDENTE["exe"], PENDENTE["nome"]
    PENDENTE.update(exe=None, nome="", ate=0.0)
    if exe.lower() in PROTEGIDOS:
        return False, f"O {nome} eu não fecho."
    if executar is None:
        def executar(e):
            r = subprocess.run(["taskkill", "/IM", e, "/T"], capture_output=True, text=True, timeout=10,
                               creationflags=0x08000000)
            return r.returncode == 0
    try:
        ok = executar(exe)
    except Exception:  # noqa: BLE001
        ok = False
    return (True, f"Pedi pro {nome} fechar. Se tiver algo sem salvar, ele vai perguntar.") if ok else \
        (False, f"Não consegui fechar o {nome}. Não executei nada à força.")


def eh_sim(t: str) -> bool:
    return bool(re.fullmatch(r"(?:jarvis )?(?:sim|pode|pode fechar|fecha|fecha sim|confirma|manda|isso|claro|bora)(?: jarvis)?",
                             _sa(t).strip(" .!?,;")))


def eh_nao(t: str) -> bool:
    return bool(re.fullmatch(r"(?:jarvis )?(?:nao|deixa|deixa aberto|cancela|esquece|para)(?: jarvis)?", _sa(t).strip(" .!?,;")))


def _autoteste() -> None:
    assert interpretar_atalho("Copia") == "ctrl+c"
    assert interpretar_atalho("Jarvis, nova aba") == "ctrl+t"
    assert interpretar_atalho("tira um print") == "win+shift+s"
    assert interpretar_atalho("aperta control shift n") == "ctrl+shift+n"
    assert interpretar_atalho("aperta ctrl + alt + delete") == "ctrl+alt+delete"
    assert interpretar_atalho("aperta f5") == "f5"
    assert interpretar_atalho("modo escuro", {"modo escuro": "ctrl+shift+d"}) == "ctrl+shift+d"
    assert interpretar_atalho("abre o chrome") is None and interpretar_atalho("copia isso pro word") is None
    assert interpretar_atalho("aperta o botao azul") is None
    assert interpretar_fechar("fecha o Chrome") == ("Chrome", "chrome.exe")
    assert interpretar_fechar("Jarvis, fecha o spotify por favor") == ("Spotify", "Spotify.exe")
    assert interpretar_fechar("fecha a aba") is None and interpretar_fechar("fecha as noticias") is None
    assert interpretar_fechar("fecha o programa xpto") is None
    ok, txt = preparar_fechar("Chrome", "chrome.exe", rodando={"chrome.exe"})
    assert ok and pendente() and "sim" in txt
    assert eh_sim("Sim") and eh_sim("pode fechar") and eh_nao("não") and not eh_sim("toca musica")
    chamados = []
    ok, txt = confirmar(lambda e: chamados.append(e) or True)
    assert ok and chamados == ["chrome.exe"] and not pendente()
    assert preparar_fechar("Chrome", "chrome.exe", rodando=set())[0] is False
    assert preparar_fechar("Explorer", "explorer.exe", rodando={"explorer.exe"})[0] is False
    preparar_fechar("Discord", "Discord.exe", rodando={"discord.exe"})
    assert "aberto" in cancelar() and not pendente()
    print("autoteste OK: atalhos (frase inteira, 'aperta ...', do config), fechar so com sim, nunca a forca, protege o sistema")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
