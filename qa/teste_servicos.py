"""Com as versoes fixas do requirements: a voz da Microsoft gera audio e a cotacao do dolar responde. Precisa de internet."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import jarvis_rede  # noqa: E402,F401  (como no Jarvis: antes de tudo que usa a rede)
ruim = 0


def conta(nome, f):
    global ruim
    try:
        print("PASSOU ", nome, "-", f())
    except Exception as e:  # noqa: BLE001
        ruim += 1
        print("FALHOU ", nome, "-", repr(e)[:200])


def voz():
    import edge_tts

    async def gerar():
        n = 0
        async for p in edge_tts.Communicate("Oi, eu sou o Jarvis.", "pt-BR-FranciscaNeural").stream():
            if p["type"] == "audio":
                n += len(p["data"])
        return n
    n = asyncio.run(gerar())
    assert n > 5000, f"so {n} bytes"
    return f"{n} bytes de audio"


def dolar():
    import jarvis_calc
    import urllib.request
    try:                                          # mostra o motivo, que o Jarvis esconde na resposta falada
        req = urllib.request.Request("https://economia.awesomeapi.com.br/json/last/USD-BRL", headers={"User-Agent": "Jarvis"})
        with urllib.request.urlopen(req, timeout=10) as x:
            print("        servico de cotacao:", x.status, x.read()[:160])
    except Exception as e:  # noqa: BLE001
        print("        servico de cotacao:", repr(e)[:160], getattr(e, "read", lambda: b"")()[:160])
    r = str(jarvis_calc.responder("quanto está o dólar"))
    assert "Não consegui" not in r and any(c.isdigit() for c in r), r
    return r


conta("voz da Microsoft", voz)
conta("cotacao do dolar", dolar)
sys.exit(ruim)
