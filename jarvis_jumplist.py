"""Jump Lists do Windows (o menu do botao direito nos icones da barra de tarefas).

Le os arquivos %APPDATA%\\Microsoft\\Windows\\Recent\\CustomDestinations\\*.customDestinations-ms (categorias e Tarefas que
cada programa registra, ex.: "Nova janela", "Nova conversa") e devolve os itens para o Jarvis mostrar no seu proprio menu.
Para abrir um item, grava o atalho (.lnk) que veio no arquivo numa pasta temporaria e deixa o Windows executar: assim argumentos,
apps da Microsoft Store e icones funcionam do mesmo jeito que no menu original.
So leitura: nada aqui altera os arquivos do Windows.
"""
from __future__ import annotations

import hashlib
import os
import re
import struct
import tempfile
import uuid

_CLSID_LNK = uuid.UUID("00021401-0000-0000-C000-000000000046").bytes_le
_ASSINATURA = _CLSID_LNK + b"\x4c\x00\x00\x00" + _CLSID_LNK
_RODAPE = b"\xab\xfb\xbf\xba"
_FMT_TITULO = uuid.UUID("F29F85E0-4FF9-1068-AB91-08002B27B3D9").bytes_le      # PKEY_Title (pid 2)
_FMT_AUMID = uuid.UUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3").bytes_le       # AppUserModel (pid 5 = ID)
_FMT_NOMEADO = uuid.UUID("D5CDD505-2E9C-101B-9397-08002B2CF9AE").bytes_le


def _resolver(txt: str) -> str:
    """'@{Pacote?ms-resource:///Resources/X}' -> texto no idioma do Windows (so no Windows). Sem resolver, devolve ''."""
    if not txt.startswith("@{"):
        return txt
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shlwapi.SHLoadIndirectString(txt, buf, 260, None) == 0 and buf.value:
            return buf.value
    except Exception:  # noqa: BLE001
        pass
    return ""


def _u16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _texto(d, o, n, unicode_=True):
    if unicode_:
        return d[o:o + 2 * n].decode("utf-16le", "ignore").split("\x00")[0]
    return d[o:o + n].decode("mbcs" if os.name == "nt" else "latin-1", "ignore").split("\x00")[0]


def _propriedades(bloco: bytes) -> dict:
    """PropertyStore do atalho -> {(guid_bytes, id): valor_texto}."""
    out: dict = {}
    o = 0
    try:
        while o + 4 <= len(bloco):
            tam = _u32(bloco, o)
            if tam == 0:
                break
            fim = o + tam
            fmt = bloco[o + 8:o + 24]
            p = o + 24
            while p + 4 <= fim:
                vtam = _u32(bloco, p)
                if vtam == 0:
                    break
                if fmt == _FMT_NOMEADO:
                    ntam = _u32(bloco, p + 4)
                    ident = bloco[p + 9:p + 9 + ntam].decode("utf-16le", "ignore").rstrip("\x00")
                    v = p + 9 + ntam
                else:
                    ident = _u32(bloco, p + 4)
                    v = p + 9
                tipo = _u16(bloco, v)
                if tipo == 0x1F:
                    n = _u32(bloco, v + 4)
                    out[(fmt, ident)] = bloco[v + 8:v + 8 + 2 * n].decode("utf-16le", "ignore").rstrip("\x00")
                elif tipo == 0x1E:
                    n = _u32(bloco, v + 4)
                    out[(fmt, ident)] = bloco[v + 8:v + 8 + n].decode("latin-1", "ignore").rstrip("\x00")
                p += vtam
            o = fim
    except Exception:  # noqa: BLE001
        pass
    return out


def ler_lnk(d: bytes, o: int):
    """Le um atalho .lnk que comeca em d[o:]. Devolve (dict, fim) ou (None, o)."""
    try:
        if _u32(d, o) != 0x4C:
            return None, o
        flags = _u32(d, o + 20)
        p = o + 76
        alvo = ""
        if flags & 1:                                  # HasLinkTargetIDList
            p += 2 + _u16(d, p)
        if flags & 2:                                  # HasLinkInfo
            li = p
            tam = _u32(d, li)
            cab = _u32(d, li + 4)
            lf = _u32(d, li + 8)
            if lf & 1:
                if cab >= 0x24 and _u32(d, li + 28):
                    q = li + _u32(d, li + 28)
                    j = q
                    while j + 1 < li + tam and d[j:j + 2] != b"\x00\x00":
                        j += 2
                    alvo = d[q:j].decode("utf-16le", "ignore")
                else:
                    q = li + _u32(d, li + 16)
                    j = d.index(b"\x00", q)
                    alvo = d[q:j].decode("mbcs" if os.name == "nt" else "latin-1", "ignore")
            p = li + tam
        uni = bool(flags & 0x80)
        campos = {}
        for bit, nome in ((4, "nome"), (8, "relativo"), (16, "pasta"), (32, "args"), (64, "icone")):
            if flags & bit:
                n = _u16(d, p)
                p += 2
                campos[nome] = _texto(d, p, n, uni)
                p += n * (2 if uni else 1)
        props: dict = {}
        while p + 4 <= len(d):
            tam = _u32(d, p)
            if tam < 4:
                p += 4
                break
            sig = _u32(d, p + 4)
            if sig == 0xA0000009:
                props = _propriedades(d[p + 8:p + tam])
            p += tam
        titulo = props.get((_FMT_TITULO, 2)) or props.get((_FMT_AUMID, 27)) or campos.get("nome") or ""
        return {"titulo": titulo, "args": campos.get("args") or props.get((_FMT_AUMID, 20), ""), "alvo": alvo or campos.get("relativo", ""),
                "descricao": campos.get("nome", ""), "aumid": props.get((_FMT_AUMID, 5), ""), "icone": campos.get("icone", ""),
                "categoria": props.get((_FMT_AUMID, 30), "")}, p
    except Exception:  # noqa: BLE001
        return None, o


def ler_arquivo(caminho: str) -> dict:
    """{"categorias": [{"tipo", "titulo", "itens": [{titulo, args, alvo, aumid, lnk: bytes}]}], "chaves": set}"""
    d = open(caminho, "rb").read()
    cats, chaves = [], set()
    if len(d) < 24 or _u32(d, 0) != 2:
        return {"categorias": cats, "chaves": chaves}
    n_cat = _u32(d, 4)
    p = 12
    for _ in range(min(n_cat, 20)):
        if p + 8 > len(d):
            break
        tipo = _u32(d, p)
        p += 4
        titulo = ""
        if tipo == 0:
            n = _u16(d, p)
            titulo = _texto(d, p + 2, n)
            p += 2 + 2 * n
        qtd = _u32(d, p)
        p += 4
        itens = []
        for _i in range(min(qtd, 200)):
            q = d.find(_ASSINATURA, p, p + 64)
            if q < 0:
                break
            ini = q + 16
            info, fim = ler_lnk(d, ini)
            if info is None:
                p = q + 16
                continue
            info["lnk"] = d[ini:fim]
            itens.append(info)
            p = fim
        # pula ate o rodape da categoria
        r = d.find(_RODAPE, p)
        p = (r + 4) if r >= 0 else len(d)
        cats.append({"tipo": tipo, "titulo": titulo, "itens": itens})
        for it in itens:
            if it["alvo"]:
                chaves.add(it["alvo"].lower())
            if it["aumid"]:
                chaves.add(_familia(it["aumid"]))
    return {"categorias": cats, "chaves": chaves}


def _familia(aumid: str) -> str:
    """'SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify' -> 'spotifyab.spotifymusic_zpdnekdrzrea0'."""
    return aumid.split("!")[0].lower()


def familia_do_exe(exe: str) -> str:
    """...\\WindowsApps\\Claude_19.9903.1.0_x64__pzs8sxrjxfjjc\\app\\claude.exe -> 'claude_pzs8sxrjxfjjc'."""
    m = re.search(r"\\WindowsApps\\([^\\_]+)_[^\\_]+_[^\\_]*__([^\\]+)\\", exe or "", re.I)
    return f"{m.group(1)}_{m.group(2)}".lower() if m else ""


_CACHE: dict = {}      # caminho -> (mtime, dados)


def _pasta() -> str:
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent", "CustomDestinations")


def _todos() -> list:
    pasta = _pasta()
    out = []
    try:
        nomes = [n for n in os.listdir(pasta) if n.lower().endswith(".customdestinations-ms")]
    except OSError:
        return out
    for n in nomes:
        c = os.path.join(pasta, n)
        try:
            mt = os.path.getmtime(c)
            if c not in _CACHE or _CACHE[c][0] != mt:
                _CACHE[c] = (mt, ler_arquivo(c))
            out.append(_CACHE[c][1])
        except Exception:  # noqa: BLE001
            continue
    return out


_NOMES_TIPO = {1: "Frequentes", 2: "Tarefas"}


def menus_do_app(exe: str, pasta_dir: str = "") -> list:
    """Grupos de itens do botao direito para este programa: [{"titulo": str, "itens": [{"titulo", "lnk", ...}]}]."""
    chaves = {os.path.normcase(exe or "").lower(), (exe or "").lower()}
    fam = familia_do_exe(exe)
    if fam:
        chaves.add(fam)
    grupos: dict = {}
    ordem: list = []
    for arq in _todos():
        if not (arq["chaves"] & chaves):
            continue
        for cat in arq["categorias"]:
            nome = _resolver(cat["titulo"]) or _NOMES_TIPO.get(cat["tipo"], "")
            for it in cat["itens"]:
                it["titulo"] = _resolver(it["titulo"])
                if not it["titulo"]:
                    continue
                nome = nome or _resolver(it.get("categoria", "")) or "Recentes"
                if nome not in grupos:
                    grupos[nome] = []
                    ordem.append(nome)
                if any(x["titulo"] == it["titulo"] for x in grupos[nome]):
                    continue
                grupos[nome].append(it)
    # Tarefas por ultimo (como no Windows), o resto na ordem do arquivo
    ordem.sort(key=lambda n: n == "Tarefas")
    return [{"titulo": n, "itens": grupos[n][:12]} for n in ordem if grupos[n]]


def aumid_do_exe(exe: str) -> str:
    """AppUserModelID de um app da Microsoft Store, achado nos Jump Lists (para abrir pelo shell:AppsFolder)."""
    fam = familia_do_exe(exe)
    if not fam:
        return ""
    for pasta_arq in _todos():
        for cat in pasta_arq["categorias"]:
            for it in cat["itens"]:
                if it["aumid"] and _familia(it["aumid"]) == fam:
                    return it["aumid"]
    return ""


def abrir_app(exe: str) -> bool:
    """Abre o programa. Apps da Store (WindowsApps) nao abrem pelo .exe: usa o AppUserModelID."""
    try:
        if "\\windowsapps\\" in (exe or "").lower():
            aumid = aumid_do_exe(exe)
            if aumid:
                os.startfile("shell:AppsFolder\\" + aumid)  # noqa: S606
                return True
        os.startfile(exe)  # noqa: S606
        return True
    except Exception:  # noqa: BLE001
        return False


def abrir_item(item: dict) -> bool:
    """Grava o atalho num arquivo temporario e pede ao Windows para abrir."""
    try:
        if item.get("aumid") and not item.get("alvo"):          # item de app da Store (ex.: Spotify > artista)
            args = item.get("args", "")
            if args.startswith("--uri="):
                os.startfile(args[6:])  # noqa: S606
            else:
                os.startfile("shell:AppsFolder\\" + item["aumid"])  # noqa: S606
            return True
        pasta = os.path.join(tempfile.gettempdir(), "jarvis_jl")
        os.makedirs(pasta, exist_ok=True)
        nome = hashlib.sha1(item["lnk"]).hexdigest()[:16] + ".lnk"
        arq = os.path.join(pasta, nome)
        with open(arq, "wb") as f:
            f.write(item["lnk"])
        os.startfile(arq)  # noqa: S606
        return True
    except Exception:  # noqa: BLE001
        return False
