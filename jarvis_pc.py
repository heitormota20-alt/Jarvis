"""Usar o PC: o Jarvis clica e escreve no programa que esta na frente, por pedidos diretos ("clica em Salvar",
"escreve Maria no campo Nome"). Sem IA e sem imagem da tela: le os nomes dos botoes e campos pela acessibilidade do
Windows, aqui no computador.

Regras: enviar, apagar e comprar (e parecidos) so com o ok da pessoa, a cada vez. Senha ele nao le nem preenche.
Na duvida entre dois botoes iguais, pergunta qual; nunca escolhe sozinho.

Teste offline: python jarvis_pc.py --autoteste
"""
from __future__ import annotations

import difflib
import re
import sys
import threading
import time
import unicodedata

# ligado pela ilha: MARCAR[0](lista de (x, y, w, h, texto), segundos) desenha a marca em volta do botao; [] apaga
MARCAR = [lambda marcas, segundos: None]
AVISAR = [lambda: None]                    # mostra/atualiza o cartao "Posso clicar em ...?" (estado em ESTADO)
ESTADO: dict = {"etapa": "", "pedido": None, "alvos": [], "campos": [], "ate": 0.0, "gen": 0, "janela": 0}

_BOTAO, _CAIXA, _COMBO, _CAMPO, _LINK, _DOC = 50000, 50002, 50003, 50004, 50005, 50030
CLICAVEIS = {50000: 0, 50031: 0, 50011: 0, 50019: 0, 50005: 1, 50002: 1, 50013: 1, 50007: 2, 50024: 2, 50029: 2,
             50003: 2, 50004: 3, 50006: 4, 50025: 4, 50026: 5, 50020: 6}    # quanto menor, mais "botao"

_SENSIVEL = re.compile(
    r"\b(envia\w*|manda\w*|send|submit|submete\w*|apaga\w*|exclui\w*|delet\w*|remov\w*|remove|descarta\w*|discard|"
    r"esvazia\w*|empty|limpar|clear|format\w*|desinstala\w*|uninstall|compra\w*|buy|purchase|paga\w*|pay|pix|checkout|"
    r"finaliza\w*|encerra\w*|assina\w*|subscribe|contrata\w*|public\w*|post|posta\w*|publish|tweet\w*|compartilha\w*|share|"
    r"transfer\w*|sacar|saque|cancela\w* (?:assinatura|conta|pedido|compra)|place order|order now|fazer pedido|"
    r"confirma\w* (?:pedido|compra|pagamento|envio|exclusao|transferencia)|nao salvar|don'?t save|redefinir|reset|"
    r"responder a todos|reply all|encaminhar|forward|desativar|bloquear|merge|deploy|aceitar|autorizar|permitir|allow)\b")
_NEUTRO = re.compile(r"^(sim|yes|ok|okay|confirmar|confirm|continuar|continue|prosseguir|concluir|aplicar|apply|avancar)$")
_ORDEM = {"primeir": 1, "segund": 2, "terceir": 3, "quart": 4, "quint": 5, "sext": 6}


def norm(s: str) -> str:
    """Sem acento e minuscula, com o MESMO tamanho do texto original (para recortar a fala como foi dita)."""
    sai = []
    for c in s or "":
        d = unicodedata.normalize("NFD", c)[0].lower()
        sai.append(d if len(d) == 1 else c)
    return "".join(sai)


def _limpo(s: str) -> str:
    s = re.sub(r"[\u200b-\u200f\u202a-\u202e]", "", norm(s)).replace("&", "")
    s = re.sub(r"\s*(?:\(|\t).*$|\s*(?:ctrl|alt)\+\S+$|\.\.\.$|…$|[:*]+\s*$", "", s.strip())
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s@.'-]", " ", s)).strip()


# ------------------------------------------------------------------ o que a pessoa pediu
_EM = r"(?:em cima d[eoa]s?|em|n[oa]s?|o|a)"
_TIPO = r"(?:botao|link|icone|item|menu|opcao|caixa|aba|guia|campo)"
_PEDIDOS = [
    ("aba", rf"(?:abre|abra|abrir|vai|va|ir|muda|troca|clica|clique)(?: (?:em|n[oa]|pr[ao]|para [ao]?|a|o))? (?:aba|guia) (?:d[eoa] )?(?P<alvo>.+)"),
    ("desmarcar", rf"(?:desmarca|desmarque|desmarcar) (?:[ao] )?(?:(?:caixa|opcao|caixinha) (?:d[eoa] )?)?(?P<alvo>.+)"),
    ("marcar", rf"(?:marca|marque|marcar) [ao] (?:caixa|opcao|caixinha) (?:d[eoa] )?(?P<alvo>.+)"),
    ("escrever", r"(?:preenche|preencha|preencher) (?:o )?(?:campo )?(?:d[eoa] )?(?P<alvo>.+?) com (?:o texto |o valor )?(?P<texto>.+)"),
    ("escrever", r"(?:escreve|escreva|escrever|digita|digite|digitar|coloca|coloque|colocar|poe|ponha|insere|insira|preenche|preencha) "
                 r"(?P<texto>.+) (?:n[oa]|em) campo (?:d[eoa] )?(?P<alvo>.+)"),
    ("escrever?", r"(?:escreve|escreva|escrever|digita|digite|digitar) (?P<texto>.+) n[oa] (?P<alvo>[^,.]+)"),
    ("clicar", rf"(?:da|de|dar) (?:um )?clique {_EM} (?:{_TIPO} (?:d[eoa] )?)?(?P<alvo>.+)"),
    ("clicar", rf"(?:clica|clique|clicar)(?: {_EM})? (?:{_TIPO} (?:d[eoa] )?)?(?P<alvo>.+)"),
    ("clicar", rf"(?:aperta|aperte|apertar|pressiona|pressione)(?: (?:em|n[oa]))? (?:o |a )?botao (?:d[eoa] )?(?P<alvo>.+)"),
]


def entender(fala: str):
    """{"op", "alvo", "texto", "qual"} quando a fala e um pedido direto para mexer no programa da frente; senao None.
    "op" com "?" no fim: so vale se existir mesmo um campo com esse nome ("escreve Maria no Nome")."""
    bruto = re.sub(r"\s+", " ", (fala or "").strip()).strip(" .!?")
    ini = re.match(r"(?:(?:ei|hey|oi|ok) )?(?:jarvis)?[ ,]*(?:por favor[ ,]*)?(?:(?:voce )?(?:pode|consegue) )?", norm(bruto))
    bruto = bruto[ini.end():] if ini else bruto
    bruto = re.sub(r"[ ,]+(?:por favor|pra mim|para mim|ai|agora)$", "", bruto, flags=re.I)
    t = norm(bruto)
    for op, padrao in _PEDIDOS:
        m = re.fullmatch(padrao, t)
        if not m:
            continue
        alvo = bruto[m.start("alvo"):m.end("alvo")].strip(" \"'“”.,")
        texto = bruto[m.start("texto"):m.end("texto")].strip(" \"“”") if "texto" in m.groupdict() else ""
        qual = 0
        mq = re.match(r"(?:(primeir|segund|terceir|quart|quint|sext)[oa]) (?:(?:botao|link|item|campo) )?(?:d[eoa] )?(.+)", norm(alvo))
        if mq:
            qual, alvo = _ORDEM[mq.group(1)], alvo[mq.start(2):]
        if not alvo or len(alvo) > 60 or (op == "escrever?" and len(alvo.split()) > 3):
            continue
        if op == "clicar" and norm(alvo) in ("aqui", "ali", "isso", "nele", "nela", "la"):
            return None
        return {"op": op, "alvo": alvo, "texto": texto, "qual": qual}
    return None


def nota(pedido: str, nome: str) -> float:
    """0 a 1: quanto o nome na tela bate com o que a pessoa falou. Abaixo de 0.8 nao serve."""
    a, b = _limpo(pedido), _limpo(nome)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ja, jb = re.sub(r"[\s-]", "", a), re.sub(r"[\s-]", "", b)       # "e mail" = "e-mail" = "email"
    if ja == jb:
        return 0.98
    if len(b) <= 80 and re.match(re.escape(a) + r"\b", b) and len(a) >= 3:
        return 0.93
    if len(b) <= 80 and len(a) >= 4 and re.search(rf"\b{re.escape(a)}\b", b):
        return 0.88
    if len(ja) >= 4 and abs(len(ja) - len(jb)) <= 3:                 # a voz troca uma letra ("Salva" por "Salvar")
        r = difflib.SequenceMatcher(None, ja, jb).ratio()
        if r >= 0.82:
            return 0.8 + (r - 0.82) * 0.3
    return 0.0


def escolher(pedido: dict, pecas: list) -> list:
    """Pecas que batem com o pedido, da melhor para a pior; so devolve mais de uma quando sao mesmo equivalentes."""
    escrever = pedido["op"].startswith("escrever")
    cand = []
    for x in pecas:
        tp = x["tipo"]
        if escrever and tp not in (_CAMPO, _COMBO, _DOC):
            continue
        if pedido["op"] == "aba" and tp not in (50019, 50007):
            continue
        if pedido["op"] in ("marcar", "desmarcar") and tp not in (_CAIXA, 50013, _BOTAO):
            continue
        if not escrever and tp not in CLICAVEIS:
            continue
        n = nota(pedido["alvo"], x["nome"])
        if n >= 0.8:
            cand.append((-round(n, 2), x["fora"], x["borda"], 0 if escrever else CLICAVEIS[tp], x))
    if not cand:
        return []
    cand.sort(key=lambda c: c[:4])
    top = [c[4] for c in cand if c[:4] == cand[0][:4]]
    unicos: list = []
    for x in top:       # o mesmo botao pode aparecer duas vezes na arvore (um dentro do outro)
        cx, cy = x["x"] + x["w"] / 2, x["y"] + x["h"] / 2
        if not any(abs(cx - (u["x"] + u["w"] / 2)) < 12 and abs(cy - (u["y"] + u["h"] / 2)) < 12 for u in unicos):
            unicos.append(x)
    unicos.sort(key=lambda x: (round(x["y"] / 12), x["x"]))
    return unicos


def precisa_ok(alvo: dict, pecas: list) -> bool:
    """Enviar, apagar, comprar e parecidos: so com o ok. "Sim"/"OK" numa caixa que fala disso tambem."""
    nome = _limpo(alvo["nome"])
    if alvo["tipo"] in (_CAMPO, 50019):            # por o cursor num campo ou trocar de aba nao envia nada
        return False
    if _SENSIVEL.search(nome):
        return True
    if _NEUTRO.match(nome):
        return any(_SENSIVEL.search(_limpo(x["nome"])) for x in pecas if x["tipo"] in (50020, 50032, 50033) or x is not alvo)
    return False


# ------------------------------------------------------------------ Windows
def _uia():
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    try:
        from comtypes.gen import UIAutomationClient as U
    except ImportError:
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
    return comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=U.IUIAutomation), U


def _user32():
    import ctypes
    from ctypes import wintypes as wt
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = u.GetWindow.restype = u.GetTopWindow.restype = wt.HWND
    u.GetWindow.argtypes = [wt.HWND, wt.UINT]
    u.GetTopWindow.argtypes = [wt.HWND]
    for f in ("IsWindow", "IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW"):
        getattr(u, f).argtypes = [wt.HWND]
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    return u


def _pid(u, h) -> int:
    import ctypes
    from ctypes import wintypes as wt
    p = wt.DWORD()
    u.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def _classe(u, h) -> str:
    import ctypes
    b = ctypes.create_unicode_buffer(80)
    u.GetClassNameW(h, b, 80)
    return b.value


def _coberta(h) -> bool:
    import ctypes
    v = ctypes.c_int(0)
    try:
        ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(ctypes.c_void_p(h), 14, ctypes.byref(v), 4)
    except OSError:
        pass
    return bool(v.value)


def _janela_da_frente(u) -> int:
    """A janela que a pessoa esta usando. Se for o proprio Jarvis (conversa, ilha), a primeira atras dele."""
    import os
    h = u.GetForegroundWindow()
    if h and _pid(u, h) != os.getpid() and _classe(u, h) not in ("Shell_TrayWnd", "Progman", "WorkerW"):
        return h
    h = u.GetTopWindow(None)
    while h:
        if (u.IsWindowVisible(h) and not u.IsIconic(h) and u.GetWindowTextLengthW(h) and _pid(u, h) != os.getpid()
                and not u.GetWindowLongW(h, -20) & 0x80 and not _coberta(h)
                and _classe(u, h) not in ("Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd")):
            return h
        h = u.GetWindow(h, 2)
    return 0


def _janelas(u, h) -> list:
    """A janela da frente e os menus/caixas abertos do mesmo programa (ficam por cima, entao vem antes)."""
    pid, lista, w = _pid(u, h), [], u.GetTopWindow(None)
    while w:
        if w != h and u.IsWindowVisible(w) and not _coberta(w) and (
                (_pid(u, w) == pid and _classe(u, w) not in ("IME", "MSCTFIME UI")) or _classe(u, w) == "#32768"):
            lista.append(w)
        if w == h:
            break
        w = u.GetWindow(w, 2)
    return lista[:4] + [h]


def _ler(a, U, h) -> list:
    req = a.CreateCacheRequest()
    for p in (30001, 30003, 30005, 30010, 30013, 30019, 30022, 30045, 30046):
        req.AddProperty(p)
    tudo = a.ElementFromHandle(h).FindAllBuildCache(4, a.ControlViewCondition, req)
    pecas, docs = [], []
    for k in range(min(tudo.Length, 6000)):
        e = tudo.GetElement(k)
        r, tp = e.CachedBoundingRectangle, e.CachedControlType
        w, al = r.right - r.left, r.bottom - r.top
        if tp == _DOC and w > 50:
            docs.append((r.left, r.top, r.right, r.bottom))
        nome = e.CachedName or ""
        if not nome and tp in (_CAMPO, _COMBO):
            nome = str(e.GetCachedPropertyValue(30013) or "")
        if not nome.strip() or w <= 1 or al <= 1 or not e.CachedIsEnabled:
            continue
        senha = bool(e.CachedIsPassword)
        pecas.append({"tipo": tp, "nome": nome.strip()[:200], "x": r.left, "y": r.top, "w": w, "h": al,
                      "fora": bool(e.CachedIsOffscreen), "senha": senha, "borda": False, "e": e, "hwnd": h,
                      "travado": bool(e.GetCachedPropertyValue(30046)) if tp in (_CAMPO, _COMBO) else False,
                      "valor": "" if senha or tp not in (_CAMPO, _COMBO) else str(e.GetCachedPropertyValue(30045) or "")[:200]})
    if docs:        # navegador: o que esta fora da pagina (barra de endereco, favoritos) fica por ultimo
        x0, y0, x1, y1 = max(docs, key=lambda d: (d[2] - d[0]) * (d[3] - d[1]))
        for x in pecas:
            cx, cy = x["x"] + x["w"] / 2, x["y"] + x["h"] / 2
            x["borda"] = not (x0 <= cx <= x1 and y0 <= cy <= y1) and x["tipo"] != _DOC and not x["fora"]
    return pecas


def _procurar(a, U, u, h, pedido, espera: float) -> tuple:
    """(alvos, pecas da janela onde achou). Navegadores montam a lista aos poucos na primeira leitura: insiste um pouco."""
    fim, pecas = time.time() + espera, []
    while True:
        for w in _janelas(u, h):
            try:
                pecas = _ler(a, U, w)
            except Exception as e:  # noqa: BLE001  (menu que fechou no meio da leitura)
                print("[pc] leitura:", str(e)[:80])
                continue
            achou = escolher(pedido, pecas)
            if achou:
                return achou, pecas
        if time.time() > fim:
            return [], pecas
        time.sleep(0.35)


def _clique_no_meio(x) -> None:
    import ctypes
    u = ctypes.WinDLL("user32")
    u.SetCursorPos(int(x["x"] + x["w"] / 2), int(x["y"] + x["h"] / 2))
    time.sleep(0.05)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)


def _padrao(U, e, pid, nome):
    p = e.GetCurrentPattern(pid)
    return p.QueryInterface(getattr(U, nome)) if p else None


def _rolar(U, x) -> None:
    try:
        p = _padrao(U, x["e"], 10017, "IUIAutomationScrollItemPattern")
        if p:
            p.ScrollIntoView()
            time.sleep(0.25)
            r = x["e"].CurrentBoundingRectangle
            x.update(x=r.left, y=r.top, w=r.right - r.left, h=r.bottom - r.top)
    except Exception:  # noqa: BLE001
        pass


def _apertar(U, x, op) -> bool:
    e, tp = x["e"], x["tipo"]
    if tp == _CAMPO:
        e.SetFocus()
        return True
    if op in ("marcar", "desmarcar") or tp == _CAIXA:
        p = _padrao(U, e, 10015, "IUIAutomationTogglePattern")
        if p:
            quer = {"marcar": 1, "desmarcar": 0}.get(op)
            if quer is None or p.CurrentToggleState != quer:
                p.Toggle()
            return True
    for pid, nome, metodo in ((10000, "IUIAutomationInvokePattern", "Invoke"),
                              (10010, "IUIAutomationSelectionItemPattern", "Select"),
                              (10005, "IUIAutomationExpandCollapsePattern", "Expand"),
                              (10015, "IUIAutomationTogglePattern", "Toggle")):
        try:
            p = _padrao(U, e, pid, nome)
            if p:
                getattr(p, metodo)()
                return True
        except Exception as err:  # noqa: BLE001
            print("[pc]", metodo, str(err)[:80])
    if x["fora"]:
        return False
    _clique_no_meio(x)
    return True


def _teclar(texto: str) -> None:
    """Digita o texto no campo em foco (programas que nao aceitam receber o texto pronto)."""
    import ctypes
    from ctypes import wintypes as wt

    class K(ctypes.Structure):
        _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("t", wt.DWORD), ("x", ctypes.c_size_t)]

    class E(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("k", K), ("_", ctypes.c_byte * 32)]
        _fields_ = [("tipo", wt.DWORD), ("u", _U)]
    u = ctypes.WinDLL("user32")
    d = texto.encode("utf-16-le")
    for i in range(0, len(d), 2):
        c = d[i] | d[i + 1] << 8
        ev = (E * 2)()
        for j, fl in enumerate((4, 6)):
            ev[j].tipo = 1
            ev[j].u.k = K(0, c, fl, 0, 0)
        u.SendInput(2, ev, ctypes.sizeof(E))
        time.sleep(0.004)


def _escrever(U, x, texto) -> bool:
    e = x["e"]
    try:
        p = _padrao(U, e, 10002, "IUIAutomationValuePattern")
        if p and not p.CurrentIsReadOnly:
            p.SetValue(texto)
            time.sleep(0.1)
            if (p.CurrentValue or "").strip() == texto.strip():
                return True
    except Exception as err:  # noqa: BLE001
        print("[pc] SetValue:", str(err)[:80])
    try:
        import jarvis_teclas
        e.SetFocus()
        time.sleep(0.12)
        if not e.CurrentHasKeyboardFocus:
            return False
        jarvis_teclas.apertar("ctrl+a")
        _teclar(texto)
        time.sleep(0.15)
        p = _padrao(U, e, 10002, "IUIAutomationValuePattern")
        return not p or texto.strip()[:40] in (p.CurrentValue or "")
    except Exception as err:  # noqa: BLE001
        print("[pc] digitar:", str(err)[:80])
        return False


# ------------------------------------------------------------------ pedido, pergunta e ok
def _marcas(alvos, textos=None) -> list:
    return [(x["x"], x["y"], x["w"], x["h"], (textos or ["Jarvis"] * len(alvos))[i]) for i, x in enumerate(alvos)]


def _em_thread(fn, limite: float):
    """Roda fn(passo) numa thread propria. Apertar um botao que abre uma caixa pode prender a chamada ate a caixa
    fechar: se ja estava apertando ("agindo"), conta como feito."""
    passo, res = {"agindo": ""}, []

    def rodar():
        try:
            res.append(fn(passo))
        except Exception as e:  # noqa: BLE001
            print("[pc] erro:", type(e).__name__, str(e)[:160])
            res.append((False, "Nao consegui mexer nesse programa. Alguns nao deixam, como os abertos como administrador."))
    th = threading.Thread(target=rodar, daemon=True)
    th.start()
    fim = time.time() + limite
    while th.is_alive() and time.time() < fim:
        th.join(0.1)
        if passo["agindo"] and time.time() - passo["t"] > 2.0:
            return True, passo["agindo"]
    return res[0] if res else (False, "Esse programa demorou para responder. Tenta de novo.")


def _agir(U, u, x, pedido, passo):
    if u.GetForegroundWindow() != x["hwnd"]:
        u.SetForegroundWindow(x["hwnd"])
        time.sleep(0.15)
    if x["fora"]:
        _rolar(U, x)
    MARCAR[0](_marcas([x]), 1.4)
    if pedido["op"].startswith("escrever"):
        if x["senha"]:
            return False, "Esse campo e de senha. Senha eu nao preencho, essa e com voce."
        if x["travado"]:
            return False, f"O campo {x['nome']} esta bloqueado, nao da para escrever nele."
        ok = _escrever(U, x, pedido["texto"])
        return ok, (f"Escrevi {pedido['texto']} em {_curto(x)}." if ok else f"Nao consegui escrever em {_curto(x)}.")
    feito = {"marcar": "Marquei", "desmarcar": "Desmarquei", "aba": "Abri a aba"}.get(pedido["op"], "Cliquei em") + f" {_curto(x)}."
    passo.update(t=time.time(), agindo=feito)
    ok = _apertar(U, x, pedido["op"])
    return ok, feito if ok else f"Achei {_curto(x)}, mas nao consegui clicar."


def _curto(x) -> str:
    n = re.sub(r"\s*(?:\(.*\)|\t.*)$", "", x["nome"]).strip() or x["nome"]
    return n if len(n) <= 40 else n[:38].rstrip() + "..."


def existe_campo(pedido: dict) -> bool:
    """"escreve Maria no Nome": so e com o Jarvis se a janela da frente tiver mesmo um campo com esse nome."""
    def f(_p):
        a, U = _uia()
        u = _user32()
        h = _janela_da_frente(u)
        return bool(h and _procurar(a, U, u, h, pedido, 0.0)[0]), ""
    return sys.platform == "win32" and _em_thread(f, 2.5)[0]


def executar(pedido: dict, so_mostrar: bool = False):
    """(ok, fala). Faz o pedido ou, se ele envia/apaga/compra, para e pergunta (ESTADO["etapa"] = "confirmando")."""
    if sys.platform != "win32":
        return False, "Isso so funciona no Windows."
    fechar()

    def f(passo):
        a, U = _uia()
        u = _user32()
        h = _janela_da_frente(u)
        if not h:
            return False, "Nao achei nenhum programa aberto na frente."
        alvos, pecas = _procurar(a, U, u, h, pedido, 3.0)
        if not alvos:
            return False, f"Nao achei {pedido['alvo']} nesta tela."
        if pedido["qual"]:
            if pedido["qual"] > len(alvos):
                return False, f"So achei {len(alvos)} com esse nome."
            alvos = [alvos[pedido["qual"] - 1]]
        if so_mostrar:
            MARCAR[0](_marcas(alvos[:6]), 4.0)
            return True, f"E aqui: {_curto(alvos[0])}. Estou so mostrando, sem clicar."
        if len(alvos) > 1:
            alvos = alvos[:6]
            ESTADO.update(etapa="escolhendo", pedido=dict(pedido), alvos=_guarda(alvos), ate=time.time() + 30, janela=h,
                          nome=_curto(alvos[0]), gen=ESTADO["gen"] + 1)
            MARCAR[0](_marcas(alvos, [str(i + 1) for i in range(len(alvos))]), 30.0)
            AVISAR[0]()
            threading.Thread(target=_vigiar, daemon=True).start()
            return True, f"Achei {len(alvos)} com o nome {_curto(alvos[0])}. Qual deles? Diga o numero."
        x = alvos[0]
        if not pedido["op"].startswith("escrever") and precisa_ok(x, pecas):
            return _pedir_ok(x, pecas, pedido, h)
        return _agir(U, u, x, pedido, passo)
    return _em_thread(f, 12.0)


def _guarda(alvos) -> list:
    """So o que e preciso para achar de novo (o objeto do Windows nao passa de uma thread para outra)."""
    return [{k: x[k] for k in ("nome", "tipo", "x", "y", "w", "h", "hwnd")} for x in alvos]


def _pedir_ok(x, pecas, pedido, h):
    campos = [(_curto(c), c["valor"]) for c in pecas
              if c["tipo"] in (_CAMPO, _COMBO) and not c["senha"] and not c["borda"] and not c["fora"] and c["valor"].strip()][:4]
    ESTADO.update(etapa="confirmando", pedido=dict(pedido), alvos=_guarda([x]), campos=campos, ate=time.time() + 60, janela=h,
                  nome=_curto(x), gen=ESTADO["gen"] + 1)
    MARCAR[0](_marcas([x]), 60.0)
    AVISAR[0]()
    threading.Thread(target=_vigiar, daemon=True).start()
    return True, f"Posso clicar em {_curto(x)}?"


def aguardando() -> str:
    """"confirmando", "escolhendo" ou "" (nada pendente)."""
    if ESTADO["etapa"] and time.time() > ESTADO["ate"]:
        fechar()
    return ESTADO["etapa"]


def _vigiar() -> None:
    """Enquanto espera o ok: Esc duas vezes para tudo; passou do tempo, apaga a marca."""
    import ctypes
    u, gen, antes, ultimo = ctypes.WinDLL("user32"), ESTADO["gen"], True, 0.0
    while ESTADO["etapa"] and ESTADO["gen"] == gen:
        agora = bool(u.GetAsyncKeyState(0x1B) & 0x8000)
        if agora and not antes:
            if time.time() - ultimo < 1.2:
                fechar()
                AVISAR[0]()
                return
            ultimo = time.time()
        antes = agora
        aguardando()
        time.sleep(0.04)


def fechar() -> None:
    if ESTADO["etapa"]:
        ESTADO.update(etapa="", pedido=None, alvos=[], campos=[])
        MARCAR[0]([], 0)


def confirmar(numero: int = 1):
    """O ok da pessoa: acha de novo o mesmo botao, no mesmo lugar, e so entao clica. Se a tela mudou, nao clica."""
    etapa, pedido, alvos, h = aguardando(), ESTADO["pedido"], ESTADO["alvos"], ESTADO["janela"]
    if not etapa or not 1 <= numero <= len(alvos):
        return False, "Nao tenho nada esperando o seu ok."
    era = alvos[numero - 1]
    fechar()

    def f(passo):
        a, U = _uia()
        u = _user32()
        if not u.IsWindow(era["hwnd"]):
            return False, "Essa janela ja fechou, entao nao cliquei."
        pecas = _ler(a, U, era["hwnd"])
        iguais = [x for x in pecas if x["nome"] == era["nome"] and x["tipo"] == era["tipo"]
                  and abs(x["x"] - era["x"]) + abs(x["y"] - era["y"]) < 40]
        if not iguais:
            return False, f"A tela mudou e nao achei mais {_curto(era)} no mesmo lugar, entao nao cliquei."
        x = iguais[0]
        if etapa == "escolhendo" and not pedido["op"].startswith("escrever") and precisa_ok(x, pecas):
            return _pedir_ok(x, pecas, pedido, h)
        return _agir(U, u, x, pedido, passo)
    return _em_thread(f, 8.0)


def resposta(fala: str):
    """Resposta da pessoa a pergunta pendente: ("sim", n), ("nao", 0) ou None (nao era para ca)."""
    etapa = aguardando()
    if not etapa:
        return None
    t = re.sub(r"[^\w\s]", " ", norm(fala))
    t = re.sub(r"\s+", " ", re.sub(r"\b(jarvis|por favor)\b", " ", t)).strip()
    if re.fullmatch(r"(?:nao|para|pare|parar|cancela|cancelar|deixa(?: pra la)?|esquece|espera|nenhum(?:a)?)"
                    r"(?: (?:nao|para|clica|clique|envia|manda|precisa|quero|deixa|pode|isso|ai)){0,3}", t):
        return "nao", 0
    if etapa == "confirmando":
        if re.fullmatch(r"(?:(?:sim|pode|ok|okay|claro|isso|confirma|confirmo|confirmado|clica|manda|envia|vai|beleza|positivo|"
                        r"com certeza|bora)(?: |$)){1,3}(?:(?:enviar|clicar|mandar|apagar|sim|ver|nele|nela|ai)(?: |$)){0,2}", t):
            return "sim", 1
        return None
    nums = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6}
    m = re.fullmatch(r"(?:n?[oa] )?(?:numero |opcao )?(?:(\d)|(um|uma|dois|duas|tres|quatro|cinco|seis)|"
                     r"(primeir|segund|terceir|quart|quint|sext)[oa])", t)
    if m:
        n = int(m.group(1)) if m.group(1) else nums[m.group(2)] if m.group(2) else _ORDEM[m.group(3)]
        if 1 <= n <= len(ESTADO["alvos"]):
            return "sim", n
    return None


def _autoteste() -> None:
    casos = {
        "Jarvis, clica em Salvar.": ("clicar", "Salvar", ""), "clique no botão Enviar cadastro": ("clicar", "Enviar cadastro", ""),
        "aperta o botão de configurações": ("clicar", "configurações", ""), "clica no segundo Editar": ("clicar", "Editar", ""),
        "Escreve Maria Souza no campo Nome": ("escrever", "Nome", "Maria Souza"), "preenche o campo e-mail com ana@x.com": ("escrever", "e-mail", "ana@x.com"),
        "Preenche o Telefone com 11 90000-0000": ("escrever", "Telefone", "11 90000-0000"), "digita São Paulo na Cidade": ("escrever?", "Cidade", "São Paulo"),
        "abre a aba Pedidos": ("aba", "Pedidos", ""), "marca a caixa Aceito os termos": ("marcar", "Aceito os termos", ""),
        "você pode clicar em Entrar, por favor?": ("clicar", "Entrar", ""),
    }
    for fala, (op, alvo, texto) in casos.items():
        r = entender(fala)
        assert r and (r["op"], r["alvo"], r["texto"]) == (op, alvo, texto), (fala, r)
    assert entender("clica no segundo Editar")["qual"] == 2
    for fala in ("aperta control c", "aperta enter", "abre o Chrome", "abre uma nova aba", "fecha a aba", "salva", "toca Exaltasamba",
                 "marca uma reunião amanhã às 10", "coloca um timer de 5 minutos", "manda mensagem pro José dizendo oi",
                 "escreve uma mensagem pro João no WhatsApp dizendo que eu chego tarde", "clica aqui", "coloca música no Spotify", "pressiona f5"):
        r = entender(fala)
        assert r is None or r["op"].endswith("?"), (fala, r)

    def peca(nome, tipo=50000, x=0, y=0, **k):
        return dict({"nome": nome, "tipo": tipo, "x": x, "y": y, "w": 80, "h": 24, "fora": False, "borda": False}, **k)

    def acha(fala, pecas):
        return [(x["nome"], x["x"]) for x in escolher(entender(fala), pecas)]
    tela = [peca("Salvar como...", x=100), peca("&Salvar\tCtrl+S", x=200), peca("Salvar", 50020, x=300), peca("Nome:", 50004, y=50),
            peca("Nome", 50020, y=30), peca("E-mail *", 50004, y=90), peca("Excluir", x=10, y=200), peca("Excluir", x=10, y=300),
            peca("Salvar", x=900, borda=True)]
    assert acha("clica em salvar", tela) == [("&Salvar\tCtrl+S", 200)]
    assert acha("clica em salva", tela)[0][0].startswith("&Salvar")
    assert acha("escreve Ana no campo nome", tela) == [("Nome:", 0)] and acha("preenche o campo email com a@b", tela) == [("E-mail *", 0)]
    assert len(acha("clica em Excluir", tela)) == 2 and acha("clica em Imprimir", tela) == []
    for n in ("Enviar", "Enviar cadastro", "Excluir", "Comprar agora", "Finalizar pedido", "Send", "Delete", "Mover para lixeira e apagar"):
        assert precisa_ok(peca(n), []), n
    for n in ("Salvar", "Cancelar", "Próximo", "Abrir", "OK", "Pesquisar", "Editar"):
        assert not precisa_ok(peca(n), []), n
    sim = peca("Sim")
    assert precisa_ok(sim, [peca("Deseja excluir este arquivo?", 50020), sim]) and not precisa_ok(sim, [peca("Abrir o arquivo?", 50020), sim])
    ESTADO.update(etapa="confirmando", ate=time.time() + 9, alvos=[1])
    for f, r in (("sim", "sim"), ("pode enviar", "sim"), ("Pode clicar.", "sim"), ("não", "nao"), ("não envia", "nao"), ("Jarvis, para", "nao"),
                 ("cancela", "nao"), ("que horas são", None), ("pode abrir o Chrome", None), ("não pode", "nao")):
        assert (resposta(f) or (None,))[0] == r, f
    ESTADO.update(etapa="escolhendo", alvos=[1, 2])
    assert resposta("o segundo") == ("sim", 2) and resposta("número 1") == ("sim", 1) and resposta("5") is None
    fechar()
    assert aguardando() == ""
    print("autoteste OK: pedidos, escolha do botao, o que pede ok e as respostas")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
