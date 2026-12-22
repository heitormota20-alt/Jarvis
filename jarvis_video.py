"""Baixar video (ou so o audio) de um link colado na conversa: YouTube, Instagram, TikTok, X, Facebook, Vimeo...

Usa o yt-dlp.exe oficial (programa livre), baixado sozinho do GitHub na primeira vez para <Jarvis>/ferramentas.
Nao precisa de ffmpeg: escolhe um arquivo que ja vem com video e audio juntos (mp4) ou o audio m4a.
O arquivo vai para a pasta Downloads. Uso pessoal: so baixe o que voce tem direito de baixar.

    achar_link(texto) -> str | None
    informacoes(url) -> {"titulo", "plataforma", "duracao", "img"}
    baixar(url, so_audio, progresso) -> caminho do arquivo
Teste offline: python jarvis_video.py --autoteste
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import urllib.request

PASTA = os.path.dirname(os.path.abspath(__file__))
FERRAMENTAS = os.path.join(PASTA, "ferramentas")
EXE = os.path.join(FERRAMENTAS, "yt-dlp.exe")
URL_EXE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
_TRAVA = threading.Lock()

_SITES = {
    "youtube.com": "YouTube", "youtu.be": "YouTube", "instagram.com": "Instagram", "tiktok.com": "TikTok",
    "x.com": "X", "twitter.com": "X", "facebook.com": "Facebook", "fb.watch": "Facebook", "vimeo.com": "Vimeo",
    "twitch.tv": "Twitch", "kwai.com": "Kwai", "pinterest.com": "Pinterest", "pin.it": "Pinterest",
    "reddit.com": "Reddit", "threads.net": "Threads", "dailymotion.com": "Dailymotion", "linkedin.com": "LinkedIn",
}
_RE_LINK = re.compile(r"https?://[^\s<>\"']+", re.I)


def plataforma(url: str) -> str:
    host = re.sub(r"^https?://", "", url.lower()).split("/")[0]
    host = re.sub(r"^(www|m|vm|mobile)\.", "", host)
    for dom, nome in _SITES.items():
        if host == dom or host.endswith("." + dom):
            return nome
    return ""


def achar_link(texto: str) -> str | None:
    """O primeiro link de video de uma plataforma conhecida no texto (com as maiusculas originais)."""
    for m in _RE_LINK.finditer(texto or ""):
        url = m.group(0).rstrip(".,;)!?")
        if plataforma(url):
            return url
    return None


def _sem_janela() -> dict:
    if sys.platform == "win32":
        return {"creationflags": 0x08000000}      # CREATE_NO_WINDOW: nada de console piscando
    return {}


def _cmd_base() -> list:
    """yt-dlp.exe na pasta do Jarvis; baixa na primeira vez. Fora do Windows, usa o modulo python se houver."""
    if sys.platform != "win32":
        return [sys.executable, "-m", "yt_dlp"]
    with _TRAVA:
        if not os.path.exists(EXE) or os.path.getsize(EXE) < 1_000_000:
            os.makedirs(FERRAMENTAS, exist_ok=True)
            tmp = EXE + ".baixando"
            req = urllib.request.Request(URL_EXE, headers={"User-Agent": "Jarvis-desktop/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                while True:
                    b = r.read(1 << 16)
                    if not b:
                        break
                    f.write(b)
            os.replace(tmp, EXE)
    return [EXE]


URL_DENO = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"
DENO = os.path.join(FERRAMENTAS, "deno.exe")


def _deno() -> str:
    """O YouTube agora exige um interpretador de JavaScript para liberar os formatos (o yt-dlp usa o Deno).
    Baixa o deno.exe oficial (~45 MB) na primeira vez que o YouTube precisar. Devolve o caminho ou ''."""
    if sys.platform != "win32":
        return ""
    with _TRAVA:
        if not os.path.exists(DENO):
            import io
            import zipfile
            os.makedirs(FERRAMENTAS, exist_ok=True)
            req = urllib.request.Request(URL_DENO, headers={"User-Agent": "Jarvis-desktop/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                dados = r.read()
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                with z.open("deno.exe") as src, open(DENO + ".baixando", "wb") as dst:
                    dst.write(src.read())
            os.replace(DENO + ".baixando", DENO)
    return DENO


def _downloads() -> str:
    pasta = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(pasta, exist_ok=True)
    return pasta


def _duracao(seg) -> str:
    try:
        seg = int(float(seg))
    except (TypeError, ValueError):
        return ""
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def informacoes(url: str) -> dict:
    """Titulo, duracao e miniatura (sem baixar o video). Leva uns segundos."""
    out = subprocess.run(_cmd_base() + ["-J", "--no-warnings", "--no-playlist", "--skip-download", url],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, **_sem_janela())
    if out.returncode != 0:
        raise RuntimeError(_erro_amigavel(out.stderr))
    d = json.loads(out.stdout or "{}")
    return {"titulo": str(d.get("title") or d.get("description") or "Vídeo")[:120],
            "plataforma": plataforma(url) or str(d.get("extractor_key") or ""),
            "duracao": _duracao(d.get("duration")), "img": str(d.get("thumbnail") or "")}


def _erro_amigavel(stderr: str) -> str:
    e = (stderr or "").lower()
    if "private" in e or "login" in e or "cookies" in e or "sign in" in e:
        return "Esse vídeo é privado ou pede login."
    if "unsupported url" in e:
        return "Esse site não é suportado."
    if "requested format" in e or "only images" in e or "n challenge" in e or "js runtime" in e:
        return "O YouTube não liberou o vídeo. Tente de novo."
    if "video unavailable" in e or "404" in e:
        return "O vídeo não está disponível."
    linhas = [l for l in (stderr or "").splitlines() if "ERROR" in l]
    return (linhas[-1].split("ERROR:", 1)[-1].strip() if linhas else "Não consegui baixar.")[:140]


def baixar(url: str, so_audio: bool = False, progresso=None) -> str:
    """Baixa para Downloads. progresso(pct: float 0..100) e chamado enquanto baixa. Devolve o caminho do arquivo.
    No YouTube, se falhar sem o Deno, baixa o Deno e tenta de novo."""
    try:
        return _baixar(url, so_audio, progresso, [])
    except RuntimeError as e:
        if plataforma(url) != "YouTube" or sys.platform != "win32":
            raise
        print("[video] tentando de novo com o Deno (YouTube):", str(e)[:100])
        try:
            deno = _deno()
        except Exception as e2:  # noqa: BLE001
            print("[video] nao consegui baixar o Deno:", str(e2)[:120])
            raise e
        return _baixar(url, so_audio, progresso, ["--js-runtimes", f"deno:{deno}"])


def _baixar(url: str, so_audio: bool, progresso, extra: list) -> str:
    if so_audio:
        fmt = "bestaudio[ext=m4a]/bestaudio"
    else:      # um arquivo so, com video e audio juntos (sem ffmpeg); ate 1080p
        fmt = "best[ext=mp4][vcodec!=none][acodec!=none][height<=1080]/18/best[vcodec!=none][acodec!=none]/best"
    modelo = os.path.join(_downloads(), "%(title).80B [%(id)s].%(ext)s")
    cmd = _cmd_base() + extra + ["-f", fmt, "--no-playlist", "--no-warnings", "--newline", "--windows-filenames",
                         "--progress-template", "download:PCT %(progress._percent_str)s",
                         "--print", "after_move:ARQ %(filepath)s", "-o", modelo, url]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", **_sem_janela())
    caminho = ""
    for linha in p.stdout:
        linha = linha.strip()
        if linha.startswith("PCT"):
            try:
                pct = float(linha[3:].strip().rstrip("%"))
                if progresso:
                    progresso(pct)
            except ValueError:
                pass
        elif linha.startswith("ARQ "):
            caminho = linha[4:].strip()
    erro = p.stderr.read()
    p.wait()
    if p.returncode != 0 or not caminho:
        print("[video] yt-dlp disse:", " | ".join(l.strip() for l in erro.splitlines() if l.strip())[-400:])
        raise RuntimeError(_erro_amigavel(erro))
    return caminho


def _autoteste() -> None:
    casos = [("olha esse https://www.youtube.com/watch?v=dQw4w9WgXcQ massa", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
             ("https://youtu.be/AbC_12", "https://youtu.be/AbC_12"),
             ("reels https://www.instagram.com/reel/C1x2Y3z/?igsh=abc.", "https://www.instagram.com/reel/C1x2Y3z/?igsh=abc"),
             ("https://vm.tiktok.com/ZMabc/", "https://vm.tiktok.com/ZMabc/"),
             ("https://x.com/fulano/status/123", "https://x.com/fulano/status/123"),
             ("https://www.google.com/search?q=x", None), ("sem link nenhum", None)]
    ok = True
    for txt, esperado in casos:
        r = achar_link(txt)
        print("ok " if r == esperado else "ERRO", txt, "->", r)
        ok = ok and r == esperado
    print("duracao", _duracao(3725), _duracao(58))
    print("tudo certo" if ok else "FALHOU")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
