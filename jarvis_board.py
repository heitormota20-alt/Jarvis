# -*- coding: utf-8 -*-
"""Board de referencias (inspirado no Merlection): junta as imagens de uma pasta num board local e abre no navegador.

Por voz: "Jarvis, monta um board da pasta Referências", "monta o board de referências", "board da pasta KV".
Sem pasta na frase, usa "pasta_referencias" do config (ou Imagens\\Referências, se existir).

So LE as imagens: nada e movido, copiado, renomeado ou enviado. O board e um HTML em <Jarvis>/boards que aponta para os
arquivos no proprio PC (file:///), entao so funciona neste computador.
Leve de proposito: le a pasta e as subpastas de primeiro nivel, no maximo 400 imagens, sem abrir nenhuma.

    python jarvis_board.py "C:\\caminho\\da\\pasta"     monta e abre o board
    python jarvis_board.py --autoteste                  teste offline
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import unicodedata
import webbrowser

PASTA = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(PASTA, "boards")
EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".svg"}
MAXIMO = 400

RE_PEDIDO = re.compile(
    r"\b(?:monta\w*|cria\w*|faz\w*|faca|gera\w*|abre|abrir|mostra\w*)\b.{0,25}?\bboard\b"
    r"|\bboard\b.{0,6}\b(?:de|das|da|do)\s+(?:referencias?|refs?|pasta)\b")
RE_PASTA = re.compile(r"\b(?:da|na|do|pasta)\s+(?:pasta\s+)?(?:de\s+)?([\w .\-]{2,40})$")


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _config() -> dict:
    try:
        with open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _raizes() -> list[str]:
    casa = os.path.expanduser("~")
    raizes = []
    for sub in ("Desktop", "Área de Trabalho", "OneDrive\\Desktop", "OneDrive\\Área de Trabalho", "Downloads", "Pictures",
                "Imagens", "OneDrive\\Pictures", "OneDrive\\Imagens", "Documents", "Documentos", "OneDrive\\Documents"):
        d = os.path.join(casa, sub)
        if os.path.isdir(d) and d not in raizes:
            raizes.append(d)
    return raizes


def achar_pasta(nome: str) -> str:
    """Procura uma pasta pelo nome falado (sem acento, parecido) nas pastas comuns e um nivel abaixo delas."""
    alvo = _sem_acento(nome).strip(" .")
    if not alvo:
        return ""
    if os.path.isdir(nome):
        return nome
    melhores = []
    for raiz in _raizes():
        if _sem_acento(os.path.basename(raiz)) == alvo:
            melhores.append((0, raiz))
        try:
            filhos = [e for e in os.scandir(raiz) if e.is_dir(follow_symlinks=False)]
        except OSError:
            continue
        for e in filhos:
            n = _sem_acento(e.name)
            if n == alvo:
                melhores.append((0, e.path))
            elif n.startswith(alvo) or alvo in n:
                melhores.append((1, e.path))
    melhores.sort(key=lambda m: (m[0], len(m[1])))
    return melhores[0][1] if melhores else ""


def pasta_padrao() -> str:
    p = str(_config().get("pasta_referencias") or "").strip()
    if p and os.path.isdir(p):
        return p
    return achar_pasta("referencias")


def listar_imagens(pasta: str) -> list[tuple[str, str]]:
    """(grupo, caminho) das imagens da pasta e das subpastas de primeiro nivel. O grupo e o nome da subpasta."""
    itens = []

    def ler(d, grupo):
        try:
            for e in sorted(os.scandir(d), key=lambda x: x.name.lower()):
                if len(itens) >= MAXIMO:
                    return
                if e.is_file() and os.path.splitext(e.name)[1].lower() in EXT:
                    itens.append((grupo, e.path))
        except OSError:
            pass

    ler(pasta, "")
    try:
        subs = sorted((e for e in os.scandir(pasta) if e.is_dir(follow_symlinks=False) and not e.name.startswith(".")),
                      key=lambda x: x.name.lower())
    except OSError:
        subs = []
    for e in subs:
        if len(itens) >= MAXIMO:
            break
        ler(e.path, e.name)
    return itens


def montar_html(pasta: str, itens: list[tuple[str, str]]) -> str:
    titulo = os.path.basename(pasta.rstrip("\\/")) or pasta
    grupos = [g for g in dict.fromkeys(g for g, _ in itens) if g]
    chips = "".join(f'<button class="chip" data-g="{html.escape(g)}">{html.escape(g)}</button>' for g in grupos)
    cartoes = []
    for g, c in itens:
        uri = pathlib.Path(c).as_uri()
        nome = os.path.basename(c)
        cartoes.append(f'<a class="card" data-g="{html.escape(g)}" href="{html.escape(uri)}" target="_blank">'
                       f'<img loading="lazy" src="{html.escape(uri)}" alt="{html.escape(nome)}">'
                       f'<span>{html.escape(nome)}</span></a>')
    data = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Board · {html.escape(titulo)}</title>
<style>
:root{{--lima:#c6f542;--preto:#111;--off:#f4f6ec}}
*{{box-sizing:border-box;margin:0}}
body{{background:var(--off);color:var(--preto);font-family:Arial,sans-serif;padding:24px 20px 48px}}
header{{background:var(--lima);border:4px solid var(--preto);border-radius:20px;padding:20px 22px;margin-bottom:18px;
  display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;justify-content:space-between}}
h1{{font-family:"Arial Black",Arial,sans-serif;font-size:34px;letter-spacing:-1px;text-transform:uppercase;line-height:1}}
.sub{{font-weight:700;margin-top:6px;word-break:break-all}}
.n{{background:var(--preto);color:var(--lima);border-radius:14px;padding:8px 14px;font-family:"Arial Black",Arial;font-size:14px}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}}
.chip{{background:#fff;border:2px solid var(--preto);border-radius:999px;padding:5px 12px;font-weight:800;cursor:pointer;font-size:13px}}
.chip.on{{background:var(--preto);color:var(--lima)}}
.grid{{columns:5 220px;column-gap:14px}}
.card{{display:block;break-inside:avoid;margin-bottom:14px;background:#fff;border:3px solid var(--preto);border-radius:14px;
  overflow:hidden;text-decoration:none;color:var(--preto);transition:transform .25s cubic-bezier(.22,1.4,.36,1)}}
.card:hover{{transform:translateY(-3px) rotate(-.4deg)}}
.card img{{display:block;width:100%;height:auto;background:#e8ebdf}}
.card span{{display:block;padding:6px 10px;font-size:12px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.vazio{{font-weight:700;padding:30px 0}}
footer{{margin-top:20px;font-size:12px;opacity:.7;font-weight:600}}
</style></head><body>
<header><div><h1>{html.escape(titulo)}</h1><p class="sub">{html.escape(pasta)}</p></div>
<div class="n">{len(itens)} imagens</div></header>
{'<div class="chips"><button class="chip on" data-g="*">Tudo</button>' + chips + '</div>' if grupos else ''}
<div class="grid">{''.join(cartoes) or '<p class="vazio">Nenhuma imagem nesta pasta.</p>'}</div>
<footer>Board montado pelo Jarvis em {data}. Só lê as imagens deste PC; nada foi movido nem enviado.</footer>
<script>
document.querySelectorAll('.chip').forEach(b=>b.onclick=()=>{{
  document.querySelectorAll('.chip').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('.card').forEach(c=>c.style.display=(b.dataset.g==='*'||c.dataset.g===b.dataset.g)?'':'none');
}});
</script></body></html>"""


def montar(pasta: str, abrir: bool = True) -> tuple[str, int]:
    """Monta o board da pasta. Devolve (arquivo html, quantas imagens)."""
    itens = listar_imagens(pasta)
    os.makedirs(SAIDA, exist_ok=True)
    nome = re.sub(r"[^\w\-]+", "_", _sem_acento(os.path.basename(pasta.rstrip("\\/")) or "board")).strip("_") or "board"
    arq = os.path.join(SAIDA, f"board_{nome}.html")
    with open(arq, "w", encoding="utf-8") as f:
        f.write(montar_html(pasta, itens))
    if abrir:
        webbrowser.open(pathlib.Path(arq).as_uri())
    return arq, len(itens)


def responder(frase: str, abrir: bool = True) -> str | None:
    """Se a frase pede um board, monta e devolve o que falar. Senao, None."""
    t = _sem_acento(frase).strip(" .!?,;")
    if not RE_PEDIDO.search(t):
        return None
    m = RE_PASTA.search(t)
    nome = (m.group(1).strip() if m else "")
    nome = re.sub(r"^(?:referencias?|refs?)$", "referencias", nome)
    pasta = achar_pasta(nome) if nome else pasta_padrao()
    if not pasta:
        if nome:
            return f"Não achei a pasta {nome} na Área de Trabalho, Downloads, Imagens nem Documentos."
        return ("Me diz qual pasta: por exemplo, monta um board da pasta Referências. "
                "Ou coloque o caminho em pasta_referencias nos ajustes.")
    _arq, n = montar(pasta, abrir)
    if not n:
        return f"A pasta {os.path.basename(pasta)} não tem imagens. Montei o board vazio mesmo assim."
    return f"Montei o board com {n} imagens da pasta {os.path.basename(pasta)}. Abri no navegador."


def _autoteste() -> int:
    import tempfile
    erros = 0

    def ok(c, n):
        nonlocal erros
        print(("ok   " if c else "FALHA") + " " + n)
        erros += 0 if c else 1

    ok(responder("que horas sao") is None, "frase comum nao vira board")
    ok(bool(RE_PEDIDO.search("monta um board da pasta referencias")), "monta um board da pasta")
    ok(bool(RE_PEDIDO.search("board de referencias")), "board de referencias")
    ok(bool(RE_PEDIDO.search("faz o board das refs")), "faz o board")
    m = RE_PASTA.search("monta um board da pasta kv do cliente")
    ok(bool(m) and m.group(1).strip() == "kv do cliente", "nome da pasta")
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "Refs & teste")
        os.makedirs(os.path.join(base, "Capas"))
        for n in ("a.png", "b.JPG", "nota.txt"):
            open(os.path.join(base, n), "wb").close()
        open(os.path.join(base, "Capas", "c.webp"), "wb").close()
        itens = listar_imagens(base)
        ok(len(itens) == 3 and ("Capas", os.path.join(base, "Capas", "c.webp")) in itens, "lista imagens e subpasta")
        global SAIDA
        antes, SAIDA = SAIDA, os.path.join(d, "saida")
        try:
            arq, n = montar(base, abrir=False)
            txt = open(arq, encoding="utf-8").read()
            ok(n == 3 and "Refs &amp; teste" in txt and "Refs & teste<" not in txt and 'data-g="Capas"' in txt, "html escapado e com grupos")
            ok(sorted(os.listdir(base)) == sorted(["a.png", "b.JPG", "nota.txt", "Capas"]), "nada criado na pasta das imagens")
        finally:
            SAIDA = antes
    print("tudo certo" if not erros else f"{erros} falha(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
    if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
        arq, n = montar(sys.argv[1])
        print(f"{n} imagens -> {arq}")
    else:
        print(__doc__)
