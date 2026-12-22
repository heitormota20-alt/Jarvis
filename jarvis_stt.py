# -*- coding: utf-8 -*-
"""Quem entende sua voz: escolhe o motor de reconhecimento de fala (inspirado no Kobi).

Motores (config "stt_motor"):
  "auto"     (padrao) Parakeet no PC se ele ja foi baixado; senao o Whisper de sempre. Sem o Parakeet e com a chave
             do Groq salva, o PEDIDO e refeito no Groq (mais preciso).
  "parakeet" Parakeet TDT 0.6B v3 (NVIDIA), roda no PC, sem internet e sem chave. Mais preciso que o Whisper
             pequeno, mas usa ~700 MB de RAM. Baixado uma vez so, quando a pessoa escolhe (botao nos Ajustes).
  "whisper"  so o Whisper local (o mais leve; e o que o Jarvis usava antes).
  "groq"     o Whisper local continua procurando o nome; o pedido vai para o Whisper grande do Groq (nuvem,
             gratis com limite diario, usa a mesma chave do cerebro Groq).

Privacidade: o Jarvis transcreve TUDO o que ouve para procurar o nome dele. Isso fica sempre no PC. So o audio de um
pedido (depois de ouvir o nome, ou na janela logo apos uma resposta) pode ir para o Groq, e so nos modos acima.

    python jarvis_stt.py --autoteste      teste offline (sem microfone, sem internet)
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave

PASTA = os.path.dirname(os.path.abspath(__file__))
TAXA = 16000
MOTORES = ("auto", "parakeet", "whisper", "groq")
# sherpa-onnx (k2-fsa): o int8 dele funciona em qualquer CPU. O int8 do onnx-asr devolvia lixo num Ryzen 5700G
# (processadores sem VNNI estouram a conta do MatMulInteger); testado em 19/12/2026.
PARAKEET_PACOTE = "sherpa-onnx"
PARAKEET_NOME = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
PARAKEET_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/" + PARAKEET_NOME + ".tar.bz2"
PARAKEET_PASTA = os.path.join(PASTA, "modelos", PARAKEET_NOME)
PARAKEET_ARQS = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt")
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODELO = "whisper-large-v3-turbo"

# estado do Parakeet: "" (nao baixado) | "baixando" | "carregando" | "pronto" | "erro"
ESTADO = {"parakeet": "", "msg": "", "groq_pausa_ate": 0.0}
_TRAVA = threading.Lock()
_MODELO = [None]


def _config() -> dict:
    try:
        with open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _salvar(chave: str, valor) -> None:
    arq = os.path.join(PASTA, "jarvis_config.json")
    cfg = _config()
    cfg[chave] = valor
    tmp = arq + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, arq)


def motor() -> str:
    m = str(_config().get("stt_motor") or "auto").lower()
    return m if m in MOTORES else "auto"


def escolher(m: str) -> None:
    """Salva o motor. Escolher o Parakeet pela primeira vez comeca o download em segundo plano."""
    if m not in MOTORES:
        return
    _salvar("stt_motor", m)
    if m == "parakeet" and not parakeet_ativo():
        preparar_parakeet()


def groq_chave() -> str:
    return str(_config().get("groq_api_key") or "").strip()


# ------------------------------------------------------------------ Parakeet (no PC)
def _pacote_ok() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("sherpa_onnx") is not None
    except Exception:  # noqa: BLE001
        return False


def _modelo_ok() -> bool:
    return all(os.path.isfile(os.path.join(PARAKEET_PASTA, a)) for a in PARAKEET_ARQS)


def parakeet_instalado() -> bool:
    return _pacote_ok() and _modelo_ok()


def parakeet_ativo() -> bool:
    return _MODELO[0] is not None


def _python_do_venv() -> str:
    cand = os.path.join(PASTA, ".venv", "Scripts", "python.exe")
    return cand if os.path.exists(cand) else sys.executable


def _instalar_pacote() -> bool:
    """Instala o sherpa-onnx no ambiente do Jarvis (uv do instalador primeiro, depois pip)."""
    py = _python_do_venv()
    uv = os.path.join(PASTA, "uv.exe")
    tentativas = []
    if os.path.exists(uv):
        tentativas.append([uv, "pip", "install", "--python", py, PARAKEET_PACOTE])
    tentativas += [["uv", "pip", "install", "--python", py, PARAKEET_PACOTE], [py, "-m", "pip", "install", PARAKEET_PACOTE]]
    for cmd in tentativas:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0:
                import importlib
                importlib.invalidate_caches()
                return True
        except Exception:  # noqa: BLE001
            continue
    return False


def _baixar_modelo() -> bool:
    """Baixa o modelo (~490 MB) e extrai em modelos/. Usa um arquivo .parcial ate terminar."""
    import tarfile
    pasta = os.path.dirname(PARAKEET_PASTA)
    os.makedirs(pasta, exist_ok=True)
    arq = os.path.join(pasta, PARAKEET_NOME + ".tar.bz2.parcial")
    try:
        req = urllib.request.Request(PARAKEET_URL, headers={"User-Agent": "jarvis-desktop"})
        with urllib.request.urlopen(req, timeout=60) as r, open(arq, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            feito = 0
            while True:
                bloco = r.read(1 << 20)
                if not bloco:
                    break
                f.write(bloco)
                feito += len(bloco)
                if total:
                    ESTADO["msg"] = f"Baixando o Parakeet… {feito * 100 // total}% de {total // 2**20} MB"
        ESTADO["msg"] = "Extraindo o Parakeet…"
        with tarfile.open(arq, "r:bz2") as t:
            base = os.path.realpath(pasta)
            for m in t.getmembers():               # so extrai o que fica dentro de modelos/ (sem caminho estranho)
                destino = os.path.realpath(os.path.join(pasta, m.name))
                if not destino.startswith(base + os.sep) or not (m.isfile() or m.isdir()):
                    raise RuntimeError("arquivo inesperado no modelo: " + m.name)
            t.extractall(pasta)
        return _modelo_ok()
    except Exception as e:  # noqa: BLE001
        print("   download do Parakeet:", str(e)[:120])
        return False
    finally:
        try:
            os.remove(arq)
        except OSError:
            pass


def _carregar() -> None:
    import sherpa_onnx
    fios = max(1, min(4, (os.cpu_count() or 4) // 2))      # deixa metade dos nucleos livre, como o Whisper
    a = lambda n: os.path.join(PARAKEET_PASTA, n)          # noqa: E731
    m = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=a("encoder.int8.onnx"), decoder=a("decoder.int8.onnx"), joiner=a("joiner.int8.onnx"),
        tokens=a("tokens.txt"), num_threads=fios, model_type="nemo_transducer", decoding_method="greedy_search")
    _MODELO[0] = m


def preparar_parakeet(avisar=None) -> None:
    """Baixa (uma vez) e carrega o Parakeet em segundo plano. avisar(titulo, texto) mostra o andamento na ilha."""
    def run():
        if not _TRAVA.acquire(blocking=False):
            return                                   # ja esta preparando
        try:
            if _MODELO[0] is not None:
                ESTADO.update(parakeet="pronto", msg="")
                return
            if not parakeet_instalado():
                ESTADO.update(parakeet="baixando", msg="Baixando o Parakeet (~490 MB, só na primeira vez)…")
                if avisar:
                    avisar("Baixando o Parakeet", "Uns minutos, só na primeira vez. Enquanto isso eu uso o Whisper.")
                if not _pacote_ok() and not _instalar_pacote():
                    ESTADO.update(parakeet="erro", msg="Não consegui instalar o Parakeet. Sigo com o Whisper.")
                    return
                if not _modelo_ok() and not _baixar_modelo():
                    ESTADO.update(parakeet="erro", msg="Não consegui baixar o Parakeet (internet?). Sigo com o Whisper.")
                    return
            ESTADO.update(parakeet="carregando", msg="Carregando o Parakeet…")
            t0 = time.time()
            _carregar()
            ESTADO.update(parakeet="pronto", msg="")
            print(f"   Parakeet pronto em {time.time() - t0:.1f}s")
            if avisar:
                avisar("Parakeet pronto", "Agora eu entendo sua voz pelo Parakeet, aqui no PC.")
        except Exception as e:  # noqa: BLE001
            _MODELO[0] = None
            ESTADO.update(parakeet="erro", msg=f"O Parakeet não carregou ({str(e)[:80]}). Sigo com o Whisper.")
            print("   Parakeet:", str(e)[:160])
        finally:
            _TRAVA.release()
    threading.Thread(target=run, daemon=True).start()


def iniciar(avisar=None) -> None:
    """No boot: carrega o Parakeet se ele foi escolhido (ou se ja esta baixado e o modo e automatico)."""
    m = motor()
    if m == "parakeet" or (m == "auto" and parakeet_instalado()):
        preparar_parakeet(avisar if m == "parakeet" and not parakeet_instalado() else None)


_TRAVA_DECODE = threading.Lock()


def usar_parakeet() -> bool:
    return motor() in ("parakeet", "auto") and _MODELO[0] is not None


def transcrever_parakeet(audio) -> str | None:
    """Texto do Parakeet, ou None se ele nao estiver pronto / falhar (quem chama usa o Whisper)."""
    m = _MODELO[0]
    if m is None:
        return None
    try:
        with _TRAVA_DECODE:        # a calculadora ao vivo rele pedacos em outra thread: um por vez
            s = m.create_stream()
            s.accept_waveform(TAXA, audio)
            m.decode_stream(s)
            return str(s.result.text or "").strip()
    except Exception as e:  # noqa: BLE001
        print("   Parakeet falhou:", str(e)[:120])
        return None


def descarregar_parakeet() -> None:
    """Devolve a memoria do Parakeet (trocou para outro motor)."""
    _MODELO[0] = None
    ESTADO.update(parakeet="", msg="")


# ------------------------------------------------------------------ Groq (nuvem, so o pedido)
def _wav(audio) -> bytes:
    import numpy as np
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(pcm)
    return buf.getvalue()


def _multipart(campos: dict, arquivo: bytes) -> tuple[bytes, str]:
    limite = "----jarvis" + uuid.uuid4().hex
    partes = []
    for k, v in campos.items():
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))
    partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="pedido.wav"\r\n'
                  f"Content-Type: audio/wav\r\n\r\n".encode("utf-8") + arquivo + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode("utf-8"))
    return b"".join(partes), "multipart/form-data; boundary=" + limite


def deve_refinar() -> bool:
    m = motor()
    if not groq_chave() or time.time() < ESTADO["groq_pausa_ate"]:
        return False
    return m == "groq" or (m == "auto" and not usar_parakeet())


def transcrever_groq(audio, dica: str = "", timeout: float = 8.0) -> str:
    """Transcreve um pedido no Groq. Devolve "" se falhar (sem internet, limite do dia...): quem chama fica com o local."""
    chave = groq_chave()
    if not chave or audio is None or getattr(audio, "size", 0) < TAXA * 0.4:
        return ""
    campos = {"model": GROQ_MODELO, "language": "pt", "response_format": "json", "temperature": "0"}
    if dica:
        campos["prompt"] = dica[:200]
    corpo, tipo = _multipart(campos, _wav(audio))
    req = urllib.request.Request(GROQ_URL, data=corpo, headers={"Authorization": "Bearer " + chave, "Content-Type": tipo,
                                                               "User-Agent": "jarvis-desktop"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return str(json.load(r).get("text") or "").strip()
    except urllib.error.HTTPError as e:
        if e.code == 429:                            # limite do plano gratis: pausa 10 min e usa o local
            ESTADO["groq_pausa_ate"] = time.time() + 600
            print("   (Groq: limite de voz atingido; uso o reconhecimento do PC por 10 min)")
        elif e.code in (401, 403):
            ESTADO["groq_pausa_ate"] = time.time() + 3600
            print("   (Groq recusou a chave para voz)")
        else:
            print(f"   (Groq voz: HTTP {e.code})")
    except Exception as e:  # noqa: BLE001
        print("   (Groq voz indisponivel:", str(e)[:80], ")")
    return ""


# ------------------------------------------------------------------ textos para a interface
OPCOES = [
    ("auto", "Automático", "Recomendado", "Parakeet se estiver baixado; senão Whisper (com o Groq, mais preciso)."),
    ("parakeet", "Parakeet (no PC)", "Mais preciso", "Da NVIDIA, sem internet, chave ou limite. Usa ~700 MB de RAM."),
    ("whisper", "Whisper (no PC)", "Mais leve", "O de sempre: gasta menos memória, mas erra mais nomes."),
    ("groq", "Groq (nuvem)", "Grátis com limite", "Só o pedido sai do PC, depois que você chama pelo nome."),
]


def descricao_estado() -> str:
    m = motor()
    if m == "parakeet" or (m == "auto" and ESTADO["parakeet"] in ("baixando", "carregando", "erro")):
        if ESTADO["msg"]:
            return ESTADO["msg"]
        if not usar_parakeet():
            return "O Parakeet ainda não está carregado. Enquanto isso, uso o Whisper."
    if m == "groq" and not groq_chave():
        return "Falta a chave do Groq (Cérebro > Groq). Enquanto isso, uso o Whisper."
    if usar_parakeet():
        return "Entendendo pelo Parakeet, aqui no PC."
    if deve_refinar():
        return "Nome pelo Whisper no PC; o pedido pelo Groq."
    return "Entendendo pelo Whisper, aqui no PC."


# ------------------------------------------------------------------ autoteste
def _autoteste() -> int:
    import numpy as np
    erros = 0

    def ok(cond, nome):
        nonlocal erros
        print(("ok   " if cond else "FALHA") + " " + nome)
        erros += 0 if cond else 1

    audio = (np.sin(np.linspace(0, 440 * 2 * np.pi, TAXA)) * 0.3).astype("float32")
    w = _wav(audio)
    with wave.open(io.BytesIO(w)) as r:
        ok(r.getframerate() == TAXA and r.getnchannels() == 1 and r.getnframes() == TAXA, "wav 16 kHz mono")
    corpo, tipo = _multipart({"model": GROQ_MODELO}, b"RIFF")
    ok(tipo.startswith("multipart/form-data; boundary=") and b'name="file"' in corpo and b"RIFF" in corpo, "multipart")
    global _config
    real = _config
    try:
        _config = lambda: {"stt_motor": "groq"}                        # noqa: E731
        ok(not deve_refinar(), "groq sem chave nao refina")
        _config = lambda: {"stt_motor": "groq", "groq_api_key": "gsk_x"}  # noqa: E731
        ok(deve_refinar(), "groq com chave refina")
        _config = lambda: {"stt_motor": "whisper", "groq_api_key": "gsk_x"}  # noqa: E731
        ok(not deve_refinar(), "whisper nao refina")
        _config = lambda: {"stt_motor": "auto", "groq_api_key": "gsk_x"}  # noqa: E731
        ok(deve_refinar(), "auto sem parakeet refina com groq")
        _MODELO[0] = object()
        ok(usar_parakeet() and not deve_refinar(), "auto com parakeet nao refina")
        _MODELO[0] = None
        _config = lambda: {"stt_motor": "xyz"}                         # noqa: E731
        ok(motor() == "auto", "motor desconhecido vira auto")
        ESTADO["groq_pausa_ate"] = time.time() + 60
        _config = lambda: {"stt_motor": "groq", "groq_api_key": "gsk_x"}  # noqa: E731
        ok(not deve_refinar(), "pausa depois do limite")
    finally:
        _config = real
        ESTADO["groq_pausa_ate"] = 0.0
        _MODELO[0] = None
    ok(transcrever_parakeet(audio) is None, "parakeet nao carregado devolve None")
    print("tudo certo" if not erros else f"{erros} falha(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
    print(__doc__)
