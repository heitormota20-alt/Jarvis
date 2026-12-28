"""Reuniao no Jarvis (caminho 2: grava pelo computador, sem robo na call).

"Jarvis, grava a reuniao"  -> grava microfone ("eu") + som do sistema ("os outros")
                              via WASAPI loopback no Windows; funciona em Meet, Zoom,
                              Teams, WhatsApp, qualquer um.
"Jarvis, encerra a reuniao" -> transcreve com faster-whisper separando eu/outros,
                              monta a ata (resumo, decisoes, tarefas, pendencias),
                              salva ata em .md e .pdf em reunioes/ e devolve as tarefas
                              para aprovacao antes de virar card no Trello.

Consentimento (LGPD): ao iniciar, o Jarvis lembra de avisar quem esta na call.
Nada e enviado ao Trello sem aprovacao: quem chama decide (ver jarvis_voz.py).
Autoteste: python jarvis_reuniao.py --autoteste
"""
import datetime as dt
import json
import os
import sys
import re
import threading
import time
import wave

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_REUNIOES = os.path.join(PASTA, "reunioes")
TAXA = 16000


class Gravador:
    """Grava mic + loopback em dois canais separados (diarizacao simples)."""

    def __init__(self):
        self.ativo = False
        self.inicio = 0.0
        self.pausado = False
        self._pausa_acum = 0.0
        self._pausa_inicio = 0.0
        self._mic, self._sistema = [], []
        self._streams = []
        self.erro_loopback = ""

    def iniciar(self):
        import numpy as np
        import sounddevice as sd
        self._mic, self._sistema, self._streams = [], [], []
        self.erro_loopback = ""

        def cb_mic(indata, frames, t, status):
            if self.ativo and not self.pausado:
                self._mic.append(indata[:, 0].copy())

        import jarvis_voz
        self._streams.append(sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", callback=cb_mic,
                                            device=jarvis_voz._mic_escolhido()))
        # som do sistema: o sounddevice NAO tem loopback (WasapiSettings so aceita exclusive/auto_convert;
        # o "loopback=True" de antes dava erro e a reuniao gravava so o microfone). Quem grava o que sai
        # nas caixas/fone e o pacote "soundcard", numa thread propria.
        self._taxa_sistema = 48000
        if not _garantir_soundcard():
            self.erro_loopback = "nao consegui instalar o componente que grava o som do sistema (soundcard)"
        self.ativo = True
        self.inicio = time.time()
        for s in self._streams:
            s.start()
        if not self.erro_loopback:
            self._pronto_sis = threading.Event()
            self._th_sis = threading.Thread(target=self._gravar_sistema, daemon=True)
            self._th_sis.start()
            self._pronto_sis.wait(5)          # espera abrir o dispositivo para poder avisar se falhou
        return self.erro_loopback

    def _gravar_sistema(self):
        """WASAPI loopback do alto-falante padrao. Sem som tocando o Windows nao entrega pacotes, entao o
        silencio e completado com zeros pelo relogio: a fala dos outros fica no tempo certo da reuniao."""
        import warnings
        import numpy as np
        try:
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 0)      # COM nesta thread (o soundcard usa WASAPI via COM)
        except Exception:  # noqa: BLE001
            pass
        taxa = self._taxa_sistema
        try:
            import soundcard as sc
            alto = sc.default_speaker()
            fonte = sc.get_microphone(id=str(alto.name), include_loopback=True)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")        # "data discontinuity" e normal no loopback
                with fonte.recorder(samplerate=taxa, blocksize=1024) as rec:
                    self._pronto_sis.set()
                    gravado = 0
                    while self.ativo:
                        dados = rec.record(numframes=None)
                        if dados is None or not len(dados):
                            time.sleep(0.01)
                            continue
                        esperado = int((time.time() - self.inicio) * taxa) - len(dados)
                        if esperado - gravado > taxa // 4:            # buraco de silencio: completa com zeros
                            self._sistema.append(np.zeros(esperado - gravado, dtype="float32"))
                            gravado = esperado
                        mono = dados.mean(axis=1) if dados.ndim > 1 else dados
                        if not self.pausado:
                            self._sistema.append(mono.astype("float32"))
                            gravado += len(mono)
        except Exception as e:  # noqa: BLE001
            self.erro_loopback = f"som do sistema indisponivel: {str(e)[:100]}"
            print("reuniao: loopback falhou:", e)
        finally:
            try:
                self._pronto_sis.set()
            except Exception:  # noqa: BLE001
                pass

    def alternar_pausa(self):
        if self.pausado:
            self._pausa_acum += time.time() - self._pausa_inicio
            self.pausado = False
        else:
            self._pausa_inicio = time.time()
            self.pausado = True
        return self.pausado

    def duracao(self):
        if not self.inicio:
            return 0.0
        extra = (time.time() - self._pausa_inicio) if self.pausado else 0.0
        return max(0.0, time.time() - self.inicio - self._pausa_acum - extra)

    def parar(self):
        self.ativo = False
        th = getattr(self, "_th_sis", None)
        if th is not None:
            th.join(timeout=1.5)          # sem som tocando, o loopback pode estar esperando um pacote
        for s in self._streams:
            try:
                s.stop(); s.close()
            except Exception:  # noqa: BLE001
                pass
        self._streams = []
        import numpy as np
        mic = np.concatenate(self._mic) if self._mic else np.zeros(0, dtype="float32")
        sis = np.concatenate(self._sistema) if self._sistema else np.zeros(0, dtype="float32")
        taxa = getattr(self, "_taxa_sistema", TAXA)
        if len(sis) and taxa != TAXA:  # reamostra o loopback (48k) para 16k do Whisper
            n = int(len(sis) * TAXA / taxa)
            sis = np.interp(np.linspace(0, len(sis) - 1, n), np.arange(len(sis)), sis).astype("float32")
        return mic, sis


def _python_do_venv() -> str:
    import sys
    pasta = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.join(pasta, ".venv", "Scripts", "python.exe")
    return cand if os.path.exists(cand) else sys.executable


def _garantir_soundcard() -> bool:
    """O 'soundcard' grava o som do sistema (loopback). Quem instalou antes da 1.0.31 nao tem: instala na hora."""
    try:
        import soundcard  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        pass
    import subprocess
    pasta = os.path.dirname(os.path.abspath(__file__))
    py = _python_do_venv()
    uv = os.path.join(pasta, "uv.exe")
    tentativas = ([[uv, "pip", "install", "--python", py, "soundcard"]] if os.path.exists(uv) else []) + \
        [["uv", "pip", "install", "--python", py, "soundcard"], [py, "-m", "pip", "install", "soundcard"]]
    for cmd in tentativas:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0:
                import importlib
                importlib.invalidate_caches()
                import soundcard  # noqa: F401
                return True
        except Exception:  # noqa: BLE001
            continue
    return False


def _salvar_wav(caminho, audio):
    import numpy as np
    dados = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(TAXA)
        w.writeframes(dados)


def transcrever(mic, sistema, modelo="small"):
    """Devolve lista [{inicio, fim, quem, texto}] ordenada no tempo."""
    from faster_whisper import WhisperModel
    jv = sys.modules.get("jarvis_voz")
    wm = WhisperModel(jv.modelo_whisper(modelo) if jv is not None else modelo, device="cpu", compute_type="int8")
    trechos = []
    for quem, audio in (("eu", mic), ("outros", sistema)):
        if audio is None or len(audio) < TAXA // 2:
            continue
        segmentos, _ = wm.transcribe(audio, language="pt", vad_filter=True)
        for s in segmentos:
            if s.text.strip():
                trechos.append({"inicio": round(s.start, 1), "fim": round(s.end, 1),
                                "quem": quem, "texto": s.text.strip()})
    return sorted(trechos, key=lambda t: t["inicio"])


def transcricao_texto(trechos):
    linhas = []
    for t in trechos:
        m, s = divmod(int(t["inicio"]), 60)
        linhas.append(f"[{m:02d}:{s:02d}] {'Eu' if t['quem'] == 'eu' else 'Outros'}: {t['texto']}")
    return "\n".join(linhas)


PEDIDO_ATA = """Voce monta atas de reuniao em portugues do Brasil a partir da transcricao.
Responda SOMENTE em JSON valido, sem markdown, neste formato:
{{"titulo":"...","resumo":"...","decisoes":["..."],
 "tarefas":[{{"titulo":"...","responsavel":"...","prazo":"AAAA-MM-DD ou vazio"}}],
 "pendencias":["..."]}}
Regras:
- DECISAO: algo que ficou definido/combinado/aprovado ("ficou decidido", "vamos fazer assim", "fechado", escolha entre opcoes). Se alguem afirmou um rumo sem contestacao, e decisao.
- TAREFA: compromisso ou pedido concreto com dono ("eu faco", "voce consegue", "preciso que", "fica de", "me manda", "ate sexta"). Inclua mesmo se o prazo nao foi dito.
- PENDENCIA: duvida aberta, algo aguardando retorno, risco ou ponto sem definicao ("ainda nao sei", "depende de", "ficou de confirmar").
- Varra a transcricao inteira item a item antes de responder; nao deixe compromisso passar.
- Ignore falas do proprio Jarvis (avisos de gravacao, LGPD, "ata pronta").
- Resumo em 3-6 frases, cobrindo objetivo, principais pontos e resultado.
responsavel e o nome dito na reuniao (ou "eu" se for o dono do computador);
prazo so se foi dito (converta "sexta", "amanha" usando a data de hoje: {hoje}).
Nao invente nada que nao esteja na transcricao.

Transcricao:
{transcricao}"""


def _cortar(texto, limite):
    """Transcricao longa demais para o cerebro: fica com o comeco e o fim (onde costumam estar objetivo e combinados)."""
    if len(texto) <= limite:
        return texto
    metade = limite // 2
    return texto[:metade] + "\n[...trecho do meio omitido...]\n" + texto[-metade:]


def montar_ata(trechos, perguntar, texto=None, limite=60000):
    """perguntar(mensagens)->texto do modelo (injetado pelo jarvis_voz). texto: ata/transcricao pronta (ex.: PDF).
    Se o cerebro falhar ou devolver JSON quebrado, a ata sai mesmo assim (so com a transcricao)."""
    bruto = texto if texto is not None else transcricao_texto(trechos)
    pedido = PEDIDO_ATA.format(hoje=dt.date.today().isoformat(), transcricao=_cortar(bruto, limite))
    ata = {}
    try:
        resposta = perguntar([{"role": "system", "content": "Voce monta atas. Responda so em JSON."},
                              {"role": "user", "content": pedido}])
        m = re.search(r"\{.*\}", resposta or "", re.S)
        ata = json.loads(m.group(0)) if m else {}
        if not isinstance(ata, dict):
            ata = {}
    except Exception as e:  # noqa: BLE001
        print("[reuniao] o cerebro nao montou a ata:", str(e)[:120])
        ata = {"resumo": "Não consegui resumir automaticamente desta vez. A transcrição completa está no fim da ata."}
    ata.setdefault("titulo", "Reuniao " + dt.datetime.now().strftime("%d/%m/%Y %H:%M"))
    for chave in ("resumo",):
        ata.setdefault(chave, "")
    for chave in ("decisoes", "tarefas", "pendencias"):
        ata.setdefault(chave, [])
    if not ata["resumo"] and not ata["tarefas"] and not ata["decisoes"]:
        ata["resumo"] = "Não consegui resumir automaticamente desta vez. A transcrição completa está no fim da ata."
    return ata


def ata_markdown(ata, trechos):
    linhas = [f"# Ata - {ata['titulo']}", "",
              f"Cliente: {ata.get('cliente') or 'Nao informado'}",
              f"Data da gravacao: {ata.get('data', '')}",
              f"Duracao: {ata.get('duracao', '')}", "",
              "## Resumo", ata["resumo"] or "-", "", "## Decisoes"]
    linhas += [f"- {d}" for d in ata["decisoes"]] or ["-"]
    linhas += ["", "## Tarefas"]
    for t in ata["tarefas"]:
        extra = " - ".join(x for x in (t.get("responsavel", ""), t.get("prazo", "")) if x)
        linhas.append(f"- [ ] {t.get('titulo', '')}" + (f" ({extra})" if extra else ""))
    if not ata["tarefas"]:
        linhas.append("-")
    linhas += ["", "## Pendencias"] + ([f"- {p}" for p in ata["pendencias"]] or ["-"])
    linhas += ["", "## Transcricao", "", transcricao_texto(trechos)]
    return "\n".join(linhas)


def _pdf_simples(caminho, texto):
    """PDF de texto sem dependencias (Helvetica, paginacao simples)."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    linhas = []
    for bruta in texto.split("\n"):
        while len(bruta) > 95:
            linhas.append(bruta[:95]); bruta = bruta[95:]
        linhas.append(bruta)
    paginas = [linhas[i:i + 48] for i in range(0, max(1, len(linhas)), 48)]
    objetos, offsets = [], []

    def obj(corpo):
        objetos.append(corpo if isinstance(corpo, bytes) else corpo.encode("latin-1", "replace"))
        return len(objetos)

    fonte = obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    ids_paginas = []
    for pagina in paginas:
        fluxo = ["BT /F1 10 Tf 40 800 Td 14 TL"]
        for linha in pagina:
            fluxo.append(f"({esc(linha)}) Tj T*")
        fluxo.append("ET")
        dados = "\n".join(fluxo).encode("latin-1", "replace")
        conteudo = obj(b"<< /Length %d >>\nstream\n" % len(dados) + dados + b"\nendstream")
        ids_paginas.append((conteudo, None))
    paginas_id = len(objetos) + len(ids_paginas) + 1
    filhos = []
    for conteudo, _ in ids_paginas:
        pid = obj(f"<< /Type /Page /Parent {paginas_id} 0 R /MediaBox [0 0 595 842] "
                  f"/Contents {conteudo} 0 R /Resources << /Font << /F1 {fonte} 0 R >> >> >>")
        filhos.append(pid)
    obj(f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in filhos)}] /Count {len(filhos)} >>")
    catalogo = obj(f"<< /Type /Catalog /Pages {paginas_id} 0 R >>")
    with open(caminho, "wb") as f:
        f.write(b"%PDF-1.4\n")
        for i, corpo in enumerate(objetos, 1):
            offsets.append(f.tell())
            f.write(f"{i} 0 obj\n".encode() + corpo + b"\nendobj\n")
        xref = f.tell()
        f.write(f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode())
        for o in offsets:
            f.write(f"{o:010d} 00000 n \n".encode())
        f.write(f"trailer\n<< /Size {len(objetos) + 1} /Root {catalogo} 0 R >>\nstartxref\n{xref}\n%%EOF".encode())


def _sem_acento_local(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def salvar_ata(ata, trechos):
    # PDF vai para Downloads (onde o Heitor acha e pode mandar no chat); MD fica em reunioes/
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    pasta = downloads if os.path.isdir(downloads) else PASTA_REUNIOES
    os.makedirs(pasta, exist_ok=True)
    os.makedirs(PASTA_REUNIOES, exist_ok=True)
    carimbo = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    cliente = re.sub(r"[^a-z0-9]+", "-", _sem_acento_local(ata.get("cliente", "")).lower()).strip("-")
    base = os.path.join(pasta, f"ata-{cliente + '-' if cliente else ''}{carimbo}")
    texto = ata_markdown(ata, trechos)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(texto)
    try:
        from PySide6.QtGui import QPdfWriter, QTextDocument
        from PySide6.QtCore import QMarginsF
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        w = QPdfWriter(base + ".pdf")
        w.setPageMargins(QMarginsF(40, 40, 40, 40))
        doc = QTextDocument()
        doc.setPlainText(texto)
        doc.print_(w)
    except Exception:  # noqa: BLE001
        _pdf_simples(base + ".pdf", texto)
    return base + ".md", base + ".pdf"


def tarefas_para_trello(ata, criar_card, caminho_pdf=""):
    """criar_card(titulo, prazo, desc)->(ok, msg). So chamar apos aprovacao."""
    criados = []
    for t in ata.get("tarefas", []):
        desc = f"Da reuniao: {ata.get('titulo', '')}"
        if t.get("responsavel"):
            desc += f"\nResponsavel: {t['responsavel']}"
        if caminho_pdf:
            desc += f"\nAta: {caminho_pdf}"
        ok, msg = criar_card(t.get("titulo", ""), t.get("prazo", ""), desc)
        criados.append((ok, msg))
    return criados


def _autoteste():
    trechos = [
        {"inicio": 0, "fim": 4, "quem": "outros", "texto": "Heitor, voce monta a capa ate sexta?"},
        {"inicio": 5, "fim": 8, "quem": "eu", "texto": "Monto sim, e o Julio revisa o texto."},
    ]
    assert "Eu: Monto sim" in transcricao_texto(trechos)

    def perguntar_fake(_msgs):
        return json.dumps({"titulo": "Reuniao teste", "resumo": "Capa e texto.",
                           "decisoes": ["Capa ate sexta"],
                           "tarefas": [{"titulo": "Montar capa", "responsavel": "eu", "prazo": "2026-12-25"}],
                           "pendencias": []})

    ata = montar_ata(trechos, perguntar_fake)
    assert ata["tarefas"][0]["titulo"] == "Montar capa"
    md, pdf = salvar_ata(ata, trechos)
    assert os.path.getsize(md) > 50 and open(pdf, "rb").read(4) == b"%PDF"
    cards = []
    criados = tarefas_para_trello(ata, lambda t, p, d: (cards.append((t, p)) or (True, "ok")), pdf)
    assert criados[0][0] and cards[0] == ("Montar capa", "2026-12-25")
    print("autoteste reuniao OK:", md, pdf)


if __name__ == "__main__":
    import sys
    if "--autoteste" in sys.argv:
        _autoteste()


def entrar_call(link: str, chave: str = "", nome: str = "Jarvis"):
    """Bot na call via Recall.ai (pago por hora). Precisa de recall_api_key no config.
    Devolve (ok, mensagem_ou_id_do_bot)."""
    import urllib.request
    if not link:
        return False, "Me passa o link da reuniao (cola ele ou fala: entra na reuniao e cola o link)."
    if not chave:
        chave = os.environ.get("RECALL_API_KEY", "")
    if not chave:
        try:
            cfg = json.load(open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8-sig"))
            chave = str(cfg.get("recall_api_key", "")).strip()
        except Exception:  # noqa: BLE001
            pass
    if not chave:
        return False, ("Para eu entrar como robo na call preciso da chave do Recall.ai "
                       "(recall_api_key no jarvis_config.json). Sem ela, gravo pelo teu computador: fala 'grava a reuniao'.")
    corpo = json.dumps({"meeting_url": link, "bot_name": nome,
                        "recording_config": {"transcript": {"provider": {"recallai_streaming": {}}}}}).encode()
    req = urllib.request.Request("https://us-east-1.recall.ai/api/v1/bot/", data=corpo, method="POST",
                                 headers={"Authorization": f"Token {chave}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            dados = json.loads(r.read())
        return True, str(dados.get("id", ""))
    except Exception as e:  # noqa: BLE001
        return False, f"O Recall recusou: {str(e)[:100]}"
