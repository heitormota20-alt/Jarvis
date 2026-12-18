"""Jarvis.exe: o Python do Jarvis com nome e icone proprios (no Gerenciador de Tarefas aparece "Jarvis", nao "Python").

Copia o python.exe da instalacao (o mesmo que o .venv usa) para .venv\\Scripts\\Jarvis.exe, troca a descricao
(recurso de versao) e o icone pelo jarvis.ico, e copia as DLLs do Python ao lado. Como o pyvenv.cfg fica na pasta
de cima, o Jarvis.exe ja abre com as bibliotecas do .venv. So troca o Jarvis.exe depois de testar a copia nova.
O jarvis_silencioso.cmd usa o Jarvis.exe quando ele existe (e cai no python.exe se nao existir).

    garantir() -> caminho do Jarvis.exe, ou "" se nao deu (nada muda; o Jarvis continua como Python)
    python jarvis_exe.py            cria/atualiza agora e mostra o resultado
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import struct
import subprocess
import sys
from ctypes import wintypes

PASTA = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(PASTA, ".venv", "Scripts")
ALVO = os.path.join(SCRIPTS, "Jarvis.exe")
MARCA = os.path.join(SCRIPTS, "Jarvis.exe.json")
ICO = os.path.join(PASTA, "jarvis.ico")
DLLS = ("python3.dll", "python313.dll", "vcruntime140.dll", "vcruntime140_1.dll")
RT_ICON, RT_GROUP_ICON, RT_VERSION = 3, 14, 16
VERSAO_MARCA = 1          # suba quando mudar o jeito de montar o exe (forca refazer)


def _base() -> str:
    """Pasta do Python que o .venv usa (linha 'home' do pyvenv.cfg)."""
    try:
        with open(os.path.join(PASTA, ".venv", "pyvenv.cfg"), encoding="utf-8") as f:
            for linha in f:
                k, _, v = linha.partition("=")
                if k.strip().lower() == "home":
                    return v.strip()
    except OSError:
        pass
    return ""


def _versao_jarvis() -> str:
    for arq in (os.path.join(PASTA, "instalador", "VERSAO"), os.path.join(PASTA, ".jarvis_versao_instalador")):
        try:
            with open(arq, encoding="utf-8-sig") as f:
                v = f.read().strip()
            if v:
                return v
        except OSError:
            pass
    return "1.0"


# ------------------------------------------------------------------ recurso de versao (VS_VERSIONINFO)
def _pad4(b: bytes) -> bytes:
    return b + b"\0" * (-len(b) % 4)


def _bloco(chave: str, valor: bytes, filhos: list, tipo: int, tam_valor: int) -> bytes:
    cab_chave = _pad4(struct.pack("<HHH", 0, tam_valor, tipo) + (chave + "\0").encode("utf-16-le"))
    corpo = cab_chave + _pad4(valor) + b"".join(_pad4(f) for f in filhos)
    return struct.pack("<H", len(corpo)) + corpo[2:]


def _texto(chave: str, valor: str) -> bytes:
    v = (valor + "\0").encode("utf-16-le")
    return _bloco(chave, v, [], 1, len(v) // 2)


def versao_recurso(versao: str) -> bytes:
    nums = [int(x) for x in (versao.split(".") + ["0", "0", "0", "0"])[:4] if x.isdigit()] + [0, 0, 0, 0]
    ms, ls = (nums[0] << 16) | nums[1], (nums[2] << 16) | nums[3]
    fixo = struct.pack("<13I", 0xFEEF04BD, 0x00010000, ms, ls, ms, ls, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    textos = [_texto("CompanyName", "Jarvis"), _texto("FileDescription", "Jarvis"),
              _texto("FileVersion", versao), _texto("InternalName", "Jarvis"),
              _texto("OriginalFilename", "Jarvis.exe"), _texto("ProductName", "Jarvis"),
              _texto("ProductVersion", versao)]
    tabela = _bloco("040904B0", b"", textos, 1, 0)
    sfi = _bloco("StringFileInfo", b"", [tabela], 1, 0)
    var = _bloco("Translation", struct.pack("<HH", 0x0409, 0x04B0), [], 0, 4)
    vfi = _bloco("VarFileInfo", b"", [var], 1, 0)
    return _bloco("VS_VERSION_INFO", fixo, [sfi, vfi], 0, len(fixo))


# ------------------------------------------------------------------ icone (.ico -> RT_ICON + RT_GROUP_ICON)
def icone_recursos(ico: bytes):
    _, tipo, n = struct.unpack_from("<HHH", ico, 0)
    if tipo != 1 or n < 1:
        raise ValueError("ico invalido")
    imagens, grupo = [], struct.pack("<HHH", 0, 1, n)
    for i in range(n):
        w, h, cores, res, planos, bits, tam, ofs = struct.unpack_from("<BBBBHHII", ico, 6 + 16 * i)
        imagens.append(ico[ofs:ofs + tam])
        grupo += struct.pack("<BBBBHHIH", w, h, cores, res, planos, bits, tam, i + 1)
    return imagens, grupo


# ------------------------------------------------------------------ edicao do exe (API do Windows)
def _api():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.BeginUpdateResourceW.restype = wintypes.HANDLE
    k.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    k.UpdateResourceW.restype = wintypes.BOOL
    k.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    k.EndUpdateResourceW.restype = wintypes.BOOL
    k.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    k.LoadLibraryExW.restype = wintypes.HMODULE
    k.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    k.FreeLibrary.argtypes = [wintypes.HMODULE]
    return k


def _existentes(k, caminho: str) -> list:
    """[(tipo, nome, idioma)] dos icones e da versao que o exe ja tem (para apagar antes de por os do Jarvis)."""
    saida = []
    mod = k.LoadLibraryExW(caminho, None, 0x00000002 | 0x00000020)   # AS_DATAFILE | AS_IMAGE_RESOURCE
    if not mod:
        return saida
    NOMES = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    LANGS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p)
    k.EnumResourceNamesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, NOMES, ctypes.c_void_p]
    k.EnumResourceLanguagesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, LANGS, ctypes.c_void_p]
    try:
        for tipo in (RT_GROUP_ICON, RT_ICON, RT_VERSION):
            nomes = []

            def cb_nome(_m, _t, nome, _p):
                v = nome or 0
                nomes.append(v if v < 0x10000 else ctypes.wstring_at(v))
                return True
            f_nome = NOMES(cb_nome)
            k.EnumResourceNamesW(mod, tipo, f_nome, None)
            for nome in nomes:
                langs = []

                def cb_lang(_m, _t, _n, lang, _p):
                    langs.append(lang)
                    return True
                f_lang = LANGS(cb_lang)
                ptr = ctypes.c_wchar_p(nome) if isinstance(nome, str) else nome
                k.EnumResourceLanguagesW(mod, tipo, ptr if isinstance(nome, int) else ctypes.cast(ptr, ctypes.c_void_p), f_lang, None)
                saida += [(tipo, nome, lg) for lg in langs]
    finally:
        k.FreeLibrary(mod)
    return saida


def montar(origem: str, destino: str, ico: bytes | None, versao: str) -> None:
    shutil.copyfile(origem, destino)
    k = _api()
    velhos = _existentes(k, destino)
    h = k.BeginUpdateResourceW(destino, False)
    if not h:
        raise OSError(f"BeginUpdateResource falhou ({ctypes.get_last_error()})")
    ok = False
    guardar = []          # mantem os buffers vivos ate o EndUpdateResource

    def por(tipo, nome, lang, dados):
        if dados is None:
            nome_p = ctypes.c_wchar_p(nome) if isinstance(nome, str) else nome
            guardar.append(nome_p)
            arg_nome = ctypes.cast(nome_p, ctypes.c_void_p) if isinstance(nome, str) else nome
            if not k.UpdateResourceW(h, tipo, arg_nome, lang, None, 0):
                raise OSError(f"apagar recurso falhou ({ctypes.get_last_error()})")
            return
        buf = ctypes.create_string_buffer(dados, len(dados))
        guardar.append(buf)
        if not k.UpdateResourceW(h, tipo, nome, lang, buf, len(dados)):
            raise OSError(f"UpdateResource falhou ({ctypes.get_last_error()})")
    try:
        for tipo, nome, lang in velhos:
            if ico is not None or tipo == RT_VERSION:
                por(tipo, nome, lang, None)
        if ico is not None:
            imagens, grupo = icone_recursos(ico)
            for i, img in enumerate(imagens, 1):
                por(RT_ICON, i, 0x0409, img)
            por(RT_GROUP_ICON, 1, 0x0409, grupo)
        por(RT_VERSION, 1, 0x0409, versao_recurso(versao))
        ok = True
    finally:
        if not k.EndUpdateResourceW(h, not ok) and ok:
            raise OSError(f"EndUpdateResource falhou ({ctypes.get_last_error()})")


def _assinatura(base: str) -> dict:
    py = os.path.join(base, "python.exe")
    st = os.stat(py)
    ico = os.stat(ICO) if os.path.exists(ICO) else None
    return {"v": VERSAO_MARCA, "py": [st.st_size, int(st.st_mtime)], "ico": [ico.st_size, int(ico.st_mtime)] if ico else None}


def garantir() -> str:
    """Cria ou atualiza o Jarvis.exe quando falta ou quando o Python/icone mudou. Devolve o caminho ou ""."""
    if os.name != "nt" or not os.path.isdir(SCRIPTS):
        return ""
    base = _base()
    if not base or not os.path.exists(os.path.join(base, "python.exe")):
        return ""
    try:
        assin = _assinatura(base)
        try:
            with open(MARCA, encoding="utf-8") as f:
                if json.load(f) == assin and os.path.exists(ALVO):
                    return ALVO
        except (OSError, ValueError):
            pass
        for dll in DLLS:
            o, d = os.path.join(base, dll), os.path.join(SCRIPTS, dll)
            if os.path.exists(o) and (not os.path.exists(d) or os.path.getsize(d) != os.path.getsize(o)):
                try:
                    shutil.copyfile(o, d)
                except OSError:
                    if not os.path.exists(d):
                        raise
        novo = os.path.join(SCRIPTS, "Jarvis.novo.exe")
        ico = None
        if os.path.exists(ICO):
            with open(ICO, "rb") as f:
                ico = f.read()
        try:
            montar(os.path.join(base, "python.exe"), novo, ico, _versao_jarvis())
        except Exception:  # noqa: BLE001
            montar(os.path.join(base, "python.exe"), novo, None, _versao_jarvis())   # sem icone, so o nome
        # so troca depois de ver que a copia abre com as bibliotecas do Jarvis
        r = subprocess.run([novo, "-c", "import sys, PySide6; print(sys.prefix)"], capture_output=True, text=True,
                           timeout=60, creationflags=0x08000000, check=False)
        if r.returncode != 0 or ".venv" not in (r.stdout or ""):
            os.remove(novo)
            return ALVO if os.path.exists(ALVO) else ""
        if os.path.exists(ALVO):
            velho = os.path.join(SCRIPTS, "Jarvis.velho.exe")
            try:
                if os.path.exists(velho):
                    os.remove(velho)
            except OSError:
                pass
            try:
                os.replace(ALVO, velho)     # aberto, o exe nao pode ser apagado, mas pode mudar de nome
            except OSError:
                os.remove(novo)
                return ALVO
        os.replace(novo, ALVO)
        with open(MARCA, "w", encoding="utf-8") as f:
            json.dump(assin, f)
        return ALVO
    except Exception as e:  # noqa: BLE001
        print("Jarvis.exe:", str(e)[:120])
        return ALVO if os.path.exists(ALVO) else ""


if __name__ == "__main__":
    print(garantir() or "nao deu para criar o Jarvis.exe")
    sys.exit(0)
