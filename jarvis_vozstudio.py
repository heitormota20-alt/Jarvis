"""Voz do Jarvis pelo VoiceStudio (app local, gratuito, github.com/debpalash/VoiceStudio).

O VoiceStudio roda no seu PC e abre uma API compativel com a da OpenAI em http://localhost:3900.
O Jarvis so chama essa API: a clonagem de voz fica por conta do app.

Configuracao (jarvis_config.json):
  "voz_motor": "voicestudio"        liga este motor (e so ele: sem o app aberto, o Jarvis responde em texto)
  "voicestudio_voz": "<id do perfil>"  id ou nome do perfil criado no app (padrao: "default")
  "voicestudio_url": "http://localhost:3900"   (opcional)

Se o app estiver fechado, o Jarvis avisa UMA vez, responde em texto e volta a tentar a cada 20 segundos.
Licenca: o app e AGPL-3.0, mas os pesos do modelo padrao sao CC-BY-NC (uso nao comercial).
"""
from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.request
import wave

URL_PADRAO = "http://localhost:3900"
_ESTADO = {"fora_ate": 0.0, "avisou": False}
_PAUSA_FORA = 20.0          # depois de uma falha, nao insiste por 20 s (cada frase ficaria esperando)


class VozIndisponivel(RuntimeError):
    pass


def ativo(cfg: dict) -> bool:
    return str((cfg or {}).get("voz_motor", "")).lower() == "voicestudio"


def _pedir(metodo: str, caminho: str, corpo, base: str, timeout: float) -> bytes:
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    req = urllib.request.Request(base.rstrip("/") + caminho, data=dados, method=metodo,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, OSError) as e:
        raise VozIndisponivel(f"VoiceStudio nao respondeu em {base} ({getattr(e, 'reason', e)})") from e


def _wav_para_numpy(brutos: bytes):
    """WAV (PCM 16/32 bits ou float) -> (audio float32 mono, taxa)."""
    import numpy as np
    try:
        with wave.open(io.BytesIO(brutos), "rb") as w:
            canais, largura, taxa = w.getnchannels(), w.getsampwidth(), w.getframerate()
            quadros = w.readframes(w.getnframes())
        if largura == 2:
            x = np.frombuffer(quadros, dtype="<i2").astype(np.float32) / 32768.0
        elif largura == 4:
            x = np.frombuffer(quadros, dtype="<i4").astype(np.float32) / 2147483648.0
        elif largura == 1:
            x = (np.frombuffer(quadros, dtype="u1").astype(np.float32) - 128.0) / 128.0
        else:
            raise ValueError("largura de amostra nao suportada")
    except (wave.Error, EOFError, ValueError):
        import soundfile as sf          # WAV em ponto flutuante ou outro formato: o soundfile le
        x, taxa = sf.read(io.BytesIO(brutos), dtype="float32", always_2d=False)
        canais = 1 if x.ndim == 1 else x.shape[1]
        return (x.mean(axis=1) if canais > 1 else x).astype(np.float32), int(taxa)
    if canais > 1:
        x = x.reshape(-1, canais).mean(axis=1)
    return x.astype(np.float32), int(taxa)


def disponivel(cfg: dict, timeout: float = 2.0) -> bool:
    try:
        _pedir("GET", "/health", None, str(cfg.get("voicestudio_url") or URL_PADRAO), timeout)
        return True
    except VozIndisponivel:
        return False


def gerar(texto: str, cfg: dict, avisar=None):
    """Devolve (audio, taxa) ou levanta VozIndisponivel (quem chama responde so em texto).

    `avisar(msg)` e chamada uma unica vez quando o app esta fora do ar.
    """
    agora = time.time()
    if agora < _ESTADO["fora_ate"]:
        raise VozIndisponivel("VoiceStudio fora do ar (esperando para tentar de novo)")
    base = str(cfg.get("voicestudio_url") or URL_PADRAO)
    corpo = {"model": "tts-1", "voice": str(cfg.get("voicestudio_voz") or "default"),
             "input": texto, "response_format": "wav"}
    try:
        brutos = _pedir("POST", "/v1/audio/speech", corpo, base, 120.0)
        audio, taxa = _wav_para_numpy(brutos)
    except VozIndisponivel:
        _ESTADO["fora_ate"] = agora + _PAUSA_FORA
        if not _ESTADO["avisou"]:
            _ESTADO["avisou"] = True
            if avisar:
                avisar("O VoiceStudio nao esta aberto, entao respondo so em texto. Abre o app que eu volto a falar.")
        raise
    except Exception as e:  # noqa: BLE001  (resposta que nao e audio, wav estranho...)
        _ESTADO["fora_ate"] = agora + _PAUSA_FORA
        raise VozIndisponivel(f"resposta do VoiceStudio nao serve como audio: {e}") from e
    if _ESTADO["avisou"]:
        _ESTADO["avisou"] = False       # voltou: se cair de novo, avisa de novo
    _ESTADO["fora_ate"] = 0.0
    return audio, taxa


def _autoteste() -> None:
    """Testa sem o app: wav falso, indisponivel e aviso unico."""
    import numpy as np

    pcm = (np.sin(np.linspace(0, 60, 2400)) * 12000).astype("<i2")
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm.tobytes())
    audio, taxa = _wav_para_numpy(b.getvalue())
    assert taxa == 24000 and audio.shape == (2400,) and abs(float(audio.max()) - 0.366) < 0.01, (taxa, audio.shape)
    avisos = []
    cfg = {"voz_motor": "voicestudio", "voicestudio_url": "http://127.0.0.1:9"}     # porta fechada
    assert ativo(cfg) and not ativo({})
    for _ in range(3):
        try:
            gerar("oi", cfg, avisar=avisos.append)
        except VozIndisponivel:
            pass
    assert len(avisos) == 1, avisos                      # avisou uma vez so
    assert not disponivel(cfg, 0.5)
    print("autoteste OK: wav -> numpy, motor ligado so por config, fora do ar = texto + aviso unico")


if __name__ == "__main__":
    import sys
    if "--autoteste" in sys.argv:
        _autoteste()
    else:
        print(__doc__)
