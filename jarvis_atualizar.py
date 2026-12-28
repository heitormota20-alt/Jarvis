"""Atualizador do Jarvis: roda antes de abrir e traz a versao mais nova do GitHub (sem PowerShell, sem fazer nada).

- Compara o commit mais recente de https://github.com/heitormota20-alt/Jarvis com o que esta instalado (.jarvis_versao).
- Baixa os jarvis_*.py novos, confere se compilam e so entao troca (guarda copia em _backup/).
- Troca todos ou nenhum: se um arquivo falhar, volta tudo como estava e tenta de novo na proxima vez.
- Sem internet ou qualquer erro: segue com o que ja esta na pasta, sem atrapalhar.
Desligar: "atualizar_sozinho": false no jarvis_config.json.
"""
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

try:
    import jarvis_rede  # noqa: F401  (certificados pelo Windows)
except Exception:  # noqa: BLE001
    pass

REPO = "heitormota20-alt/Jarvis"
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_VERSAO = os.path.join(PASTA, ".jarvis_versao")
CABECALHO = {"User-Agent": "jarvis-atualizador"}


def _get(url: str, aceita: str = "", tempo: float = 8.0) -> bytes:
    req = urllib.request.Request(url, headers={**CABECALHO, **({"Accept": aceita} if aceita else {})})
    for espera in (1.5, 3.0, None):
        try:
            with urllib.request.urlopen(req, timeout=tempo) as r:
                return r.read()
        except urllib.error.HTTPError as e:     # GitHub cheio por um instante (503, 429): insiste; o resto nao adianta repetir
            if espera is None or (e.code != 429 and e.code < 500):
                raise
            time.sleep(espera)


def _sha_blob(dados: bytes) -> str:
    """Mesma conta que o git faz: serve para conferir que o arquivo baixado e exatamente o do commit."""
    return hashlib.sha1(b"blob %d\0" % len(dados) + dados).hexdigest()


def _trocar_tudo(baixados: dict) -> list:
    """Troca todos os arquivos ou nenhum. Se um falhar (em uso, sem espaco...), devolve os que ja tinham sido
    trocados e repassa o erro, para a pasta nunca ficar com parte nova e parte velha."""
    backup = os.path.join(PASTA, "_backup")
    os.makedirs(backup, exist_ok=True)
    novos, trocados = [], []
    try:
        for nome, dados in baixados.items():       # 1) prepara tudo ao lado, sem tocar no que esta em uso
            destino = os.path.join(PASTA, nome)
            existia = os.path.exists(destino)
            if existia:
                with open(destino, "rb") as f:
                    if f.read() == dados:
                        continue
                shutil.copy2(destino, os.path.join(backup, nome))
            novos.append((nome, destino, existia))
            with open(destino + ".novo", "wb") as f:
                f.write(dados)
        for nome, destino, existia in novos:       # 2) so entao troca
            os.replace(destino + ".novo", destino)
            trocados.append((nome, destino, existia))
    except OSError:
        for nome, destino, existia in reversed(trocados):
            try:
                if existia:      # copy2 guarda a data do arquivo: a ilha nao reinicia a toa
                    shutil.copy2(os.path.join(backup, nome), destino + ".novo")
                    os.replace(destino + ".novo", destino)
                else:
                    os.remove(destino)
            except OSError as e:
                print("[atualizador] nao consegui devolver", nome, "-", str(e)[:60])
        for _nome, destino, _existia in novos:
            try:
                os.remove(destino + ".novo")
            except OSError:
                pass
        raise
    return [nome for nome, _destino, _existia in novos]


def main(forcar: bool = False) -> str:
    """Devolve o que aconteceu: "atualizado", "em_dia", "sem_rede", "erro" ou "desligado".
    forcar=True (botao "Procurar atualizacao"): procura mesmo com "atualizar_sozinho" desligado."""
    try:
        with open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8-sig") as f:
            if not forcar and json.load(f).get("atualizar_sozinho", True) is False:
                return "desligado"
    except (OSError, ValueError):
        pass
    try:
        novo = _get(f"https://api.github.com/repos/{REPO}/commits/main", "application/vnd.github.sha").decode().strip()
    except Exception as e:  # noqa: BLE001
        print("[atualizador] sem acesso ao GitHub agora:", str(e)[:80])
        return "sem_rede"
    try:
        with open(ARQ_VERSAO, encoding="utf-8-sig") as f:
            atual = f.read().strip()
    except OSError:
        atual = ""
    if not novo or novo == atual:
        print("[atualizador] ja esta na versao mais nova")
        return "em_dia"
    try:
        itens = json.loads(_get(f"https://api.github.com/repos/{REPO}/contents/?ref={novo}"))
        alvo = [i for i in itens if i.get("type") == "file" and i["name"].startswith("jarvis_") and i["name"].endswith(".py")
                and i["name"] != "jarvis_atualizar.py"]
        baixados = {}
        for i in alvo:
            # endereco fixo no commit; o "raw" as vezes serve copia velha logo apos um envio, entao confere o hash
            # do git e, se nao bater, pega o arquivo pela API (sempre exato)
            dados = _get(f"https://raw.githubusercontent.com/{REPO}/{novo}/{i['name']}", tempo=30)
            if _sha_blob(dados) != i.get("sha"):
                dados = _get(f"https://api.github.com/repos/{REPO}/contents/{i['name']}?ref={novo}",
                             "application/vnd.github.raw", tempo=30)
                if _sha_blob(dados) != i.get("sha"):
                    raise ValueError(f"{i['name']} ainda nao bate com o commit {novo[:7]}; tento de novo na proxima vez")
            compile(dados, i["name"], "exec")          # so troca se o arquivo novo esta integro
            baixados[i["name"]] = dados
    except Exception as e:  # noqa: BLE001
        print("[atualizador] nao consegui baixar a atualizacao:", str(e)[:100])
        return "erro"
    if not baixados:
        return "em_dia"
    try:
        mudou = _trocar_tudo(baixados)
    except OSError as e:        # nao grava a versao: a proxima procura tenta de novo
        print("[atualizador] nao consegui trocar os arquivos, fica a versao de antes:", str(e)[:100])
        return "erro"
    with open(ARQ_VERSAO, "w", encoding="utf-8") as f:
        f.write(novo)
    try:      # numero da versao (1.0.18...) para o menu e o "Procurar atualizacao"
        v = _get(f"https://raw.githubusercontent.com/{REPO}/{novo}/instalador/VERSAO").decode("utf-8-sig").strip()
        if v and v[0].isdigit():
            with open(os.path.join(PASTA, ".jarvis_versao_instalador"), "w", encoding="utf-8") as f:
                f.write(v)
    except Exception:  # noqa: BLE001
        pass
    print("[atualizador] atualizado:", ", ".join(mudou) if mudou else "nada mudou", "(" + novo[:7] + ")")
    return "atualizado" if mudou else "em_dia"


def _autoteste_insistir() -> None:
    """GitHub respondendo 503 duas vezes: a terceira tentativa vale. 404 nao se repete."""
    import io
    abrir, dormir, pedidos = urllib.request.urlopen, time.sleep, []
    respostas = [503, 503, 200, 404]

    def falso(req, timeout=0):
        codigo = respostas[len(pedidos)]
        pedidos.append(codigo)
        if codigo != 200:
            raise urllib.error.HTTPError(req.full_url, codigo, "teste", None, None)
        return io.BytesIO(b"ok")
    urllib.request.urlopen, time.sleep = falso, lambda _s: None
    try:
        assert _get("https://exemplo") == b"ok" and len(pedidos) == 3
        try:
            _get("https://exemplo")
            raise AssertionError("404 deveria falhar")
        except urllib.error.HTTPError:
            assert len(pedidos) == 4
    finally:
        urllib.request.urlopen, time.sleep = abrir, dormir


def _autoteste() -> None:
    """Sem internet e numa pasta temporaria: atualizacao normal, arquivo bloqueado e queda no meio do download."""
    import tempfile
    global PASTA, ARQ_VERSAO, _get
    antes, troca = (PASTA, ARQ_VERSAO, _get), os.replace
    velho, novo = b"x = 1\n", b"x = 2\n"
    nomes = ("jarvis_a.py", "jarvis_b.py", "jarvis_c.py")      # o "c" so existe na versao nova
    caiu = [""]

    def get_falso(url, aceita="", tempo=8.0):
        if caiu[0] and caiu[0] in url:
            raise OSError("sem internet")
        if url.endswith("/commits/main"):
            return b"novo"
        if "/contents/?ref=" in url:
            return json.dumps([{"type": "file", "name": n, "sha": _sha_blob(novo)} for n in nomes]).encode()
        return b"1.0.99" if url.endswith("VERSAO") else novo

    def ler(nome):
        with open(os.path.join(PASTA, nome), "rb") as f:
            return f.read()

    def intacta():
        return (ler("jarvis_a.py") == ler("jarvis_b.py") == velho and ler(".jarvis_versao") == b"velho"
                and not os.path.exists(os.path.join(PASTA, "jarvis_c.py"))
                and not any(n.endswith(".novo") for n in os.listdir(PASTA)))

    try:
        with tempfile.TemporaryDirectory() as PASTA:
            ARQ_VERSAO, _get = os.path.join(PASTA, ".jarvis_versao"), get_falso
            for nome, dados in (("jarvis_a.py", velho), ("jarvis_b.py", velho), (".jarvis_versao", b"velho")):
                with open(os.path.join(PASTA, nome), "wb") as f:
                    f.write(dados)
            data = os.stat(os.path.join(PASTA, "jarvis_a.py")).st_mtime_ns
            for preso in nomes:                    # cada arquivo, um por vez, bloqueado pelo Windows
                def replace_falso(de, para):
                    if para.endswith(preso) and ler(os.path.basename(de)) == novo:
                        raise PermissionError("em uso")
                    troca(de, para)
                os.replace = replace_falso
                assert main() == "erro" and intacta(), preso
            assert os.stat(os.path.join(PASTA, "jarvis_a.py")).st_mtime_ns == data
            os.replace = troca
            caiu[0] = "jarvis_b.py"                # cai no meio do download
            assert main() == "erro" and intacta()
            caiu[0] = "/commits/main"              # sem internet desde o comeco
            assert main() == "sem_rede" and intacta()
            caiu[0] = ""
            assert main() == "atualizado"          # liberou: a mesma versao entra inteira
            assert all(ler(n) == novo for n in nomes) and ler(".jarvis_versao") == b"novo"
            assert main() == "em_dia"
    finally:
        os.replace = troca
        PASTA, ARQ_VERSAO, _get = antes
    print("autoteste OK: troca todos ou nenhum (arquivo em uso, internet caindo), tenta de novo e atualiza")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste_insistir()
        _autoteste()
        sys.exit(0)
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("[atualizador] erro:", str(e)[:100])
    sys.exit(0)
