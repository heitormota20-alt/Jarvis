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
    dados = json.dumps({"api_key": chave, "query": consulta,
                        "include_answer": True, "include_images": True, "max_results": 3}).encode()
    try:
        if _BAIXAR[0] is not None:
            res = json.loads(_BAIXAR[0](dados))
        else:
            req = urllib.request.Request("https://api.tavily.com/search", data=dados,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                res = json.loads(r.read().decode())
    except Exception:  # noqa: BLE001 - busca rapida nunca pode derrubar o Jarvis
        return {"resposta": "", "fontes": []}
    imgs = [i if isinstance(i, str) else (i or {}).get("url", "") for i in (res.get("images") or [])]
    return {"resposta": (res.get("answer") or "").strip(),
            "fontes": [x["url"] for x in res.get("results", []) if x.get("url")],
            "imagens": [i for i in imgs if i]}


def url_avancada(consulta: str, destino: str = "google") -> str:
    base = DESTINOS.get(str(destino).lower(), DESTINOS["google"])
    return base.format(q=urllib.parse.quote_plus((consulta or "").strip()))


def abrir_avancado(consulta: str, destino: str = "google", popup: bool = False) -> str:
    url = url_avancada(consulta, destino)
    if popup:
        chrome = (shutil.which("chrome") or shutil.which("google-chrome")
                  or shutil.which("chromium"))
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
    assert r == {"resposta": "Nao lancou.", "fontes": ["https://exemplo.com"], "imagens": []}, r
    _BAIXAR[0] = None
    os.environ.pop("TAVILY_API_KEY", None)
    print("jarvis_busca: autoteste OK")
    return 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
    print(resposta_rapida(" ".join(sys.argv[1:]) or "gta 6 lancou pra pc?"))
