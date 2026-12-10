"""Atualizador do Jarvis: roda antes de abrir e traz a versao mais nova do GitHub (sem PowerShell, sem fazer nada).

- Compara o commit mais recente de https://github.com/heitormota20-alt/Jarvis com o que esta instalado (.jarvis_versao).
- Baixa os jarvis_*.py novos, confere se compilam e so entao troca (guarda copia em _backup/).
- Sem internet ou qualquer erro: segue com o que ja esta na pasta, sem atrapalhar.
Desligar: "atualizar_sozinho": false no jarvis_config.json.
"""
import json
import os
import shutil
import sys
import urllib.request

REPO = "heitormota20-alt/Jarvis"
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_VERSAO = os.path.join(PASTA, ".jarvis_versao")
CABECALHO = {"User-Agent": "jarvis-atualizador"}


def _get(url: str, aceita: str = "", tempo: float = 8.0) -> bytes:
    req = urllib.request.Request(url, headers={**CABECALHO, **({"Accept": aceita} if aceita else {})})
    with urllib.request.urlopen(req, timeout=tempo) as r:
        return r.read()


def main() -> None:
    try:
        with open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8") as f:
            if json.load(f).get("atualizar_sozinho", True) is False:
                return
    except (OSError, ValueError):
        pass
    try:
        novo = _get(f"https://api.github.com/repos/{REPO}/commits/main", "application/vnd.github.sha").decode().strip()
    except Exception as e:  # noqa: BLE001
        print("[atualizador] sem acesso ao GitHub agora:", str(e)[:80])
        return
    try:
        with open(ARQ_VERSAO, encoding="utf-8") as f:
            atual = f.read().strip()
    except OSError:
        atual = ""
    if not novo or novo == atual:
        print("[atualizador] ja esta na versao mais nova")
        return
    try:
        itens = json.loads(_get(f"https://api.github.com/repos/{REPO}/contents/?ref=main"))
        alvo = [i for i in itens if i.get("type") == "file" and i["name"].startswith("jarvis_") and i["name"].endswith(".py")
                and i["name"] != "jarvis_atualizar.py"]
        baixados = {}
        for i in alvo:
            # endereco fixo no commit (imutavel): evita pegar copia velha do cache do GitHub
            dados = _get(f"https://raw.githubusercontent.com/{REPO}/{novo}/{i['name']}", tempo=30)
            compile(dados, i["name"], "exec")          # so troca se o arquivo novo esta integro
            baixados[i["name"]] = dados
    except Exception as e:  # noqa: BLE001
        print("[atualizador] nao consegui baixar a atualizacao:", str(e)[:100])
        return
    if not baixados:
        return
    backup = os.path.join(PASTA, "_backup")
    os.makedirs(backup, exist_ok=True)
    mudou = []
    for nome, dados in baixados.items():
        destino = os.path.join(PASTA, nome)
        try:
            if os.path.exists(destino):
                with open(destino, "rb") as f:
                    if f.read() == dados:
                        continue
                shutil.copyfile(destino, os.path.join(backup, nome))
            tmp = destino + ".novo"
            with open(tmp, "wb") as f:
                f.write(dados)
            os.replace(tmp, destino)
            mudou.append(nome)
        except OSError as e:
            print("[atualizador] nao consegui trocar", nome, "-", str(e)[:60])
    with open(ARQ_VERSAO, "w", encoding="utf-8") as f:
        f.write(novo)
    print("[atualizador] atualizado:", ", ".join(mudou) if mudou else "nada mudou", "(" + novo[:7] + ")")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("[atualizador] erro:", str(e)[:100])
    sys.exit(0)
