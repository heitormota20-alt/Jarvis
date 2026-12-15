"""Varredura de disco do Jarvis (estilo MangoDisk): so LE, e so manda para a LIXEIRA depois do seu clique.

Procura, em Downloads e na Area de Trabalho:
  - instaladores antigos (.exe .msi .iso .img .zip .rar .7z com mais de 90 dias sem mexer)
  - duplicados (mesmo conteudo, confirmado lendo o arquivo inteiro; fica o mais antigo)
  - arquivos grandes (500 MB+): so aparecem no relatorio, o Jarvis NUNCA oferece apagar esses

Regras: nada e apagado sem o clique em "Aprovar" na ilha; apagar = mandar para a Lixeira (da para restaurar);
sem mexer no registro e sem "otimizacoes automaticas"; so pastas suas, nunca Windows/Arquivos de Programas.

Uso solto (so relatorio, nao apaga nada):  python jarvis_disco.py [pasta ...]   |   --autoteste
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

SUFIXOS_INSTALADOR = {".exe", ".msi", ".iso", ".img", ".zip", ".rar", ".7z"}
PASTAS_PULAR = {"windows", "system32", "program files", "program files (x86)", "appdata", "$recycle.bin", ".git", "node_modules"}
LIMITE_HASH = 2 * 1024**3          # duplicados acima de 2 GB nao sao comparados (leitura demorada demais)
PLANO: dict = {"relatorio": None, "quando": 0.0}      # ultimo relatorio (a ilha le daqui)


@dataclass
class Item:
    caminho: str
    tamanho: int
    mtime: float
    motivo: str


@dataclass
class Relatorio:
    instaladores: list = field(default_factory=list)
    duplicados: list = field(default_factory=list)
    grandes: list = field(default_factory=list)
    arquivos: int = 0
    bytes: int = 0
    raizes: list = field(default_factory=list)

    def liberavel(self) -> int:
        """Bytes que as categorias aprovaveis (instaladores + duplicados) liberam, contando cada arquivo uma vez."""
        vistos = {}
        for i in self.instaladores + self.duplicados:
            vistos[i.caminho] = i.tamanho
        return sum(vistos.values())

    def texto(self) -> str:
        linhas = [f"Varri {self.arquivos} arquivos ({fmt(self.bytes)}). Da pra liberar {fmt(self.liberavel())} (sem apagar nada ainda)."]
        for nome, lista in (("Instaladores antigos", self.instaladores), ("Duplicados", self.duplicados),
                            ("Arquivos grandes (so informativo)", self.grandes)):
            if lista:
                linhas.append(f"\n[{nome}] {len(lista)} itens, {fmt(sum(i.tamanho for i in lista))}")
                for i in sorted(lista, key=lambda x: -x.tamanho)[:5]:
                    linhas.append(f"  {fmt(i.tamanho):>10}  {i.caminho}  ({i.motivo})")
        return "\n".join(linhas)


def fmt(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def raizes_padrao() -> list:
    casa = Path.home()
    return [p for p in (casa / "Downloads", casa / "Desktop", casa / "Área de Trabalho") if p.exists()]


def _hash_inteiro(caminho: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with caminho.open("rb") as f:
            while True:
                bloco = f.read(1024 * 1024)
                if not bloco:
                    break
                h.update(bloco)
        return h.hexdigest()
    except OSError:
        return None


def varrer(raizes=None, *, dias_antigo: int = 90, grande_bytes: int = 500 * 1024**2, agora: float | None = None) -> Relatorio:
    agora = time.time() if agora is None else agora
    rel = Relatorio()
    raizes = [Path(r).expanduser() for r in (raizes or raizes_padrao())]
    rel.raizes = [str(r) for r in raizes]
    por_tamanho: dict = {}
    for raiz in raizes:
        if not raiz.exists():
            continue
        for pasta, subs, nomes in os.walk(raiz):
            subs[:] = [d for d in subs if d.lower() not in PASTAS_PULAR]
            for nome in nomes:
                caminho = Path(pasta) / nome
                try:
                    if caminho.is_symlink():
                        continue
                    st = caminho.stat()
                except OSError:
                    continue
                rel.arquivos += 1
                rel.bytes += st.st_size
                idade = (agora - st.st_mtime) / 86400
                if caminho.suffix.lower() in SUFIXOS_INSTALADOR and idade >= dias_antigo:
                    rel.instaladores.append(Item(str(caminho), st.st_size, st.st_mtime, f"sem mexer ha {idade:.0f} dias"))
                if st.st_size >= grande_bytes:
                    rel.grandes.append(Item(str(caminho), st.st_size, st.st_mtime, f"maior que {fmt(grande_bytes)}"))
                if 0 < st.st_size <= LIMITE_HASH:
                    por_tamanho.setdefault(st.st_size, []).append((caminho, st.st_mtime))
    for tamanho, grupo in por_tamanho.items():
        if len(grupo) < 2:
            continue
        por_hash: dict = {}
        for caminho, mt in grupo:
            d = _hash_inteiro(caminho)
            if d:
                por_hash.setdefault(d, []).append((caminho, mt))
        for iguais in por_hash.values():
            iguais.sort(key=lambda x: x[1])                    # o mais antigo fica
            for caminho, mt in iguais[1:]:
                rel.duplicados.append(Item(str(caminho), tamanho, mt, f"copia de {iguais[0][0].name}"))
    # um arquivo que e instalador antigo E duplicado so conta numa lista (a de instaladores)
    inst = {i.caminho for i in rel.instaladores}
    rel.duplicados = [d for d in rel.duplicados if d.caminho not in inst]
    PLANO["relatorio"], PLANO["quando"] = rel, time.time()
    return rel


# ----------------------------------------------------------------------------- apagar = Lixeira (so apos aprovacao)
def _dentro_das_raizes(caminho: str, raizes) -> bool:
    try:
        c = Path(caminho).resolve()
        return any(c.is_relative_to(Path(r).resolve()) for r in raizes)
    except (OSError, ValueError):
        return False


def _para_lixeira_windows(caminhos: list) -> bool:
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = "\0".join(caminhos) + "\0\0"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI      # ALLOWUNDO = vai para a Lixeira
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted


def mandar_para_lixeira(itens: list, raizes: list, mover=None) -> tuple:
    """Manda os itens para a Lixeira. So chame depois do clique em Aprovar. Devolve (quantos, bytes).

    Pula o que mudou desde a varredura (tamanho/data diferentes), o que saiu das pastas varridas e qualquer link.
    `mover(lista_de_caminhos)` e injetavel para teste; no Windows usa a Lixeira de verdade.
    """
    boa = []
    for it in itens:
        try:
            p = Path(it.caminho)
            if p.is_symlink() or not p.is_file() or not _dentro_das_raizes(it.caminho, raizes):
                continue
            st = p.stat()
            if st.st_size != it.tamanho or abs(st.st_mtime - it.mtime) > 2:
                continue
            boa.append(it)
        except OSError:
            continue
    if not boa:
        return 0, 0
    if mover is None:
        if sys.platform != "win32":
            raise RuntimeError("Lixeira so no Windows")
        mover = _para_lixeira_windows
    mover([i.caminho for i in boa])
    ficaram = [i for i in boa if Path(i.caminho).exists()]
    feitos = [i for i in boa if i not in ficaram]
    return len(feitos), sum(i.tamanho for i in feitos)


def pedido_para_ilha(rel: Relatorio) -> dict:
    """Resumo no formato do cartao da ilha."""
    partes = []
    if rel.instaladores:
        partes.append(f"Instaladores antigos {len(rel.instaladores)} · {fmt(sum(i.tamanho for i in rel.instaladores))}")
    if rel.duplicados:
        partes.append(f"Duplicados {len(rel.duplicados)} · {fmt(sum(i.tamanho for i in rel.duplicados))}")
    if rel.grandes:
        partes.append(f"Grandes {len(rel.grandes)} (so aviso)")
    return {"titulo": f"Limpar {fmt(rel.liberavel())} do disco?" if rel.liberavel() else "Disco em dia",
            "texto": " | ".join(partes) or "Nada para limpar em Downloads e Área de Trabalho."}


def _ilha():
    for nome in ("jarvis_ilha", "__main__"):
        m = sys.modules.get(nome)
        il = getattr(m, "_ILHA", [None])[0] if m else None
        if il is not None:
            return il
    return None


def analisar_e_perguntar(il=None, avisar=None) -> None:
    """Varre em segundo plano e poe na ilha o cartao "Limpar X do disco?" com Negar / Aprovar.

    So aprovar manda para a Lixeira. `avisar(texto)` (opcional) recebe a frase para falar.
    """
    import threading

    def trabalho():
        il_ = il or _ilha()
        try:
            rel = varrer()
        except Exception as e:  # noqa: BLE001
            if avisar:
                avisar(f"Não consegui varrer o disco: {e}")
            return
        ped = pedido_para_ilha(rel)
        if avisar:
            avisar(ped["titulo"] if rel.liberavel() else "Disco em dia, não achei nada pra limpar em Downloads e Área de Trabalho.")
        if il_ is None or not rel.liberavel():
            return
        itens = rel.instaladores + [d for d in rel.duplicados]

        def negar():
            il_.aviso = None
            print("[disco] limpeza negada")

        def aprovar():
            il_.aviso = None
            try:
                n, b = mandar_para_lixeira(itens, rel.raizes)
            except Exception as e:  # noqa: BLE001
                il_.empurrar_aviso({"app": "Sistema", "titulo": "Limpeza não feita", "texto": str(e)[:120], "tipo": "notif", "dur": 6.0})
                return
            print(f"[disco] {n} arquivos para a Lixeira ({fmt(b)})")
            il_.empurrar_aviso({"app": "Sistema", "titulo": "Mandei para a Lixeira",
                                "texto": f"{n} arquivos · {fmt(b)} (dá pra restaurar pela Lixeira)", "tipo": "notif", "dur": 7.0})
        il_.empurrar_aviso({"app": "Sistema", "titulo": ped["titulo"], "texto": ped["texto"], "tipo": "saude", "dur": 30.0,
                            "botoes": [("Negar", False, negar), ("Aprovar", True, aprovar)]})
    threading.Thread(target=trabalho, daemon=True).start()


def criar_ponto_restauracao(rodar=None) -> tuple:
    """Cria um ponto de restauracao do Windows (so chame depois do Sim). O Windows mostra o pedido de administrador;
    se a pessoa negar, nada acontece. O Windows so aceita 1 ponto a cada 24 h e precisa da Protecao do Sistema ligada."""
    cmd = ("try { $p = Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -PassThru -ErrorAction Stop -ArgumentList "
           "'-NoProfile -Command Checkpoint-Computer -Description Jarvis -RestorePointType MODIFY_SETTINGS' } catch { exit 2 }; "
           "if (-not $p) { exit 2 }; exit $p.ExitCode")
    if rodar is None:
        if sys.platform != "win32":
            return False, "Ponto de restauração só no Windows."
        import subprocess

        def rodar(c):
            return subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True,
                                  timeout=600, creationflags=0x08000000).returncode
    try:
        cod = rodar(cmd)
    except Exception as e:  # noqa: BLE001
        return False, f"Não criei o ponto de restauração: {str(e)[:80]}"
    if cod == 0:
        return True, "Ponto de restauração criado. Se o Windows já tinha criado um nas últimas 24 horas, ele mantém o anterior."
    return False, "Não criei o ponto de restauração (pedido de administrador negado ou Proteção do Sistema desligada)."


def _autoteste() -> None:
    with tempfile.TemporaryDirectory(prefix="jarvis-disco-") as tmp:
        base = Path(tmp)
        (base / "velho.iso").write_bytes(b"y" * 200)
        velho = time.time() - 200 * 86400
        os.utime(base / "velho.iso", (velho, velho))
        (base / "novo.iso").write_bytes(b"w" * 300)
        (base / "a.bin").write_bytes(b"z" * 400)
        os.utime(base / "a.bin", (velho - 10, velho - 10))
        (base / "b.bin").write_bytes(b"z" * 400)
        (base / "c.bin").write_bytes(b"q" * 400)                 # mesmo tamanho, conteudo diferente: nao e duplicado
        (base / "grande.dat").write_bytes(b"g" * 5000)
        rel = varrer([base], grande_bytes=4000)
        assert [Path(i.caminho).name for i in rel.instaladores] == ["velho.iso"], rel.instaladores
        assert [Path(i.caminho).name for i in rel.duplicados] == ["b.bin"], rel.duplicados      # fica o mais antigo (a.bin)
        assert [Path(i.caminho).name for i in rel.grandes] == ["grande.dat"]
        assert rel.liberavel() == 200 + 400, rel.liberavel()
        assert len(list(base.iterdir())) == 6                    # varrer nao apagou nada
        pedido = pedido_para_ilha(rel)
        assert pedido["titulo"].startswith("Limpar "), pedido
        # aprovar -> lixeira (falsa aqui): so o que ainda bate com a varredura
        (base / "b.bin").write_bytes(b"z" * 401)                  # mudou depois da varredura: tem que ser pulado
        os.utime(base / "b.bin", (time.time(), time.time()))
        movidos = []

        def lixeira_falsa(caminhos):
            movidos.extend(caminhos)
            for c in caminhos:
                os.remove(c)
        n, b = mandar_para_lixeira(rel.instaladores + rel.duplicados, [str(base)], mover=lixeira_falsa)
        assert (n, b) == (1, 200) and [Path(c).name for c in movidos] == ["velho.iso"], (n, b, movidos)
        # fora das pastas varridas: recusa
        assert mandar_para_lixeira(rel.grandes, [str(base / "outra")], mover=lixeira_falsa) == (0, 0)
    assert criar_ponto_restauracao(lambda c: 0)[0] and not criar_ponto_restauracao(lambda c: 1)[0]
    print("autoteste OK: instaladores antigos, duplicados (fica o mais antigo), grandes so informativo, "
          "nada apagado na varredura, lixeira so do que nao mudou")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
    else:
        print(varrer([a for a in sys.argv[1:] if not a.startswith("-")] or None).texto())
