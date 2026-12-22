"""Busca web em dois modos.

Modo rapido: resposta curta e concreta via API (Tavily com include_answer;
chave em jarvis_config.json -> "tavily_api_key" ou variavel TAVILY_API_KEY).
Sem chave, devolve vazio e quem chama cai para o DuckDuckGo/Wikipedia.

Modo avancado: abre Google/Bing/Grok/Perplexity com a pergunta ja
preenchida. Com popup=True, tenta janela estilo app do Chrome (--app=),
uma janelinha flutuante sem barra de abas; sem Chrome, aba normal.

Teste offline: python jarvis_busca.py --autoteste
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

DESTINOS = {
    "google": "https://www.google.com/search?q={q}",
    "bing": "https://www.bing.com/search?q={q}",
    "grok": "https://grok.com/?q={q}",
    "perplexity": "https://www.perplexity.ai/search?q={q}",
    "chatgpt": "https://chatgpt.com/?q={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
}
_BAIXAR = [None]  # o autoteste troca por uma funcao falsa


def _chave_tavily() -> str:
    chave = os.environ.get("TAVILY_API_KEY", "").strip()
    if chave:
        return chave
    try:
        caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_config.json")
        with open(caminho, encoding="utf-8-sig") as f:
            return str(json.load(f).get("tavily_api_key", "")).strip()
    except (OSError, ValueError):
        return ""


def resposta_rapida(consulta: str) -> dict:
    """{"resposta": str, "fontes": [url]}; vazio sem chave ou em erro."""
    consulta = (consulta or "").strip()
    chave = _chave_tavily()
    if not consulta or not chave:
        return {"resposta": "", "fontes": []}
    # sem o resumo do Tavily (vinha em ingles e era mais uma IA no caminho): so os resultados, mais rapido
    base = {"api_key": chave, "query": consulta, "include_answer": False, "include_images": True, "max_results": 4}
    res = None
    # 1a tentativa: prioriza sites do Brasil e em portugues; se a API recusar esses campos, busca sem eles
    for extra in ({"country": "brazil", "language": "pt"}, {}):
        dados = json.dumps({**base, **extra}).encode()
        try:
            if _BAIXAR[0] is not None:
                res = json.loads(_BAIXAR[0](dados))
            else:
                req = urllib.request.Request("https://api.tavily.com/search", data=dados,
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    res = json.loads(r.read().decode())
            break
        except Exception:  # noqa: BLE001 - busca rapida nunca pode derrubar o Jarvis
            res = None
    if not res:
        return {"resposta": "", "fontes": []}
    imgs = [i if isinstance(i, str) else (i or {}).get("url", "") for i in (res.get("images") or [])]
    resultados = [x for x in res.get("results", []) if isinstance(x, dict)]
    # sites de texto antes de video/rede social (a "descricao" do YouTube costuma ser transcricao solta)
    resultados.sort(key=lambda x: 1 if _e_video(x.get("url", "")) else 0)
    for x in resultados:
        x["content"] = limpar_trecho(x.get("content", "") or "")
    return {"resposta": (res.get("answer") or "").strip(),
            "fontes": [x["url"] for x in resultados if x.get("url")],
            "trechos": [f"{x.get('title', '')}: {x['content']}"[:700] for x in resultados if len(x["content"]) > 30],
            "imagens": [i for i in imgs if i]}


_VIDEO = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "kwai", "x.com", "twitter.com")


def _e_video(url: str) -> bool:
    return any(v in (url or "").lower() for v in _VIDEO)


def limpar_trecho(t: str) -> str:
    """Tira marcacao de pagina (#, ##, ###, *, links), linhas de 'Transcript', datas soltas e espacos repetidos."""
    linhas = []
    for ln in (t or "").splitlines():
        ln = ln.strip()
        if not ln or re.match(r"^(#+\s*)?(transcript|transcri[cç][aã]o|inscreva-se|subscribe)\b", ln, re.I):
            continue
        ln = re.sub(r"^#+\s*", "", ln)
        ln = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", ln)      # [texto](link) -> texto
        ln = re.sub(r"[*_`|]+", "", ln)
        linhas.append(ln)
    return re.sub(r"\s+", " ", " ".join(linhas)).strip()


def url_avancada(consulta: str, destino: str = "google") -> str:
    base = DESTINOS.get(str(destino).lower(), DESTINOS["google"])
    return base.format(q=urllib.parse.quote_plus((consulta or "").strip()))


def _navegador_windows() -> str:
    """No Windows o Chrome quase nunca esta no PATH: procura nos lugares de sempre (e o Edge, que todo Windows tem)."""
    bases = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    for b in bases:
        for rel in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
            c = os.path.join(b, rel) if b else ""
            if c and os.path.exists(c):
                return c
    return ""


def abrir_avancado(consulta: str, destino: str = "google", popup: bool = False) -> str:
    url = url_avancada(consulta, destino)
    if popup:
        chrome = (shutil.which("chrome") or shutil.which("google-chrome")
                  or shutil.which("chromium") or _navegador_windows())
        if chrome:
            subprocess.Popen([chrome, f"--app={url}", "--window-size=900,700"])
            return url
    try:
        os.startfile(url)  # noqa: S606 - so existe no Windows
    except (AttributeError, OSError):
        import webbrowser
        webbrowser.open(url)
    return url


def _autoteste() -> int:
    assert url_avancada("gta 6 pc", "grok") == "https://grok.com/?q=gta+6+pc"
    assert url_avancada("teste", "bing").startswith("https://www.bing.com/search?q=")
    assert url_avancada("teste", "destino-invalido").startswith("https://www.google.com/search?q=")
    os.environ.pop("TAVILY_API_KEY", None)
    # sem chave no ambiente e sem config de teste: nao quebra
    r = resposta_rapida("gta 6 lancou pra pc?")
    assert set(r) == {"resposta", "fontes"}
    os.environ["TAVILY_API_KEY"] = "chave-de-teste"
    _BAIXAR[0] = lambda dados: json.dumps(
        {"answer": "Nao lancou.", "results": [{"url": "https://exemplo.com"}]})
    r = resposta_rapida("gta 6 lancou pra pc?")
    assert r == {"resposta": "Nao lancou.", "fontes": ["https://exemplo.com"], "trechos": [], "imagens": []}, r
    _BAIXAR[0] = None
    os.environ.pop("TAVILY_API_KEY", None)
    print("jarvis_busca: autoteste OK")
    return 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
    print(resposta_rapida(" ".join(sys.argv[1:]) or "gta 6 lancou pra pc?"))
