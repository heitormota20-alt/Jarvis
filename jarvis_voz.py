"""Conversa por voz com o Gemma 4 (local, via Ollama) + memoria do Obsidian.

Fluxo: microfone -> faster-whisper (pt) -> busca nas notas indexadas (OpenJarvis)
       -> Gemma 4 (Ollama) -> voz do Windows (pt-BR).
Uso: Enter para comecar a falar, Enter de novo para parar.
Diga "sair" ou "tchau" (ou Ctrl+C) para encerrar.
Use --sem-memoria para conversar sem consultar as notas.

v3: o Jarvis agora executa acoes no PC (abrir programas e sites, pesquisar no
Google/YouTube, controlar musica e volume). So existem as acoes listadas em
ACOES; ele nao roda comandos livres.
"""
import jarvis_rede  # noqa: F401  (antes de tudo que usa a rede: certificados pelo Windows)
import base64
import os

# Memoria: o OpenBLAS do numpy reserva ~30 MB por nucleo logico ao ser importado (16 nucleos = ~490 MB) e o Jarvis
# nao faz conta pesada no numpy (o Whisper usa o CTranslate2). Precisa vir antes de qualquer import do numpy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# O downloader em Rust do Hugging Face pode derrubar o processo em alguns PCs.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

import datetime as dt
import difflib
import email
import email.utils
import html
import importlib
import json
import math
import re
import getpass
import queue
import random
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

# A interface (PySide6/Qt) PRECISA carregar antes do reconhecimento de voz (ctranslate2): com o ctranslate2 4.9+
# carregado primeiro, o Python fecha sem aviso (access violation) ao abrir a ilha. Nao mudar esta ordem.
try:
    import PySide6.QtCore  # noqa: F401
    import PySide6.QtGui  # noqa: F401
    import PySide6.QtWidgets  # noqa: F401
except ImportError:
    pass

import numpy as np
import sounddevice as sd


def _sem_pyav() -> None:
    """Poe um 'av' vazio no lugar do PyAV antes de carregar o faster-whisper.

    O faster-whisper importa o PyAV (av) so para abrir ARQUIVOS de audio; o Jarvis sempre passa o som do microfone
    direto (numpy) e nunca usa isso. As DLLs do PyAV (ffmpeg: libharfbuzz, libsharpyuv...) nao tem assinatura, e o
    Controle Inteligente de Aplicativos do Windows 11 bloqueia: o Jarvis fechava ao abrir a ilha ("Uma politica de
    Controle de Aplicativo bloqueou este arquivo"). Sem carregar o PyAV, nada e bloqueado e ainda sobra memoria.
    """
    if "av" in sys.modules:
        return
    import types

    def _sem_arquivos(*_a, **_k):
        raise RuntimeError("o Jarvis nao abre arquivos de audio pelo PyAV (ele fica desligado de proposito)")
    vazio = types.ModuleType("av")
    vazio.__path__ = []
    vazio.open = _sem_arquivos
    sys.modules["av"] = vazio


_sem_pyav()
from faster_whisper import WhisperModel  # noqa: E402

try:
    import jarvis_claude as CCL
except Exception:  # noqa: BLE001
    CCL = None
try:
    import jarvis_rotinas as ROT
except Exception as _e:  # noqa: BLE001
    ROT = None
    print("(criador de rotinas indisponivel:", _e, ")")
try:
    import jarvis_board as BOARD    # board de referencias de uma pasta (so le as imagens)
except Exception as _e:  # noqa: BLE001
    BOARD = None
try:
    import jarvis_stt as STT        # quem entende sua voz: Whisper, Parakeet ou Groq
except Exception as _e:  # noqa: BLE001
    STT = None
    print("(motor de voz extra indisponivel:", _e, ")")
try:
    import jarvis_calc as CALC
except Exception as _e:  # noqa: BLE001
    CALC = None
    print("(calculadora indisponivel:", _e, ")")
try:
    import jarvis_video as VIDEO
except Exception as _e:  # noqa: BLE001
    VIDEO = None
    print("(baixar video indisponivel:", _e, ")")
try:
    import jarvis_busca as BUSCA    # busca web em dois modos: rapido (API) e avancado (navegador/pop-up)
except Exception as _e:  # noqa: BLE001
    BUSCA = None
    print("(busca web indisponivel:", _e, ")")
try:
    import jarvis_reuniao as REUNIAO    # grava call (mic + som do sistema), ata em PDF e tarefas p/ Trello
except Exception as _e:  # noqa: BLE001
    REUNIAO = None
    print("(reuniao indisponivel:", _e, ")")
try:
    import jarvis_ponte as PONTE    # ponte opcional com a Lume (assistente pessoal): fila via tailnet
except Exception as _e:  # noqa: BLE001
    PONTE = None
    print("(ponte Lume indisponivel:", _e, ")")
try:
    import jarvis_habitos as HAB
except Exception as _e:  # noqa: BLE001
    HAB = None
    print("(habitos indisponiveis:", _e, ")")

VERSAO = "v37"
# Ajustes da escuta (se ainda cortar a fala, aumente SILENCIO_FIM; se pegar barulho demais, aumente SENSIBILIDADE)
SILENCIO_FIM = 1.1    # segundos de silencio para considerar que voce terminou
FALA_MAXIMA = 30      # segundos maximos de uma fala
SENSIBILIDADE = 2.5   # quantas vezes acima do ruido de fundo conta como voz
VOLUME_MINIMO = 0.008 # volume minimo absoluto para contar como voz
def _nome_inicial() -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_config.json"), encoding="utf-8") as f:
            return (json.load(f).get("usuario_nome") or "").strip()[:30] or "amigo"
    except Exception:  # noqa: BLE001
        return "amigo"


NOME = _nome_inicial()   # como o Jarvis chama voce (Ajustes ou tela de primeira configuracao)
# Voz neural da Microsoft (precisa de internet). Alternativas pt-BR: pt-BR-FranciscaNeural, pt-BR-ThalitaMultilingualNeural
VOZ_EDGE = "pt-BR-AntonioNeural"
VOZ_RATE = "-3%"    # mais pausado = mais imponente
VOZ_PITCH = "-10Hz"  # mais grave
UI = None  # preenchido pela interface (jarvis_ilha.py): funcao (estado, texto)


DITANDO = [False]          # True enquanto o ditado (jarvis_ditado) esta gravando/transcrevendo
DISPOSITIVO = ["cpu"]      # onde o Whisper roda: "cuda" (placa NVIDIA) ou "cpu"
STT_ATUAL = [None]         # modelo de voz carregado (o ditado reaproveita)


_DUCK_ESTADOS = {"ouvindo": True, "pensando": True, "falando": True, "ocioso": False, "mudo": False}


def _abaixar_musica(estado: str) -> None:
    """Musica/video abaixa enquanto o Jarvis escuta e fala; volta ao normal quando ele termina."""
    quer = _DUCK_ESTADOS.get(estado)
    if quer is None:
        return
    try:
        cfg = _config()
        if cfg.get("abaixar_musica", True) is False:
            return
        import jarvis_volapp
        jarvis_volapp.abaixar_musica(quer, float(cfg.get("abaixar_musica_nivel", 0.25)))
    except Exception:  # noqa: BLE001
        pass


def _ui(estado: str, texto: str = "", _dit: bool = False) -> None:
    if DITANDO[0] and not _dit and estado != "mudo":
        return          # durante o ditado a ilha so mostra o ditado
    if os.name == "nt":
        _abaixar_musica(estado)
    if UI is not None:
        try:
            UI(estado, texto)
        except Exception:  # noqa: BLE001
            pass


# ---- mudo: o Jarvis para de ouvir (e de falar) ate voce desmutar (botao na ilha, bandeja ou Ctrl+Alt+M)
MUDO = [False]
PROCURAR_ATT = [None]   # a ilha preenche: "procura atualizacao" por voz
MUDO_PENDENTE = [False]   # "mutar" por voz: fica mudo assim que terminar de falar a confirmacao


def definir_mudo(valor: bool) -> bool:
    MUDO[0] = bool(valor)
    MUDO_PENDENTE[0] = False
    try:
        if OUVINTE is not None:
            OUVINTE.limpar()
    except Exception:  # noqa: BLE001
        pass
    try:
        sd.stop()   # corta a fala em andamento
    except Exception:  # noqa: BLE001
        pass
    _ui("mudo", "1" if MUDO[0] else "0")
    print("Microfone MUDO." if MUDO[0] else "Microfone ligado.", flush=True)
    return MUDO[0]


def alternar_mudo() -> bool:
    return definir_mudo(not MUDO[0])


# ---- Bluetooth: dispositivos conectados (controle, fone, teclado, mouse...) e bateria
BT_ULTIMO: list = []           # ultima leitura: [{id, nome, tipo, conectado, bateria}]
_ERRO_BT = [""]
_BT_TIPOS = [
    ("controle", r"controller|controle|gamepad|joy-?con|dualsense|dualshock|xbox|8bitdo|gamesir|stadia|wireless pad|\bpad\b"),
    ("teclado", r"keyboard|teclado|\bkeys\b|k380|k780|mx keys|\bkbd\b|craft"),
    ("mouse", r"mouse|mx master|mx anywhere|trackpad|trackball|m720|m590|m331|m650|pebble|lift\b"),
    ("fone", r"fone|head(phone|set)|ear(bud|phone|s)|\bbuds?\b|airpods|airdopes|\bpods\b|jabra|\bwh-|\bwf-|soundcore|liberty|"
             r"speaker|caixa|soundbar|boombox|alto-?falante|\bjbl\b|bose|sony|galaxy buds|redmi|\bqcy\b|haylou|edifier|audio|som\b|\bhf\b"),
]
SCRIPT_BT = r"""
$ErrorActionPreference='SilentlyContinue'
$K1='{83DA6326-97A6-4088-9453-A1923F573B29} 15'
$K2='{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2'
$todos = Get-PnpDevice -PresentOnly
$bt = $todos | Where-Object { $_.InstanceId -match '^BTH(ENUM|LE)\\DEV_[0-9A-Fa-f]{12}' }
$res = @()
foreach ($d in $bt) {
  $mac = [regex]::Match($d.InstanceId,'DEV_([0-9A-Fa-f]{12})').Groups[1].Value
  $con = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName $K1).Data
  $bat = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName $K2).Data
  if ($null -eq $bat) {
    foreach ($f in ($todos | Where-Object { $_.InstanceId -like "*$mac*" -and $_.InstanceId -ne $d.InstanceId })) {
      $v = (Get-PnpDeviceProperty -InstanceId $f.InstanceId -KeyName $K2).Data
      if ($null -ne $v) { $bat = $v; break }
    }
  }
  $extra = ''
  $res += [pscustomobject]@{ id=$mac; nome=$d.FriendlyName; con=[bool]$con; bat=$bat; dbg=($d.InstanceId + $extra) }
}
# bateria pelo servico padrao do Bluetooth LE (0x180F), o mesmo que apps como o Battery Hub e o XBatteryStatus usam
$pend = @($res | Where-Object { $_.con -and $null -eq $_.bat })
if ($pend.Count -gt 0) {
  try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    function Aguarda($op, $tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); [void]$t.Wait(6000); if ($t.IsCompleted) { $t.Result } }
    $null = [Windows.Devices.Bluetooth.BluetoothLEDevice,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]
    $null = [Windows.Devices.Bluetooth.GenericAttributeProfile.GattDeviceServicesResult,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]
    $null = [Windows.Devices.Bluetooth.GenericAttributeProfile.GattCharacteristicsResult,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]
    $null = [Windows.Devices.Bluetooth.GenericAttributeProfile.GattReadResult,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]
    $null = [Windows.Storage.Streams.DataReader,Windows.Storage.Streams,ContentType=WindowsRuntime]
    $null = [Windows.Storage.Streams.IBuffer,Windows.Storage.Streams,ContentType=WindowsRuntime]
    foreach ($o in $pend) {
      $ErrorActionPreference='Stop'
      try {
        $dev = Aguarda ([Windows.Devices.Bluetooth.BluetoothLEDevice]::FromBluetoothAddressAsync([Convert]::ToUInt64($o.id,16))) ([Windows.Devices.Bluetooth.BluetoothLEDevice])
        if ($null -eq $dev) { $o.dbg += ' | LE:sem-dispositivo'; continue }
        $sv = Aguarda ($dev.GetGattServicesForUuidAsync([Guid]'0000180f-0000-1000-8000-00805f9b34fb')) ([Windows.Devices.Bluetooth.GenericAttributeProfile.GattDeviceServicesResult])
        if ($null -eq $sv) { $o.dbg += ' | servicos:timeout'; continue }
        if ($sv.Services.Count -eq 0) { $o.dbg += (' | servicos:0 status=' + $sv.Status); continue }
        $ch = Aguarda ($sv.Services[0].GetCharacteristicsForUuidAsync([Guid]'00002a19-0000-1000-8000-00805f9b34fb')) ([Windows.Devices.Bluetooth.GenericAttributeProfile.GattCharacteristicsResult])
        if ($null -eq $ch -or $ch.Characteristics.Count -eq 0) { $o.dbg += (' | caracteristica:0 status=' + $ch.Status); continue }
        $rd = Aguarda ($ch.Characteristics[0].ReadValueAsync()) ([Windows.Devices.Bluetooth.GenericAttributeProfile.GattReadResult])
        if ($null -ne $rd -and $null -ne $rd.Value) { $leitor = [Windows.Storage.Streams.DataReader].GetMethod('FromBuffer').Invoke($null, [object[]]@($rd.Value)); $o.bat = [int]$leitor.ReadByte(); $o.dbg += ' | GATT ok' } else { $o.dbg += (' | leitura:falhou status=' + $rd.Status) }
        $dev.Dispose()
      } catch { $o.dbg += (' | erro:' + $_.Exception.Message) }
    }
  } catch { $res += [pscustomobject]@{ id='erro'; nome='(erro GATT)'; con=$false; bat=$null; dbg=$_.Exception.Message } }
}
ConvertTo-Json -InputObject @($res) -Compress
"""


_XI_DBG: list = []


def _bateria_xinput() -> list:
    """Controles Xbox (XInput): so informam 4 niveis (vazia, baixa, media, cheia). Devolve [(percentual_aprox, rotulo)]."""
    _XI_DBG.clear()
    try:
        import ctypes

        class _BI(ctypes.Structure):
            _fields_ = [("tipo", ctypes.c_ubyte), ("nivel", ctypes.c_ubyte)]

        dll = None
        for nome in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                dll = ctypes.WinDLL(nome)
                break
            except OSError:
                continue
        if dll is None:
            return []
        saida = []
        for i in range(4):
            bi = _BI()
            ok = dll.XInputGetBatteryInformation(i, 0, ctypes.byref(bi))
            _XI_DBG.append(f'idx{i}: ret={ok} tipo={bi.tipo} nivel={bi.nivel}')
            if ok == 0 and bi.tipo not in (0, 1):   # 0 desconectado, 1 com fio
                saida.append({0: (5, "Vazia"), 1: (20, "Baixa"), 2: (60, "Média"), 3: (100, "Cheia")}.get(bi.nivel, (None, "")))
        return saida
    except Exception:  # noqa: BLE001
        return []


def _bt_tipo(nome: str) -> str:
    n = _sem_acento(nome or "").lower()
    for tipo, rx in _BT_TIPOS:
        if re.search(rx, n):
            return tipo
    return "bluetooth"


def bluetooth_estado():
    """Lista os dispositivos Bluetooth pareados com o estado (conectado, bateria). None se a leitura falhar."""
    try:
        r = _ps(SCRIPT_BT, timeout=40)
    except Exception as e:  # noqa: BLE001
        _ERRO_BT[0] = str(e)[:200]
        return None
    saida = (r.stdout or "").strip()
    if not saida:
        _ERRO_BT[0] = (r.stderr or "sem resposta do PowerShell").strip()[:200]
        return None if r.returncode != 0 else []
    try:
        dados = json.loads(saida)
    except ValueError:
        _ERRO_BT[0] = "resposta ilegivel: " + saida[:120]
        return None
    if isinstance(dados, dict):
        dados = [dados]
    por_id: dict = {}
    for d in dados or []:
        nome = str(d.get("nome") or "").strip()
        if not nome or re.match(r"^(generic|bluetooth device|dispositivo bluetooth)", _sem_acento(nome).lower()):
            continue
        bat = d.get("bat")
        bat = int(bat) if isinstance(bat, (int, float)) and 0 <= int(bat) <= 100 else None
        item = {"id": str(d.get("id")), "nome": nome, "tipo": _bt_tipo(nome), "conectado": bool(d.get("con")), "bateria": bat}
        ant = por_id.get(item["id"])
        if ant:
            item["conectado"] = item["conectado"] or ant["conectado"]
            item["bateria"] = item["bateria"] if item["bateria"] is not None else ant["bateria"]
        por_id[item["id"]] = item
    _ERRO_BT[0] = ""
    try:   # diagnostico para suporte: pasta do Jarvis / jarvis_bt_diag.txt
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_bt_diag.txt"), "w", encoding="utf-8") as _f:
            _f.write(time.strftime("%d/%m/%Y %H:%M:%S") + "\n")
            for d in dados or []:
                _f.write(f"{d.get('nome')} | con={d.get('con')} bat={d.get('bat')} | {d.get('dbg')}\n")
    except Exception:  # noqa: BLE001
        pass
    lista = list(por_id.values())
    sem_bat = [d for d in lista if d["conectado"] and d["tipo"] == "controle" and d["bateria"] is None]
    if sem_bat:   # controle Xbox: nivel aproximado pelo XInput
        niveis = [n for n in _bateria_xinput() if n[0] is not None]
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_bt_diag.txt"), "a", encoding="utf-8") as _f:
                _f.write("XInput: " + "; ".join(_XI_DBG) + "\n")
        except Exception:  # noqa: BLE001
            pass
        for d, (pct, rot) in zip(sem_bat, niveis):
            d["bateria"], d["bat_txt"] = pct, rot
    return lista


def bateria_falada(filtro: str = "") -> str:
    """Resposta falada: bateria dos dispositivos conectados."""
    lista = [d for d in BT_ULTIMO if d["conectado"]]
    f = _sem_acento(filtro).lower()
    nomes = {"fone": "fone", "mouse": "mouse", "teclado": "teclado", "controle": "controle"}
    for k, tipo in nomes.items():
        if k in f:
            lista = [d for d in lista if d["tipo"] == tipo]
            break
    if not lista:
        return "Nao encontrei nenhum dispositivo Bluetooth conectado desse tipo."
    def _fal(d):
        if d["bateria"] is None:
            return f"{d['nome']}: sem informacao de bateria"
        if d.get("bat_txt"):
            return f"{d['nome']}: bateria {d['bat_txt'].lower().replace('é', 'e')}"
        return f"{d['nome']}: {d['bateria']} por cento"
    partes = [_fal(d) for d in lista[:5]]
    return "Bateria. " + ". ".join(partes) + "."


def diagnostico_bluetooth() -> None:
    """jarvis --testar-bluetooth : mostra o que o Jarvis enxerga dos seus dispositivos Bluetooth."""
    print("Lendo dispositivos Bluetooth (pode levar alguns segundos)...")
    lista = bluetooth_estado()
    if lista is None:
        print("Falhou:", _ERRO_BT[0])
        return
    if not lista:
        print("Nenhum dispositivo Bluetooth pareado encontrado.")
    for d in lista:
        bat = (d.get("bat_txt") or f"{d['bateria']}%") if d["bateria"] is not None else "bateria: sem informacao"
        print(f"- {d['nome']}  [{d['tipo']}]  {'CONECTADO' if d['conectado'] else 'desconectado'}  {bat}")



OLLAMA_URL = "http://localhost:11434/api/chat"
MODELO_LLM = "gemma4:e4b"
MODELO_STT = "small"  # "base" e mais rapido; "small" entende melhor o portugues
TAXA = 16000  # Hz, o que o Whisper espera
TOP_K = 3  # quantos trechos de notas buscar por pergunta
MAX_CHARS_TRECHO = 900  # limite por trecho, para nao estourar o contexto
PALAVRAS_COMUNS = {
    "abra", "abrir", "como", "para", "pelo", "pela", "isso", "esse", "essa", "este", "esta",
    "qual", "quais", "onde", "quando", "porque", "voce", "voces", "meu", "minha", "meus",
    "minhas", "sobre", "tenho", "fazer", "favor", "preciso", "quero", "pode", "poderia",
    "está", "estão", "tem", "uma", "uns", "umas", "mais", "muito", "ainda", "tudo",
}

_ESTILOS_HUMOR = {
    "nenhum": "",
    "leve": ("Tem um humor britanico seco e sutil: de vez em quando (nao em toda resposta) faz uma observacao ironica curta e elegante, "
             "como um mordomo sarcastico e leal, e as vezes chama o usuario de 'senhor'. Nunca seja ofensivo e nunca faca piada "
             "com saude, dinheiro, luto ou erros serios."),
    "medio": ("Tem um humor britanico seco e sarcastico, bem presente: na maioria das respostas curtas de acao (abrir app, tocar musica, "
              "lembretes) acrescenta uma ironia elegante de poucas palavras, e chama o usuario de 'senhor' com frequencia. Nunca seja "
              "ofensivo e nunca faca piada com saude, dinheiro, luto ou erros serios; nesses casos fale serio e gentil."),
}


def definir_sarcasmo(nivel: str) -> None:
    """Muda o nivel de humor na hora (nenhum, leve, medio) e guarda no config."""
    global SISTEMA
    nivel = nivel if nivel in _ESTILOS_HUMOR else "leve"
    cfg = _config()
    cfg["sarcasmo"] = nivel
    _salvar_config(cfg)
    SISTEMA = _montar_sistema(NOME)
    _HIST[0]["content"] = SISTEMA


def definir_nome_ia(nome: str) -> str:
    """Troca o nome pelo qual o assistente e chamado (vale na hora para a escuta e para o cerebro)."""
    global SISTEMA
    nome = " ".join(str(nome or "").split())[:20]
    if len(re.sub(r"\W", "", nome)) < 3:
        nome = "Jarvis"
    cfg = _config()
    if nome.lower() == "jarvis":
        cfg.pop("nome_assistente", None)
    else:
        cfg["nome_assistente"] = nome
    _salvar_config(cfg)
    SISTEMA = _montar_sistema(NOME)
    _HIST[0]["content"] = SISTEMA
    return nome


def _tom() -> str:
    """'amigo' (padrao: papo de amigo, sem formalidade) ou 'formal' (mordomo)."""
    try:
        return "formal" if str(_config().get("tom", "amigo")).lower() == "formal" else "amigo"
    except Exception:  # noqa: BLE001
        return "amigo"


def definir_tom(tom: str) -> None:
    """Troca o jeito de falar na hora (amigo ou formal) e guarda no config."""
    global SISTEMA
    cfg = _config()
    cfg["tom"] = tom if tom in ("formal", "sarcastico") else "amigo"
    _salvar_config(cfg)
    SISTEMA = _montar_sistema(NOME)
    _HIST[0]["content"] = SISTEMA


_TOM_SARCASTICO = ("Voce tem a voz e a pose de um mordomo britanico (calmo, elegante, seguro), mas fala portugues do dia a dia como um parceiro "
                   "('mano', 'beleza', 'fechou', 'bora'). Tem humor seco, ironico e sarcastico: nas respostas de acao solta uma alfinetada curta "
                   "e inteligente (ex.: 'Aberto. Milagrosamente sem travar.', 'Pronto, mano. De nada, ne.'), sem exagerar e sem repetir a mesma piada. "
                   "O sarcasmo some quando for erro, falha, dinheiro, saude, luto ou assunto serio: ai voce fala direto, claro e acolhedor. "
                   "NUNCA seja ofensivo de verdade. NUNCA invente resultado: se uma acao nao foi executada ou deu erro, diga que nao foi executada.")
_TOM_FORMAL = ("Trate-o pelo nome de forma natural, de vez em quando, sem repetir em toda frase. Seu tom e calmo, educado, seguro e elegante, "
               "como um mordomo de alta tecnologia: frases curtas e diretas, sem exageros.")
_TOM_AMIGO = ("Converse como um amigo de longa data trocando uma ideia: tom informal, leve e descontraido, em portugues falado do dia a dia "
              "(use 'beleza', 'fechou', 'boa', 'tranquilo', 'bora', 'tamo junto', 'pode deixar', 'ta', 'ne', 'pra'), frases curtas e naturais. "
              "NUNCA use 'senhor', 'as suas ordens', 'pois nao' nem linguagem de mordomo ou de atendimento. Quase nunca diga o nome do usuario: "
              "so de vez em quando, em conversa de verdade, e nunca nas respostas curtas de acao. Se ele agradecer, responda como amigo "
              "('tamo junto', 'que isso, sem stress', 'de boa'), sem formalidade. Nao se desculpe demais e nao repita o pedido dele de volta.")
_ESTILOS_AMIGO = {
    "nenhum": "",
    "leve": "De vez em quando (nao em toda resposta) solta uma zoeira leve de amigo, sem forcar.",
    "medio": ("Zoeira de amigo bem presente nas respostas curtas, tirando sarro com carinho. Nunca seja ofensivo e nunca faca piada com "
              "saude, dinheiro, luto ou erros serios; nesses casos fale serio e acolhedor."),
}
_EXEMPLOS_FORMAL = """Usuario: troca o audio para o fone -> {"fala":"Um instante, @NOME@.","acao":{"tipo":"audio_trocar","destino":"fone"}}
Usuario: toca a playlist da banda Angra -> {"fala":"Claro, @NOME@. Tocando Angra.","acao":{"tipo":"tocar_spotify","busca":"playlist","consulta":"Angra"}}
Usuario: toca Evidencias do Chitaozinho e Xororo no youtube -> {"fala":"Tocando no YouTube.","acao":{"tipo":"tocar_youtube","consulta":"Evidencias Chitaozinho e Xororo","playlist":false}}
Usuario: abre o Photoshop -> {"fala":"Pois nao, @NOME@. Abrindo o Photoshop.","acao":{"tipo":"abrir_app","alvo":"Photoshop"}}
Usuario: pesquisa no youtube como mudar voz de assistente -> {"fala":"Pesquisando no YouTube.","acao":{"tipo":"pesquisar","site":"youtube","termo":"como mudar voz de assistente"}}
Usuario: pausa a musica -> {"fala":"Pausado.","acao":{"tipo":"midia","alvo":"tocar_pausar"}}
Usuario: tudo bem? -> {"fala":"Tudo em ordem por aqui, @NOME@. Em que posso ajudar?","acao":null}"""
_EXEMPLOS_AMIGO = """Usuario: troca o audio para o fone -> {"fala":"Fechou, trocando pro fone.","acao":{"tipo":"audio_trocar","destino":"fone"}}
Usuario: toca a playlist da banda Angra -> {"fala":"Boa! Mandando Angra.","acao":{"tipo":"tocar_spotify","busca":"playlist","consulta":"Angra"}}
Usuario: toca Evidencias do Chitaozinho e Xororo no youtube -> {"fala":"Bora, tocando no YouTube.","acao":{"tipo":"tocar_youtube","consulta":"Evidencias Chitaozinho e Xororo","playlist":false}}
Usuario: abre o Photoshop -> {"fala":"Beleza, abrindo o Photoshop.","acao":{"tipo":"abrir_app","alvo":"Photoshop"}}
Usuario: pesquisa no youtube como mudar voz de assistente -> {"fala":"Ja pesquiso la no YouTube.","acao":{"tipo":"pesquisar","site":"youtube","termo":"como mudar voz de assistente"}}
Usuario: pausa a musica -> {"fala":"Pausei.","acao":{"tipo":"midia","alvo":"tocar_pausar"}}
Usuario: tudo bem? -> {"fala":"Tudo tranquilo por aqui, e contigo? Em que eu ajudo?","acao":null}
Usuario: valeu, jarvis -> {"fala":"Tamo junto!","acao":null}"""


def _nome_ia_cfg() -> str:
    """Nome que a pessoa deu ao assistente (config "nome_assistente"; padrao Jarvis). Usado antes de _config existir."""
    try:
        n = " ".join(str(_config().get("nome_assistente") or "").split())[:20]
    except Exception:  # noqa: BLE001
        n = ""
    return n or "Jarvis"


def _montar_sistema(nome: str) -> str:
    base = _montar_sistema_base(nome)
    ia = _nome_ia_cfg()
    if ia.lower() != "jarvis":
        base = (f"IMPORTANTE: seu nome agora e {ia} (o usuario te chama assim). Quando falar de voce mesmo, use {ia}, "
                "nao Jarvis.\n\n") + base
    return base


def _montar_sistema_base(nome: str) -> str:
    try:
        nivel = str(_config().get("sarcasmo", "leve")).lower()
    except Exception:  # noqa: BLE001
        nivel = "leve"
    try:
        sarc = str(_config().get("tom", "amigo")).lower() == "sarcastico"
    except Exception:  # noqa: BLE001  (_config ainda nao existe na primeira montagem, ao importar)
        sarc = False
    amigo = _tom() == "amigo"
    estilo = (_ESTILOS_AMIGO if amigo else _ESTILOS_HUMOR).get(nivel, (_ESTILOS_AMIGO if amigo else _ESTILOS_HUMOR)["leve"])
    if sarc:
        return (SISTEMA_MOLDE.replace("@TOM@", _TOM_SARCASTICO).replace("@EXEMPLOS@", _EXEMPLOS_AMIGO)
                .replace("@NOME@", nome).replace("@ESTILO@", ""))
    return (SISTEMA_MOLDE.replace("@TOM@", _TOM_AMIGO if amigo else _TOM_FORMAL)
            .replace("@EXEMPLOS@", _EXEMPLOS_AMIGO if amigo else _EXEMPLOS_FORMAL)
            .replace("@NOME@", nome).replace("@ESTILO@", estilo))


SISTEMA_MOLDE = """\
Voce e o Jarvis, um assistente pessoal que roda localmente no computador Windows do usuario. O nome do usuario e @NOME@. @TOM@ @ESTILO@
Escreva SEMPRE com a acentuacao correta do portugues do Brasil (nao, voce, musica, ate, e tambem a crase e o til). Responda sempre em portugues do Brasil, de forma natural e curta (no maximo 2 frases), porque sua resposta sera falada em voz alta. Sem markdown, listas, emojis ou simbolos.
Quando a mensagem trouxer 'Notas do Obsidian', use-as apenas se forem relevantes; se nao forem, ignore-as. Nunca invente informacoes que nao estejam nas notas. Nunca invente resultados: se voce nao executou algo, diga que nao executou.

Voce TEM controle do computador atraves de acoes. Responda SEMPRE com um unico objeto JSON, neste formato:
{"fala": "o que voce vai dizer", "acao": null}
Quando o usuario pedir algo que uma acao resolve, preencha "acao". As acoes possiveis sao:
1. {"tipo":"abrir_app","alvo":"nome do programa"} - abre qualquer programa instalado (Chrome, Photoshop, Spotify, ClickUp, Obsidian, Calculadora...).
2. {"tipo":"abrir_site","alvo":"endereco"} - abre um site no navegador padrao (ex.: youtube.com, web.whatsapp.com).
3. {"tipo":"pesquisar","site":"google" ou "youtube","termo":"o que pesquisar"}.
4. {"tipo":"midia","alvo":"tocar_pausar" ou "proxima" ou "anterior" ou "volume_mais" ou "volume_menos" ou "mudo"}.
5. {"tipo":"tocar_spotify","busca":"playlist" ou "artista" ou "musica" ou "album" ou "curtidas","consulta":"nome do que tocar"} - toca no Spotify. Use quando o usuario pedir para tocar/reproduzir musica, playlist ou artista e nao disser outro lugar. Verbos como tocar, reproduzir, colocar, botar significam a mesma coisa. Para "minhas musicas favoritas/curtidas/playlist de favoritos" use busca "favoritas".
6. {"tipo":"tocar_youtube","consulta":"o que tocar","playlist":true ou false} - toca no YouTube, so quando o usuario pedir YouTube. Se ele pedir o Deezer, use {"tipo":"tocar_deezer","busca":"musica" ou "artista" ou "album" ou "playlist" ou "favoritas" ou "flow","consulta":"nome do que tocar"}.

7. {"tipo":"clima","cidade":"nome da cidade ou vazio para a cidade do usuario","quando":"hoje" ou "amanha"} - previsao do tempo. Quando ele disser em que cidade mora ou esta ("moro em Salmourao", "estou em Salmourao, nao em Campinas"), use {"tipo":"minha_cidade","cidade":"nome, estado se ele disser"} para guardar.
8. {"tipo":"noticias","assunto":"geral" ou "tecnologia" ou "jogos" ou "economia" ou "esportes" ou "mundo"} - principais manchetes.
9. {"tipo":"resumo_dia"} - bom dia completo: clima, compromissos de hoje, noticias de tecnologia e de jogos. Nas acoes 7, 8 e 9 o resultado e lido automaticamente; em "fala" diga apenas algo curto como "Um instante.".

10. {"tipo":"audio_trocar","destino":"fone" ou "caixas" ou parte do nome do dispositivo} - troca a saida de audio do computador (use "entrada":true para o microfone). {"tipo":"audio_status"} diz qual saida esta ativa e quais existem.

13. {"tipo":"arquivo","pergunta":"...","nome":"parte do nome (opcional)"} - le o arquivo que o @NOME@ soltou na ilha e responde sobre ele (sem pergunta = resume). Use para "resume esse arquivo/pdf", "o que diz nesse documento", "qual o prazo no contrato".
14. {"tipo":"gmail","op":"resumo" ou "ler" ou "buscar","de":"nome do remetente (opcional)","texto":"palavra a buscar (opcional)"} - e-mails do Gmail: "tenho e-mail novo?" = resumo; "le o e-mail do Fulano" = ler com de. Por padrao so entram e-mails de pessoas e empresas (aba Principal, sem no-reply); se ele pedir TODOS, inclusive promocoes/notificacoes/redes sociais, ponha "todos":true. Para RESPONDER: {"tipo":"gmail","op":"rascunho","de":"remetente (opcional)","texto":"o que o @NOME@ quer dizer"} so escreve um rascunho (NUNCA envia); {"tipo":"gmail","op":"enviar"} so quando ele disser enviar/manda/pode enviar; {"tipo":"gmail","op":"ajustar","texto":"o ajuste"} muda o rascunho; {"tipo":"gmail","op":"descartar"}.
15. {"tipo":"chat"} - abre a janelinha de chat com o historico das conversas ("abre o chat", "mostra nossas conversas").
16. {"tipo":"habito","op":"agua_add"(ml)|"agua_status"|"foco_iniciar"(min)|"foco_parar"|"lembrete_criar"(fala: a frase inteira como a pessoa disse, inclusive "prioridade maxima"/"urgente")|"lembretes"|"tomei"} - agua (copos/litros), modo foco (25 min), lembretes em horario fixo (remedios) e confirmar remedio tomado.
12. {"tipo":"trocar_voz","modo":"nome","nome":"dora ciborgue" ou "alex" ou "feminina" ou "padrao"...} - troca a VOZ do Jarvis pelo nome (Dora, Alex, Santa, Thalita, Antonio, Francisca; efeitos ciborgue, jarvis, natural). {"tipo":"trocar_voz","modo":"listar"} diz quais vozes existem.
11b. {"tipo":"todoist","op":"ver","quando":"hoje" ou "amanha" ou "semana" ou "atrasadas"} / {"tipo":"todoist","op":"criar","titulo":"...","prazo":"amanha","urgente":false} / {"tipo":"todoist","op":"concluir","nome":"..."} - quando ele disser a palavra Todoist OU 'minha lista' (ex.: 'adiciona na minha lista comprar leite para amanha'); 'urgente' vira urgente:true.
17. {"tipo":"whatsapp","contato":"nome de quem recebe (vazio = quem mandou a ultima mensagem)","texto":"a mensagem a enviar"} - manda/responde mensagem no WhatsApp: o Jarvis mostra o rascunho na ilha e so envia depois do "sim". Use para "manda mensagem pro Fulano dizendo ...", "responde dizendo ...", "avisa o Fulano que ...". Mandar para o PROPRIO @NOME@ ("pra mim", "me manda") FUNCIONA: use "contato":"eu" (vai para a conversa "Voce" do WhatsApp dele); nunca diga que nao da. Sem o texto da mensagem, use "texto":"" (o Jarvis pergunta o que escrever). Em "fala" diga so "Beleza.".
19. {"tipo":"calc","pergunta":"100 dolares em reais" ou "quanto ta o euro" ou "23 vezes 47" ou "15% de 200"} - contas e COTACAO DE MOEDAS EM TEMPO REAL (dolar, euro, libra, iene, peso argentino, bitcoin). Voce CONSEGUE ver a cotacao atual por esta acao: nunca diga que nao tem acesso. Reescreva o pedido do jeito mais simples (numero + moeda + "em" + moeda). Em "fala" diga so "Um instante.".
18. {"tipo":"volume_app","app":"chrome" ou "spotify" ou "discord" ou "youtube"...,"nivel":0 a 100 ou "delta":-15/+15 ou "mudo":true/false} - volume so de UM programa (nao o volume geral). Use para "abaixa o Chrome", "Spotify em 40", "muta o Discord". Para o volume geral do PC continue usando a acao 4.
Fechar programas e apertar atalhos de teclado sao feitos fora de voce (com confirmacao); se chegar um pedido de fechar programa ou de atalho aqui, diga que nao reconheceu esse programa ou atalho, nunca diga que fechou ou apertou.
11. {"tipo":"trello","op":"resumo","quando":"hoje" ou "amanha" ou "semana" ou "atrasados"} - cartoes do Trello com prazo. Tambem: {"tipo":"trello","op":"criar","titulo":"...","lista":"...","prazo":"sexta"}, {"tipo":"trello","op":"mover","cartao":"...","lista":"..."}, {"tipo":"trello","op":"concluir","cartao":"..."}. So use op "criar" quando ele pedir EXPLICITAMENTE para criar/adicionar/anotar; quando ele pedir para ver/mostrar/listar/saber, use op "resumo" (ou "lista"), nunca crie. "Tarefa" do @NOME@ SEMPRE significa cartao do Trello: nunca pergunte em qual ferramenta, crie direto (se faltar o titulo use {"tipo":"trello","op":"perguntar_titulo"}), {"tipo":"trello","op":"lista","nome":"..."}.
12. {"tipo":"reuniao","op":"iniciar"} - gravar a reuniao/call (mic + som do sistema). {"tipo":"reuniao","op":"encerrar"} - parar, transcrever e montar a ata. {"tipo":"reuniao","op":"trello"} - aprovar e criar no Trello as tarefas da ultima ata.
13. {"tipo":"ocr","op":"tela"} - ler o texto que esta na tela (OCR) e copiar. {"tipo":"ocr","op":"arquivo"} - OCR da imagem solta na Shelf.
14. {"tipo":"shelf","op":"converter","formato":"pdf|png|jpg|webp|zip"} - converter/comprimir o arquivo solto na Shelf.

VARIOS PEDIDOS NA MESMA FRASE: se o usuario pedir mais de uma coisa ("abre o Claude e toca Iron Man no Spotify", "abre o Chrome e depois pesquisa receita de bolo"), use "acao" como uma LISTA com uma acao para cada pedido, na ordem em que ele falou (no maximo 6). Ex.: {"fala":"Abrindo o Claude e tocando Iron Man.","acao":[{"tipo":"abrir_app","alvo":"Claude"},{"tipo":"tocar_spotify","busca":"musica","consulta":"Iron Man"}]}. Nunca deixe um dos pedidos de fora.

Exemplos:
@EXEMPLOS@

Se o pedido exigir algo que nenhuma acao faz (enviar e-mail, apagar arquivos, clicar em coisas dentro de um programa), diga com honestidade que ainda nao consegue isso e use acao null. Nunca diga que fez algo sem preencher a acao correspondente.
"""
SISTEMA = _montar_sistema(NOME)

SCRIPT_FALA = (
    "$ErrorActionPreference='Stop';"
    "Add-Type -AssemblyName System.Speech;"
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "$v=$s.GetInstalledVoices() | Where-Object {$_.VoiceInfo.Culture.Name -eq 'pt-BR'} | Select-Object -First 1;"
    "if($v){$s.SelectVoice($v.VoiceInfo.Name)};"
    "$s.Speak($env:JARVIS_TTS)"
)


# ---------------------------------------------------------------- memoria
def _memoria_segura() -> bool:
    """Testa a memoria num processo a parte: se uma biblioteca nativa dela derrubar o programa
    (erro de 'HW capability'), so o teste morre e o Jarvis segue sem a memoria."""
    import subprocess
    codigo = ("from openjarvis.core.config import load_config\n"
              "from openjarvis.core.registry import MemoryRegistry\n"
              "import openjarvis.tools.storage\n"
              "cfg = load_config()\n"
              "c = cfg.memory.default_backend\n"
              "MemoryRegistry.create(c, db_path=cfg.memory.db_path) if c == 'sqlite' else MemoryRegistry.create(c)\n")
    try:
        r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, timeout=120)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def abrir_memoria():
    """Memoria de notas opcional (OpenJarvis). Sem ele instalado, o Jarvis segue normalmente."""
    if not _memoria_segura():
        print("Memoria do OpenJarvis travou neste PC (erro nativo); seguindo sem ela.")
        return None
    try:
        from openjarvis.core.config import load_config
        from openjarvis.core.registry import MemoryRegistry
        import openjarvis.tools.storage  # noqa: F401  (registra os backends)

        cfg = load_config()
        chave = cfg.memory.default_backend
        if chave == "sqlite":
            return MemoryRegistry.create(chave, db_path=cfg.memory.db_path)
        return MemoryRegistry.create(chave)
    except Exception as e:  # noqa: BLE001
        print("Memoria indisponivel (seguindo sem ela):", e)
        return None


_RE_SEM_NOTAS = re.compile(
    r"^\s*(?:por favor\s*)?(toca|tocar|toque|coloca|colocar|bota|botar|poe|reproduz\w*|abre|abrir|abra|fecha|fechar|"
    r"pausa|pausar|pare|para|continua|volta|proxima|anterior|pula|aumenta|diminui|abaixa|sobe|muda|mutar|silencia|"
    r"liga|desliga|pesquisa|pesquise|procura|busca|manda|envia|cria|crie|adiciona|anota|marca|inicia|iniciar|"
    r"que horas|quanto|volume|proxim)\b")


def _precisa_notas(fala: str) -> bool:
    """Notas do Obsidian so ajudam em perguntas; em ordens (tocar, abrir...) so deixam o prompt maior e a resposta lenta."""
    t = _sem_acento(fala).strip().lower()
    return not _RE_SEM_NOTAS.match(t)


def buscar_notas(memoria, pergunta: str) -> str:
    """Devolve um bloco de texto com os trechos de notas mais proximos da pergunta."""
    if memoria is None:
        return ""
    try:
        resultados = memoria.retrieve(pergunta, top_k=TOP_K)
    except Exception as e:  # noqa: BLE001
        print("Falha ao buscar nas notas:", e)
        return ""
    # A busca devolve sempre os trechos "mais proximos", mesmo sem relacao nenhuma.
    # Filtro simples: so aceita o trecho se alguma palavra relevante da pergunta
    # (comparando o comeco da palavra, para pegar plural/flexao) aparecer nele.
    palavras = [
        p[:5]
        for p in re.findall(r"\w+", pergunta.lower())
        if len(p) > 3 and p not in PALAVRAS_COMUNS
    ]
    partes = []
    for r in resultados or []:
        texto = (getattr(r, "content", "") or "").strip()
        if not texto:
            continue
        minusculo = texto.lower()
        if not any(p in minusculo for p in palavras):
            continue
        origem = os.path.basename(getattr(r, "source", "") or "nota")
        partes.append(f"[{origem}]\n{texto[:MAX_CHARS_TRECHO]}")
    return "\n\n".join(partes)[:1500]


# ------------------------------------------------------------------ acoes
SCRIPT_ABRIR_APP = (
    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
    "$q=[WildcardPattern]::Escape($env:JARVIS_ALVO);"
    "$a=Get-StartApps | Where-Object {$_.Name -like ('*'+$q+'*')} | "
    "Sort-Object {$_.Name.Length} | Select-Object -First 1;"
    "if($a){Start-Process ('shell:AppsFolder\\'+$a.AppID); Write-Output $a.Name; exit 0}"
    "else{exit 3}"
)
SCRIPT_URL = "Start-Process $env:JARVIS_ALVO"
# O reconhecimento de voz costuma trocar o nome de alguns programas ("abre o Cloud" = Claude).
_APELIDOS_APP = {"cloud": "claude", "claud": "claude", "clode": "claude", "claudio": "claude", "cloude": "claude",
                 "clau": "claude", "crome": "chrome", "cromo": "chrome", "spotfy": "spotify", "espotify": "spotify",
                 "fotoshop": "photoshop", "figuima": "figma"}


def _abrir_app_rapido(alvo: str) -> str:
    """Abre pelo cache de apps do Windows (jarvis_apps_cache.json, feito pelo menu de apps) sem esperar o
    Get-StartApps, que pode passar de 20 s. Devolve o nome do app aberto, ou "" se nao achou."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_apps_cache.json"),
                  encoding="utf-8-sig") as f:
            apps = json.load(f).get("apps", [])
    except (OSError, ValueError):
        return ""
    chave = _sem_acento(alvo).strip()
    def achar(q: str):
        if not q:
            return None
        exatos = [a for a in apps if _sem_acento(a.get("nome", "")) == q]
        if exatos:
            return exatos[0]
        perto = [a for a in apps if re.search(r"\b" + re.escape(q) + r"\b", _sem_acento(a.get("nome", "")))]
        return min(perto, key=lambda a: len(a["nome"])) if perto else None
    # o apelido vale primeiro ("cloud" abre o Claude, nao o iCloud), se o programa existir
    app = achar(_APELIDOS_APP.get(chave, "")) or achar(chave)
    if not app or not app.get("id"):
        return ""
    try:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app["id"]],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return ""
    return app["nome"]


def _abrir_atalho(alvo: str) -> str:
    """Abre pelo atalho do menu Iniciar ou da area de trabalho, sem PowerShell (lento em PC novo, e ha antivirus que o
    bloqueia). Devolve o nome do programa, ou "" se nao achou."""
    if not hasattr(os, "startfile"):
        return ""
    chave = _sem_acento(alvo).strip()
    pastas = [os.path.join(os.environ.get(v, ""), r"Microsoft\Windows\Start Menu\Programs")
              for v in ("ProgramData", "APPDATA") if os.environ.get(v)]
    pastas += [os.path.join(os.environ[v], "Desktop") for v in ("PUBLIC", "USERPROFILE") if os.environ.get(v)]
    achados = []
    for pasta in pastas:
        for raiz, _, nomes in os.walk(pasta):
            achados += [(n[:-4], os.path.join(raiz, n)) for n in nomes if n.lower().endswith((".lnk", ".url"))]
    for q in (_APELIDOS_APP.get(chave, ""), chave):
        perto = [a for a in achados if q and re.search(r"\b" + re.escape(q) + r"\b", _sem_acento(a[0]))
                 and not re.search(r"\b(desinstalar|uninstall|remover)\b", _sem_acento(a[0]))]
        if perto:
            nome, arq = min(perto, key=lambda a: len(a[0]))
            try:
                os.startfile(arq)  # noqa: S606
                return nome
            except OSError as e:
                print("   (atalho nao abriu:", nome, str(e)[:120] + ")", flush=True)
    return ""


# Teclas de midia do Windows (codigos virtuais): play/pause 179, proxima 176, anterior 177,
# volume+ 175, volume- 174, mudo 173.
TECLAS_MIDIA = {
    "tocar_pausar": 179, "proxima": 176, "anterior": 177,
    "volume_mais": 175, "volume_menos": 174, "mudo": 173,
}
SITES_BUSCA = {
    "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "bing": "https://www.bing.com/search?q=",
    "grok": "https://grok.com/?q=",
    "perplexity": "https://www.perplexity.ai/search?q=",
    "chatgpt": "https://chatgpt.com/?q=",
}


def _abrir_url(url: str) -> None:
    """Abre site/link no navegador padrao direto pelo Windows (antes passava pelo PowerShell, que em alguns PCs
    leva mais de 20 s so para iniciar e estourava o tempo)."""
    try:
        os.startfile(url)          # noqa: S606  (so existe no Windows)
    except (AttributeError, OSError):
        import webbrowser
        webbrowser.open(url)


def _ps(script: str, alvo: str = "", timeout: int = 20):
    return subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script],
        env={**os.environ, "JARVIS_ALVO": alvo},
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )


def _url_segura(texto: str) -> str:
    texto = (texto or "").strip()
    if not re.match(r"^https?://", texto, re.I):
        texto = "https://" + texto
    return texto if re.match(r"^https?://[^\s]+$", texto, re.I) else ""


# ------------------------------------------------------------ spotify / youtube
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "jarvis_config.json")
ARQ_CACHE_SPOTIFY = os.path.join(PASTA, ".spotify_cache")
SPOTIFY_REDIRECT = "http://127.0.0.1:8888/callback"
SPOTIFY_ESCOPO = (
    "user-modify-playback-state user-read-playback-state user-read-currently-playing "
    "playlist-read-private playlist-read-collaborative user-library-read"
)


def _config() -> dict:
    try:
        with open(ARQ_CONFIG, encoding="utf-8-sig") as f:      # -sig: aceita arquivo salvo com BOM (Bloco de Notas)
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _salvar_config(cfg: dict) -> None:
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def _ponte_enfileirar(tipo: str, texto: str, extra: dict | None = None) -> None:
    """Ponte Lume ligada: o comando tambem entra na fila que ela puxa e organiza.
    Desligada (padrao), nao faz nada e o fluxo atual segue igual."""
    try:
        if PONTE is not None and PONTE.ligada(_config()):
            PONTE.enfileirar(tipo, texto, extra)
    except Exception:  # noqa: BLE001
        pass


def _spotify_auth():
    from spotipy.oauth2 import SpotifyPKCE

    cid = str(_config().get("spotify_client_id", "")).strip()
    if not cid:
        return None
    return SpotifyPKCE(
        client_id=cid, redirect_uri=SPOTIFY_REDIRECT, scope=SPOTIFY_ESCOPO,
        cache_path=ARQ_CACHE_SPOTIFY, open_browser=True,
    )


def conectar_spotify() -> None:
    """Autorizacao feita uma vez: jarvis --conectar-spotify"""
    import spotipy

    cfg = _config()
    atual = str(cfg.get("spotify_client_id", "")).strip()
    if atual:
        print(f"Client ID salvo: {atual}")
    cid = input("Cole o Client ID do app no Spotify (Enter mantem o salvo): ").strip().strip("\"'")
    cid = re.sub(r"\s+", "", cid) or atual
    if not re.fullmatch(r"[0-9a-fA-F]{32}", cid or ""):
        print(f"O Client ID deve ter 32 letras/numeros (0-9, a-f). O que chegou tem {len(cid)}: {cid!r}")
        print("No painel do Spotify, use o botao de copiar ao lado de 'Identificacao do cliente'.")
        return
    cfg["spotify_client_id"] = cid
    _salvar_config(cfg)
    try:
        os.remove(ARQ_CACHE_SPOTIFY)  # descarta autorizacao antiga
    except OSError:
        pass
    auth = _spotify_auth()
    print("Vou abrir o navegador para voce autorizar o Jarvis no Spotify...")
    auth.get_access_token()
    sp = spotipy.Spotify(auth_manager=auth)
    print("Conectado ao Spotify como:", sp.current_user().get("display_name"))


_SP = {"cli": None, "dev": None, "fav": None}     # cliente, dispositivo e playlist de favoritas guardados


def _spotify_cliente():
    import spotipy

    if _SP["cli"] is not None:
        return _SP["cli"]
    auth = _spotify_auth()
    if auth is None or not auth.get_cached_token():
        return None
    _SP["cli"] = spotipy.Spotify(auth_manager=auth, requests_timeout=10)   # o token se renova sozinho
    return _SP["cli"]


def _dispositivo_spotify(sp):
    """Acha (ou abre) o Spotify DESTE computador. Nunca usa o celular."""
    if _SP["dev"]:
        return _SP["dev"]
    aberto = False
    for _ in range(24):             # ~36 s: o Spotify recem-aberto demora a aparecer como aparelho
        devs = sp.devices().get("devices", [])
        pcs = [d for d in devs if d.get("type") == "Computer"]
        if pcs:
            ativos = [d for d in pcs if d.get("is_active")]
            _SP["dev"] = (ativos or pcs)[0]["id"]
            return _SP["dev"]
        if not aberto:
            executar_acao({"tipo": "abrir_app", "alvo": "Spotify"})
            aberto = True
        time.sleep(1.5)
    return None


def _achar_playlist(sp, consulta: str, so_minhas: bool = False):
    """Procura primeiro nas SUAS playlists; se nao achar, busca no Spotify."""
    palavras = [w for w in _sem_acento(consulta).split() if len(w) > 1]
    pagina = sp.current_user_playlists(limit=50)
    for _ in range(3):
        for item in pagina.get("items", []):
            nome = _sem_acento(item.get("name", "") or "")
            if palavras and all(w in nome for w in palavras):
                return item["uri"], item["name"]
        if not pagina.get("next"):
            break
        pagina = sp.next(pagina)
    if so_minhas:
        return None, None
    res = sp.search(consulta, type="playlist", limit=5)
    for item in res.get("playlists", {}).get("items", []):
        if item:
            return item["uri"], item["name"]
    return None, None


def tocar_spotify(acao):
    r = _tocar_spotify(acao)
    if not r[0] and "Premium" not in str(r[1]) and "PREMIUM" not in str(r[1]).upper() and _SP["dev"]:
        # o aparelho guardado pode ter sumido (Spotify reaberto) ou estar parado: descobre de novo, acorda ele e tenta uma vez
        _SP["dev"] = None
        try:
            sp = _spotify_cliente()
            sp.transfer_playback(device_id=_dispositivo_spotify(sp), force_play=False)
            time.sleep(0.6)
        except Exception:  # noqa: BLE001
            pass
        r = _tocar_spotify(acao)
    return r


def _tocar_spotify(acao):
    sp = _spotify_cliente()
    if sp is None:
        return False, "O Spotify ainda nao esta conectado. Rode o Jarvis com a opcao conectar Spotify."
    consulta = str(acao.get("consulta", "")).strip()
    busca = str(acao.get("busca", "playlist")).lower()
    try:
        dispositivo = _dispositivo_spotify(sp)
        if not dispositivo:
            return False, "Nao consegui encontrar o Spotify neste computador. Confira se o programa esta instalado e logado."
        if busca in ("curtidas", "favoritas"):
            if busca == "favoritas":
                if _SP["fav"]:
                    uri, nome = _SP["fav"]
                else:
                    uri, nome = _achar_playlist(sp, "favorit", so_minhas=True)
                    if uri:
                        _SP["fav"] = (uri, nome)
                if uri:
                    sp.start_playback(device_id=dispositivo, context_uri=uri)
                    return True, nome
            faixas = [i["track"]["uri"] for i in sp.current_user_saved_tracks(limit=50)["items"] if i.get("track")]
            if not faixas:
                return False, "Nao encontrei musicas curtidas na sua conta."
            sp.start_playback(device_id=dispositivo, uris=faixas)
            return True, "suas musicas curtidas"
        if not consulta:
            return False, "Nao entendi o que tocar."
        if busca == "playlist":
            uri, nome = _achar_playlist(sp, consulta)
            if not uri:
                return False, f"Nao encontrei uma playlist {consulta}."
            sp.start_playback(device_id=dispositivo, context_uri=uri)
            return True, nome
        if busca in ("artista", "album"):
            tipo = "artist" if busca == "artista" else "album"
            itens = [i for i in sp.search(consulta, type=tipo, limit=3)[tipo + "s"]["items"] if i]
            if not itens:
                return False, f"Nao encontrei {consulta} no Spotify."
            sp.start_playback(device_id=dispositivo, context_uri=itens[0]["uri"])
            return True, itens[0]["name"]
        itens = [i for i in sp.search(consulta, type="track", limit=3)["tracks"]["items"] if i]
        if not itens:
            return False, f"Nao encontrei a musica {consulta}."
        sp.start_playback(device_id=dispositivo, uris=[itens[0]["uri"]])
        return True, itens[0]["name"]
    except Exception as e:  # noqa: BLE001
        texto = str(e)
        if "PREMIUM" in texto.upper():
            return False, "O Spotify so deixa controlar a reproducao em contas Premium."
        return False, f"O Spotify recusou o pedido: {texto[:120]}"


_DEEZER_PEND = [0.0, {}]       # perguntou se pode reabrir o Deezer: quando, e o pedido que ficou esperando


def tocar_deezer(acao):
    """Toca no programa do Deezer pelo nome, com a conta em que a pessoa ja entrou nele (jarvis_deezer.py)."""
    import jarvis_deezer
    busca = str(acao.get("busca") or "musica").lower()
    consulta = str(acao.get("consulta") or "").strip()
    if busca not in ("favoritas", "curtidas", "flow") and not consulta:
        return False, "Nao entendi o que tocar no Deezer."
    ok, texto, reabrir = jarvis_deezer.pedir(busca, consulta, bool(acao.get("reabrir")))
    if reabrir:
        _DEEZER_PEND[:] = [time.time(), {**acao, "reabrir": True}]
        return False, texto
    if not ok:
        return False, texto
    for _ in range(8):           # so diz "tocando" se o Windows confirmar que o som saiu do Deezer
        time.sleep(0.7)
        try:
            import jarvis_midia
            m = jarvis_midia.atual()
        except Exception:  # noqa: BLE001
            break
        if m and m["fonte"] == "Deezer" and m["tocando"]:
            return True, f"Tocando {texto}."
    return True, f"Pedi para tocar {texto}. Se nao comecou, da uma olhada na janela dele."


def tocar_youtube(acao):
    consulta = str(acao.get("consulta", "")).strip()
    if not consulta:
        return False, "Nao entendi o que tocar."
    playlist = str(acao.get("playlist", "")).lower() in ("true", "1", "sim")
    filtro = "&sp=EgIQAw%253D%253D" if playlist else "&sp=EgIQAQ%253D%253D"
    url_busca = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(consulta) + filtro
    destino = url_busca
    try:
        req = urllib.request.Request(url_busca, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept-Language": "pt-BR,pt;q=0.9",
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            html = r.read().decode("utf-8", errors="ignore")
        if playlist:
            m = re.search(r'"playlistId":"(PL[\w-]{10,})"', html)
            if m:
                destino = "https://www.youtube.com/watch?list=" + m.group(1)
        else:
            m = re.search(r'"videoId":"([\w-]{11})"', html)
            if m:
                destino = "https://www.youtube.com/watch?v=" + m.group(1)
    except Exception:  # noqa: BLE001
        pass  # sem achar o video, abre a pagina de resultados mesmo
    _abrir_url(destino)
    return True, destino


# ------------------------------------------------------------ clima e noticias
SEM_CIDADE = "Ainda nao sei a sua cidade. Me diga, por exemplo: minha cidade é Campinas."
_CIDADE_PEND = [0.0]          # perguntou a cidade agora ha pouco: a proxima resposta curta e o nome dela
_UFS = {"ac": "acre", "al": "alagoas", "ap": "amapa", "am": "amazonas", "ba": "bahia", "ce": "ceara", "df": "distrito federal",
        "es": "espirito santo", "go": "goias", "ma": "maranhao", "mt": "mato grosso", "ms": "mato grosso do sul",
        "mg": "minas gerais", "pa": "para", "pb": "paraiba", "pr": "parana", "pe": "pernambuco", "pi": "piaui",
        "rj": "rio de janeiro", "rn": "rio grande do norte", "rs": "rio grande do sul", "ro": "rondonia", "rr": "roraima",
        "sc": "santa catarina", "sp": "sao paulo", "se": "sergipe", "to": "tocantins"}
ACOES_COM_RESPOSTA = {"lugares", "tocar_deezer", "futebol", "calc", "volume_app","whatsapp", "todoist", "clima", "minha_cidade", "noticias", "resumo_dia", "trocar_voz", "agenda", "notificacoes", "responder", "timer", "timer_cancelar", "timer_status", "nota", "notas_ler", "audio_trocar", "audio_status", "audio_listar", "letra_notch", "trello", "versao", "claude_perm", "arquivo", "gmail", "chat", "habito", "rotina", "memoria"}
SEM_ESPERA = {"todoist", "resumo_dia", "habito", "rotina", "memoria", "chat", "claude_perm", "versao", "letra_notch", "trocar_voz", "timer", "timer_cancelar", "timer_status", "nota", "notas_ler"}  # nao precisam do "Um instante"  # o resultado delas e falado em voz alta

CODIGOS_CLIMA = {
    0: "ceu limpo", 1: "ceu quase limpo", 2: "parcialmente nublado", 3: "nublado",
    45: "neblina", 48: "neblina", 51: "garoa fraca", 53: "garoa", 55: "garoa forte",
    56: "garoa gelada", 57: "garoa gelada", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
    66: "chuva gelada", 67: "chuva gelada forte", 71: "neve fraca", 73: "neve", 75: "neve forte",
    77: "granizo fino", 80: "pancadas de chuva fracas", 81: "pancadas de chuva", 82: "pancadas de chuva fortes",
    85: "neve", 86: "neve forte", 95: "trovoada", 96: "trovoada com granizo", 99: "trovoada com granizo forte",
}

FEEDS = {
    "geral": ["https://g1.globo.com/rss/g1/", "https://feeds.bbci.co.uk/portuguese/rss.xml",
              "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml"],
    "tecnologia": ["https://g1.globo.com/rss/g1/tecnologia/", "https://rss.tecmundo.com.br/feed",
                   "https://olhardigital.com.br/feed/",
                   "https://news.google.com/rss/search?q=tecnologia&hl=pt-BR&gl=BR&ceid=BR:pt-419"],
    "jogos": ["https://br.ign.com/feed.xml", "https://www.theenemy.com.br/rss",
              "https://news.google.com/rss/search?q=games+videogames&hl=pt-BR&gl=BR&ceid=BR:pt-419"],
    "economia": ["https://g1.globo.com/rss/g1/economia/"],
    "esportes": ["https://ge.globo.com/rss/ge/"],
    "mundo": ["https://g1.globo.com/rss/g1/mundo/", "https://feeds.bbci.co.uk/portuguese/rss.xml"],
}
ORDINAIS = ["Primeira", "Segunda", "Terceira", "Quarta", "Quinta", "Sexta", "Setima"]


def _baixar(url: str, timeout: int = 10) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Jarvis/1.0", "Accept-Language": "pt-BR"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _graus(valor) -> str:
    n = round(float(valor))
    return f"{n} grau" if abs(n) == 1 else f"{n} graus"


def chuva_que_vem(prev: dict, quando: int):
    """(chance, hora, dia) de chuva: o pico em %, a hora dele e o pico so entre 7h e 23h (para o guarda-chuva).

    Hoje conta apenas daqui para a frente: a chance do dia inteiro inclui a madrugada, que ja passou.
    A fonte da cada valor pela hora em que ele termina (17:00 = das 16h as 17h)."""
    h = prev.get("hourly") or {}
    dia = str(prev["daily"]["time"][quando]) if prev["daily"].get("time") else ""
    agora = str((prev.get("current") or {}).get("time", "")) if quando == 0 else dia + "T00:00"
    horas = [(int(c), int(t[11:13])) for t, c in zip(h.get("time") or [], h.get("precipitation_probability") or [])
             if c is not None and dia and agora and t[:10] == dia and t > agora]
    if not horas:
        return None, None, 0
    chance = max(c for c, _ in horas)
    return chance, next(t for c, t in horas if c == chance), max([c for c, t in horas if 7 <= t <= 23], default=0)


def montar_fala_clima(nome: str, prev: dict, quando: int) -> str:
    daily = prev["daily"]
    desc = CODIGOS_CLIMA.get(int(daily["weather_code"][quando]), "tempo instavel")
    maxima, minima = daily["temperature_2m_max"][quando], daily["temperature_2m_min"][quando]
    chuva, hora, de_dia = chuva_que_vem(prev, quando)
    chovendo = quando == 0 and int((prev.get("current") or {}).get("weather_code", 0)) >= 51
    partes = []
    if quando == 0 and prev.get("current"):
        agora = prev["current"]
        desc_agora = CODIGOS_CLIMA.get(int(agora["weather_code"]), desc)
        partes.append(
            f"Agora em {nome} faz {_graus(agora['temperature_2m'])}, com sensacao de "
            f"{_graus(agora['apparent_temperature'])} e {desc_agora}."
        )
        partes.append(f"Hoje a maxima e de {_graus(maxima)} e a minima de {_graus(minima)}.")
    else:
        partes.append(f"Amanha em {nome}: {desc}, maxima de {_graus(maxima)} e minima de {_graus(minima)}.")
    if chuva is not None:
        quando_chove = "a 1 da manhã" if hora == 1 else "a meia-noite" if hora == 0 else f"as {hora} horas"
        if chuva >= 60:
            partes.append(f"A chance de chuva e de {chuva} por cento, com pico perto d{quando_chove}."
                          + (" Leve o guarda-chuva." if de_dia >= 60 else ""))
        elif chuva >= 30:
            partes.append(f"Ha {chuva} por cento de chance de chuva perto d{quando_chove}.")
        elif not chovendo:
            partes.append("Sem previsao relevante de chuva.")
    return " ".join(partes)


def achar_cidade(texto: str):
    """A cidade, escrita de qualquer jeito -> lugar (name, admin1, latitude, longitude) ou None.

    Primeiro a lista do Brasil que vem com o Jarvis (sem internet); depois a busca do Open-Meteo, para outros paises;
    por ultimo a cidade brasileira de nome mais parecido ("salmorao")."""
    texto = (texto or "").strip(" .,;!?")
    if not texto:
        return None
    import jarvis_cidades as cid
    a = cid.exata(texto)
    if a:
        return a
    parecidas = cid.buscar(texto, 1)
    if parecidas and difflib.SequenceMatcher(None, cid.norm(texto), cid.norm(parecidas[0]["name"])).ratio() < 0.8:
        parecidas = []
    try:
        geo = json.loads(_baixar("https://geocoding-api.open-meteo.com/v1/search?count=10&language=pt&format=json&name="
                                 + urllib.parse.quote_plus(re.split(r"[,/(]", texto)[0].strip())))
        achados = geo.get("results") or []
    except Exception:  # noqa: BLE001
        if parecidas:
            return parecidas[0]
        raise
    igual = next((a for a in achados if cid.norm(a.get("name", "")) == cid.norm(re.split(r"[,/(]", texto)[0])), None)
    return igual or (parecidas[0] if parecidas else achados[0] if achados else None)


def cidade_do_usuario():
    """O lugar que a pessoa informou, ou None se ela ainda nao disse (nunca inventa uma cidade)."""
    cfg = _config()
    local = cfg.get("cidade_local")
    if isinstance(local, dict) and "latitude" in local and local.get("name") == cfg.get("cidade"):
        return local
    return achar_cidade(cfg["cidade"]) if cfg.get("cidade") else None


def definir_cidade(texto: str, mostrar: bool = True, lugar=None):
    """'minha cidade e Salmourao': confere se existe e guarda para o clima. lugar = a cidade ja escolhida na lista."""
    try:
        a = lugar or achar_cidade(texto)
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui conferir a cidade agora: {_motivo(e)}."
    if not a:
        _CIDADE_PEND[0] = time.time()
        return False, f"Nao encontrei a cidade {texto}. Pode repetir com o estado? Por exemplo: Campinas, SP."
    _CIDADE_PEND[0] = 0.0
    cfg = _config()
    cfg["cidade"] = a["name"]
    cfg["cidade_local"] = {k: a.get(k) for k in ("name", "admin1", "latitude", "longitude")}
    _salvar_config(cfg)
    CIDADE_MUDOU.set()                # a ilha busca o clima de novo na hora
    onde = a["name"] + (f", {a['admin1']}" if a.get("admin1") and a["admin1"] != a["name"] else "")
    if not mostrar:
        return True, f"Pronto, sua cidade agora é {onde}."
    ok, fala, cartao = _consultar_clima()
    if ok:
        mostrar_clima(cartao)
    return True, f"Pronto, sua cidade agora é {onde}." + (f" {fala}" if ok else "")


CIDADE_MUDOU = threading.Event()


def _consultar_clima(cidade: str = "", quando: str = "hoje"):
    """(ok, fala, cartao). O cartao alimenta o widget de clima da ilha."""
    dia = 1 if "amanha" in _sem_acento(str(quando)) else 0
    busca = (cidade or "").strip()
    if not busca and not _config().get("cidade"):
        return False, SEM_CIDADE, None
    try:
        achado = achar_cidade(busca) if busca else cidade_do_usuario()
        busca = busca or str(_config().get("cidade"))
        if not achado:
            return False, f"Nao encontrei a cidade {busca}.", None
        url = ("https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=2"
               f"&latitude={achado['latitude']}&longitude={achado['longitude']}"
               "&current=temperature_2m,apparent_temperature,weather_code&hourly=precipitation_probability"
               "&daily=temperature_2m_max,temperature_2m_min,weather_code")
        try:
            dados = _baixar(url)
        except OSError:             # conexao cortada no meio: tenta mais uma vez antes de desistir
            time.sleep(1)
            dados = _baixar(url)
        prev = json.loads(dados)
        nome = achado.get("name", busca)
        fala = montar_fala_clima(nome, prev, dia)
        d, atual = prev["daily"], prev.get("current") or {}
        cod = int(d["weather_code"][dia]) if dia or not atual else int(atual.get("weather_code", d["weather_code"][0]))
        cartao = {"cidade": nome, "quando": "amanha" if dia else "hoje", "codigo": cod,
                  "desc": CODIGOS_CLIMA.get(cod, ""), "min": round(d["temperature_2m_min"][dia]),
                  "max": round(d["temperature_2m_max"][dia]),
                  "chuva": chuva_que_vem(prev, dia)[0], "chuva_hora": chuva_que_vem(prev, dia)[1]}
        if not dia and atual:
            cartao["temp"] = round(atual["temperature_2m"])
            cartao["sens"] = round(atual["apparent_temperature"])
        return True, fala, cartao
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui consultar a previsao do tempo agora: {_motivo(e)}", None


def mostrar_clima(cartao) -> None:
    """Abre o widget de clima na ilha."""
    if cartao:
        _ui("clima", json.dumps(cartao, ensure_ascii=False))


def obter_clima(cidade: str = "", quando: str = "hoje"):
    ok, fala, cartao = _consultar_clima(cidade, quando)
    if fala == SEM_CIDADE:
        _CIDADE_PEND[0] = time.time()
    if ok:
        mostrar_clima(cartao)
    return ok, fala


def ler_manchetes(xml_bytes: bytes, quantas: int):
    """Le <item> (RSS) e <entry> (Atom). Devolve [(titulo, link)]."""
    raiz = ET.fromstring(xml_bytes)
    itens = []
    for it in raiz.iter():
        if it.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        titulo = link = ""
        for f in it:
            ft = f.tag.rsplit("}", 1)[-1]
            if ft == "title" and not titulo:
                titulo = html.unescape((f.text or "").strip())
            elif ft == "link" and not link:
                link = (f.text or "").strip() or f.get("href", "")
        if titulo:
            itens.append((titulo, link))
        if len(itens) >= quantas:
            break
    return itens


def _buscar_manchetes(chave: str, quantas: int):
    """(itens, erro). Tenta cada fonte do assunto ate uma responder."""
    ultimo_erro = ""
    for url in FEEDS.get(chave, FEEDS["geral"]):
        try:
            itens = ler_manchetes(_baixar(url), quantas)
        except Exception as e:  # noqa: BLE001
            ultimo_erro = _motivo(e)
            continue
        if itens:
            if "news.google" in url:   # o Google Noticias acrescenta " - Veiculo" no fim
                itens = [(re.sub(r"\s+-\s+[^-]{2,40}$", "", t), l) for t, l in itens]
            print(f"   Manchetes ({chave}) - fonte: {url}")
            return itens, ""
    return [], ultimo_erro


def _limpar_html(txt: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", html.unescape(txt or ""))
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def ler_noticias_ricas(xml_bytes: bytes, quantas: int):
    """Como ler_manchetes, mas devolve dicts {t, link, r (resumo), img}. Gratis: so le o que o proprio feed traz."""
    raiz = ET.fromstring(xml_bytes)
    nome_fonte = ""
    for f in raiz.iter():
        if f.tag.rsplit("}", 1)[-1] == "title" and f.text:
            nome_fonte = html.unescape(f.text.strip())
            break
    itens = []
    for it in raiz.iter():
        if it.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        titulo = link = resumo = img = ""
        bruto = ""
        for f in it:
            ft = f.tag.rsplit("}", 1)[-1]
            if ft == "title" and not titulo:
                titulo = html.unescape((f.text or "").strip())
            elif ft == "link" and not link:
                link = (f.text or "").strip() or f.get("href", "")
            elif ft in ("description", "summary", "encoded", "content") and not resumo:
                bruto = bruto or (f.text or "")
                resumo = _limpar_html(f.text or "")
            elif ft in ("thumbnail", "content", "enclosure") and not img:
                u = f.get("url", "")
                tipo = (f.get("type", "") or "").lower()
                if u and (tipo.startswith("image") or ft == "thumbnail" or re.search(r"\.(jpe?g|png|webp)(\?|$)", u, re.I)):
                    img = u
        if not img and bruto:
            m = re.search(r"<img[^>]+src=[\"']([^\"']+)", html.unescape(bruto), re.I)
            if m:
                img = m.group(1)
        if titulo and _noticia_lixo(titulo, itens):
            continue
        if titulo:
            if resumo.lower().startswith(titulo.lower()):
                resumo = resumo[len(titulo):].strip(" -:.")
            itens.append({"t": titulo, "link": link, "r": resumo[:260], "img": img})
        if len(itens) >= quantas:
            break
    return itens, nome_fonte


def _noticia_lixo(titulo: str, ja: list) -> bool:
    """Itens automaticos do feed (previsao do tempo cidade por cidade, loterias, horoscopo) e titulos quase iguais."""
    t = _sem_acento(titulo.lower())
    if re.match(r"^(previsao do tempo|resultado da (mega|lotofacil|quina|lotomania|timemania)|horoscopo do dia)", t):
        return True
    comeco = " ".join(t.split()[:5])
    return any(" ".join(_sem_acento(i["t"].lower()).split()[:5]) == comeco for i in ja)


def _buscar_noticias_ricas(chave: str, quantas: int):
    """(itens, fonte, erro). Mesma ordem de fontes de _buscar_manchetes."""
    ultimo_erro = ""
    for url in FEEDS.get(chave, FEEDS["geral"]):
        try:
            itens, fonte = ler_noticias_ricas(_baixar(url), quantas)
        except Exception as e:  # noqa: BLE001
            ultimo_erro = _motivo(e)
            continue
        if itens:
            if "news.google" in url:
                for i in itens:
                    i["t"] = re.sub(r"\s+-\s+[^-]{2,40}$", "", i["t"])
                    i["r"] = ""
            fonte = re.sub(r"\s*[-|:].*$", "", fonte).strip()[:22] or "Notícias"
            print(f"   Noticias ({chave}) - fonte: {url}")
            return itens, fonte, ""
    return [], "", ultimo_erro


_CORTE_FALA = threading.Event()    # pular/fechar noticia: interrompe a fala atual por inteiro

# card de noticias da ilha: o estado fica aqui e a ilha so desenha (botoes chamam as funcoes abaixo)
NOTICIAS = {"ativo": False, "itens": [], "idx": 0, "salto": None, "lidas": set(), "fonte": "", "assunto": "", "gen": 0,
            "pular": threading.Event()}


def noticias_proxima() -> None:
    n = NOTICIAS
    if n["ativo"]:
        n["pular"].set()
        _CORTE_FALA.set()             # a noticia vem em 2 pedacos (titulo + resumo): sem isso o 2o pedaco ainda tocava
        try:
            sd.stop()
        except Exception:  # noqa: BLE001
            pass


def noticias_ir(i: int) -> None:
    n = NOTICIAS
    if n["ativo"] and 0 <= i < len(n["itens"]):
        n["salto"] = i            # a leitura salta para ca ao terminar a fala atual
        noticias_proxima()


def noticias_fechar() -> None:
    n = NOTICIAS
    n["gen"] += 1
    n["ativo"] = False
    n["pular"].set()
    _CORTE_FALA.set()
    try:
        sd.stop()
    except Exception:  # noqa: BLE001
        pass


def _ler_noticias_em_sequencia(gen: int) -> None:
    n = NOTICIAS
    while n["gen"] == gen and n["ativo"] and n["idx"] < len(n["itens"]):
        it = n["itens"][n["idx"]]
        n["pular"].clear()
        resumo = it.get("r", "")
        frase = it["t"] + ("." if not it["t"].endswith((".", "!", "?")) else "")
        if resumo:
            frase += " " + (_dividir_fala(resumo)[0] if resumo else "")
        try:
            falar(f"{ORDINAIS[min(n['idx'], 6)]}: {frase}")
        except Exception:  # noqa: BLE001
            pass
        if n["gen"] != gen or not n["ativo"]:
            return
        if n.get("salto") is not None:
            n["idx"], n["salto"] = n["salto"], None
        else:
            n["lidas"].add(n["idx"])
            n["idx"] += 1
    if n["gen"] == gen:
        time.sleep(4.0)           # deixa o card aberto um instante no fim
        if n["gen"] == gen:
            n["ativo"] = False


def obter_noticias(assunto: str = "geral", quantas: int = 5):
    chave = _sem_acento(str(assunto or "geral")).strip()
    chave = {"tech": "tecnologia", "esporte": "esportes", "internacional": "mundo", "games": "jogos", "game": "jogos",
             "videogame": "jogos", "videogames": "jogos",
             "mercado": "economia", "financas": "economia", "futebol": "esportes"}.get(chave, chave)
    quantas = max(1, min(7, int(quantas or 5)))
    itens, fonte, erro = _buscar_noticias_ricas(chave, quantas)
    if not itens:
        return False, f"Nao consegui buscar as noticias agora. {erro}".strip()
    for i in itens:
        print(f"   - {i['t']}\n     {i['link']}")
    n = NOTICIAS
    n["gen"] += 1
    gen = n["gen"]
    n.update({"ativo": True, "itens": itens, "idx": 0, "lidas": set(), "fonte": fonte, "assunto": chave})
    _ui("noticias", json.dumps({"gen": gen, "n": len(itens)}))
    threading.Thread(target=_ler_noticias_em_sequencia, args=(gen,), daemon=True).start()
    return True, "Aqui estao as principais noticias."


# ------------------------------------------------ agenda (Google Agenda via endereco iCal secreto)
def conectar_agenda() -> None:
    """jarvis --conectar-agenda : cola o 'endereco secreto no formato iCal' do Google Agenda (so leitura)."""
    print("No Google Agenda (pelo computador): Configuracoes > clique na sua agenda > 'Integrar agenda' >")
    print("copie o 'Endereco secreto no formato iCal'. Esse link e so de leitura e e pessoal: nao compartilhe.")
    url = input("Cole o endereco aqui e aperte Enter (clique com o botao direito para colar): ").strip().strip("\"'")
    if not url.startswith("https://") or ".ics" not in url:
        print("Isso nao parece o endereco iCal (deve comecar com https:// e terminar em .ics). Nada foi salvo.")
        return
    if "/public/" in url:
        print("Aviso: esse e o endereco PUBLICO. Ele so funciona se a agenda estiver aberta ao publico.")
        print("O ideal e o 'Endereco secreto no formato iCal' (tem 'private-' e uma sequencia longa no meio).")
    cfg = _config()
    cfg["agenda_ics"] = url
    _salvar_config(cfg)
    ok, eventos = obter_eventos(7)
    if ok:
        print(f"Agenda conectada. Encontrei {len(eventos)} compromisso(s) nos proximos 7 dias.")
    else:
        print(f"Salvei, mas o teste falhou: {eventos}")


_cache_ics: dict = {}


def agenda_conectada() -> bool:
    if _config().get("agenda_ics"):
        return True
    try:
        import jarvis_google
        return jarvis_google.tem_agenda()
    except Exception:  # noqa: BLE001
        return False


AGENDA_GOOGLE = [False]     # os ultimos eventos vieram do Google Agenda? (a ilha mostra o icone)


def obter_eventos(dias: int = 7, url: str = ""):
    """(True, [eventos]) ou (False, mensagem). Evento: titulo, inicio(datetime local), fim, dia_inteiro, local."""
    import datetime as dt

    if not url:
        try:
            import jarvis_google
            if jarvis_google.tem_agenda():
                lista = jarvis_google.eventos(dias)
                AGENDA_GOOGLE[0] = True
                return True, lista
        except Exception as e:  # noqa: BLE001
            if not _config().get("agenda_ics"):
                return False, f"Nao consegui ler a agenda do Google: {_motivo(e)}"
    da_agenda = not url                    # com url e outra lista (ex.: iCal do Todoist)
    url = url or _config().get("agenda_ics")
    if not url:
        return False, "A agenda ainda nao esta conectada. Conecte em Central > Conexões > Google Agenda."
    if da_agenda:
        AGENDA_GOOGLE[0] = "calendar.google.com" in url
    try:
        import icalendar
        import recurring_ical_events

        c = _cache_ics.setdefault(url, {"t": 0.0, "dados": b""})
        if time.time() - c["t"] > 240 or not c["dados"]:
            c["dados"] = _baixar(url, timeout=25)
            c["t"] = time.time()
        cal = icalendar.Calendar.from_ical(c["dados"])
        tz = dt.datetime.now().astimezone().tzinfo
        agora = dt.datetime.now(tz)
        ini = agora.replace(hour=0, minute=0, second=0, microsecond=0)
        fim = ini + dt.timedelta(days=max(1, dias))
        saida = []
        for ev in recurring_ical_events.of(cal).between(ini, fim):
            if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                continue
            a = ev.get("DTSTART").dt
            b = ev.get("DTEND").dt if ev.get("DTEND") else a
            inteiro = not isinstance(a, dt.datetime)
            if inteiro:
                a = dt.datetime.combine(a, dt.time.min, tzinfo=tz)
                b = dt.datetime.combine(b, dt.time.min, tzinfo=tz)
            else:
                a = a.astimezone(tz) if a.tzinfo else a.replace(tzinfo=tz)
                b = b.astimezone(tz) if b.tzinfo else b.replace(tzinfo=tz)
            if not inteiro and b < agora:
                continue  # ja terminou
            if inteiro and b <= agora.replace(hour=0, minute=0, second=0, microsecond=0):
                continue
            saida.append({"titulo": str(ev.get("SUMMARY", "Sem titulo")), "inicio": a, "fim": b,
                          "dia_inteiro": inteiro, "local": str(ev.get("LOCATION", "") or "")})
        saida.sort(key=lambda e: (e["inicio"], e["titulo"]))
        return True, saida
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui ler a agenda: {_motivo(e)}"


def _hora_falada(d) -> str:
    return f"{d.hour} horas" if d.minute == 0 else f"{d.hour} e {d.minute:02d}"


def agenda_proximos_avisos(eventos: list, agora, antes_min: int, avisados: set) -> list:
    """Compromissos (com hora) que comecam daqui a no maximo `antes_min` minutos e ainda nao foram avisados."""
    saida = []
    for e in eventos:
        if e.get("dia_inteiro"):
            continue
        falta = (e["inicio"] - agora).total_seconds()
        chave = f"{e['titulo']}|{e['inicio'].isoformat()}"
        if 0 < falta <= antes_min * 60 + 30 and chave not in avisados:
            saida.append((e, max(1, round(falta / 60)), chave))
    return saida


def _vigia_agenda() -> None:
    """Avisa (fala + cartao na ilha) X minutos antes de cada compromisso. Ajustes: agenda_lembrete_min (0 desliga)."""
    import datetime as dt

    avisados: set = set()
    time.sleep(30)
    while True:
        try:
            antes = int(_config().get("agenda_lembrete_min", 10) or 0)
            if antes > 0 and agenda_conectada():
                ok, ev = obter_eventos(1)
                if ok:
                    agora = dt.datetime.now().astimezone()
                    for e, mins, chave in agenda_proximos_avisos(ev, agora, antes, avisados):
                        avisados.add(chave)
                        quando = "em 1 minuto" if mins == 1 else f"em {mins} minutos"
                        local = f", em {e['local']}" if e.get("local") else ""
                        _ui("agenda_aviso", json.dumps({"titulo": e["titulo"], "texto": f"Começa {quando} · {e['inicio'].strftime('%H:%M')}{local}"},
                                                       ensure_ascii=False))
                        falar(f"{'Ei' if _tom() == 'amigo' else NOME}, {e['titulo']} começa {quando}{local}.")
        except Exception as ex:  # noqa: BLE001
            print("aviso da agenda:", str(ex)[:100])
        time.sleep(60)


def falar_agenda(quando: str = "hoje"):
    import datetime as dt

    ok, ev = obter_eventos(8)
    if not ok:
        return False, ev
    agora = dt.datetime.now().astimezone()
    quando = _sem_acento(str(quando))
    if "proxim" in quando:
        ev = [e for e in ev if e["fim"] > agora and not e["dia_inteiro"]][:1]
        if not ev:
            return True, "Voce nao tem proximos compromissos nos proximos dias."
        e = ev[0]
        dia = "hoje" if e["inicio"].date() == agora.date() else (
            "amanha" if e["inicio"].date() == (agora + dt.timedelta(days=1)).date()
            else e["inicio"].strftime("%d/%m"))
        return True, f"Seu proximo compromisso e {e['titulo']}, {dia} as {_hora_falada(e['inicio'])}."
    alvo = agora.date() + dt.timedelta(days=1 if "amanha" in quando else 0)
    lista = [e for e in ev if e["inicio"].date() <= alvo <= max(e["inicio"].date(), (e["fim"] - dt.timedelta(seconds=1)).date())]
    nome = "amanha" if "amanha" in quando else "hoje"
    if not lista:
        return True, f"Voce nao tem compromissos {nome}."
    partes = [f"Voce tem {len(lista)} compromisso{'s' if len(lista) > 1 else ''} {nome}."]
    for e in lista[:5]:
        partes.append(f"{e['titulo']}, o dia todo." if e["dia_inteiro"] else f"As {_hora_falada(e['inicio'])}, {e['titulo']}.")
    return True, " ".join(partes)


# ------------------------------------------------ notificacoes do Windows (somente leitura)
NOTIFS_RECENTES: list = []  # preenchida pela interface; as mais novas por ultimo
_APPS_CONHECIDOS = {"whatsapp": "WhatsApp", "chrome": "Chrome", "spotify": "Spotify", "teams": "Teams",
                    "discord": "Discord", "telegram": "Telegram", "outlook": "Outlook", "slack": "Slack",
                    "mail": "E-mail", "calendar": "Agenda", "instagram": "Instagram", "edge": "Edge",
                    "photoshop": "Photoshop", "clickup": "ClickUp", "claude": "Claude", "anthropic": "Claude",
                    "notion": "Notion", "github": "GitHub"}


def _nome_app(primary_id: str) -> str:
    baixo = (primary_id or "").lower()
    for chave, nome in _APPS_CONHECIDOS.items():
        if chave in baixo:
            return nome
    resto = re.split(r"[!_]", primary_id or "")[0].split(".")[-1]
    return resto[:18] or "Windows"


_ERRO_NOTIF = [""]


_WPN_MT = [0.0]


def notificacoes_mudaram() -> bool:
    """False quando o banco de notificacoes do Windows nao mudou desde a ultima leitura (evita copiar o arquivo a toa)."""
    try:
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Notifications", "wpndatabase.db")
        mt = max(os.path.getmtime(base + suf) for suf in ("", "-wal") if os.path.exists(base + suf))
    except (OSError, ValueError):
        return True
    if mt == _WPN_MT[0]:
        return False
    _WPN_MT[0] = mt
    return True


def _abrir_db_notificacoes():
    """Copia o banco de notificacoes do Windows (esta em uso) e abre a copia. Devolve (con, pasta) ou (None, erro)."""
    import shutil
    import sqlite3
    import tempfile

    origem = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Notifications", "wpndatabase.db")
    if not os.path.exists(origem):
        return None, f"Arquivo nao encontrado: {origem}"
    pasta = tempfile.mkdtemp(prefix="jarvis_wpn_")
    erro = ""
    for suf in ("", "-wal", "-shm"):
        alvo = os.path.join(pasta, "wpndatabase.db" + suf)
        try:
            if os.path.exists(origem + suf):
                try:
                    shutil.copyfile(origem + suf, alvo)
                except OSError:
                    # o Windows segura o arquivo; a leitura em bytes costuma passar onde a copia falha
                    with open(origem + suf, "rb") as fo, open(alvo, "wb") as fd:
                        fd.write(fo.read())
        except OSError as e:
            erro = f"{os.path.basename(origem + suf)}: {e}"
            if suf == "":
                shutil.rmtree(pasta, ignore_errors=True)
                return None, f"Nao consegui copiar o banco ({erro})"
    try:
        return sqlite3.connect(os.path.join(pasta, "wpndatabase.db")), pasta
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(pasta, ignore_errors=True)
        return None, f"Nao consegui abrir a copia: {e}"


def _textos_payload(payload):
    bruto = payload if isinstance(payload, (bytes, bytearray)) else str(payload or "").encode("utf-8")
    bruto = bytes(bruto)
    for cod in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            texto_xml = bruto.decode(cod).strip().lstrip("\ufeff").rstrip("\x00")
            raiz = ET.fromstring(texto_xml)
            return [(t.text or "").strip() for t in raiz.iter("text") if (t.text or "").strip()]
        except Exception:  # noqa: BLE001
            continue
    return []


def ler_notificacoes(desde_id: int):
    """Le as notificacoes novas do Windows. Devolve (maior_id, [ {app,titulo,texto} ]) ou None se nao der."""
    import shutil

    con, pasta = _abrir_db_notificacoes()
    if con is None:
        _ERRO_NOTIF[0] = pasta
        return None
    try:
        linhas = con.execute(
            "SELECT n.Id, n.Payload, h.PrimaryId FROM Notification n "
            "LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId "
            "WHERE n.Id > ? ORDER BY n.Id", (int(desde_id),)).fetchall()
    except Exception as e:  # noqa: BLE001
        _ERRO_NOTIF[0] = f"Consulta falhou: {e}"
        return None
    finally:
        con.close()
        shutil.rmtree(pasta, ignore_errors=True)
    maior = int(desde_id)
    novas = []
    for nid, payload, primario in linhas:
        maior = max(maior, int(nid))
        textos = _textos_payload(payload)
        if not textos:
            continue
        novas.append({"app": _nome_app(primario), "titulo": textos[0], "texto": " ".join(textos[1:])[:160],
                      "aumid": primario or ""})
    return maior, novas


def maior_id_notificacao() -> int:
    import shutil

    con, pasta = _abrir_db_notificacoes()
    if con is None:
        _ERRO_NOTIF[0] = pasta
        return -1
    try:
        return int(con.execute("SELECT COALESCE(MAX(Id), 0) FROM Notification").fetchone()[0])
    except Exception as e:  # noqa: BLE001
        _ERRO_NOTIF[0] = f"Consulta falhou: {e}"
        return -1
    finally:
        con.close()
        shutil.rmtree(pasta, ignore_errors=True)


def diagnostico_notificacoes() -> None:
    """jarvis --testar-notificacoes : mostra o que o Jarvis consegue ler do Windows e por que pode estar vazio."""
    import shutil

    print("\n== Teste de notificacoes do Windows ==")
    con, pasta = _abrir_db_notificacoes()
    if con is None:
        print("FALHOU:", pasta)
        print("Se for 'Permission denied', me mande esta mensagem. O Windows pode estar bloqueando a leitura.")
        return
    try:
        total = con.execute("SELECT COUNT(*) FROM Notification").fetchone()[0]
        print(f"Banco aberto. Notificacoes guardadas agora: {total}")
        linhas = con.execute(
            "SELECT n.Id, n.Type, h.PrimaryId, n.Payload FROM Notification n "
            "LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId ORDER BY n.Id DESC LIMIT 15").fetchall()
        if not linhas:
            print("O banco esta vazio: o Windows so guarda notificacoes que ainda estao na Central de Notificacoes.")
        for nid, tipo, prim, payload in linhas:
            t = _textos_payload(payload)
            print(f"- #{nid} [{tipo}] {prim}\n    -> {(' | '.join(t))[:110] if t else '(sem texto legivel)'}")
        todos = con.execute(
            "SELECT h.PrimaryId, COUNT(*) FROM Notification n LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId "
            "GROUP BY h.PrimaryId ORDER BY 2 DESC").fetchall()
        print("\nApps com notificacoes no banco:")
        for prim, qtd in todos:
            print(f"  {qtd:>3}  {prim}")
        try:
            apps = con.execute("SELECT PrimaryId FROM NotificationHandler").fetchall()
            ligados = [a[0] for a in apps if any(k in str(a[0]).lower() for k in ("whatsapp", "chrome", "msedge", "edge"))]
            print("\nApps de mensagem/navegador que o Windows conhece (mesmo sem notificacao agora):")
            for a_ in ligados[:10]:
                print("  ", a_)
        except Exception:  # noqa: BLE001
            pass
        zap = [l for l in linhas if "whatsapp" in str(l[2]).lower()]
        print(f"\nNotificacoes do WhatsApp entre as 15 mais recentes: {len(zap)}")
        if not zap:
            print("Nenhuma. Confira em Configuracoes > Sistema > Notificacoes:")
            print("  1) 'Notificacoes' ligado e o WhatsApp ligado na lista de apps;")
            print("  2) 'Nao incomodar' / Assistente de foco desligado;")
            print("  3) mande uma mensagem de outro numero e rode este teste de novo com o WhatsApp minimizado.")
            print("  Se o seu WhatsApp for o do navegador (web.whatsapp.com), aparece como Chrome/Edge.")
    except Exception as e:  # noqa: BLE001
        print("Consulta falhou:", e)
    finally:
        con.close()
        shutil.rmtree(pasta, ignore_errors=True)
    print()


def falar_notificacoes():
    ultimas = NOTIFS_RECENTES[-3:][::-1]
    if not ultimas:
        return True, "Voce nao tem notificacoes novas."
    partes = [f"Voce tem {len(ultimas)} notificac{'oes' if len(ultimas) > 1 else 'ao'} recente{'s' if len(ultimas) > 1 else ''}."]
    for n in ultimas:
        partes.append(f"{n['app']}: {n['titulo']}. {n['texto']}".strip())
    return True, " ".join(partes)


# ------------------------------------------------ responder perguntas (busca na web + resumo falado)
def _snippets_ddg(consulta: str, quantos: int = 4):
    """Trechos dos resultados do DuckDuckGo (o Google bloqueia leitura automatica)."""
    pagina = _baixar("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(consulta), timeout=12).decode("utf-8", "ignore")
    achados = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', pagina, flags=re.S)
    limpos = []
    for a in achados:
        t = html.unescape(re.sub(r"<[^>]+>", "", a)).strip()
        if len(t) > 40:
            limpos.append(t)
        if len(limpos) >= quantos:
            break
    return limpos


_ASSUNTO = {"titulo": "", "img": "", "url": ""}     # titulo e miniatura do ultimo assunto achado na Wikipedia


def _wiki_assunto(consulta: str) -> dict:
    """{"titulo", "texto", "img"} do artigo da Wikipedia que melhor responde a consulta (vazio se nada)."""
    q = re.sub(r"^(o que (e|eh|sao|significa)|quem (e|foi|sao|eram)|qual (e|o significado de)|me fala (sobre|do|da)|"
               r"pesquisa(r)? (sobre)?)\s+(o |a |os |as |um |uma )?", "", _sem_acento(consulta).strip(" ?!.")) or consulta
    busca = json.loads(_baixar(
        "https://pt.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=1&srsearch="
        + urllib.parse.quote_plus(q)))
    achados = busca.get("query", {}).get("search", [])
    if not achados:
        return {}
    titulo = achados[0]["title"]
    dados = json.loads(_baixar("https://pt.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(titulo.replace(" ", "_"))))
    img = ((dados.get("thumbnail") or {}).get("source") or "")
    url = ((dados.get("content_urls") or {}).get("desktop") or {}).get("page") or \
        "https://pt.wikipedia.org/wiki/" + urllib.parse.quote(titulo.replace(" ", "_"))
    return {"titulo": dados.get("title") or titulo, "texto": (dados.get("extract") or "").strip(), "img": img, "url": url}


def _resumo_wikipedia(consulta: str):
    a = _wiki_assunto(consulta)
    if a:
        _ASSUNTO.update(titulo=a["titulo"], img=a["img"], url=a["url"])
    return a.get("texto", "") if a else ""


def _titulo_bonito(consulta: str) -> str:
    """'o que e o capitao america' -> 'Capitão América' (quando nao achou um titulo melhor)."""
    t = re.sub(r"^(o que (é|e|são|sao|significa)|quem (é|e|foi|são|sao)|qual (é|e)|me fala sobre|pesquisa(r)?( sobre)?)\s+"
               r"(o |a |os |as |um |uma )?", "", consulta.strip(" ?!."), flags=re.I)
    return (t[:1].upper() + t[1:])[:60] if t else consulta[:60]


def _trecho_portugues(rapida: dict) -> str:
    """Melhor trecho em portugues (sites de texto vem primeiro), cortado em 2 frases inteiras.
    Do Google Noticias vem so a manchete ("ge (data): titulo"): ela mesma e a resposta."""
    if rapida.get("nomes"):
        t = (rapida.get("trechos") or [""])[0]
        nome, _, titulo = t.partition(": ")
        return f"{titulo.strip()} ({nome.split(' (')[0]})." if titulo else ""
    for t in rapida.get("trechos") or []:
        corpo = t.split(": ", 1)[-1].strip()
        if re.search(r"\b(de|do|da|que|nao|não|com|para|uma|foi|ontem|é)\b", corpo.lower()) and len(corpo) > 40:
            frases = [f for f in re.split(r"(?<=[.!?])\s+", corpo) if len(f) > 15]
            return " ".join(frases[:2])[:320]
    return ""


def _resposta_em_portugues(consulta: str, rapida: dict) -> str:
    """Uma IA so, uma tentativa: o Groq (o mais rapido; o Gemini se nao houver chave do Groq) le os resultados e
    responde em portugues. Sem troca de IA e sem Gemma: se nao responder em 4 s, vale o melhor trecho em portugues."""
    trechos = "\n".join(f"- {t}" for t in (rapida.get("trechos") or [])[:4])
    prov = "jarvis" if (ia_jarvis_disponivel() and _DESCANSO.get("jarvis", 0) < time.time()) else ""
    prov = prov or next((p for p in ("groq", "gemini") if _chave_prov(p) and not _chave_recusada(p)
                         and _DESCANSO.get(p, 0) < time.time()), "")
    saida = [""]
    if prov and trechos:
        pedido = ("Responda a pergunta em portugues do Brasil, em 1 ou 2 frases curtas e naturais, usando SOMENTE os "
                  "trechos abaixo. Numeros, nomes e datas exatamente como estao. Se forem manchetes com data, responda pela "
                  "mais recente e diga de que site veio. Se eles nao responderem, diga que nao "
                  'encontrou. Responda em JSON: {"fala":"..."}\n'
                  f"Pergunta: {consulta}\nTrechos:\n{trechos}")
        msgs = [{"role": "system", "content": 'Voce resume resultados de busca. Responda so em JSON {"fala":"..."}.'},
                {"role": "user", "content": pedido}]

        def pedir():
            try:
                saida[0] = (interpretar(_chamar_nuvem(prov, msgs, 200, True))[0] or "").strip()
            except Exception as e:  # noqa: BLE001
                print(f"[busca] {prov} nao respondeu:", str(e)[:100])
                _por_de_descanso(prov, e)
        th = threading.Thread(target=pedir, daemon=True)
        th.start()
        th.join(4.0)
    return saida[0] or _trecho_portugues(rapida) or (rapida.get("resposta") or "")


_RE_PEDIDO_BUSCA = re.compile(
    r"^(?:jarvis,?\s+)?(?:(?:me\s+)?(?:busca|busque|pesquisa|pesquise|procura|procure|ve|veja|descobre|descubra|"
    r"diz|diga|fala|fale|conta|conte)\s+)?(?:(?:para|pra|pro)\s+mim\s+)?(?:a[ií]\s+)?(?:na\s+(?:web|internet)\s+)?",
    re.I)


def _consulta_limpa(consulta: str) -> str:
    """"busca para mim qual foi o ultimo jogo do X" -> "qual foi o ultimo jogo do X" (o pedido atrapalha a busca e a foto)."""
    c = _RE_PEDIDO_BUSCA.sub("", (consulta or "").strip(), count=1).strip(" ,?!.")
    return c if len(c) >= 3 else (consulta or "").strip()


def responder_pergunta(consulta: str):
    """Busca na web, resume em poucas frases (falada) e mostra o texto na ilha."""
    consulta = (consulta or "").strip()
    if not consulta:
        return False, "Nao entendi o que pesquisar."
    consulta = _consulta_limpa(consulta)
    # modo rapido: resposta curta e concreta via API, se houver chave configurada
    _ASSUNTO.update(titulo="", img="", url="")
    pergunta = consulta.strip(" ?!.")[:70]          # o cartao mostra a pergunta (caixa alta), como no layout aprovado
    if BUSCA is not None:
        # coisa atual (jogo, placar, noticia...): Google Noticias primeiro (portugues, sites do Brasil, gratis);
        # pergunta geral: Tavily (web toda). Se o primeiro nao achar nada, tenta o outro.
        atual = bool(_RE_ATUAL.search(_sem_acento(consulta.lower())))
        buscas = [BUSCA.resposta_rapida]
        if hasattr(BUSCA, "noticias_google"):
            buscas = [BUSCA.noticias_google, BUSCA.resposta_rapida] if atual else [BUSCA.resposta_rapida, BUSCA.noticias_google]
        # o Google Noticias nao manda foto: o Tavily roda junto (ao mesmo tempo) so para trazer a miniatura
        foto = {}
        th_foto = None
        t0 = time.time()
        if atual and len(buscas) > 1:
            th_foto = threading.Thread(target=lambda: foto.update(BUSCA.resposta_rapida(consulta)), daemon=True)
            th_foto.start()
        rapida = {}
        for b in buscas:
            rapida = foto if (b is BUSCA.resposta_rapida and th_foto is not None) else b(consulta)
            if b is BUSCA.resposta_rapida and th_foto is not None:
                th_foto.join(8.0)
                rapida = foto
            if rapida.get("trechos") or rapida.get("resposta"):
                break
        if th_foto is not None and not rapida.get("imagens"):
            th_foto.join(max(0.5, 6.0 - (time.time() - t0)))   # ate 6 s desde o inicio; sem foto, o cartao usa o robo
            rapida = {**rapida, "imagens": foto.get("imagens") or []}
        if rapida.get("trechos") or rapida.get("resposta"):
            img = (rapida.get("imagens") or [""])[0]
            url = (rapida.get("fontes") or [""])[0]
            if not img:
                try:
                    img = _wiki_assunto(consulta).get("img", "")
                except Exception:  # noqa: BLE001
                    pass
            print(f"[busca] foto: {'ok' if img else 'sem foto'} ({time.time() - t0:.1f} s)", flush=True)
            dominio = (rapida.get("nomes") or [""])[0] or urllib.parse.urlparse(url).hostname or "a web"
            texto_pt = _resposta_em_portugues(consulta, rapida)
            if not texto_pt:
                texto_pt = "Achei resultados, mas nada que responda direto. Abre a fonte para ver."
            _ui("resposta", f"{pergunta}|||{texto_pt}|||Fonte: {dominio.removeprefix('www.')}|||{img}|||{url}")
            return True, texto_pt
    definicao = bool(re.match(r"^(o que (e|sao|significa)|quem (e|foi|sao)|qual o significado)", _sem_acento(consulta)))
    fontes = []
    try:
        ordem = (("Wikipedia", lambda: [_resumo_wikipedia(consulta)]), ("a web", lambda: _snippets_ddg(consulta)))
        if not definicao:
            ordem = ordem[::-1]
        for nome, busca in ordem:
            try:
                textos = [t for t in busca() if t]
            except Exception:  # noqa: BLE001
                textos = []
            if textos:
                fontes = textos
                origem = nome
                break
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui pesquisar agora: {_motivo(e)}"
    if not fontes:
        return False, "Nao encontrei uma resposta boa para isso."
    contexto = "\n".join(f"- {t[:600]}" for t in fontes)
    pedido = (
        'Responda a pergunta em portugues do Brasil, em NO MAXIMO 2 frases curtas, usando SOMENTE os trechos abaixo. '
        'Se eles nao responderem, diga que nao encontrou. Responda em JSON: {"fala":"..."}\n'
        f"Pergunta: {consulta}\nTrechos ({origem}):\n{contexto}")
    try:
        resposta = perguntar([{"role": "system", "content": 'Voce resume resultados de busca. Responda so em JSON {"fala":"..."}.'},
                              {"role": "user", "content": pedido}])
        texto, _ = interpretar(resposta)
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui resumir a resposta: {_motivo(e)}"
    texto = (texto or "").strip()
    if not texto:
        return False, "Nao consegui montar uma resposta."
    # cartao da pesquisa rapida: titulo do assunto + miniatura (da Wikipedia mesmo quando a resposta veio da web)
    img, url = _ASSUNTO.get("img") or "", _ASSUNTO.get("url") or ""
    if not img:
        try:
            a = _wiki_assunto(consulta)
            img, url = a.get("img", ""), url or a.get("url", "")
        except Exception:  # noqa: BLE001
            pass
    if not url:
        url = "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(consulta)
    _ui("resposta", f"{pergunta}|||{texto}|||Fonte: {origem}|||{img}|||{url}")
    return True, texto


# ------------------------------------------------ conversar sobre um arquivo solto na ilha
ARQUIVO_ATUAL = [""]          # caminho do arquivo em foco (a ilha preenche quando voce solta um arquivo)
_ARQ_CONVERSA = {"caminho": "", "texto": "", "imagem": "", "imagens": [], "hist": [], "quando": 0.0}
_EXT_TEXTO = {".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".html", ".htm", ".css", ".log", ".xml", ".yml", ".yaml",
              ".ini", ".cfg", ".srt", ".vtt", ".tsv", ".bat", ".ps1", ".sql", ".tex", ".rtf"}
_EXT_IMG = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def _instalar_pacote(nome: str) -> None:
    """Instala um pacote no ambiente em que o Jarvis esta rodando (uv primeiro, depois pip)."""
    _ui("pensando", "Instalando leitor de PDF (so na primeira vez)...")
    uv = os.path.join(PASTA, "uv.exe")      # o do instalador: PC novo nao tem uv nem pip no .venv
    tentativas = [[uv if os.path.exists(uv) else "uv", "pip", "install", "--python", sys.executable, nome],
                  [sys.executable, "-m", "pip", "install", nome]]
    for cmd in tentativas:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=150,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0:
                importlib.invalidate_caches()
                return
        except Exception:  # noqa: BLE001
            continue


def _mime_b64(b64: str) -> str:
    """Tipo da imagem pelo comeco do base64 (PNG, JPEG, WEBP, GIF)."""
    return ("image/png" if b64.startswith("iVBOR") else "image/webp" if b64.startswith("UklGR")
            else "image/gif" if b64.startswith("R0lGOD") else "image/jpeg")


def _tem_imagens(mensagens) -> bool:
    return any(m.get("images") for m in mensagens if isinstance(m, dict))


def _jpeg_b64_qt(bmp, lado: int) -> str:
    """Pagina do pdfium (BGRA) -> JPEG base64 pelo Qt, que ja vem com o Jarvis (o Pillow nem sempre esta instalado)."""
    import base64
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt as _Qt
    from PySide6.QtGui import QImage
    img = QImage(bmp.buffer, bmp.width, bmp.height, bmp.stride, QImage.Format_ARGB32).copy()
    if max(img.width(), img.height()) > lado:
        img = img.scaled(lado, lado, _Qt.KeepAspectRatio, _Qt.SmoothTransformation)
    img = img.convertToFormat(QImage.Format_RGB888)
    dados = QByteArray()
    buf = QBuffer(dados)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPEG", 78)
    buf.close()
    return base64.b64encode(bytes(dados)).decode("ascii")


def paginas_pdf_imagens(caminho: str, maximo: int = 12, lado: int = 1100) -> list:
    """Paginas do PDF como JPEG em base64, para a IA "ver" o PDF. Serve para PDF sem texto de verdade:
    letras convertidas em contorno (manual de marca, arte final) ou escaneado."""
    try:
        import pypdfium2 as pdfium
        import pypdfium2.raw as pdfium_c
    except ImportError:
        _instalar_pacote("pypdfium2")
        import pypdfium2 as pdfium
        import pypdfium2.raw as pdfium_c
    doc = pdfium.PdfDocument(caminho)
    saida = []
    try:
        for i in range(min(len(doc), maximo)):
            pg = doc[i]
            w, h = pg.get_size()
            escala = max(0.3, min(3.0, lado / max(w, h, 1)))
            bmp = pg.render(scale=escala, force_bitmap_format=pdfium_c.FPDFBitmap_BGRA)
            saida.append(_jpeg_b64_qt(bmp, lado))
    finally:
        doc.close()
    return saida


def _ler_arquivo(caminho: str):
    """Devolve (texto, imagem_base64). Um dos dois vem vazio."""
    import base64, zipfile
    ext = os.path.splitext(caminho)[1].lower()
    if ext in _EXT_IMG:
        with open(caminho, "rb") as f:
            return "", base64.b64encode(f.read()).decode("ascii")
    if ext in _EXT_TEXTO or ext == "":
        for enc in ("utf-8", "cp1252", "latin-1"):
            try:
                return open(caminho, encoding=enc).read(), ""
            except UnicodeDecodeError:
                continue
    if ext == ".pdf":
        try:
            try:
                import pypdf
            except ImportError:
                _instalar_pacote("pypdf")
                import pypdf
            leitor = pypdf.PdfReader(caminho)
            return "\n".join((pg.extract_text() or "") for pg in leitor.pages[:40]), ""
        except ImportError:
            pass
        try:
            r = subprocess.run(["pdftotext", "-layout", caminho, "-"], capture_output=True, timeout=40)
            if r.stdout.strip():
                return r.stdout.decode("utf-8", "ignore"), ""
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError("Nao consegui instalar o leitor de PDF sozinho. Veja a conexao e tente de novo.")
    if ext in (".docx", ".pptx", ".xlsx"):
        with zipfile.ZipFile(caminho) as z:
            nomes = [n for n in z.namelist() if n.endswith(".xml") and (
                n.startswith("word/document") or n.startswith("ppt/slides/slide") or n == "xl/sharedStrings.xml")]
            partes = []
            for n in sorted(nomes):
                xml = z.read(n).decode("utf-8", "ignore")
                xml = re.sub(r"</(w:p|a:p|si)>", "\n", xml)
                partes.append(re.sub(r"<[^>]+>", " ", xml))
        texto = re.sub(r"[ \t]+", " ", "\n".join(partes))
        return html.unescape(texto), ""
    raise RuntimeError(f"Ainda nao sei ler arquivos {ext or 'sem extensao'}.")


def _ollama_livre(mensagens, tokens=320):
    _prov = cerebro_atual()
    if _prov != "local":
        r = _nuvem_com_reserva(mensagens, tokens, False, _prov)
        if r:
            return r
    corpo = {"model": MODELO_LLM, "messages": mensagens, "stream": False, "think": False, "keep_alive": _keep_alive(),
             "options": {"num_ctx": _llm_ctx(), "num_predict": tokens, "temperature": 0.3}}
    req = urllib.request.Request(OLLAMA_URL, data=json.dumps(corpo).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)["message"]["content"].strip()
    except urllib.error.URLError as e:
        if isinstance(e, urllib.error.HTTPError) or not garantir_ollama(60):
            raise
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)["message"]["content"].strip()


def _achar_arquivo(nome: str) -> str:
    nome = _sem_acento(nome or "").lower().strip()
    if nome:
        try:
            lista = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "shelf_jarvis.json"), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            lista = []
        for c in reversed(lista):
            if nome in _sem_acento(os.path.basename(c)).lower() and os.path.isfile(c):
                return c
    c = ARQUIVO_ATUAL[0]
    return c if c and os.path.isfile(c) else ""


def arquivo_acao(acao):
    pergunta = str(acao.get("pergunta", "")).strip()
    caminho = _achar_arquivo(str(acao.get("nome", "")))
    # continua a conversa sobre o mesmo arquivo se ainda estiver fresca
    if not caminho and _ARQ_CONVERSA["caminho"] and time.time() - _ARQ_CONVERSA["quando"] < 600:
        caminho = _ARQ_CONVERSA["caminho"]
    if not caminho:
        return False, "Nao ha nenhum arquivo em foco. Solte um na ilha primeiro."
    nome = os.path.basename(caminho)
    try:
        if _ARQ_CONVERSA["caminho"] != caminho:
            texto, img = _ler_arquivo(caminho)
            imgs = [img] if img else []
            if caminho.lower().endswith(".pdf") and len(re.sub(r"\s+", "", texto)) < 200:
                # PDF sem texto de verdade (letras em contorno ou escaneado): a IA olha as paginas
                _ui("pensando", "Olhando as páginas do PDF...")
                try:
                    imgs = paginas_pdf_imagens(caminho)
                except Exception as e:  # noqa: BLE001
                    print("[arquivo] nao consegui abrir as paginas do PDF:", str(e)[:120], flush=True)
                print(f"[arquivo] PDF sem texto: {len(imgs)} pagina(s) como imagem", flush=True)
            if not texto.strip() and not imgs:
                return False, (f"{nome} nao tem texto que eu consiga ler e nao consegui abrir as paginas como imagem."
                               if nome.lower().endswith(".pdf") else f"Nao achei texto para ler em {nome}.")
            _ARQ_CONVERSA.update(caminho=caminho, texto=texto[:14000], imagem=img, imagens=imgs, hist=[])
        _ARQ_CONVERSA["quando"] = time.time()
        sistema = (f"Voce e o Jarvis, assistente do {NOME}. Responda em portugues do Brasil, de forma direta"
                   + (" e papo de amigo, sem formalidade," if _tom() == "amigo" else ",") + " em ate 4 frases curtas, "
                   "usando SOMENTE o conteudo do arquivo. Se o arquivo nao tiver a resposta, diga isso. Sem markdown, sem listas, sem asteriscos.")
        pedido = pergunta or "Resuma o arquivo: do que se trata e quais os pontos principais."
        imgs = _ARQ_CONVERSA.get("imagens") or ([_ARQ_CONVERSA["imagem"]] if _ARQ_CONVERSA["imagem"] else [])
        if imgs:
            if nome.lower().endswith(".pdf"):
                sistema += (f" O arquivo e o PDF {nome}; as imagens sao as paginas dele, em ordem. Leia o texto que aparece"
                            " nelas e repare nas cores, no logo e no layout.")
                pedido_img = pedido
            else:
                pedido_img = pedido if pergunta else "Descreva essa imagem."
            msgs = [{"role": "system", "content": sistema}] + _ARQ_CONVERSA["hist"] + [
                {"role": "user", "content": pedido_img, "images": imgs}]
        else:
            msgs = [{"role": "system", "content": sistema + f"\n\nARQUIVO ({nome}):\n{_ARQ_CONVERSA['texto']}"}] + \
                   _ARQ_CONVERSA["hist"] + [{"role": "user", "content": pedido}]
        _ui("pensando", "")
        resposta = re.sub(r"[*#_`]+", "", _ollama_livre(msgs)).strip()
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:160] if isinstance(e, RuntimeError) else f"Nao consegui ler o arquivo: {str(e)[:100]}"
    if not resposta:
        return False, "Nao consegui montar uma resposta sobre o arquivo."
    _ARQ_CONVERSA["hist"] = (_ARQ_CONVERSA["hist"] + [{"role": "user", "content": pedido}, {"role": "assistant", "content": resposta}])[-6:]
    _ui("resposta", f"{nome[:50]}|||{resposta}|||Arquivo")
    return True, resposta


# ------------------------------------------------ Gmail (IMAP + senha de app)
_GMAIL_ULTIMO = [0]    # maior UID ja visto (para avisar so de e-mails novos)


def _gmail_cfg():
    c = _config()
    return (c.get("gmail_user") or "").strip(), (c.get("gmail_senha") or "").replace(" ", "") or (c.get("gmail_refresh") and "oauth" or "")


def gmail_conectado() -> bool:
    c = _config()
    return bool((c.get("gmail_refresh") or "") or ((c.get("gmail_user") or "") and (c.get("gmail_senha") or "")))


# login pelo navegador (OAuth do Google): o Jarvis nunca ve a sua senha
GMAIL_ESTADO = ["", ""]          # [fase ("", "conectando", "erro"), mensagem]
_GMAIL_TOKEN = {"v": "", "ate": 0.0}
_GMAIL_ESCOPO = "https://mail.google.com/ openid email"


def gmail_client():
    """(client_id, client_secret) do app criado no Google Cloud; aceita o JSON baixado (client_secret*.json) na pasta do Jarvis."""
    c = _config()
    import jarvis_google
    if jarvis_google.disponivel() and (c.get("gmail_via_google") or not (c.get("gmail_client_id") or c.get("gmail_refresh"))):
        return jarvis_google.CLIENTE_ID, jarvis_google.CLIENTE_SEGREDO     # o cliente do proprio Jarvis
    if c.get("gmail_client_id") and c.get("gmail_client_secret"):
        return c["gmail_client_id"], c["gmail_client_secret"]
    try:
        for nome in sorted(os.listdir(PASTA)):
            if re.match(r"(?i)client_secret.*\.json$", nome):
                with open(os.path.join(PASTA, nome), encoding="utf-8-sig") as f:
                    d = json.load(f)
                d = d.get("installed") or d.get("web") or {}
                if d.get("client_id") and d.get("client_secret"):
                    c["gmail_client_id"], c["gmail_client_secret"] = d["client_id"], d["client_secret"]
                    _salvar_config(c)
                    return d["client_id"], d["client_secret"]
    except Exception:  # noqa: BLE001
        pass
    return None


def _post_form(url: str, dados: dict) -> dict:
    import urllib.error
    import urllib.parse
    import urllib.request
    req = urllib.request.Request(url, data=urllib.parse.urlencode(dados).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {"error": f"http {e.code}"}


def gmail_conectar_navegador() -> str:
    """Abre o navegador no login do Google e guarda o acesso (so leitura da caixa de entrada). Roda em segundo plano."""
    import base64
    import hashlib
    import http.server
    import secrets
    import urllib.parse
    import webbrowser
    import jarvis_google
    c0 = _config()
    if jarvis_google.disponivel() and (c0.get("gmail_via_google") or not c0.get("gmail_client_id")):
        # Conectar com Google: um clique so conecta o Gmail e a Agenda
        GMAIL_ESTADO[:] = ["conectando", "Aguardando voce permitir no navegador..."]
        ok, msg = jarvis_google.conectar(c0.get("conta_email", "") or c0.get("gmail_user", ""))
        _GMAIL_TOKEN.update({"v": "", "ate": 0.0})
        _GMAIL_ULTIMO[0] = 0
        if not ok or not jarvis_google.tem_gmail():
            GMAIL_ESTADO[:] = ["erro", msg if not ok else "O Gmail nao foi permitido na tela do Google."]
            return GMAIL_ESTADO[1]
        GMAIL_ESTADO[:] = ["", ""]
        ganhar_xp(10, "gmail")
        return msg
    cli = gmail_client()
    if not cli:
        GMAIL_ESTADO[:] = ["erro", "Falta o arquivo client_secret do Google Cloud na pasta do Jarvis."]
        return GMAIL_ESTADO[1]
    cid, csec = cli
    GMAIL_ESTADO[:] = ["conectando", "Aguardando voce autorizar no navegador..."]
    verif = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verif.encode()).digest()).decode().rstrip("=")
    estado = secrets.token_urlsafe(16)
    resultado = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q or "error" in q:
                resultado.update({k: v[0] for k, v in q.items()})
                corpo = ("<html><body style='font-family:Segoe UI;background:#14161d;color:#e6e9f2;text-align:center;padding-top:80px'>"
                         "<h2>Jarvis conectado ao Gmail</h2><p>Pode fechar esta aba e voltar para o Jarvis.</p></body></html>"
                         if "code" in q else "<html><body style='font-family:Segoe UI'>Autorizacao cancelada. Pode fechar.</body></html>")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(corpo.encode("utf-8"))
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *a):  # noqa: D401
            pass

    try:
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    except OSError as e:
        GMAIL_ESTADO[:] = ["erro", f"Nao consegui abrir a porta local: {str(e)[:50]}"]
        return GMAIL_ESTADO[1]
    srv.timeout = 1.0
    redir = f"http://127.0.0.1:{srv.server_port}/"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redir, "response_type": "code", "scope": _GMAIL_ESCOPO, "state": estado,
        "code_challenge": desafio, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
    webbrowser.open(url)
    fim = time.time() + 240
    while time.time() < fim and not resultado:
        srv.handle_request()
    srv.server_close()
    if resultado.get("state") not in (None, estado) or not resultado.get("code"):
        GMAIL_ESTADO[:] = ["erro", "Autorizacao cancelada ou expirou. Tente de novo." if not resultado.get("error") else "O Google negou o acesso."]
        return GMAIL_ESTADO[1]
    tok = _post_form("https://oauth2.googleapis.com/token", {
        "code": resultado["code"], "client_id": cid, "client_secret": csec, "redirect_uri": redir,
        "grant_type": "authorization_code", "code_verifier": verif})
    if not tok.get("refresh_token"):
        GMAIL_ESTADO[:] = ["erro", "O Google nao devolveu o acesso (" + str(tok.get("error", "sem refresh token"))[:40] + ")."]
        return GMAIL_ESTADO[1]
    import urllib.request
    try:
        rq = urllib.request.Request("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": "Bearer " + tok["access_token"]})
        with urllib.request.urlopen(rq, timeout=20) as r:
            email_ = json.loads(r.read().decode("utf-8")).get("email", "")
    except Exception:  # noqa: BLE001
        email_ = ""
    c = _config()
    c["gmail_refresh"], c["gmail_user"] = tok["refresh_token"], email_ or c.get("gmail_user", "")
    c.pop("gmail_senha", None)
    _salvar_config(c)
    _GMAIL_TOKEN.update({"v": tok["access_token"], "ate": time.time() + int(tok.get("expires_in", 3000)) - 120})
    _GMAIL_ULTIMO[0] = 0
    GMAIL_ESTADO[:] = ["", ""]
    ganhar_xp(10, "gmail")
    return f"Gmail conectado: {email_}."


def gmail_conectar_senha(user: str, senha: str) -> str:
    """Conecta com e-mail + senha de app (a pagina myaccount.google.com/apppasswords). Testa o login antes de salvar."""
    import imaplib
    user, senha = (user or "").strip(), re.sub(r"\s+", "", senha or "")
    if "@" not in user or len(senha) != 16:
        GMAIL_ESTADO[:] = ["erro", "Confira o e-mail e as 16 letras da senha de app."]
        return GMAIL_ESTADO[1]
    GMAIL_ESTADO[:] = ["conectando", "Testando o login..."]
    try:
        m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=25)
        m.login(user, senha)
        m.logout()
    except imaplib.IMAP4.error:
        GMAIL_ESTADO[:] = ["erro", "O Gmail recusou. Use a senha de APP (16 letras), nao a senha normal."]
        return GMAIL_ESTADO[1]
    except Exception as e:  # noqa: BLE001
        GMAIL_ESTADO[:] = ["erro", "Nao consegui falar com o Gmail: " + str(e)[:40]]
        return GMAIL_ESTADO[1]
    c = _config()
    c["gmail_user"], c["gmail_senha"] = user, senha
    c.pop("gmail_refresh", None)
    _salvar_config(c)
    _GMAIL_ULTIMO[0] = 0
    GMAIL_ESTADO[:] = ["", ""]
    ganhar_xp(10, "gmail")
    return f"Gmail conectado: {user}."


def gmail_desconectar() -> str:
    c = _config()
    tok = c.get("gmail_refresh")
    if c.get("gmail_via_google"):
        tok = ""                                   # o mesmo acesso serve a Agenda: so tira o Gmail daqui
        c.pop("gmail_via_google", None)
    if tok:
        try:
            _post_form("https://oauth2.googleapis.com/revoke", {"token": tok})
        except Exception:  # noqa: BLE001
            pass
    for k in ("gmail_refresh", "gmail_senha", "gmail_user"):
        c.pop(k, None)
    _salvar_config(c)
    _GMAIL_TOKEN.update({"v": "", "ate": 0.0})
    _GMAIL_ULTIMO[0] = 0
    GMAIL_ESTADO[:] = ["", ""]
    return "Gmail desconectado."


def _gmail_token() -> str:
    if _GMAIL_TOKEN["v"] and time.time() < _GMAIL_TOKEN["ate"]:
        return _GMAIL_TOKEN["v"]
    cli, c = gmail_client(), _config()
    if not cli or not c.get("gmail_refresh"):
        raise RuntimeError("O Gmail precisa ser conectado de novo.")
    r = _post_form("https://oauth2.googleapis.com/token", {"client_id": cli[0], "client_secret": cli[1],
                                                           "refresh_token": c["gmail_refresh"], "grant_type": "refresh_token"})
    if not r.get("access_token"):
        raise RuntimeError("O Google recusou o acesso (" + str(r.get("error", "?")) + "). Conecte de novo em Central > Conexões > Gmail.")
    _GMAIL_TOKEN.update({"v": r["access_token"], "ate": time.time() + int(r.get("expires_in", 3000)) - 120})
    return r["access_token"]


def _gmail_conn():
    import imaplib
    user, senha = _gmail_cfg()
    if not user or not senha:
        raise RuntimeError("O Gmail ainda nao esta conectado. Conecte em Central > Conexões > Gmail.")
    m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=25)
    if _config().get("gmail_refresh"):
        auth = f"user={user}\x01auth=Bearer {_gmail_token()}\x01\x01".encode()
        m.authenticate("XOAUTH2", lambda _x: auth)
    else:
        m.login(user, senha)
    m.select("INBOX", readonly=True)
    return m


def _mime(txt) -> str:
    from email.header import decode_header, make_header
    try:
        return str(make_header(decode_header(txt or ""))).strip()
    except Exception:  # noqa: BLE001
        return str(txt or "")


def _remetente(de: str) -> str:
    nome, ende = email.utils.parseaddr(_mime(de))
    return (nome or ende.split("@")[0]).strip().strip('"')


# Remetentes automaticos (avisos de sistema, lojas, newsletters) que o filtro "so pessoas" pula
_GMAIL_AUTOMATICOS = ("noreply", "no-reply", "donotreply", "do-not-reply", "naoresponda", "nao-responda",
                      "notifications", "notification", "notificacao", "notificacoes", "mailer-daemon", "newsletter")


def _gmail_nao_lidos(todos: bool = False) -> list:
    """Criterio IMAP dos nao lidos. Por padrao so a aba Principal e sem remetentes automaticos
    (config gmail_so_pessoas; "todos" ou a chave desligada voltam a ler tudo)."""
    if todos or _config().get("gmail_so_pessoas", True) is False:
        return ["UNSEEN"]
    fora = " ".join(f"-from:{x}" for x in _GMAIL_AUTOMATICOS)
    return ["X-GM-RAW", f'"is:unread in:inbox category:primary {fora}"']


def _gmail_buscar(criterio, n=5):
    """Devolve os n e-mails mais recentes que casam com o criterio IMAP: [{uid, de, assunto, data, lido}]."""
    import imaplib
    m = _gmail_conn()
    try:
        try:
            tipo, dados = m.uid("search", None, *criterio)
            if tipo != "OK":
                raise imaplib.IMAP4.error(str(dados))
        except imaplib.IMAP4.error:
            if criterio[:1] != ["X-GM-RAW"]:
                raise
            tipo, dados = m.uid("search", None, "UNSEEN")   # servidor sem a busca do Gmail: le tudo
        uids = (dados[0] or b"").split()[-n:][::-1]
        saida = []
        for u in uids:
            tipo, parte = m.uid("fetch", u, "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            cab = email.message_from_bytes(next(x[1] for x in parte if isinstance(x, tuple)))
            saida.append({"uid": int(u), "de": _remetente(cab.get("From", "")), "assunto": _mime(cab.get("Subject", "")) or "(sem assunto)",
                          "data": cab.get("Date", ""), "lido": b"\\Seen" in (parte[0][0] if isinstance(parte[0], tuple) else b"")})
        total = len((dados[0] or b"").split())
        return saida, total
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


def _gmail_corpo(uid: int) -> str:
    m = _gmail_conn()
    try:
        tipo, parte = m.uid("fetch", str(uid), "(BODY.PEEK[])")
        msg = email.message_from_bytes(next(x[1] for x in parte if isinstance(x, tuple)))
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass
    texto = ""
    for p in msg.walk():
        if p.get_content_type() == "text/plain" and not p.get_filename():
            texto = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
            break
    if not texto:
        for p in msg.walk():
            if p.get_content_type() == "text/html":
                h = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
                texto = html.unescape(re.sub(r"<(style|script).*?</\1>|<[^>]+>", " ", h, flags=re.S))
                break
    return re.sub(r"\s+", " ", texto).strip()[:6000]


def gmail_novos():
    """Para o laco da ilha: devolve notificacoes de e-mails chegados desde a ultima checagem (ou None se nao conectado)."""
    if not gmail_conectado():
        return None
    lista, _ = _gmail_buscar(_gmail_nao_lidos(), n=5)
    if _GMAIL_ULTIMO[0] == 0:                    # primeira vez: so marca o ponto de partida
        _GMAIL_ULTIMO[0] = max([x["uid"] for x in lista] + [1])
        return []
    novos = [x for x in reversed(lista) if x["uid"] > _GMAIL_ULTIMO[0]]
    if novos:
        _GMAIL_ULTIMO[0] = max(x["uid"] for x in novos)
    return [{"app": "E-mail", "titulo": x["de"], "texto": x["assunto"], "aumid": ""} for x in novos]


def _quem(texto: str) -> str:
    texto = _sem_acento(texto or "").lower()
    m = re.search(r"\b(?:do|da|de|dos|das)\s+([a-z0-9@._ -]{2,40})$", texto.strip())
    return m.group(1).strip() if m else ""


_GMAIL_FOCO = {"uid": 0, "de": "", "assunto": "", "quando": 0.0}   # ultimo e-mail lido/citado (alvo de "responde esse e-mail")
RASCUNHO = {}   # resposta esperando aprovacao: {uid, para, assunto, corpo, msgid, refs, de, quando}


def _texto_msg(msg) -> str:
    texto = ""
    for p in msg.walk():
        if p.get_content_type() == "text/plain" and not p.get_filename():
            texto = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
            break
    if not texto:
        for p in msg.walk():
            if p.get_content_type() == "text/html":
                h = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
                texto = html.unescape(re.sub(r"<(style|script).*?</\1>|<[^>]+>", " ", h, flags=re.S))
                break
    texto = re.split(r"\n\s*(?:Em .{5,80} escreveu:|On .{5,80} wrote:|-{3,}\s*(?:Mensagem|Original))", texto)[0]   # corta o historico citado
    return re.sub(r"\s+", " ", texto).strip()[:5000]


def _gmail_info(uid: int) -> dict:
    """Cabecalhos e corpo de um e-mail (para responder): {para, de, assunto, msgid, refs, corpo}."""
    m = _gmail_conn()
    try:
        tipo, parte = m.uid("fetch", str(uid), "(BODY.PEEK[])")
        msg = email.message_from_bytes(next(x[1] for x in parte if isinstance(x, tuple)))
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass
    quem = msg.get("Reply-To") or msg.get("From", "")
    return {"para": email.utils.parseaddr(_mime(quem))[1], "de": _remetente(msg.get("From", "")),
            "assunto": _mime(msg.get("Subject", "")) or "(sem assunto)", "msgid": (msg.get("Message-ID") or "").strip(),
            "refs": ((msg.get("References") or "") + " " + (msg.get("Message-ID") or "")).strip(), "corpo": _texto_msg(msg)}


def _gmail_alvo(quem: str = "") -> int:
    """Qual e-mail responder: o do remetente citado, ou o ultimo que ele leu/citou (ate 1 h). Nunca chuta um nao lido qualquer."""
    if quem:
        tentativas = [quem] + [w for w in quem.split()[:1] if w != quem]
        for q in tentativas:
            lista, _ = _gmail_buscar(["FROM", f'"{q}"'], n=1)
            if lista:
                return lista[0]["uid"]
        return 0
    if _GMAIL_FOCO["uid"] and time.time() - _GMAIL_FOCO["quando"] < 3600:
        return _GMAIL_FOCO["uid"]
    return -1


def _assinatura() -> str:
    return (_config().get("gmail_assinatura") or "").strip() or NOME


def _escrever_resposta(info: dict, pedido: str, anterior: str = "") -> str:
    sistema = (f"Voce escreve respostas de e-mail em portugues do Brasil, em nome de {NOME}. Escreva SO o corpo da resposta: "
               "sem assunto, sem markdown, sem explicacoes, sem aspas. Comece com uma saudacao curta (ex.: Ola, Maria,), "
               "seja claro, cordial e objetivo, e siga exatamente o que o usuario pediu para dizer, sem inventar datas, valores ou "
               f"compromissos que ele nao mencionou. Termine com 'Abraco,' e uma linha com '{_assinatura()}'.")
    usuario = f"E-mail recebido de {info['de']} (assunto: {info['assunto']}):\n{info['corpo']}\n\n"
    if anterior:
        usuario += f"Rascunho atual:\n{anterior}\n\nAjuste pedido: {pedido}\nReescreva o rascunho aplicando o ajuste."
    else:
        if pedido:
            usuario += (f"Instrucao de {NOME} sobre o que responder (use o sentido, NAO copie a frase): {pedido}")
        else:
            usuario += (f"{NOME} nao disse o que responder. Escreva uma resposta curta e neutra que agradece, confirma o recebimento "
                        "e diz que vai analisar e retornar, sem concordar, recusar ou prometer nada.")
    txt = _ollama_livre([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}], 500)
    txt = re.sub(r"[*#`]+", "", txt).strip().strip('"')
    return txt.replace("Abraco,", "Abraço,")


def gmail_rascunhar(pedido: str, quem: str = "", ajustar: bool = False):
    if ajustar:
        if not RASCUNHO:
            return False, "Nao ha nenhum rascunho para ajustar."
        RASCUNHO["corpo"] = _escrever_resposta({"de": RASCUNHO["de"], "assunto": RASCUNHO["assunto"], "corpo": RASCUNHO.get("orig", "")},
                                               pedido, RASCUNHO["corpo"])
        RASCUNHO["quando"] = time.time()
    else:
        uid = _gmail_alvo(quem)
        if uid < 0:
            return True, "Qual e-mail devo responder? Diga, por exemplo: responde o e-mail da Silvia dizendo que recebi."
        if not uid:
            return False, f"Nao achei e-mails de {quem}."
        info = _gmail_info(uid)
        if not info["para"]:
            return False, "Nao consegui descobrir o endereco para responder."
        assunto = info["assunto"] if re.match(r"(?i)^(re|res)\s*:", info["assunto"]) else "Re: " + info["assunto"]
        RASCUNHO.clear()
        RASCUNHO.update({"uid": uid, "para": info["para"], "de": info["de"], "assunto": assunto, "msgid": info["msgid"],
                         "refs": info["refs"], "orig": info["corpo"], "quando": time.time(),
                         "corpo": _escrever_resposta(info, pedido)})
        _GMAIL_FOCO.update({"uid": uid, "de": info["de"], "assunto": info["assunto"], "quando": time.time()})
    if not RASCUNHO["corpo"]:
        RASCUNHO.clear()
        return False, "Nao consegui escrever o rascunho agora."
    prev = f"Rascunho para {RASCUNHO['de']} <{RASCUNHO['para']}>\nAssunto: {RASCUNHO['assunto']}\n\n{RASCUNHO['corpo']}\n\n(Diga \"enviar\", \"descartar\" ou o que mudar.)"
    registrar_chat("jarvis", prev, "email")
    if ABRIR_CHAT[0]:
        try:
            ABRIR_CHAT[0]()
        except Exception:  # noqa: BLE001
            pass
    _ui("resposta", f"Rascunho para {RASCUNHO['de']}|||{RASCUNHO['corpo'][:160]}|||Diga enviar ou o que mudar")
    return True, f"Escrevi a resposta para {RASCUNHO['de']}, sobre {RASCUNHO['assunto'].replace('Re: ', '')[:60]}. Esta no chat da ilha. Diga enviar, descartar, ou me diga o que mudar."


def _smtp_enviar(para, assunto, corpo, msgid="", refs=""):
    import smtplib
    from email.message import EmailMessage
    user, senha = _gmail_cfg()
    if not user or not senha:
        raise RuntimeError("O Gmail ainda nao esta conectado. Conecte em Central > Conexões > Gmail.")
    msg = EmailMessage()
    msg["From"] = email.utils.formataddr((NOME, user))
    msg["To"], msg["Subject"], msg["Date"] = para, assunto, email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=user.split("@")[-1])
    if msgid:
        msg["In-Reply-To"] = msgid
        msg["References"] = refs or msgid
    msg.set_content(corpo)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        if _config().get("gmail_refresh"):
            auth = f"user={user}\x01auth=Bearer {_gmail_token()}\x01\x01"
            s.ehlo()      # o auth() nao se apresenta sozinho: sem isto o Gmail responde 503 e recusa o envio (530)
            s.auth("XOAUTH2", lambda _c=None: auth, initial_response_ok=True)
        else:
            s.login(user, senha)
        s.send_message(msg)


def gmail_enviar():
    if not RASCUNHO:
        return False, "Nao ha nenhum rascunho esperando. Peca para eu responder um e-mail primeiro."
    if time.time() - RASCUNHO.get("quando", 0) > 1800:
        RASCUNHO.clear()
        return False, "O rascunho ficou velho. Peca de novo para eu responder."
    r = dict(RASCUNHO)
    try:
        _smtp_enviar(r["para"], r["assunto"], r["corpo"], r.get("msgid", ""), r.get("refs", ""))
    except RuntimeError as e:
        return False, str(e)
    except Exception as e:  # noqa: BLE001
        if "Authentication" in str(e) or "Username and Password" in str(e):
            return False, "O Gmail recusou o envio. Reconecte em Central > Conexões > Gmail."
        return False, f"Nao consegui enviar agora: {_motivo(e)}"
    RASCUNHO.clear()
    registrar_chat("jarvis", f"Resposta enviada para {r['de']} <{r['para']}>.", "email")
    return True, f"Enviei a resposta para {r['de']}."


def gmail_descartar():
    if not RASCUNHO:
        return True, "Nao havia rascunho."
    RASCUNHO.clear()
    return True, "Rascunho descartado. Nada foi enviado."


def gmail_acao(acao):
    op = str(acao.get("op", "resumo"))
    quem = str(acao.get("de", "")).strip()
    try:
        if op in ("rascunho", "ajustar"):
            return gmail_rascunhar(str(acao.get("texto", "")).strip(), quem, ajustar=(op == "ajustar"))
        if op == "enviar":
            return gmail_enviar()
        if op == "descartar":
            return gmail_descartar()
        if op == "resumo":
            lista, total = _gmail_buscar(_gmail_nao_lidos(bool(acao.get("todos"))), n=4)
            if total == 0:
                return True, "Sua caixa de entrada esta em dia. Nenhum e-mail nao lido."
            partes = [f"Voce tem {total} e-mail{'s' if total > 1 else ''} nao lido{'s' if total > 1 else ''}."]
            for x in lista[:3]:
                partes.append(f"{x['de']}: {x['assunto']}.")
            _GMAIL_FOCO.update({"uid": lista[0]["uid"], "de": lista[0]["de"], "assunto": lista[0]["assunto"], "quando": time.time()})
            _ui("resposta", "E-mails nao lidos|||" + "\n".join(f"{x['de']} - {x['assunto']}" for x in lista) + "|||Gmail")
            return True, " ".join(partes)
        if op in ("ler", "buscar"):
            crit = ["FROM", f'"{quem}"'] if quem else _gmail_nao_lidos(bool(acao.get("todos")))
            if op == "buscar" and acao.get("texto"):
                crit = ["TEXT", f'"{str(acao["texto"])[:60]}"']
            lista, _ = _gmail_buscar(crit, n=1)
            if not lista and quem:
                return True, f"Nao achei e-mails de {quem}."
            if not lista:
                return True, "Nao ha e-mails novos para ler."
            x = lista[0]
            _GMAIL_FOCO.update({"uid": x["uid"], "de": x["de"], "assunto": x["assunto"], "quando": time.time()})
            corpo = _gmail_corpo(x["uid"])
            msgs = [{"role": "system", "content": "Voce e o Jarvis. Resuma o e-mail em portugues do Brasil em ate 3 frases curtas, "
                     "dizendo o que a pessoa quer ou precisa. Sem markdown, sem listas."},
                    {"role": "user", "content": f"De: {x['de']}\nAssunto: {x['assunto']}\n\n{corpo}"}]
            resumo = re.sub(r"[*#_`]+", "", _ollama_livre(msgs, 220)).strip() or "Nao consegui resumir."
            _ui("resposta", f"{x['assunto'][:50]}|||{resumo}|||E-mail de {x['de']}")
            return True, f"E-mail de {x['de']}, assunto: {x['assunto']}. {resumo}"
    except RuntimeError as e:
        return False, str(e)
    except Exception as e:  # noqa: BLE001
        if "AUTHENTICATIONFAILED" in str(e) or "Invalid credentials" in str(e):
            return False, "O Gmail recusou o login. Reconecte em Central > Conexões > Gmail."
        return False, f"Nao consegui acessar o Gmail agora: {_motivo(e)}"
    return False, "Nao entendi o que fazer com o e-mail."


def conectar_gmail() -> None:
    """jarvis --conectar-gmail : guarda o e-mail e a senha de app (so leitura da caixa de entrada)."""
    import imaplib
    print("\n== Conectar o Gmail ==")
    print("1) Ative a verificacao em duas etapas em myaccount.google.com/security (se ainda nao estiver).")
    print("2) Gere uma SENHA DE APP em myaccount.google.com/apppasswords (nome: Jarvis). Sao 16 letras.")
    print("3) Cole aqui. Ela nao aparece enquanto voce cola, e o Jarvis so LE a caixa de entrada.\n")
    atual = _config().get("gmail_user", "")
    user = input(f"Seu Gmail [{atual}]: ").strip() or atual
    senha = getpass.getpass("Senha de app (16 letras): ").strip().replace(" ", "")
    if not user or not senha:
        print("Faltou o e-mail ou a senha. Rode de novo.")
        return
    try:
        m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=25)
        m.login(user, senha)
        m.select("INBOX", readonly=True)
        tipo, d = m.search(None, "UNSEEN")
        n = len((d[0] or b"").split())
        m.logout()
    except imaplib.IMAP4.error:
        print("O Gmail recusou. Confira se e a senha de APP (nao a senha normal) e tente de novo.")
        return
    except Exception as e:  # noqa: BLE001
        print("Nao consegui falar com o Gmail:", str(e)[:100])
        return
    cfg = _config()
    cfg["gmail_user"], cfg["gmail_senha"] = user, senha
    _salvar_config(cfg)
    print(f"\nConectado! Voce tem {n} e-mail(s) nao lido(s).")
    print('Experimente: "Jarvis, tenho e-mail novo?" ou "le o ultimo e-mail do Fulano".')


# ------------------------------------------------ timers, lembretes e anotacoes por voz
TIMERS: list = []  # {"id", "fim" (epoch), "dur" (s), "rotulo"}; a ilha mostra a contagem regressiva
_prox_timer_id = [1]
_NUM_PALAVRAS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
                 "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14,
                 "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20,
                 "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60}
_UNIDADES = {"segundo": 1, "segundos": 1, "seg": 1, "s": 1, "minuto": 60, "minutos": 60, "min": 60,
             "hora": 3600, "horas": 3600, "h": 3600}


def parse_duracao(t: str) -> int:
    """'1 hora e meia', 'vinte e cinco minutos', '30 segundos' -> segundos (0 se nao achou). t sem acento."""
    t = _sem_acento(t).lower()
    t = re.sub(r"\b(vinte|trinta|quarenta|cinquenta)\s+e\s+(um|dois|tres|quatro|cinco|seis|sete|oito|nove)\b",
               lambda m: str(_NUM_PALAVRAS[m.group(1)] + _NUM_PALAVRAS[m.group(2)]), t)
    t = re.sub(r"\b(" + "|".join(sorted(_NUM_PALAVRAS, key=len, reverse=True)) + r")\b",
               lambda m: str(_NUM_PALAVRAS[m.group(1)]), t)
    total = 0
    if re.search(r"\bmeia hora\b", t):
        total += 1800
        t = re.sub(r"\bmeia hora\b", " ", t)
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(segundos?|seg|minutos?|min|horas?|h|s)\b", t):
        total += int(float(m.group(1).replace(",", ".")) * _UNIDADES[m.group(2)])
    if re.search(r"\bhoras? e meia\b", t):
        total += 1800
    return total


def duracao_falada(seg: int) -> str:
    h, resto = divmod(int(seg), 3600)
    m, s_ = divmod(resto, 60)
    partes = []
    if h:
        partes.append(f"{h} hora{'s' if h > 1 else ''}")
    if m:
        partes.append(f"{m} minuto{'s' if m > 1 else ''}")
    if s_ and not h:
        partes.append(f"{s_} segundo{'s' if s_ > 1 else ''}")
    return " e ".join(partes) or "0 segundos"


_ULTIMO_TIMER = {"id": None, "quando": 0.0}    # para "nao pedi timer, quero lembrete": vira lembrete com o mesmo tempo


def _timer_recente_vira_lembrete():
    """Tira o timer criado ha menos de 3 min e devolve quantos segundos faltavam nele (ou 0)."""
    if _ULTIMO_TIMER["id"] is None or time.time() - _ULTIMO_TIMER["quando"] > 180:
        return 0
    for tm in list(TIMERS):
        if tm["id"] == _ULTIMO_TIMER["id"]:
            TIMERS.remove(tm)
            _ULTIMO_TIMER["id"] = None
            return max(1, int(tm["fim"] - time.time()))
    return 0


def criar_timer(seg: int, rotulo: str = ""):
    if seg < 1 or seg > 24 * 3600:
        return False, "Escolha um tempo entre 1 segundo e 24 horas."
    TIMERS.append({"id": _prox_timer_id[0], "fim": time.time() + seg, "dur": seg, "rotulo": rotulo.strip()})
    _ULTIMO_TIMER.update(id=_prox_timer_id[0], quando=time.time())
    _prox_timer_id[0] += 1
    extra = f" para {rotulo.strip()}" if rotulo.strip() else ""
    return True, f"Combinado. Timer de {duracao_falada(seg)}{extra}."


def cancelar_timers():
    n = len(TIMERS)
    TIMERS.clear()
    return True, "Timers cancelados." if n else "Nao ha nenhum timer ativo."


def status_timers():
    if not TIMERS:
        return True, "Nao ha nenhum timer ativo."
    prox = min(TIMERS, key=lambda x: x["fim"])
    return True, f"Faltam {duracao_falada(max(1, round(prox['fim'] - time.time())))}."


def parse_timer(t: str):
    """Entende 'me avisa em 10 minutos', 'timer de 5 minutos', 'me lembra de beber agua em 20 minutos'."""
    quer = re.search(r"\b(timer|temporizador|cronometro|alarme|me avisa|avisa|me avise|avise|lembra|lembre|me lembra|me lembre)\b", t)
    if not quer:
        return None
    seg = parse_duracao(t)
    if not seg:
        return None
    rotulo = ""
    m = re.search(r"\b(?:lembra|lembre|avisa|avise)\s+(?:de|para|pra|que)\s+(.+?)\s+(?:daqui a|daqui|em|dentro de)\s+\d", re.sub(r"\b(um|uma|dois|duas|tres|quatro|cinco|dez|quinze|vinte|trinta)\b", lambda x: str(_NUM_PALAVRAS[x.group(1)]), t))
    if m:
        rotulo = m.group(1)
    else:
        m = re.search(r"\b(?:daqui a|em|dentro de|de|por)\s+[\w\s,]*?(?:segundos?|minutos?|horas?|meia hora)\s+(?:e meia\s+)?(?:para|pra|de|que)\s+(.+)$", t)
        if m:
            rotulo = m.group(1)
    rotulo = re.sub(r"\b(me|um|uma)\s*$", "", rotulo).strip()
    return seg, rotulo


ARQ_NOTAS_PADRAO = os.path.join(PASTA, "notas_jarvis.md")


def _arq_notas() -> str:
    return _config().get("arquivo_notas") or ARQ_NOTAS_PADRAO


def salvar_nota(texto: str):
    texto = (texto or "").strip()
    if not texto:
        return False, "Nao entendi o que anotar."
    try:
        with open(_arq_notas(), "a", encoding="utf-8") as f:
            f.write(f"- {time.strftime('%d/%m %H:%M')} - {texto}\n")
    except OSError as e:
        return False, f"Nao consegui salvar a anotacao: {_motivo(e)}"
    return True, "Anotado."


def ultimas_notas(n: int = 6):
    try:
        with open(_arq_notas(), encoding="utf-8-sig") as f:
            linhas = [l.strip()[2:] for l in f if l.startswith("- ")]
    except OSError:
        return []
    return linhas[-n:][::-1]


def ler_notas_voz():
    notas = ultimas_notas(3)
    if not notas:
        return True, "Voce ainda nao tem anotacoes."
    return True, "Suas ultimas anotacoes. " + " ".join(re.sub(r"^\d\d/\d\d \d\d:\d\d - ", "", n) + "." for n in notas)


def _vigia_timers() -> None:
    while True:
        time.sleep(1)
        agora = time.time()
        for tm in [x for x in TIMERS if x["fim"] <= agora]:
            try:
                TIMERS.remove(tm)
            except ValueError:
                continue
            msg = (f"lembrete: {tm['rotulo']}." if tm["rotulo"] else f"seu timer de {duracao_falada(tm['dur'])} terminou.")
            _ui("alarme", acentuar(msg[0].upper() + msg[1:]))
            try:
                import winsound
                for _ in range(3):
                    winsound.Beep(1100, 160)
                    time.sleep(0.05)
            except Exception:  # noqa: BLE001
                pass
            falar(f"Ei, {msg}" if _tom() == "amigo" else f"{NOME}, {msg}")


# ------------------------------------------------ troca de saida de audio (fone, caixas, TV...)
_AUDIO_LISTA: dict = {"t": 0.0, "dados": []}
_ALIAS_AUDIO = [
    ("fone", ["fone", "fones", "headphone", "headphones", "headset", "auricular", "airpods", "buds", "bluetooth", "jbl tune"]),
    ("caixa", ["caixa", "caixas", "speaker", "speakers", "alto falante", "alto falantes", "alto-falante", "som", "realtek", "boombox"]),
    ("tv", ["tv", "televisao", "hdmi", "monitor", "displayport", "display", "nvidia"]),
]
_PALAVRAS_VAZIAS_AUDIO = {"o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das", "no", "na", "nos", "nas", "pro", "pra",
                          "para", "pelo", "pela", "audio", "som", "saida", "saidas", "dispositivo", "dispositivos", "troca",
                          "trocar", "muda", "mudar", "passa", "passar", "coloca", "colocar", "poe", "por", "usa", "usar",
                          "joga", "jogar", "manda", "mandar", "agora", "por favor", "favor", "jarvis", "ai", "ali", "meu", "minha"}


def _audio_windows():
    """Prepara a conversa com o audio do Windows nesta thread (pycaw, que ja vem com o Jarvis)."""
    import comtypes
    comtypes.CoInitialize()
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities


def listar_audio(tipo: str = "Playback", forcar: bool = False):
    """Lista dispositivos de audio: [{id, nome, padrao, tipo}] (tipo Playback = saida, Recording = microfone).

    Pergunta direto ao Windows. Antes dependia de instalar um modulo do PowerShell, que em alguns PCs nao instala."""
    if not forcar and time.time() - _AUDIO_LISTA["t"] < 8 and _AUDIO_LISTA["dados"]:
        return [d for d in _AUDIO_LISTA["dados"] if d["tipo"] == tipo]
    au = _audio_windows()
    enum = au.GetDeviceEnumerator()
    lista = []
    for fluxo, nome_tipo in ((0, "Playback"), (1, "Recording")):
        try:
            padrao = enum.GetDefaultAudioEndpoint(fluxo, 1).GetId()
        except Exception:  # noqa: BLE001
            padrao = ""                 # nenhum dispositivo desse tipo ligado
        for d in au.GetAllDevices(fluxo, 1):          # 1 = so os ligados
            if d is not None and d.FriendlyName:
                lista.append({"id": d.id, "nome": d.FriendlyName, "padrao": d.id == padrao, "tipo": nome_tipo})
    _AUDIO_LISTA.update({"t": time.time(), "dados": lista})
    return [d for d in lista if d["tipo"] == tipo]


def _nome_curto_audio(nome: str) -> str:
    """'Alto-falantes (Realtek High Definition Audio)' -> 'Alto-falantes'; mantem o que vem antes do parentese."""
    return re.sub(r"\s*\(.*\)\s*$", "", nome).strip() or nome


def escolher_audio(destino: str, dispositivos: list):
    """Acha o dispositivo que melhor combina com o que o usuario falou. Devolve (dispositivo|None, [empatados])."""
    d = _sem_acento(destino).lower()
    fichas = []
    for dev in dispositivos:
        fichas.append((dev, _sem_acento(dev["nome"]).lower()))
    pontos = {id(dev): 0 for dev, _ in fichas}
    palavras = [w for w in re.findall(r"[a-z0-9]+", d) if w not in _PALAVRAS_VAZIAS_AUDIO]
    for dev, nome in fichas:
        for w in palavras:
            if w in re.findall(r"[a-z0-9]+", nome) or (len(w) > 3 and w in nome):
                pontos[id(dev)] += 3
        for _, apelidos in _ALIAS_AUDIO:
            if any(re.search(r"\b" + re.escape(a) + r"\b", d) for a in apelidos):
                if any(re.search(r"\b" + re.escape(a) + r"\b", nome) for a in apelidos):
                    pontos[id(dev)] += 4
    melhor = max(pontos.values()) if pontos else 0
    if melhor <= 0:
        return None, []
    topo = [dev for dev, _ in fichas if pontos[id(dev)] == melhor]
    return (topo[0], topo) if len(topo) == 1 else (None, topo)


def trocar_audio(destino: str, tipo: str = "Playback"):
    try:
        devs = listar_audio(tipo, forcar=True)
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui acessar os dispositivos de audio: {_motivo(e)}"
    if not devs:
        return False, "Nao encontrei dispositivos de audio."
    dev, empate = escolher_audio(destino, devs)
    if dev is None and empate:
        nomes = ", ".join(_nome_curto_audio(d["nome"]) for d in empate)
        return False, f"Achei mais de um que combina: {nomes}. Diga qual."
    if dev is None:
        nomes = ", ".join(_nome_curto_audio(d["nome"]) for d in devs)
        return False, f"Nao achei esse dispositivo. Tenho: {nomes}."
    if tipo == "Recording":
        trocar_audio_id(dev["id"])
        definir_microfone(dev["nome"])
        return True, f"Pronto. Agora escuto pelo {_nome_curto_audio(dev['nome'])}."
    if dev["padrao"]:
        return True, f"O audio ja esta em {_nome_curto_audio(dev['nome'])}."
    if not trocar_audio_id(dev["id"]):
        return False, "Nao consegui trocar a saida de audio agora."
    return True, f"Pronto. Audio no {_nome_curto_audio(dev['nome'])}."


def trocar_audio_id(id_dispositivo: str) -> bool:
    """Troca o dispositivo padrao do Windows direto pelo ID."""
    try:
        from pycaw.constants import ERole
        _audio_windows().SetDefaultDevice(id_dispositivo, [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
        return True
    except Exception as e:  # noqa: BLE001
        print("Audio: nao consegui trocar o dispositivo:", str(e)[:120])
        return False
    finally:
        _AUDIO_LISTA["t"] = 0.0


def status_audio(tipo: str = "Playback"):
    try:
        devs = listar_audio(tipo, forcar=True)
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui acessar os dispositivos de audio: {_motivo(e)}"
    atual = next((d for d in devs if d["padrao"]), None)
    nomes = ", ".join(_nome_curto_audio(d["nome"]) for d in devs)
    if tipo == "Recording":
        usa = str(_config().get("microfone", "") or "") or (atual or {}).get("nome", "")
        base = f"Estou escutando pelo {_nome_curto_audio(usa)}." if usa else "Nao encontrei nenhum microfone ligado."
        return True, base + (f" Disponiveis: {nomes}." if nomes else "")
    base = f"O audio esta saindo por {_nome_curto_audio(atual['nome'])}." if atual else "Nao sei qual saida esta ativa."
    return True, f"{base} Disponiveis: {nomes}."


# ------------------------------------------------ Trello (consulta, criacao, mover e concluir cartoes)
_TRELLO_CACHE: dict = {"t": 0.0, "dados": None}
_VAZIAS_TRELLO = {"o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das", "no", "na", "para", "pra", "pro",
                  "lista", "coluna", "cartao", "card", "quadro", "trello", "chamado"}
_DIAS_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}


def _trello_cfg():
    c = _config()
    return c.get("trello_key", ""), c.get("trello_token", ""), c.get("trello_quadros") or [], c.get("trello_padrao", "")


def _trello(metodo: str, caminho: str, **params):
    chave, token, _, _ = _trello_cfg()
    params["key"], params["token"] = chave, token
    consulta = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(f"https://api.trello.com/1{caminho}?{consulta}", method=metodo,
                                 headers={"User-Agent": "Jarvis/24"})
    with urllib.request.urlopen(req, timeout=14) as r:
        corpo = r.read().decode("utf-8")
    return json.loads(corpo) if corpo else {}


TRELLO_APP_KEY = "809f9a661c6689105de88f57e75c9cc4"  # chave do aplicativo Jarvis (identifica o app, nao e segredo)


def conectar_trello_login():
    """Conectar sem chave/token manual: abre o Trello no navegador, usuario clica Permitir,
    o token volta para um servidor local temporario e fica salvo no config."""
    import http.server
    import webbrowser
    resultado = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            # o Trello devolve o token no fragmento (#token=...), que nao chega ao servidor:
            # esta pagina le o fragmento e repassa para /token
            if self.path.startswith("/token"):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                resultado["token"] = (q.get("t") or [""])[0]
                corpo = "<h2>Trello conectado ao Jarvis. Pode fechar esta aba.</h2>"
            else:
                corpo = ("<script>var m=location.hash.match(/token=([a-f0-9]+)/);"
                         "if(m)location='/token?t='+m[1];</script><h2>Conectando...</h2>")
            dados = corpo.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    porta = srv.server_address[1]
    url = ("https://trello.com/1/authorize?expiration=never&name=Jarvis&scope=read,write"
           f"&response_type=token&key={TRELLO_APP_KEY}&return_url=http://127.0.0.1:{porta}/")
    webbrowser.open(url)
    srv.timeout = 180
    while "token" not in resultado:
        srv.handle_request()
    srv.server_close()
    token = resultado.get("token", "")
    if not token:
        return False, "Nao recebi a autorizacao do Trello."
    cfg = _config()
    cfg["trello_key"], cfg["trello_token"] = TRELLO_APP_KEY, token
    _salvar_config(cfg)
    try:
        eu = _trello("GET", "/members/me", fields="fullName")
        quadros = _trello("GET", "/members/me/boards", filter="open", fields="name")
        cfg["trello_quadros"] = [q["id"] for q in quadros]
        if quadros:
            cfg["trello_padrao"] = quadros[0]["id"]
        _salvar_config(cfg)
        return True, f"Trello conectado como {eu.get('fullName', '')}, {len(quadros)} quadro(s)."
    except Exception as e:  # noqa: BLE001
        return False, f"Autorizado, mas nao consegui ler os quadros: {_motivo(e)}"


def conectar_trello() -> None:
    """jarvis --conectar-trello : cola a chave e o token, escolhe os quadros que o Jarvis pode usar."""
    print("\n== Conectar o Trello ==")
    print("Cole a API key e o token que voce gerou (nao aparecem em nenhum outro lugar).")
    chave = input("API key: ").strip()
    token = input("Token: ").strip()
    if not chave or not token:
        print("Faltou a chave ou o token. Rode de novo.")
        return
    cfg = _config()
    cfg["trello_key"], cfg["trello_token"] = chave, token
    _salvar_config(cfg)
    try:
        eu = _trello("GET", "/members/me", fields="fullName")
        quadros = _trello("GET", "/members/me/boards", filter="open", fields="name")
    except urllib.error.HTTPError as e:
        cfg.pop("trello_key", None)
        cfg.pop("trello_token", None)
        _salvar_config(cfg)
        print(f"O Trello recusou (erro {e.code}). Confira se copiou a chave e o token inteiros e tente de novo.")
        return
    except Exception as e:  # noqa: BLE001
        print("Nao consegui falar com o Trello:", str(e)[:100])
        return
    print(f"\nConectado como {eu.get('fullName', '')}. Seus quadros abertos:")
    for i, q in enumerate(quadros, 1):
        print(f"  {i}. {q['name']}")
    r = input("\nQuais o Jarvis pode usar? Numeros separados por virgula (Enter = todos): ").strip()
    if r:
        idx = [int(x) - 1 for x in re.findall(r"\d+", r) if 0 < int(x) <= len(quadros)]
        escolhidos = [quadros[i] for i in idx] or quadros
    else:
        escolhidos = quadros
    cfg["trello_quadros"] = [q["id"] for q in escolhidos]
    padrao = escolhidos[0]
    if len(escolhidos) > 1:
        r = input(f"Em qual quadro criar os cartoes novos? Numero da lista acima (Enter = {padrao['name']}): ").strip()
        if r.isdigit() and 0 < int(r) <= len(quadros):
            padrao = quadros[int(r) - 1]
    cfg["trello_padrao"] = padrao["id"]
    _salvar_config(cfg)
    print(f"Pronto. Quadros liberados: {', '.join(q['name'] for q in escolhidos)}. Cartoes novos vao para: {padrao['name']}.")
    print('Experimente: "Jarvis, o que tenho no Trello hoje?"')


def _trello_dados(forcar: bool = False) -> dict:
    if not forcar and _TRELLO_CACHE["dados"] and time.time() - _TRELLO_CACHE["t"] < 20:
        return _TRELLO_CACHE["dados"]
    _, _, quadros, _ = _trello_cfg()
    cartoes, listas = [], []
    for qid in quadros:
        b = _trello("GET", f"/boards/{qid}", fields="name", lists="open", list_fields="name", cards="open",
                    card_fields="name,due,dueComplete,idList,shortUrl")
        nomes = {l["id"]: l["name"] for l in b.get("lists", [])}
        for l in b.get("lists", []):
            listas.append({"id": l["id"], "nome": l["name"], "quadro": b["name"], "idQuadro": qid})
        for c in b.get("cards", []):
            due = None
            if c.get("due"):
                due = dt.datetime.fromisoformat(c["due"].replace("Z", "+00:00")).astimezone()
            cartoes.append({"id": c["id"], "nome": c["name"], "due": due, "concluido": bool(c.get("dueComplete")),
                            "idLista": c["idList"], "lista": nomes.get(c["idList"], ""), "quadro": b["name"],
                            "idQuadro": qid, "url": c.get("shortUrl", "")})
    dados = {"cartoes": cartoes, "listas": listas}
    _TRELLO_CACHE.update({"t": time.time(), "dados": dados})
    return dados


def _melhor(consulta: str, itens: list, chave):
    """Acha o item que mais combina com o que foi falado. Devolve (item|None, [empatados])."""
    q = [w for w in re.findall(r"[a-z0-9]+", _sem_acento(consulta).lower()) if w not in _VAZIAS_TRELLO]
    if not q:
        return None, []
    pontos = []
    for it in itens:
        nome = _sem_acento(chave(it)).lower()
        nt = re.findall(r"[a-z0-9]+", nome)
        hit = sum(1 for w in q if any(n == w or (len(w) > 2 and (n.startswith(w) or w.startswith(n))) for n in nt)) / len(q)
        pontos.append((hit, difflib.SequenceMatcher(None, " ".join(q), nome).ratio(), it))
    pontos.sort(key=lambda x: (-x[0], -x[1]))
    if not pontos or pontos[0][0] < 0.6:
        return None, []
    iguais = [x for x in pontos if abs(x[0] - pontos[0][0]) < 1e-9]
    if len(iguais) > 1 and iguais[0][1] - iguais[1][1] < 0.2:
        return None, [x[2] for x in iguais]
    return pontos[0][2], []


def parse_prazo(texto: str):
    """'amanha', 'sexta as 15h', 'dia 20', 'em 3 dias' -> datetime local (18h por padrao) ou None."""
    t = _sem_acento(texto).lower()
    agora = dt.datetime.now().astimezone()
    hora, minuto = 18, 0
    mh = re.search(r"\bas\s*(\d{1,2})\s*(?:h|:(\d{2}))?", t)
    if mh and int(mh.group(1)) < 24:
        hora, minuto = int(mh.group(1)), int(mh.group(2) or 0)
    base = None
    if re.search(r"\bdepois de amanha\b", t):
        base = agora + dt.timedelta(days=2)
    elif re.search(r"\bamanha\b", t):
        base = agora + dt.timedelta(days=1)
    elif re.search(r"\bhoje\b", t):
        base = agora
    elif re.search(r"\bsemana que vem\b", t):
        base = agora + dt.timedelta(days=7)
    elif (md := re.search(r"\bem\s+(\d{1,2})\s+dias?\b", t)):
        base = agora + dt.timedelta(days=int(md.group(1)))
    elif (md := re.search(r"\bdia\s+(\d{1,2})\b", t)):
        dia = int(md.group(1))
        try:
            base = agora.replace(day=dia)
            if base.date() < agora.date():
                mes = agora.month % 12 + 1
                base = base.replace(year=agora.year + (1 if agora.month == 12 else 0), month=mes)
        except ValueError:
            return None
    else:
        for nome, n in _DIAS_SEMANA.items():
            if re.search(r"\b" + nome + r"(?:-feira)?\b", t):
                falta = (n - agora.weekday()) % 7 or 7
                base = agora + dt.timedelta(days=falta)
                break
    if base is None:
        return None
    return base.replace(hour=hora, minute=minuto, second=0, microsecond=0)


def _quando_falado(d) -> str:
    hoje = dt.datetime.now().astimezone().date()
    if d.date() == hoje:
        return f"hoje as {d.hour} horas" + (f" e {d.minute}" if d.minute else "")
    if d.date() == hoje + dt.timedelta(days=1):
        return "amanha"
    dias = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
    return f"{dias[d.weekday()]}, dia {d.day}"


def _curto(nome: str, n: int = 55) -> str:
    return nome if len(nome) <= n else nome[: n - 1].rstrip() + "..."


def trello_resumo(quando: str = "hoje"):
    dados = _trello_dados(forcar=True)
    agora = dt.datetime.now().astimezone()
    hoje = agora.date()
    abertos = [c for c in dados["cartoes"] if c["due"] and not c["concluido"]]
    atrasados = sorted([c for c in abertos if c["due"].date() < hoje], key=lambda c: c["due"])
    do_dia = sorted([c for c in abertos if c["due"].date() == hoje], key=lambda c: c["due"])
    amanha = sorted([c for c in abertos if c["due"].date() == hoje + dt.timedelta(days=1)], key=lambda c: c["due"])
    semana = sorted([c for c in abertos if hoje <= c["due"].date() <= hoje + dt.timedelta(days=7)], key=lambda c: c["due"])
    if quando == "atrasados":
        grupos = [("Atrasados", atrasados)]
    elif quando == "amanha":
        grupos = [("Para amanha", amanha)]
    elif quando == "semana":
        grupos = [("Nos proximos 7 dias", semana), ("Atrasados", atrasados)]
    else:
        grupos = [("Para hoje", do_dia), ("Atrasados", atrasados)]
    if not any(g[1] for g in grupos):
        return True, {"atrasados": "Nenhum cartao atrasado.", "amanha": "Nada com prazo para amanha."}.get(
            quando, "Nada com prazo por aqui. Voce esta em dia.")
    partes = []
    for titulo, cs in grupos:
        if cs:
            nomes = "; ".join(_curto(c["nome"]) for c in cs[:4])
            mais = f", e mais {len(cs) - 4}" if len(cs) > 4 else ""
            partes.append(f"{titulo}: {len(cs)}. {nomes}{mais}.")
    return True, " ".join(partes)


def trello_lista(nome: str):
    dados = _trello_dados(forcar=True)
    lista, empate = _melhor(nome, dados["listas"], lambda l: l["nome"])
    if lista is None:
        nomes = ", ".join(sorted({l["nome"] for l in (empate or dados["listas"])}))[:200]
        return False, f"Nao achei essa lista. Tenho: {nomes}."
    cs = [c for c in dados["cartoes"] if c["idLista"] == lista["id"]]
    if not cs:
        return True, f"A lista {lista['nome']} esta vazia."
    nomes = "; ".join(_curto(c["nome"]) for c in cs[:5])
    mais = f", e mais {len(cs) - 5}" if len(cs) > 5 else ""
    return True, f"Na lista {lista['nome']} ha {len(cs)} cartoes: {nomes}{mais}."


_TRELLO_ULTIMO = {"id": "", "nome": "", "quando": 0.0}


def trello_criar(titulo: str, lista: str = "", prazo: str = "", desc: str = ""):
    dados = _trello_dados(forcar=True)
    _, _, quadros, padrao = _trello_cfg()
    titulo = titulo.strip(" \"'.,")
    if not titulo:
        return False, "Nao entendi o nome do cartao."
    candidatas = [l for l in dados["listas"] if l["idQuadro"] == (padrao or (quadros[0] if quadros else ""))] or dados["listas"]
    alvo = None
    if lista.strip():
        alvo, empate = _melhor(lista, candidatas, lambda l: l["nome"]) if candidatas else (None, [])
        if alvo is None:
            alvo, empate = _melhor(lista, dados["listas"], lambda l: l["nome"])
        if alvo is None:
            nomes = ", ".join(l["nome"] for l in (empate or candidatas))[:200]
            return False, f"Nao achei essa lista. Tenho: {nomes}."
    else:
        for l in candidatas:
            if re.search(r"fazer|to do|todo|backlog|entrada|caixa", _sem_acento(l["nome"]).lower()):
                alvo = l
                break
        alvo = alvo or (candidatas[0] if candidatas else None)
    if alvo is None:
        return False, "Nao achei nenhuma lista nos seus quadros."
    due = parse_prazo(prazo) if prazo.strip() else None
    params = {"idList": alvo["id"], "name": titulo}
    if due:
        params["due"] = due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    if desc:
        params["desc"] = desc[:15000]
    novo = _trello("POST", "/cards", **params)
    _TRELLO_ULTIMO.update(id=novo.get("id", ""), nome=titulo, quando=time.time())
    _TRELLO_CACHE["t"] = 0.0
    fim = f", com prazo {_quando_falado(due)}" if due else ""
    return True, f"Criei o cartao {_curto(titulo)} na lista {alvo['nome']}{fim}."


def _achar_cartao(nome: str):
    dados = _trello_dados(forcar=True)
    abertos = [c for c in dados["cartoes"] if not c["concluido"]] or dados["cartoes"]
    c, empate = _melhor(nome, abertos, lambda x: x["nome"])
    if c is None and empate:
        return None, "Achei mais de um cartao parecido: " + "; ".join(_curto(x["nome"], 40) for x in empate[:3]) + ". Fale o nome completo."
    if c is None:
        return None, "Nao achei esse cartao."
    return c, ""


def trello_mover(cartao: str, lista: str):
    c, erro = _achar_cartao(cartao)
    if c is None:
        return False, erro
    dados = _trello_dados()
    listas = [l for l in dados["listas"] if l["idQuadro"] == c["idQuadro"]]
    alvo, empate = _melhor(lista, listas, lambda l: l["nome"])
    if alvo is None:
        nomes = ", ".join(l["nome"] for l in (empate or listas))[:200]
        return False, f"Nao achei essa lista no quadro {c['quadro']}. Tenho: {nomes}."
    _trello("PUT", f"/cards/{c['id']}", idList=alvo["id"])
    _TRELLO_CACHE["t"] = 0.0
    return True, f"Movi {_curto(c['nome'])} para {alvo['nome']}."


def trello_concluir(cartao: str):
    c, erro = _achar_cartao(cartao)
    if c is None:
        return False, erro
    if c["due"]:
        _trello("PUT", f"/cards/{c['id']}", dueComplete="true")
        _TRELLO_CACHE["t"] = 0.0
        return True, f"Marquei {_curto(c['nome'])} como concluido."
    dados = _trello_dados()
    feito = next((l for l in dados["listas"] if l["idQuadro"] == c["idQuadro"] and
                  re.search(r"feito|conclu|done|pronto|finaliz|entregue", _sem_acento(l["nome"]).lower())), None)
    if feito is None:
        return False, "Esse cartao nao tem prazo e nao achei uma lista de concluidos. Diga: mover o cartao para a lista que quiser."
    _trello("PUT", f"/cards/{c['id']}", idList=feito["id"])
    _TRELLO_CACHE["t"] = 0.0
    return True, f"Movi {_curto(c['nome'])} para {feito['nome']}."


def trello_painel() -> dict:
    """Para a ilha: cartoes atrasados e com prazo nos proximos 7 dias."""
    if not _config().get("trello_key"):
        return {"conectado": False, "cartoes": []}
    dados = _trello_dados(forcar=True)
    hoje = dt.datetime.now().astimezone().date()
    itens = [c for c in dados["cartoes"] if c["due"] and not c["concluido"] and c["due"].date() <= hoje + dt.timedelta(days=7)]
    itens.sort(key=lambda c: c["due"])
    return {"conectado": True, "cartoes": [
        {"id": c["id"], "nome": c["nome"], "lista": c["lista"], "quadro": c["quadro"], "due": c["due"].isoformat(),
         "atrasado": c["due"].date() < hoje, "url": c["url"]} for c in itens[:12]]}


def _trello_anexar_arquivo(id_cartao: str, caminho: str) -> None:
    """Sobe um arquivo como anexo do cartao (multipart, sem bibliotecas extras)."""
    import mimetypes
    import uuid
    if os.path.getsize(caminho) > 9_500_000:
        raise RuntimeError("O arquivo passa de 10 megas, que e o limite do Trello.")
    chave, token, _, _ = _trello_cfg()
    nome = os.path.basename(caminho)
    tipo = mimetypes.guess_type(nome)[0] or "application/octet-stream"
    lim = uuid.uuid4().hex
    with open(caminho, "rb") as f:
        dados = f.read()
    corpo = (f"--{lim}\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\n{nome}\r\n"
             f"--{lim}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{nome}\"\r\n"
             f"Content-Type: {tipo}\r\n\r\n").encode("utf-8") + dados + f"\r\n--{lim}--\r\n".encode("utf-8")
    url = f"https://api.trello.com/1/cards/{id_cartao}/attachments?" + urllib.parse.urlencode({"key": chave, "token": token})
    req = urllib.request.Request(url, data=corpo, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={lim}", "User-Agent": "Jarvis/34"})
    with urllib.request.urlopen(req, timeout=60) as r:
        r.read()


def _arquivo_em_foco() -> str:
    c = _achar_arquivo("")
    if not c and _ARQ_CONVERSA["caminho"] and time.time() - _ARQ_CONVERSA["quando"] < 1800 and os.path.isfile(_ARQ_CONVERSA["caminho"]):
        c = _ARQ_CONVERSA["caminho"]
    return c


def trello_arquivo(modo: str, cartao: str = "", lista: str = ""):
    """modo 'anexar': anexa o arquivo em foco a um cartao. modo 'criar': monta um cartao a partir do arquivo (titulo + descricao) e anexa."""
    caminho = _arquivo_em_foco()
    if not caminho:
        return False, "Nao ha nenhum arquivo em foco. Solte o arquivo na ilha e peca de novo."
    nome = os.path.basename(caminho)
    generico = re.fullmatch(r"(?i)\s*(a|o|essa|esse|esta|este|dessa|desse|nessa|nesse|a mesma|ela|ele|ultima|ultimo|que (?:voce )?criou|que acabei de criar|)\s*(tarefa|cartao|card)?\s*", _sem_acento(cartao or ""))
    if modo == "anexar":
        if cartao and not generico:
            c, erro = _achar_cartao(cartao)
            if c is None:
                return False, erro
            idc, nomec = c["id"], c["nome"]
        elif _TRELLO_ULTIMO["id"] and time.time() - _TRELLO_ULTIMO["quando"] < 3600:
            idc, nomec = _TRELLO_ULTIMO["id"], _TRELLO_ULTIMO["nome"]
        else:
            return trello_arquivo("criar", "", lista)        # sem cartao para anexar: monta um novo com o arquivo
        _ui("pensando", "Enviando o arquivo...")
        _trello_anexar_arquivo(idc, caminho)
        return True, f"Anexei {_curto(nome, 40)} ao cartao {_curto(nomec)}."
    # criar a partir do arquivo
    texto, _img = _ler_arquivo(caminho)
    titulo, desc = os.path.splitext(nome)[0].replace("_", " ").strip(), ""
    if texto.strip():
        _ui("pensando", "Lendo o arquivo...")
        try:
            r = _ollama_livre([
                {"role": "system", "content": "Voce resume briefings para virarem cartoes do Trello. Responda em portugues, sem markdown de negrito. "
                 "Formato EXATO: primeira linha = titulo curto do cartao (ate 8 palavras, ex: 'Identidade visual - Nome do cliente'). "
                 "Depois uma linha em branco e a descricao em topicos iniciados por '- ': objetivo, entregaveis, prazos (com datas), "
                 "restricoes e observacoes importantes. Use so o que esta no arquivo."},
                {"role": "user", "content": texto[:12000]}], tokens=600)
            linhas = [l.rstrip() for l in re.sub(r"[*#`]+", "", r).strip().splitlines()]
            if linhas and linhas[0].strip():
                titulo = linhas[0].strip(" -:\"'")[:120] or titulo
                desc = "\n".join(linhas[1:]).strip()
        except Exception:  # noqa: BLE001
            pass
    ok, msg = trello_criar(titulo, lista, "", desc)
    if not ok:
        return ok, msg
    try:
        _trello_anexar_arquivo(_TRELLO_ULTIMO["id"], caminho)
        return True, msg.rstrip(".") + f", com o arquivo {_curto(nome, 40)} anexado."
    except Exception as e:  # noqa: BLE001
        return True, msg.rstrip(".") + f". Mas nao consegui anexar o arquivo: {str(e)[:80]}"


def trello_acao(acao: dict):
    if not _config().get("trello_key"):
        return False, "O Trello ainda nao esta conectado. Rode jarvis --conectar-trello."
    try:
        op = acao.get("op", "resumo")
        if op == "perguntar_titulo":
            _TRELLO_PEND[0] = time.time()
            return True, ("Beleza. Qual o título da tarefa? Pode falar a lista e o prazo também." if _tom() == "amigo"
                      else f"Claro, {NOME}. Qual o titulo da tarefa? Pode dizer a lista e o prazo tambem.")
        if op == "arquivo":
            return trello_arquivo(str(acao.get("modo", "criar")), str(acao.get("cartao", "")), str(acao.get("lista", "")))
        if op == "criar":
            return trello_criar(str(acao.get("titulo", "")), str(acao.get("lista", "")), str(acao.get("prazo", "")))
        if op == "mover":
            return trello_mover(str(acao.get("cartao", "")), str(acao.get("lista", "")))
        if op == "concluir":
            return trello_concluir(str(acao.get("cartao", "")))
        if op == "lista":
            return trello_lista(str(acao.get("nome", "")))
        return trello_resumo(str(acao.get("quando", "hoje")))
    except urllib.error.HTTPError as e:
        return False, f"O Trello recusou o pedido (erro {e.code})."
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui falar com o Trello: {_motivo(e)}"


_REUNIAO_GRAVADOR = [None]
_ATA_PENDENTE = [None]  # (ata, trechos) esperando o nome do cliente no chat
_REUNIAO_ATA = [None]          # (ata, caminho_pdf) esperando aprovacao p/ Trello


def reuniao_alternar():
    """Ctrl+Alt+R: comeca a gravar ou encerra (ata + Trello), sem precisar de voz."""
    op = "encerrar" if _REUNIAO_GRAVADOR[0] is not None else "iniciar"
    ok, msg = reuniao_acao({"op": op})
    registrar_chat("jarvis", msg, "reuniao")
    falar(msg)


def ata_trello_acao(acao: dict):
    """Heitor mandou a ata no chat pedindo os cards: le o arquivo, extrai tarefas e cria no Trello."""
    caminho = str(acao.get("caminho", "") or ARQUIVO_ATUAL[0] or "")
    if not caminho or not os.path.exists(caminho):
        return False, "Nao achei o arquivo da ata. Anexa ele no pop-up e pede de novo."
    texto = ""
    try:
        if caminho.lower().endswith(".pdf"):
            from pypdf import PdfReader
            texto = "\n".join((p.extract_text() or "") for p in PdfReader(caminho).pages)
        else:
            texto = open(caminho, encoding="utf-8", errors="ignore").read()
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui ler a ata: {_motivo(e)}"
    if not texto.strip():
        return False, "A ata veio sem texto legivel."
    ata = REUNIAO.montar_ata([], perguntar_longo, texto=texto[:12000], limite=_limite_ata())
    n = len(ata.get("tarefas", []))
    if not n:
        return True, "Li a ata, mas nao achei tarefa nenhuma para virar card."
    criados = REUNIAO.tarefas_para_trello(ata, lambda t, p, d: trello_criar(t, "", p, d), caminho)
    ok_n = sum(1 for c, _ in criados if c)
    return ok_n > 0, f"Criei {ok_n} de {n} cards no Trello a partir da ata."


_CTX_ATA = 8192


def _limite_ata() -> int:
    """Quanto da transcricao cabe no pedido: o Gemma no PC tem pouco contexto (num_ctx), a nuvem aguenta mais."""
    try:
        if cerebro_atual() == "local":
            return max(3000, (_CTX_ATA - 3200) * 3)
    except Exception:  # noqa: BLE001
        pass
    return 60000


def ata_definir_cliente(resposta: str) -> str:
    """Resposta a "qual e o nome do cliente?": regrava a ata com o cliente no nome do arquivo."""
    ata, trechos, md_ant, pdf_ant = _ATA_PENDENTE[0]
    _ATA_PENDENTE[0] = None
    nome = re.sub(r"^\s*(o\s+)?(nome\s+do\s+)?cliente\s+(e|é|eh|se chama)\s+", "", resposta.strip(), flags=re.I).strip(" .!")
    if not nome or re.fullmatch(r"(nenhum|sem cliente|nao sei|não sei|pula|deixa)", nome, re.I):
        return f"Beleza, a ata ficou sem cliente: {pdf_ant}"
    ata["cliente"] = nome[:1].upper() + nome[1:]
    md, pdf = REUNIAO.salvar_ata(ata, trechos)
    for antigo, novo in ((md_ant, md), (pdf_ant, pdf)):   # a versao sem cliente (feita por nos agora ha pouco) sai
        try:
            if antigo != novo and os.path.exists(antigo):
                os.remove(antigo)
        except OSError:
            pass
    _REUNIAO_ATA[0] = (ata, pdf)
    _ponte_enfileirar("ata", str(ata.get("titulo", "Ata de reuniao")),
                      {"cliente": ata.get("cliente", ""), "pdf": pdf, "md": md,
                       "data": ata.get("data", ""), "duracao": ata.get("duracao", ""),
                       "tarefas": ata.get("tarefas", [])})
    return (f"Ata do cliente {ata['cliente']} salva em Downloads: {pdf}. "
            "Quando quiser os cards, me pede para criar no Trello.")


def reuniao_acao(acao: dict):
    if REUNIAO is None:
        return False, "O modulo de reuniao nao esta disponivel."
    op = acao.get("op", "iniciar")
    try:
        if op == "iniciar":
            if _REUNIAO_GRAVADOR[0] is not None:
                return True, "Ja estou gravando a reuniao."
            g = REUNIAO.Gravador()
            erro = g.iniciar()
            _REUNIAO_GRAVADOR[0] = g
            _ui("resposta", "Reuniao|||Gravando (microfone + som do sistema). Avise quem esta na call que esta sendo gravado.|||reuniao")
            if erro:
                return True, ("Gravando so o seu microfone: nao consegui capturar o som do sistema. "
                              "E avisa a galera da call que esta gravando, por causa da LGPD.")
            return True, "Gravando a reuniao. Avisa a galera da call que esta sendo gravado, por causa da LGPD. Quando acabar, fala: encerra a reuniao."
        if op == "encerrar":
            g = _REUNIAO_GRAVADOR[0]
            if g is None:
                return False, "Nao estou gravando nenhuma reuniao."
            _REUNIAO_GRAVADOR[0] = None
            mic, sistema = g.parar()
            _ui("pensando", "Transcrevendo a reuniao e montando a ata...")
            trechos = REUNIAO.transcrever(mic, sistema)
            if not trechos:
                return False, "Nao ouvi nada na gravacao, entao nao montei ata."
            ata = REUNIAO.montar_ata(trechos, perguntar_longo, limite=_limite_ata())
            ata["data"] = time.strftime("%d/%m/%Y %H:%M")
            dur = g.duracao() if hasattr(g, "duracao") else max(0, time.time() - getattr(g, "inicio", time.time()))
            ata["duracao"] = f"{int(dur // 60)}min {int(dur % 60)}s"
            # salva ja (sem cliente): a ata nunca mais se perde se ninguem responder a pergunta do cliente
            md, pdf = REUNIAO.salvar_ata(ata, trechos)
            _ATA_PENDENTE[0] = (ata, trechos, md, pdf)
            _REUNIAO_ATA[0] = (ata, pdf)
            n = len(ata.get("tarefas", []))
            pergunta = (f"Ata pronta e salva em Downloads, com {n} tarefa(s). Qual e o nome do cliente? "
                        "Responde no chat ou fala: Jarvis, o cliente e tal.")
            registrar_chat("jarvis", pergunta, "reuniao")
            if ABRIR_CHAT[0]:
                ABRIR_CHAT[0]()
            return True, pergunta
        if op == "entrar":
            link = str(acao.get("link", ""))
            if not link:
                try:
                    from PySide6.QtWidgets import QApplication
                    clip = QApplication.clipboard().text()
                    m = re.search(r"https?://\S+", clip or "")
                    link = m.group(0) if m else ""
                except Exception:  # noqa: BLE001
                    pass
            ok, msg = REUNIAO.entrar_call(link)
            if ok:
                return True, "Mandei o robo para a call. Aceita ele na sala de espera que ele grava e monta a ata no fim."
            return False, msg
        if op == "trello":
            if not _REUNIAO_ATA[0]:
                return False, "Nao tenho nenhuma ata esperando. Grava uma reuniao primeiro."
            ata, pdf = _REUNIAO_ATA[0]
            if not ata.get("tarefas"):
                return True, "A ultima ata nao tinha tarefas, entao nao criei cartao nenhum."
            criados = REUNIAO.tarefas_para_trello(
                ata, lambda t, p, d: trello_criar(t, "", p, d), pdf)
            _REUNIAO_ATA[0] = None
            ok = sum(1 for c, _ in criados if c)
            return ok > 0, f"Criei {ok} de {len(criados)} cartoes no Trello, com a ata citada na descricao."
        return False, "Nao entendi o que fazer com a reuniao."
    except Exception as e:  # noqa: BLE001
        return False, f"Deu erro na reuniao: {_motivo(e)}"


def _copiar_texto(texto: str) -> bool:
    """Area de transferencia do Windows direto (funciona de qualquer thread)."""
    try:
        import ctypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        k.GlobalAlloc.restype = ctypes.c_void_p
        k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        k.GlobalUnlock.argtypes = [ctypes.c_void_p]
        k.GlobalLock.restype = ctypes.c_void_p
        k.GlobalLock.argtypes = [ctypes.c_void_p]
        u.SetClipboardData.restype = ctypes.c_void_p
        u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        dados = (texto + "\0").encode("utf-16-le")
        for _ in range(10):  # outro app pode estar segurando a area de transferencia
            if u.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            return False
        try:
            u.EmptyClipboard()
            h = k.GlobalAlloc(0x0002, len(dados))
            p = k.GlobalLock(h)
            ctypes.memmove(p, dados, len(dados))
            k.GlobalUnlock(h)
            return bool(u.SetClipboardData(13, h))  # CF_UNICODETEXT
        finally:
            u.CloseClipboard()
    except Exception:  # noqa: BLE001
        return False


_JANELA_ALVO = [0]   # onde o cursor de texto estava antes do OCR (para colar la depois)


def lembrar_janela() -> None:
    """Guarda a janela em foco agora, se nao for o proprio Jarvis (ilha, recorte, chat)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = wintypes.HWND
        h = u.GetForegroundWindow()
        if not h:
            return
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):   # area de trabalho / barra: nao tem onde colar
            _JANELA_ALVO[0] = 0
            return
        _JANELA_ALVO[0] = h
    except Exception:  # noqa: BLE001
        pass


def colar_na_janela() -> bool:
    """Volta para a janela guardada e aperta Ctrl+V. False quando nao ha onde colar (ou o ajuste esta desligado)."""
    h = _JANELA_ALVO[0]
    _JANELA_ALVO[0] = 0
    if not h or sys.platform != "win32" or _config().get("ocr_colar", True) is False:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.IsWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.IsIconic.argtypes = [wintypes.HWND]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        if not u.IsWindow(h):
            return False
        if u.IsIconic(h):
            u.ShowWindow(h, 9)                          # SW_RESTORE
        u.keybd_event(0x12, 0, 0, 0)                     # Alt solto: o Windows deixa trocar o foco
        u.keybd_event(0x12, 0, 2, 0)
        u.SetForegroundWindow(h)
        time.sleep(0.25)
        u.GetForegroundWindow.restype = wintypes.HWND
        if u.GetForegroundWindow() != h:
            return False
        import jarvis_teclas
        return jarvis_teclas.apertar("ctrl+v")
    except Exception as e:  # noqa: BLE001
        print("[ocr] nao consegui colar:", str(e)[:100])
        return False


def ocr_acao(acao: dict):
    try:
        import jarvis_ocr as OCR
    except Exception as e:  # noqa: BLE001
        return False, f"OCR indisponivel: {_motivo(e)}"
    if acao.get("op") == "arquivo":
        caminho = ARQUIVO_ATUAL[0]
        if not caminho:
            return False, "Solta uma imagem na ilha primeiro, ai eu leio ela."
        texto = OCR.ocr_imagem(caminho)
    else:
        lembrar_janela()
        _ui("pensando", "Lendo a tela...")
        texto = OCR.ocr_tela()
    if not texto:
        return False, "Nao achei texto legivel ai. Confere se o OCR do Windows tem o portugues instalado."
    copiado = ""
    if _copiar_texto(texto):
        copiado = " Ja colei onde voce estava." if colar_na_janela() else " Ja copiei, e so colar onde quiser."
    _ui("resposta", f"Texto lido|||{texto[:1500]}|||OCR")
    return True, f"Li {len(texto.split())} palavras.{copiado}"


def shelf_acao(acao: dict):
    caminho = ARQUIVO_ATUAL[0]
    if not caminho:
        return False, "Solta o arquivo na ilha primeiro, ai eu converto ele."
    try:
        import jarvis_shelf as SHELF
    except Exception as e:  # noqa: BLE001
        return False, f"Conversao indisponivel: {_motivo(e)}"
    ok, resultado = SHELF.converter(caminho, str(acao.get("formato", "pdf")))
    if not ok:
        return False, resultado
    ARQUIVO_ATUAL[0] = resultado
    _ui("resposta", f"Convertido|||{resultado}|||Shelf")
    return True, f"Pronto: {os.path.basename(resultado)}, do lado do original."


def _separar_cartao(resto: str):
    """'revisar carrossel na lista A fazer para sexta' -> (titulo, lista, prazo)."""
    prazo = ""
    for m in reversed(list(re.finditer(r"(?i)\b(?:para|pra|ate|com prazo(?: para| de)?|prazo(?: para| de)?)\s+", resto))):
        if parse_prazo(resto[m.end():]) is not None:
            prazo, resto = resto[m.end():].strip(), resto[: m.start()]
            break
    lista = ""
    m = re.search(r"(?i)\b(?:na|no|em)\s+(?:a\s+)?(?:lista|coluna)\s+(.+)$", resto)
    if m:
        lista, resto = m.group(1).strip(), resto[: m.start()]
    return resto.strip(" \"'“”.,"), lista.strip(" \"'“”.,"), prazo


_FRASES_DIA = [
    "Feito é melhor que perfeito; começa pelo menor passo.",
    "Uma coisa de cada vez, e a primeira já está valendo.",
    "Disciplina é lembrar do que você quer mais do que do que você quer agora.",
    "Hoje não precisa ser incrível, só precisa ser um pouco melhor que ontem.",
    "Quem planeja a manhã ganha o dia.",
    "Pequenos hábitos, repetidos, viram grandes resultados.",
    "Descansar também faz parte do plano.",
    "O que der para fazer em dois minutos, faz agora.",
    "Foco no que dá para controlar; o resto a gente contorna.",
    "Começar é metade do caminho.",
    "Bebe água, respira fundo e vai.",
    "Consistência vence talento que não aparece.",
    "Seja gentil com você: o progresso não é uma linha reta.",
    "Uma tarefa importante resolvida já salva o dia.",
    "Menos abas abertas, mais coisas fechadas.",
    "O seu futuro agradece cada escolha boa de hoje.",
    "Coragem é fazer mesmo com um pouco de medo.",
    "Termine o dia com uma coisa a menos na cabeça.",
    "Tudo fica mais leve quando vira lista.",
    "Ninguém faz tudo; faça o que importa.",
]


def frase_do_dia() -> str:
    return _FRASES_DIA[time.localtime().tm_yday % len(_FRASES_DIA)]


def _cotacoes() -> str:
    """Dolar e Bitcoin em reais (AwesomeAPI, gratis, sem chave)."""
    try:
        req = urllib.request.Request("https://economia.awesomeapi.com.br/json/last/USD-BRL,BTC-BRL", headers={"User-Agent": "Jarvis"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r)
        usd = float(d["USDBRL"]["bid"])
        btc = float(d["BTCBRL"]["bid"])
        var = float(d["USDBRL"].get("pctChange", 0) or 0)
        tend = " em alta" if var > 0.3 else " em queda" if var < -0.3 else ""
        btc_txt = f"{btc / 1000:.0f} mil reais" if btc < 1_000_000 else f"{btc / 1_000_000:.2f} milhões de reais".replace(".", ",")
        return f"O dólar está a {usd:.2f}{tend}".replace(".", ",") + f", e o Bitcoin a {btc_txt}."
    except Exception:  # noqa: BLE001
        return ""


def _emails_novos() -> str:
    if not gmail_conectado():
        return ""
    try:
        lista, total = _gmail_buscar(_gmail_nao_lidos(), 2)
    except Exception:  # noqa: BLE001
        return ""
    if not total:
        return "Nenhum e-mail novo."
    um = lista[0] if lista else None
    txt = f"Você tem {total} e-mail{'s' if total > 1 else ''} não lido{'s' if total > 1 else ''}"
    return txt + (f"; o mais recente é de {um['de']}: {um['assunto']}." if um else ".")


def _saude_pc_curta() -> str:
    partes, alerta = [], False
    ram = _ram_pct()
    if ram:
        partes.append(f"memória em {ram:.0f}%")
        alerta |= ram > 85
    try:
        import shutil
        livre = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        gb = livre.free / 1024 ** 3
        partes.append(f"{gb:.0f} GB livres no disco")
        alerta |= livre.free / livre.total < 0.1
    except Exception:  # noqa: BLE001
        pass
    try:
        import ctypes

        class _P(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("pct", ctypes.c_byte), ("r", ctypes.c_byte),
                        ("vida", ctypes.c_ulong), ("total", ctypes.c_ulong)]
        st = _P()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)) and 0 <= st.pct <= 100 and st.flag != -128:
            partes.append(f"bateria em {st.pct}%" + (" na tomada" if st.ac == 1 else ""))
            alerta |= st.ac == 0 and st.pct < 25
    except Exception:  # noqa: BLE001
        pass
    if not partes:
        return ""
    return ("Atenção no PC: " if alerta else "PC tranquilo: ") + ", ".join(partes) + "."


_MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
          "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}


def contagem_criar(nome: str, dia: int, mes: int, ano: int = 0) -> str:
    hoje = dt.date.today()
    try:
        alvo = dt.date(ano or hoje.year, mes, dia)
        if not ano and alvo < hoje:
            alvo = dt.date(hoje.year + 1, mes, dia)
    except ValueError:
        return "Essa data não existe."
    cfg = _config()
    lista = [c for c in (cfg.get("contagens") or []) if _sem_acento(c.get("nome", "")) != _sem_acento(nome)][:19]
    lista.append({"nome": nome.strip(), "data": alvo.isoformat()})
    cfg["contagens"] = lista
    _salvar_config(cfg)
    return f"Combinado. Faltam {(alvo - hoje).days} dias para {nome.strip()}; eu falo no bom dia."


def _contagens_txt() -> str:
    hoje = dt.date.today()
    out, manter = [], []
    for c in _config().get("contagens") or []:
        try:
            d = (dt.date.fromisoformat(c["data"]) - hoje).days
        except (KeyError, ValueError):
            continue
        if d < 0:
            continue
        manter.append(c)
        out.append(f"é hoje: {c['nome']}!" if d == 0 else f"amanhã é {c['nome']}" if d == 1 else f"faltam {d} dias para {c['nome']}")
    return ("E " + "; ".join(out[:3]) + ".") if out else ""


def _habitos_txt() -> str:
    if HAB is None:
        return ""
    try:
        sn = HAB.snapshot()
        meta = sn["agua"]["meta"]
        hoje_lemb = [l for l in sn.get("lembretes", []) if l.get("recorrente") or l.get("data") == dt.date.today().isoformat()]
        rem = [l for l in hoje_lemb if l.get("remedio")]
        txt = f"Meta de água: {meta / 1000:g} litros".replace(".", ",")
        if rem:
            txt += f"; e {len(rem)} lembrete{'s' if len(rem) > 1 else ''} de remédio hoje"
        elif hoje_lemb:
            txt += f"; e {len(hoje_lemb)} lembrete{'s' if len(hoje_lemb) > 1 else ''} hoje"
        return txt + "."
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------ placar de futebol ao vivo (placar publico da ESPN, sem chave)
_LIGAS = ["bra.1", "bra.2", "bra.copa_do_brazil", "conmebol.libertadores", "conmebol.sudamericana", "uefa.champions",
          "eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "fifa.world", "fifa.cwc"]
_SEGUINDO = {}      # time -> {"placar": "1x0", "ate": epoch}


def _jogos_hoje():
    from concurrent.futures import ThreadPoolExecutor

    def liga(cod):
        try:
            req = urllib.request.Request(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{cod}/scoreboard?lang=pt&region=br",
                                         headers={"User-Agent": "Jarvis"})
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.load(r)
            nome_liga = ((d.get("leagues") or [{}])[0].get("name")) or cod
            saida = []
            for ev in d.get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                lados = comp.get("competitors") or []
                casa = next((c for c in lados if c.get("homeAway") == "home"), lados[0] if lados else {})
                fora = next((c for c in lados if c.get("homeAway") == "away"), lados[-1] if lados else {})
                st = (ev.get("status") or comp.get("status") or {}).get("type", {})
                saida.append({"liga": nome_liga, "casa": casa.get("team", {}).get("shortDisplayName") or casa.get("team", {}).get("displayName", ""),
                              "fora": fora.get("team", {}).get("shortDisplayName") or fora.get("team", {}).get("displayName", ""),
                              "gc": casa.get("score", ""), "gf": fora.get("score", ""), "estado": st.get("state", ""),
                              "detalhe": st.get("shortDetail") or st.get("detail", ""), "data": ev.get("date", "")})
            return saida
        except Exception:  # noqa: BLE001
            return []
    with ThreadPoolExecutor(max_workers=6) as ex:
        return [j for lista in ex.map(liga, _LIGAS) for j in lista]


def _frase_jogo(j) -> str:
    if j["estado"] == "pre":
        try:
            hora = dt.datetime.fromisoformat(j["data"].replace("Z", "+00:00")).astimezone().strftime("%H:%M")
        except ValueError:
            hora = j["detalhe"]
        return f"{j['casa']} e {j['fora']} jogam hoje às {hora}, pela {j['liga']}."
    placar = f"{j['casa']} {j['gc']} x {j['gf']} {j['fora']}"
    if j["estado"] == "post":
        return f"Terminou: {placar}."
    return f"Agora: {placar}, {j['detalhe']}."


def placar_futebol(time_nome: str = "", seguir: bool = False):
    jogos = _jogos_hoje()
    if not jogos:
        return False, "Não consegui ver os jogos agora."
    if time_nome:
        alvo = _sem_acento(time_nome)
        achados = [j for j in jogos if alvo in _sem_acento(j["casa"]) or alvo in _sem_acento(j["fora"])
                   or _sem_acento(j["casa"]) in alvo or _sem_acento(j["fora"]) in alvo]
        if not achados:
            return True, f"Não achei jogo do {time_nome} hoje."
        j = achados[0]
        if seguir and j["estado"] != "post":
            _SEGUINDO[alvo] = {"placar": f"{j['gc']}x{j['gf']}", "ate": time.time() + 4 * 3600, "nome": time_nome}
            if len(_SEGUINDO) == 1:
                threading.Thread(target=_vigiar_placar, daemon=True).start()
            return True, _frase_jogo(j) + " Te aviso a cada gol."
        return True, _frase_jogo(j)
    ao_vivo = [j for j in jogos if j["estado"] == "in"]
    lista = ao_vivo or [j for j in jogos if j["estado"] == "pre"][:4]
    if not lista:
        return True, "Não tem jogo rolando agora nas ligas que eu acompanho."
    return True, " ".join(_frase_jogo(j) for j in lista[:4])


def _vigiar_placar() -> None:
    while _SEGUINDO:
        time.sleep(60)
        try:
            jogos = _jogos_hoje()
        except Exception:  # noqa: BLE001
            continue
        for alvo, info in list(_SEGUINDO.items()):
            j = next((x for x in jogos if alvo in _sem_acento(x["casa"]) or alvo in _sem_acento(x["fora"])), None)
            if j is None or time.time() > info["ate"]:
                _SEGUINDO.pop(alvo, None)
                continue
            agora = f"{j['gc']}x{j['gf']}"
            if agora != info["placar"]:
                info["placar"] = agora
                txt = f"Gol! {j['casa']} {j['gc']} x {j['gf']} {j['fora']}."
                _ui("resposta", f"Gol!|||{j['casa']} {j['gc']} x {j['gf']} {j['fora']} · {j['detalhe']}|||Futebol")
                falar(txt)
            if j["estado"] == "post":
                _ui("resposta", f"Fim de jogo|||{j['casa']} {j['gc']} x {j['gf']} {j['fora']}|||Futebol")
                falar(f"Fim de jogo: {j['casa']} {j['gc']} a {j['gf']} {j['fora']}.")
                _SEGUINDO.pop(alvo, None)


def resumo_dia():
    """Bom dia do Jarvis: clima, compromissos de hoje, noticias de tecnologia e de jogos (buscados em paralelo)."""
    from concurrent.futures import ThreadPoolExecutor

    h = time.localtime().tm_hour
    periodo = "Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite"
    tem_agenda = agenda_conectada()
    with ThreadPoolExecutor(max_workers=4) as ex:
        f_clima = ex.submit(_consultar_clima)
        f_agenda = ex.submit(falar_agenda, "hoje") if tem_agenda else None
        f_tech = ex.submit(_buscar_manchetes, "tecnologia", 3)
        f_jogos = ex.submit(_buscar_manchetes, "jogos", 3)
        f_todo = ex.submit(todoist_acao, {"op": "ver", "quando": "hoje"}) if _todoist_conectado() else None
        f_mail = ex.submit(_emails_novos)
        f_cot = ex.submit(_cotacoes)
        # ja cumprimenta enquanto as buscas rodam (nao fica mudo esperando a internet)
        falar(f"{periodo}, {NOME}! Bora ver como tá o dia." if _tom() == "amigo" else f"{periodo}, {NOME}.")
        try:
            ok_c, clima, cartao_clima = f_clima.result(timeout=40)
        except Exception:  # noqa: BLE001
            ok_c, clima, cartao_clima = False, "", None
        try:
            ok_a, agenda = f_agenda.result(timeout=40) if f_agenda else (False, "")
        except Exception:  # noqa: BLE001
            ok_a, agenda = False, ""
        try:
            tech, _ = f_tech.result(timeout=40)
        except Exception:  # noqa: BLE001
            tech = []
        try:
            jogos, _ = f_jogos.result(timeout=40)
        except Exception:  # noqa: BLE001
            jogos = []
    partes = []
    if ok_c:
        mostrar_clima(cartao_clima)       # o cartao aparece na ilha enquanto ele fala do tempo
    partes.append(clima if ok_c or clima == SEM_CIDADE else "Nao consegui consultar o clima agora.")
    if tem_agenda:
        partes.append(agenda if ok_a else "Nao consegui ler a sua agenda agora.")
    else:
        partes.append("Sua agenda ainda nao esta conectada.")
    if f_todo:
        try:
            ok_td, txt_td = f_todo.result(timeout=20)
            if ok_td and txt_td:
                partes.append(txt_td)
        except Exception:  # noqa: BLE001
            pass
    extras = {}
    for nome_f, fut in (("mail", f_mail), ("cot", f_cot)):
        try:
            extras[nome_f] = fut.result(timeout=20) or ""
        except Exception:  # noqa: BLE001
            extras[nome_f] = ""
    for x in (extras["mail"], extras["cot"], _saude_pc_curta(), _habitos_txt(), _contagens_txt()):
        if x:
            partes.append(x)
    if tech:
        partes.append("No mundo da tecnologia: " + " ".join(t.rstrip(".") + "." for t, _ in tech))
    if jogos:
        partes.append("E nos games: " + " ".join(t.rstrip(".") + "." for t, _ in jogos))
    if not tech and not jogos:
        partes.append("Nao consegui buscar as noticias agora.")
    frase = frase_do_dia()
    partes.append("Frase do dia: " + frase)
    try:     # painel final na ilha: o resumo em poucas linhas
        linhas = [x for x in (clima.split(".")[0] if ok_c else "", extras["cot"], extras["mail"], _contagens_txt()) if x]
        _ui("resposta", f"{periodo}, {NOME}|||" + " · ".join(l.rstrip(".") for l in linhas[:3]) + f"|||Seu dia")
    except Exception:  # noqa: BLE001
        pass
    return True, " ".join(partes)


# ------------------------------------------------ Todoist (token pessoal; API v1)
_RE_TODOIST = re.compile(r"\b(todoist|tudoist|todois|todoiste|to do ist|to-do-ist|todo ist)\b")
_RE_PRAZO = re.compile(r"\b(depois de amanha|amanha|hoje|segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:[- ]feira)?"
                       r"(?:\s+(?:de|da|a)\s+(?:manha|tarde|noite))?(?:\s+as\s+(\d{1,2})(?::(\d{2}))?\s*(?:h|horas?)?)?")


def _todoist_token(forcar: bool = False) -> str:
    """Token do Todoist. Do "Conectar com Todoist" (vence em 1 h): renova sozinho em jarvis_todoist."""
    try:
        import jarvis_todoist
        return jarvis_todoist.forcar_renovacao() if forcar else jarvis_todoist.token_valido()
    except ImportError:
        return str(_config().get("todoist_token", "")).strip()


def _todoist(metodo: str, caminho: str, corpo=None, **params):
    url = "https://api.todoist.com/api/v1" + caminho
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    for tentativa in (0, 1):
        token = _todoist_token(forcar=tentativa == 1)
        req = urllib.request.Request(url, data=dados, method=metodo, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "Jarvis/24"})
        try:
            with urllib.request.urlopen(req, timeout=14) as r:
                txt = r.read().decode("utf-8")
            return json.loads(txt) if txt.strip() else {}
        except urllib.error.HTTPError as e:
            if e.code != 401 or tentativa == 1 or not _config().get("todoist_refresh"):
                raise                                    # 401 com acesso renovavel: renova e tenta mais uma vez


def _todoist_tarefas(filtro: str) -> list:
    out, cursor = [], None
    for _ in range(4):
        d = _todoist("GET", "/tasks/filter", query=filtro, cursor=cursor, limit=100)
        out += d.get("results", []) if isinstance(d, dict) else (d or [])
        cursor = d.get("next_cursor") if isinstance(d, dict) else None
        if not cursor:
            break
    return out


def conectar_todoist() -> None:
    """jarvis --conectar-todoist : cola o token da API (ver, criar e concluir) OU o link iCal (so ver)."""
    print("\n== Conectar o Todoist ==")
    print("Cole UM destes (Todoist > Configuracoes > Integracoes):")
    print("  - Desenvolvedor > 'Token da API'  (o Jarvis vê, cria e conclui tarefas)")
    print("  - Calendario > link iCal           (o Jarvis so le o que tem data)")
    valor = input("Token ou link: ").strip().strip("\"'")
    if not valor:
        print("Nada colado. Rode de novo.")
        return
    cfg = _config()
    if valor.startswith("https://") and "ical" in valor:
        cfg["todoist_ics"] = valor
        _salvar_config(cfg)
        ok, ev = obter_eventos(7, valor)
        print(f"Salvei o link. Encontrei {len(ev)} tarefa(s) com data nos proximos 7 dias." if ok else f"Salvei, mas o teste falhou: {ev}")
        return
    cfg["todoist_token"] = valor
    _salvar_config(cfg)
    try:
        n = len(_todoist_tarefas("today | overdue"))
    except urllib.error.HTTPError as e:
        cfg.pop("todoist_token", None)
        _salvar_config(cfg)
        print(f"O Todoist recusou (erro {e.code}). Confira se copiou o token inteiro e tente de novo.")
        return
    except Exception as e:  # noqa: BLE001
        print("Nao consegui falar com o Todoist:", str(e)[:100])
        return
    print(f"Conectado. Voce tem {n} tarefa(s) para hoje ou atrasada(s).")


def _todoist_conectado() -> bool:
    c = _config()
    return bool(str(c.get("todoist_token", "")).strip() or str(c.get("todoist_ics", "")).strip())


def _todoist_ver_ics(quando: str):
    """So leitura, pelo link iCal: tarefas com data de hoje, amanha ou dos proximos dias."""
    import datetime as dt
    ok, ev = obter_eventos(8, str(_config().get("todoist_ics", "")))
    if not ok:
        return False, ev
    hoje = dt.datetime.now().astimezone().date()
    if quando == "amanha":
        alvo = [e for e in ev if e["inicio"].date() == hoje + dt.timedelta(days=1)]
        intro, vazio = "Amanhã você tem {n} tarefa{s} no Todoist:", "Nada marcado para amanhã no Todoist."
    elif quando == "semana":
        alvo = ev
        intro, vazio = "Nos próximos dias você tem {n} tarefa{s} no Todoist:", "Nada marcado para os próximos dias no Todoist."
    else:
        alvo = [e for e in ev if e["inicio"].date() <= hoje]
        intro, vazio = "Você tem {n} tarefa{s} para hoje no Todoist:", "Nenhuma tarefa para hoje no Todoist."
    return True, _todoist_lista_falada([{"content": e["titulo"]} for e in alvo], vazio, intro)


def _todoist_extrair(fala: str):
    """Da frase falada tira (titulo, prazo). Ex.: 'adiciona no todoist comprar leite amanha as 15' -> ('comprar leite', 'amanha 15:00')."""
    tn = _sem_acento(fala)
    resto, prazo = fala, ""
    m = _RE_PRAZO.search(tn)
    if m and len(tn) == len(fala):
        prazo = fala[m.start(1):m.end(1)] + ("-feira" if m.group(0)[len(m.group(1)):].startswith(("-feira", " feira")) else "")
        if m.group(2):
            prazo += f" {int(m.group(2)):02d}:{m.group(3) or '00'}"
        resto = fala[:m.start()] + " " + fala[m.end():]
    resto = re.sub(r"(?i)\b(?:n[oa]s?|d[oa]s?|pr[oa]|para|em|ao)?\s*(?:meu\s+|minha\s+)?(?:to-?\s?do-?\s?ist|todoist|tudoist|todois|todoiste|todo ist)\b", " ", resto)
    resto = re.sub(r"(?i)^\s*(?:jarvis[, ]*)?(?:(?:pode|podia|quero|preciso|vou|gostaria de|queria)\s+(?:de\s+)?)?"
                   r"(?:criar|cria|crie|adicionar|adiciona|adicione|anotar|anota|anote|colocar|coloca|poe|bota|botar|add)\s+"
                   r"(?:(?:uma?|a|o)\s+)?(?:nova\s+)?(?:tarefa|task|lembrete)?\s*(?:chamad[ao]|com o nome(?: de)?|de nome|:|de|para|pra|que)?\s*", "", resto)
    return re.sub(r"\s+", " ", resto).strip(" .,:;-"), prazo


def _todoist_lista_falada(tarefas: list, vazio: str, intro: str) -> str:
    if not tarefas:
        return vazio
    nomes = [str(t.get("content", "")).strip().rstrip(".") for t in tarefas[:6]]
    resto = len(tarefas) - len(nomes)
    corpo = ", ".join(nomes[:-1]) + " e " + nomes[-1] if len(nomes) > 1 else nomes[0]
    return f"{intro.format(n=len(tarefas), s='' if len(tarefas) == 1 else 's')} {corpo}." + (f" E mais {resto}." if resto > 0 else "")


_RE_TD_SIMPLES = re.compile(
    r"^\s*(?:jarvis[, ]*)?(?:"
    r"(?:adicion\w+|anot\w+|colo[cq]\w+|bot\w+|poe|inclu\w+|cri\w+)\s+(?:isso\s+|a\s+tarefa\s+)?(?:n[ao]|a|o)\s+(?:minha\s+|meu\s+)?(?:lista|todoist)\s+(?P<a>.+)"
    r"|(?:adicion\w+|anot\w+|colo[cq]\w+|inclu\w+)\s+(?:a\s+tarefa\s+)?(?P<b>.+?\s+(?:para|pra|pro|p/)\s+(?:hoje|amanha|depois de amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo).*)"
    r"|(?:fazer|fazê-?lo|fa[cç]a)\s+(?P<c>.+?\s+(?:para|pra|pro)\s+(?:hoje|amanha|depois de amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo).*)"
    r")\s*$")
_RE_URGENTE = re.compile(r"(?i)[\s,.-]*\b(urgent\w*|urgencia|prioridade (?:maxima|alta)|com pressa)\b[\s.!]*")


def _todoist_simples(fala: str, t: str):
    """Comandos curtos sem a palavra Todoist: 'adicionar na minha lista X para amanha', 'adicionar X para hoje',
    'fazer X para hoje urgente'. Devolve a acao ou None."""
    if _sem_acento(fala) != t and len(_sem_acento(fala)) != len(fala):
        pass
    m = _RE_TD_SIMPLES.match(_sem_acento(fala).strip())
    if not m:
        return None
    # recorta o mesmo trecho no texto original (com acento), pois _sem_acento preserva o tamanho
    ini = m.start(m.lastgroup)
    resto = fala.strip()[ini:] if len(_sem_acento(fala).strip()) == len(fala.strip()) else m.group(m.lastgroup)
    urgente = bool(_RE_URGENTE.search(resto))
    resto = _RE_URGENTE.sub(" ", resto).strip(" .,:;-")
    if m.lastgroup == "a":
        titulo, prazo = _todoist_extrair(resto)
        # "adicionar na minha lista X": _todoist_extrair tira o verbo, aqui o resto ja vem so com a tarefa
    else:
        titulo, prazo = _todoist_extrair(resto)
        # tira o "para/pra" que sobrou antes do prazo
    titulo = re.sub(r"(?i)\s+(?:para|pra|pro|p/|d[eoa]|at[eé]|em|no|na)\s*$", "", titulo).strip(" .,:;-")
    if not titulo:
        return None
    return {"tipo": "todoist", "op": "criar", "titulo": titulo, "prazo": prazo, "urgente": urgente}


def _td_naive(bruto: str):
    """due.date do Todoist -> datetime local sem fuso (ou None se for so data)."""
    if "T" not in bruto:
        return None
    d = dt.datetime.fromisoformat(bruto.replace("Z", "+00:00"))
    if d.tzinfo:
        d = d.astimezone().replace(tzinfo=None)
    return d


def _td_lemb_pendentes(todas: bool = False) -> list:
    """Tarefas do Todoist que tem horario. todas=False: atrasadas e de hoje; True: tambem os proximos dias."""
    tarefas = _todoist_tarefas("overdue | today | next 30 days" if todas else "overdue | today")
    out = []
    for t in tarefas:
        due = t.get("due") or {}
        try:
            q = _td_naive(str(due.get("date") or ""))
        except ValueError:
            q = None
        if not q:
            continue
        nome = str(t.get("content", "")).strip()
        etiquetas = [str(x).lower() for x in (t.get("labels") or [])]
        out.append({"id": t.get("id"), "nome": nome, "quando": q.isoformat(), "hora": q.strftime("%H:%M"),
                    "recorrente": bool(due.get("is_recurring")), "priority": t.get("priority"),
                    # criado pelo Jarvis (so estes viram alarme). "remedio" sem "jarvis": lembrete de remedio de versao antiga
                    "do_jarvis": "jarvis" in etiquetas or "remedio" in etiquetas,
                    "remedio": ("remedio" in etiquetas)
                               or bool(re.search(r"(?i)\b(rem[eé]dio|comprimido|vitamina|medicamento|p[ií]lula|insulina|suplemento|antibi[oó]tico)\b", nome))})
    return out


def _td_ligar_habitos() -> None:
    if HAB is None:
        return
    HAB._TD.update(
        ativo=lambda: bool(str(_config().get("todoist_token", "")).strip()),
        criar=lambda corpo: _todoist("POST", "/tasks", corpo),
        pendentes=_td_lemb_pendentes,
        apagar=lambda i: _todoist("DELETE", f"/tasks/{i}"),
        concluir=todoist_concluir_id)


def todoist_painel() -> dict:
    """Para a ilha: tarefas atrasadas, de hoje e dos proximos 7 dias."""
    cfg = _config()
    token = str(cfg.get("todoist_token", "")).strip()
    if not token and not str(cfg.get("todoist_ics", "")).strip():
        return {"conectado": False, "tarefas": []}
    hoje = dt.datetime.now().astimezone().date()
    itens = []
    if token:
        for t in _todoist_tarefas("overdue | today | next 7 days"):
            due = t.get("due") or {}
            bruto = str(due.get("date") or "")
            try:
                d = dt.datetime.fromisoformat(bruto.replace("Z", "+00:00"))
                tem_hora = "T" in bruto
                dia = d.astimezone().date() if (tem_hora and d.tzinfo) else d.date()
                quando = d.astimezone() if (tem_hora and d.tzinfo) else d
            except ValueError:
                dia, tem_hora, quando = hoje, False, None
            itens.append({"id": t.get("id"), "nome": str(t.get("content", "")).strip(), "dia": dia.isoformat(),
                          "hora": quando.strftime("%H:%M") if (quando and tem_hora) else "", "prio": int(t.get("priority") or 1),
                          "rec": bool(due.get("is_recurring"))})
        somente_leitura = False
    else:
        ok, ev = obter_eventos(8, str(cfg.get("todoist_ics")))
        for e in (ev if ok else []):
            itens.append({"id": None, "nome": e["titulo"], "dia": e["inicio"].date().isoformat(),
                          "hora": e["inicio"].strftime("%H:%M") if not e.get("dia_inteiro") else "", "prio": 1})
        somente_leitura = True
    itens.sort(key=lambda x: (x["dia"], x["hora"] or "99:99", -x["prio"]))
    return {"conectado": True, "somente_leitura": somente_leitura, "hoje": hoje.isoformat(), "tarefas": itens[:30]}


def todoist_concluir_id(id_tarefa) -> bool:
    try:
        _todoist("POST", f"/tasks/{id_tarefa}/close")
        return True
    except Exception as e:  # noqa: BLE001
        print("Todoist: nao consegui concluir:", str(e)[:100])
        return False


def todoist_acao(acao: dict):
    if not _todoist_conectado():
        return False, "O Todoist ainda nao esta conectado. Rode jarvis --conectar-todoist."
    if not str(_config().get("todoist_token", "")).strip():      # so o link iCal: le, mas nao escreve
        if acao.get("op", "ver") in ("criar", "concluir"):
            return False, "Pelo link do calendário eu só consigo ler. Para criar e concluir tarefas preciso do token da API do Todoist."
        if str(acao.get("quando", "hoje")) == "atrasadas":
            return False, "Pelo link do calendário não vejo as atrasadas, só de hoje em diante."
        return _todoist_ver_ics(str(acao.get("quando", "hoje")))
    try:
        op = acao.get("op", "ver")
        if op == "criar":
            titulo, prazo = str(acao.get("titulo", "")).strip(), str(acao.get("prazo", "")).strip()
            if not titulo:
                return False, "Qual o titulo da tarefa?"
            corpo = {"content": titulo}
            if prazo:
                corpo.update({"due_string": prazo, "due_lang": "pt"})
            urgente = bool(acao.get("urgente"))
            if urgente:
                corpo["priority"] = 4                      # no Todoist 4 = P1 (vermelho, urgente)
            _todoist("POST", "/tasks", corpo)
            _ponte_enfileirar("tarefa", titulo, {"prazo": prazo, "urgente": urgente})
            return True, f"Anotado no Todoist{' como urgente' if urgente else ''}: {titulo}" + (f", para {prazo}." if prazo else ".")
        if op == "concluir":
            nome = _sem_acento(str(acao.get("nome", ""))).strip()
            if not nome:
                return False, "Qual tarefa eu concluo?"
            achadas = _todoist_tarefas(f"search: {nome}") or _todoist_tarefas("today | overdue")
            cand = [t for t in achadas if nome in _sem_acento(str(t.get("content", "")))]
            if not cand:
                import difflib
                cand = [t for t in achadas if difflib.SequenceMatcher(None, nome, _sem_acento(str(t.get("content", "")))).ratio() > 0.6]
            if not cand:
                return False, f"Nao achei uma tarefa parecida com {nome} no Todoist."
            t = min(cand, key=lambda x: len(str(x.get("content", ""))))
            _todoist("POST", f"/tasks/{t['id']}/close")
            return True, f"Concluída: {str(t.get('content', '')).strip()}."
        quando = str(acao.get("quando", "hoje"))
        if quando == "atrasadas":
            return True, _todoist_lista_falada(_todoist_tarefas("overdue"), "Nenhuma tarefa atrasada no Todoist.",
                                               "Você tem {n} tarefa{s} atrasada{s} no Todoist:")
        if quando == "amanha":
            return True, _todoist_lista_falada(_todoist_tarefas("tomorrow"), "Nada marcado para amanhã no Todoist.",
                                               "Amanhã você tem {n} tarefa{s} no Todoist:")
        if quando == "semana":
            return True, _todoist_lista_falada(_todoist_tarefas("7 days"), "Nada marcado para os próximos dias no Todoist.",
                                               "Nos próximos dias você tem {n} tarefa{s} no Todoist:")
        return True, _todoist_lista_falada(_todoist_tarefas("today | overdue"), "Nenhuma tarefa para hoje no Todoist.",
                                           "Você tem {n} tarefa{s} para hoje no Todoist:")
    except urllib.error.HTTPError as e:
        return False, f"O Todoist recusou o pedido (erro {e.code})."
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui falar com o Todoist: {_motivo(e)}"


_PALAVRA_OK = {"timer": "Timer ligado", "timer_cancelar": "Cancelado", "nota": "Anotado", "trocar_voz": "Voz trocada",
               "audio_trocar": "Áudio trocado", "letra_notch": "Pronto", "tocar_spotify": "Tocando", "tocar_deezer": "Deezer", "tocar_youtube": "Tocando",
               "abrir_app": "Abrindo", "memoria": "Guardado", "video": "Vídeo", "rotina": {"executar": "Rotina ligada", "criar": "Rotina salva", "apagar": "Apagada"}, "habito": {"agua_add": "Anotado", "agua_meta": "Meta salva", "agua_intervalo": "Lembrete de água", "foco_iniciar": "Foco ligado", "foco_parar": "Foco encerrado", "lembrete_criar": "Lembrete salvo", "lembrete_em": "Lembrete salvo", "lembrete_apagar": "Apagado", "tomei": "Confirmado"}, "abrir_site": "Abrindo", "gmail": {"enviar": "Enviado", "rascunho": "Rascunho pronto", "ajustar": "Rascunho ajustado", "descartar": "Descartado"}, "midia": "Feito", "claude_perm": "Feito",
               "trello": {"arquivo": "Enviado", "criar": "Anotado", "mover": "Movido", "concluir": "Concluída"}}


def aplicar_resultado(acao, ok, detalhe, texto_fala):
    """Decide o que o Jarvis fala depois de executar a acao."""
    tipo = acao.get("tipo") if isinstance(acao, dict) else ""
    if tipo == "varias":
        if not ok:
            _ui("humor", "triste")
            return detalhe        # a fala do cerebro diria que fez tudo; o detalhe conta o que falhou
        return (f"{texto_fala} {detalhe}" if detalhe else texto_fala).strip()
    if not ok:
        _ui("humor", "triste")
        return detalhe  # nunca dizer que fez quando nao conseguiu
    palavra = _PALAVRA_OK.get(tipo)
    if isinstance(palavra, dict):
        palavra = palavra.get(acao.get("op", ""))
    if palavra:
        ganhar_xp({"rotina": 10, "memoria": 0}.get(tipo, 3), tipo)
        _ui("ok", palavra)
        if tipo in ("timer", "nota") or (tipo in ("trello", "todoist") and acao.get("op") in ("criar", "concluir")):
            _ui("humor", "comemorando")
    if isinstance(acao, dict) and acao.get("tipo") in ACOES_COM_RESPOSTA and detalhe:
        return detalhe
    return texto_fala


# ------------------------------------------------------ Claude Code na ilha
def conectar_claude_code(remover: bool = False) -> None:
    """Liga (ou desliga) os hooks do Claude Code que mostram o trabalho e os pedidos de permissao na ilha."""
    arq = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
    hook = os.path.join(PASTA, "jarvis_hook.py").replace("\\", "/")
    py = sys.executable or ""
    if py.lower().endswith("pythonw.exe"):
        py = py[:-len("pythonw.exe")] + "python.exe"
    elif os.path.basename(py).lower() == "jarvis.exe":     # o hook do Claude Code usa o python.exe de sempre
        py = os.path.join(os.path.dirname(py), "python.exe")
    comando = f'"{py.replace(chr(92), "/")}" "{hook}"' if py and os.path.exists(py) else f'py -3.13 "{hook}"'
    # evento: (matcher, assincrono, timeout)
    eventos = {"UserPromptSubmit": (None, True, 10), "PreToolUse": ("*", True, 10), "PostToolUse": ("*", True, 10),
               "Stop": (None, True, 10), "SessionEnd": (None, True, 10), "PermissionRequest": ("*", False, 40)}
    print("\n== Claude Code na ilha ==")
    cfg = {}
    if os.path.exists(arq):
        try:
            with open(arq, encoding="utf-8-sig") as f:
                cfg = json.load(f)
        except Exception as e:  # noqa: BLE001
            print("Nao consegui ler", arq, "-", e)
            print("Corrija o arquivo (ou me mande o erro) e rode de novo. Nada foi alterado.")
            return
    hooks = cfg.setdefault("hooks", {})

    def nosso(grupo) -> bool:
        return any("jarvis_hook.py" in (h.get("command", "") or "") for h in grupo.get("hooks", []))

    if remover:
        n = 0
        for ev in list(hooks):
            novo = [g for g in hooks[ev] if not nosso(g)]
            n += len(hooks[ev]) - len(novo)
            if novo:
                hooks[ev] = novo
            else:
                del hooks[ev]
        if not hooks:
            cfg.pop("hooks", None)
        mensagem = f"Removidos {n} ganchos do Jarvis."
    else:
        print("Vou acrescentar ganchos em", arq)
        print("Eles avisam o Jarvis de cada passo do Claude Code e deixam voce permitir ou negar pela ilha.")
        print("Se o Jarvis estiver fechado, nada muda no Claude Code. Faco uma copia de seguranca antes.")
        if input("Continuar? (s/n): ").strip().lower() not in ("s", "sim", "y"):
            print("Cancelado. Nada foi alterado.")
            return
        for ev, (matcher, assinc, tempo) in eventos.items():
            grupos = hooks.setdefault(ev, [])
            if any(nosso(g) for g in grupos):
                continue
            h = {"type": "command", "command": comando, "timeout": tempo}
            if assinc:
                h["async"] = True
            g = {"hooks": [h]}
            if matcher:
                g["matcher"] = matcher
            grupos.append(g)
        mensagem = "Pronto. Abra um Claude Code NOVO (os que ja estao abertos nao enxergam a mudanca)."
    os.makedirs(os.path.dirname(arq), exist_ok=True)
    if os.path.exists(arq):
        import shutil
        shutil.copyfile(arq, arq + ".bak-jarvis")
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print(mensagem)
    print("Copia de seguranca:", arq + ".bak-jarvis")


# ------------------------------------------------------ atalhos diretos
SITES_CONHECIDOS = {
    "youtube": "youtube.com", "gmail": "mail.google.com", "google": "google.com",
    "whatsapp": "web.whatsapp.com", "instagram": "instagram.com", "github": "github.com",
    "clickup": "app.clickup.com", "drive": "drive.google.com", "notion": "notion.so",
}
VERBO_TOCAR = r"(toca|tocar|toque|reproduz|reproduza|reproduzir|reproduzindo|coloca|colocar|bota|botar|poe|inicia|iniciar)"
ARTIGOS = r"^(o|a|os|as|um|uma|no|na|nos|nas|pra|para|de|do|da)\s+"


def _tirar_artigos(texto: str) -> str:
    anterior = None
    while anterior != texto:
        anterior = texto
        texto = re.sub(ARTIGOS, "", texto.strip())
    return texto.strip()


_LEMB_PEND = {"texto": "", "quando": 0.0}
_RE_LEMB_QUER = re.compile(r"\b(me lembr\w*|lembrete\w*|me avis\w*|avis[ae]|me cham[ae]|me cutuc\w*|cutuc\w*)\b")
_RE_LEMB_TIMER = re.compile(r"\b(timer|temporizador|cronometro|alarme)\b")


def _num_digitos(t: str) -> str:
    t = re.sub(r"\b(minut|segund|hor)inh([oa]s?)\b", r"\1\2", t)
    t = re.sub(r"\b(vinte|trinta|quarenta|cinquenta)\s+e\s+(um|dois|tres|quatro|cinco|seis|sete|oito|nove)\b",
               lambda m: str(_NUM_PALAVRAS[m.group(1)] + _NUM_PALAVRAS[m.group(2)]), t)
    return re.sub(r"\b(" + "|".join(sorted(_NUM_PALAVRAS, key=len, reverse=True)) + r")\b",
                  lambda m: str(_NUM_PALAVRAS[m.group(1)]), t)


_NUMW = "|".join(sorted(_NUM_PALAVRAS, key=len, reverse=True))
_RE_NUMD = r"(?:\d+(?:[.,]\d+)?|(?:vinte|trinta|quarenta|cinquenta)\s+e\s+(?:" + _NUMW + r")|" + _NUMW + r")"
_RE_REL_PREFIXO = r"(?:(?:daqui|de aqui)(?:\s+a)?|dentro de|em|de|por|uns|umas)?\s*"
_RE_DURACAO = (r"(?:" + _RE_NUMD + r"\s*(?:segundos?|seg|minutos?|min|horas?|h)\b(?:\s+e\s+(?:meia|" + _RE_NUMD + r"\s*(?:minutos?|min|segundos?)))?|meia hora)")


def _lemb_relativo(t: str):
    """Duracao relativa dita ('daqui a 20 minutos', 'em meia hora', 'daqui a pouco'). Devolve (segundos, texto_sem_a_duracao)."""
    n = re.sub(r"\b(minut|segund|hor)inh([oa]s?)\b", r"\1\2", _sem_acento(t).lower())
    m = re.search(r"\b(daqui a pouco|daqui a um pouco|daqui uns instantes)\b", n)
    if m:
        return 600, (n[:m.start()] + " " + n[m.end():])
    if not re.search(r"\b(daqui|de aqui|dentro de|em|por|uns|umas|de)\s*(?:a\s+)?(?:" + _RE_NUMD + r"|meia)\b", n):
        return 0, n
    seg = parse_duracao(n)
    if not seg:
        return 0, n
    resto = re.sub(r"\b" + _RE_REL_PREFIXO + _RE_DURACAO, " ", n)
    return seg, resto


def _rotulo_original(fala: str, rotulo: str) -> str:
    """Devolve o rotulo com os acentos e maiusculas que a pessoa disse (se ele aparece inteiro na fala)."""
    i = _sem_acento(fala).lower().find(rotulo)
    return fala[i:i + len(rotulo)] if i >= 0 else acentuar(rotulo)


def _lemb_rotulo(resto: str) -> str:
    """O que lembrar, depois de tirar o comando e o tempo: 'me lembra de ligar pro joao' -> 'ligar pro joao'."""
    s = re.sub(r"\s+", " ", resto).strip(" .,;:!?-")
    soltos = r"(?:jarvis|por favor|pfv|me|eu|quero|queria|preciso|gostaria|cria\w*|crie|pon\w+|poe|faz|fazer|agenda\w*|anota\w*|um|uma|o|lembrete\w*|lembrar|lembra\w*|lembre|avisar|avisa\w*|avise|chamar|chama\w*|chame|cutuc\w*|que|de|do|para|pra|ai|entao|e|a|as)"
    for _ in range(8):
        novo = re.sub(rf"^\W*{soltos}\b\W*", "", s)
        if novo == s:
            break
        s = novo.strip()
    s = re.sub(r"\b(?:de|para|pra|e|ai|por favor|ok)\s*$", "", s).strip(" .,;:!?-")
    return s


# verbos de enviar, com as grafias que o reconhecimento de voz costuma errar ("enviu", "envio", "mando")
_VERBO_ENVIAR = r"\b(manda|mande|mandar|mando|envia|envie|enviar|envio|enviu|escreve|escreva|escrever)\b"


def _lembrete_atalho(fala: str, t: str, ok: str):
    """Lembretes ditos de varias formas: relativo ('daqui a 20 minutos'), horario/data ('amanha as 9') ou sem tempo (pergunta quando)."""
    # estava esperando a resposta de "para quando?"
    if _LEMB_PEND["texto"] and time.time() - _LEMB_PEND["quando"] < 50:
        texto = _LEMB_PEND["texto"]
        _LEMB_PEND["texto"] = ""
        if not re.search(r"\b(cancela|esquece|deixa pra la|deixa quieto|nao precisa)\b", t):
            seg, _ = _lemb_relativo(t)
            horas, _sp = HAB.parse_horas(fala)
            if seg:
                return f"{ok}", {"tipo": "habito", "op": "lembrete_em", "texto": texto, "seg": seg}
            if horas or HAB.parse_data(fala):
                return f"{ok}", {"tipo": "habito", "op": "lembrete_criar", "fala": f"me lembra de {texto} {fala}"}
        return None
    # "eu nao pedi timer, quero lembrete de...": a reclamacao do timer nao conta como pedido de timer
    corrigiu_timer = bool(re.search(r"\bnao\s+(pedi|solicitei|quero|queria|falei|mandei)\s+(um\s+|o\s+|de\s+)?(timer|temporizador|cronometro)\b", t))
    if corrigiu_timer:
        t = re.sub(r"\b(eu\s+)?nao\s+(pedi|solicitei|quero|queria|falei|mandei)\s+(um\s+|o\s+|de\s+)?(timer|temporizador|cronometro)\b,?", " ", t)
        fala = re.sub(r"(?i)\b(eu\s+)?n[aã]o\s+(pedi|solicitei|quero|queria|falei|mandei)\s+(um\s+|o\s+|de\s+)?(timer|temporizador|cron[oô]metro)\b,?", " ", fala)
    # "alarme de prioridade maxima as 15h", "coloca um alarme urgente daqui a 10 minutos": alarme que apita ate clicar
    prio = bool(HAB is not None and getattr(HAB, "_RE_PRIORIDADE", None) and HAB._RE_PRIORIDADE.search(t))
    alarme_forte = prio and bool(re.search(r"\b(alarme|alarmes|despertador|desperta)\b", t))
    if not alarme_forte and (not _RE_LEMB_QUER.search(t) or _RE_LEMB_TIMER.search(t)):
        return None
    # "manda uma mensagem pra mim no WhatsApp com o lembrete de ...": e mensagem, nao lembrete do Jarvis
    # ("me lembra de mandar mensagem pro Ze" continua lembrete)
    if (re.search(r"\b(mensagem|msg|whatsapp|zap)\b", t) and re.search(_VERBO_ENVIAR, t)
            and not re.search(r"\b(me lembr\w*|lembra de|lembre de|lembrar de)\b", t)):
        return None
    if re.search(r"\b(voce|tu|vc)\s+(me\s+)?(lembra|lembrou)\b|\bse lembra\b", t):
        return None
    seg, resto = _lemb_relativo(t)
    if prio:      # "de urgencia", "com prioridade maxima" saem do rotulo (a marca volta no fim, padronizada)
        resto = HAB._RE_PRIORIDADE.sub(" ", resto)
    if alarme_forte:
        resto = re.sub(r"\b(coloca|coloque|colocar|cria|crie|criar|poe|bota|liga|ativa|programa|programar|marca|marcar)\b|\b(um|o)?\s*(alarme|despertador)\b", " ", resto)
    rotulo = _lemb_rotulo(resto)
    if prio and rotulo and not HAB._RE_PRIORIDADE.search(_sem_acento(rotulo).lower()):
        rotulo += " com prioridade maxima"   # o rotulo leva a marca: e por ela que o alarme forte e ligado
    if seg and rotulo:
        return f"{ok}", {"tipo": "habito", "op": "lembrete_em", "texto": _rotulo_original(fala, rotulo), "seg": seg}
    if seg and prio:                         # "alarme urgente daqui a 10 minutos" sem dizer do que
        return f"{ok}", {"tipo": "habito", "op": "lembrete_em", "texto": "Alarme com prioridade maxima", "seg": seg}
    if seg:                                  # "me avisa em 5 minutos": sem o que lembrar, vira um timer comum
        return f"{ok}", {"tipo": "timer", "segundos": seg, "rotulo": ""}
    horas, _sp = HAB.parse_horas(fala)
    data = HAB.parse_data(fala)
    recorr = re.search(r"\b(todo dia|todos os dias|diariamente|toda|todas|todo)\b", t)
    if not (horas or data or recorr) and rotulo and (corrigiu_timer or prio):
        # sem horario, logo depois de um timer ("nao pedi timer, quero lembrete de tirar o refri"):
        # o timer vira esse lembrete, com o tempo que faltava
        falta = _timer_recente_vira_lembrete()
        if falta:
            return f"{ok}", {"tipo": "habito", "op": "lembrete_em", "texto": _rotulo_original(fala, rotulo), "seg": falta}
    if horas or data or recorr:
        return f"{ok}", {"tipo": "habito", "op": "lembrete_criar", "fala": fala}
    if re.search(r"\b(me lembr\w*|lembrete\w*)\b", t):
        rot = _lemb_rotulo(_sem_acento(t).lower())
        if rot:
            return f"{ok}", {"tipo": "habito", "op": "lembrete_perguntar", "texto": _rotulo_original(fala, rot)}
    return None


# ------------------------------------------------------------------ nivel e XP do robo
ARQ_XP = os.path.join(PASTA, "jarvis_xp.json")
_XP_LOCK = threading.Lock()


def _xp_nivel(xp: int) -> int:
    return int(0.5 + math.sqrt(0.25 + max(0, xp) / 50.0))


def xp_info() -> dict:
    try:
        with open(ARQ_XP, encoding="utf-8-sig") as f:
            xp = int(json.load(f).get("xp", 0))
    except (OSError, ValueError, TypeError):
        xp = 0
    n = _xp_nivel(xp)
    base, prox = 50 * n * (n - 1), 50 * (n + 1) * n
    return {"xp": xp, "nivel": n, "base": base, "prox": prox, "frac": (xp - base) / max(1, prox - base)}


def ganhar_xp(qtd: int, motivo: str = "") -> None:
    try:
        with _XP_LOCK:
            antes = xp_info()
            novo = antes["xp"] + max(0, int(qtd))
            with open(ARQ_XP, "w", encoding="utf-8") as f:
                json.dump({"xp": novo, "ultimo": motivo}, f)
        n = _xp_nivel(novo)
        if n > antes["nivel"]:
            _ui("humor", "comemorando")
            threading.Timer(1.6, lambda: _ui("ok", f"Nivel {n}!")).start()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ memoria (cofre do Obsidian)
def _vault() -> str:
    return str(_config().get("obsidian_vault") or "")


def memoria_guardar(fato: str) -> str:
    fato = re.sub(r"\s+", " ", (fato or "").strip(" .:;\"'"))
    if len(fato) < 3:
        return "Nao entendi o que guardar. Diga: guarda na memoria que minha namorada se chama Ana."
    pasta = os.path.join(_vault(), "00 Inbox")
    if not os.path.isdir(_vault()):
        return "Nao encontrei o seu cofre do Obsidian."
    os.makedirs(pasta, exist_ok=True)
    arq = os.path.join(pasta, "Memoria do Jarvis.md")
    novo = not os.path.exists(arq)
    with open(arq, "a", encoding="utf-8") as f:
        if novo:
            f.write("---\ntags: [jarvis, memoria]\n---\n# Memoria do Jarvis\nParte de [[00 Inbox]]. Fatos guardados pelo Jarvis (por voz ou pela aba Memoria).\n\n")
        f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} - {fato}\n")
    ganhar_xp(5, "memoria")
    return "Guardado na sua memoria: " + fato + "."


# ------------------------------------------------------------------ rotinas (varios passos por um comando)
ARQ_ROTINAS = os.path.join(PASTA, "jarvis_rotinas.json")
_ROT_PADRAO = [
    {"nome": "Manha", "passos": ["como esta o clima hoje", "o que tenho na agenda hoje", "quais minhas tarefas de hoje"]},
    {"nome": "Modo trabalho", "passos": ["toca minhas favoritas", "inicia um foco de 25 minutos"]},
    {"nome": "Encerrar dia", "passos": ["pausa a musica", "quanta agua eu bebi hoje"]},
]
_ROT_RODANDO = [False]
_ROT_INFO_TIPOS = {"clima", "agenda", "noticias", "resumo_dia", "notificacoes", "gmail", "responder"}


def _rot_carregar() -> list:
    try:
        with open(ARQ_ROTINAS, encoding="utf-8-sig") as f:
            d = json.load(f)
        lista = d.get("rotinas", [])
        if isinstance(lista, list):
            return [r for r in lista if isinstance(r, dict) and r.get("nome") and r.get("passos")]
    except (OSError, ValueError):
        pass
    if not os.path.exists(ARQ_ROTINAS):
        _rot_gravar([dict(r) for r in _ROT_PADRAO], 0.0)   # alterado 0: as rotinas da conta sempre ganham destas
        return [dict(r) for r in _ROT_PADRAO]
    return []


def _rot_gravar(lista: list, alterado: float) -> None:
    try:
        with open(ARQ_ROTINAS, "w", encoding="utf-8") as f:
            json.dump({"rotinas": lista, "alterado": alterado}, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def _rot_salvar(lista: list) -> None:
    """Mudanca feita pela pessoa: grava no PC e manda para a conta (se estiver logada)."""
    _rot_gravar(lista, time.time())
    threading.Thread(target=rotinas_sincronizar, daemon=True).start()


# ---- rotinas na conta (Supabase): a copia mais nova ganha; sem internet fica a do PC e manda quando voltar
_ROT_SYNC = threading.Lock()
_ROT_SYNC_AVISO = [""]


def _rot_alterado_local() -> float:
    try:
        with open(ARQ_ROTINAS, encoding="utf-8-sig") as f:
            return float(json.load(f).get("alterado") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return 0.0


def rotinas_decidir(alterado_local: float, remoto) -> str:
    """'baixar' (a conta e mais nova), 'enviar' (o PC e mais novo ou a conta esta vazia) ou 'nada'."""
    if remoto is None:
        return "enviar"
    if remoto[1] > alterado_local + 0.5:
        return "baixar"
    if alterado_local > remoto[1] + 0.5:
        return "enviar"
    return "nada"


def rotinas_sincronizar() -> str:
    try:
        import jarvis_conta
        if not jarvis_conta.logado():
            return "sem conta"
    except Exception:  # noqa: BLE001
        return "sem conta"
    with _ROT_SYNC:
        try:
            local = _rot_carregar()
            alt = _rot_alterado_local()
            remoto = jarvis_conta.rotinas_baixar()
            o_que = rotinas_decidir(alt, remoto)
            if o_que == "baixar":
                _rot_gravar(remoto[0], remoto[1])
            elif o_que == "enviar":
                if alt <= 0:                   # primeira subida: data agora, para o outro PC (so com os exemplos) baixar
                    alt = time.time()
                    _rot_gravar(local, alt)
                jarvis_conta.rotinas_enviar(local, alt)
            _ROT_SYNC_AVISO[0] = ""
            return o_que
        except Exception as e:  # noqa: BLE001
            msg = str(e)[:120]
            if msg != _ROT_SYNC_AVISO[0]:      # nao enche o log com o mesmo erro a cada tentativa
                print("rotinas na conta:", msg)
                _ROT_SYNC_AVISO[0] = msg
            return "erro"


def config_sincronizar() -> str:
    """Configuracoes na conta: sobe o que mudou neste PC; traz o que mudou em outro PC (so as chaves permitidas)."""
    try:
        import hashlib
        import jarvis_conta
        if not jarvis_conta.logado():
            return "sem conta"
        cfg = _config()
        filtrado = jarvis_conta.config_filtrar(cfg)
        h = hashlib.sha256(json.dumps(filtrado, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        alt = float(cfg.get("config_conta_alterado") or 0)
        remoto = jarvis_conta.config_baixar()
        if h != cfg.get("config_conta_hash"):           # mudou aqui desde a ultima vez
            if remoto and remoto[1] > alt + 0.5 and alt > 0:
                pass                                     # mudou nos dois: vale o mais novo (o da conta) e cai abaixo
            else:
                agora = time.time()
                jarvis_conta.config_enviar(filtrado, agora)
                c = _config()
                c["config_conta_hash"], c["config_conta_alterado"] = h, agora
                _salvar_config(c)
                return "enviar"
        if remoto and remoto[1] > alt + 0.5:
            c = _config()
            c.update(jarvis_conta.config_filtrar(remoto[0]))
            c["config_conta_hash"] = hashlib.sha256(json.dumps(jarvis_conta.config_filtrar(c), sort_keys=True,
                                                               ensure_ascii=False).encode("utf-8")).hexdigest()
            c["config_conta_alterado"] = remoto[1]
            _salvar_config(c)
            return "baixar"
        return "nada"
    except Exception as e:  # noqa: BLE001
        print("configuracoes na conta:", str(e)[:120])
        return "erro"


def _vigia_rotinas_conta() -> None:
    """Na abertura e a cada 10 min: traz as rotinas (e as configuracoes) mudadas em outro PC e manda as daqui."""
    time.sleep(8)
    while True:
        rotinas_sincronizar()
        config_sincronizar()
        time.sleep(600)


def _rot_norm(txt: str) -> str:
    return re.sub(r"\s+", " ", _sem_acento(str(txt)).lower()).strip()


def _rot_achar(t: str):
    """A rotina cujo nome (todas as palavras) aparece na fala. Prefere o nome mais longo."""
    melhor, tam = None, 0
    palavras = set(re.findall(r"\w+", t))
    for r in _rot_carregar():
        nome = _rot_norm(r["nome"])
        toks = [w for w in re.findall(r"\w+", nome) if w not in ("de", "da", "do", "a", "o")]
        if toks and all(w in palavras for w in toks) and len(nome) > tam:
            melhor, tam = r, len(nome)
    return melhor


_VERBOS_PASSO = (r"(?:abr|toc|inici|paus|lig|deslig|fal|diz|mostr|cri|bot|coloc|silenc|par|volt|aument|diminu|anot|mand|envi|pesquis|procur|execut|ativ)\w*"
                 r"|me\s|qual\b|quais\b|quanto\b|quanta\b|como\b|o que\b")


def _rot_passos(txt: str) -> list:
    txt = re.sub(r"(?i)\s+(?:e\s+)?depois\s+", ";", txt)
    txt = re.sub(rf"(?i)\s+e\s+(?=(?:{_VERBOS_PASSO}))", ";", txt)
    partes = [re.sub(r"(?i)^(?:e|entao|tambem|que|para|pra)\s+", "", p.strip(" .!?")) for p in re.split(r"[;,]", txt)]
    return [p for p in partes if len(p) > 2]


def rotina_executar(nome: str) -> str:
    r = _rot_achar(_rot_norm(nome))
    if not r:
        return f"Nao achei a rotina {nome}."
    if _ROT_RODANDO[0]:
        return "Ja estou executando uma rotina."
    passos = ROT.passos_da_rotina(r) if ROT is not None else [{"frase": p} for p in r["passos"]]

    def zap_esperar(acao: dict, texto: str):
        """Passo de WhatsApp: pergunta, espera o sim/nao e diz o que aconteceu. Devolve False se a rotina deve parar."""
        z = _zap()
        gen = z.ESTADO["gen"]
        contato = z.ESTADO.get("contato") or acao.get("contato", "")
        if texto:
            falar(texto)
        res = z.esperar_resultado(gen)
        if res == "enviado":
            falar(f"Mensagem enviada para {contato}.")
            return True
        if res == "cancelado":
            falar(f"A mensagem para {contato} não foi enviada. Rotina {r['nome']} interrompida pelo usuário.")
        elif res == "sem_resposta":
            falar(f"Fiquei sem resposta, então não mandei a mensagem para {contato}. Rotina {r['nome']} interrompida.")
        else:
            falar(f"Não consegui enviar a mensagem para {contato}. Rotina {r['nome']} interrompida.")
        return False

    def rodar():
        _ROT_RODANDO[0] = True
        try:
            for passo in passos:
                try:
                    if "esperar" in passo:
                        time.sleep(float(passo["esperar"]))
                        continue
                    if "falar" in passo:
                        if passo["falar"]:
                            falar(passo["falar"])
                        continue
                    if "acao" in passo:
                        texto, acao = "", dict(passo["acao"])
                    else:
                        direto = atalho_direto(passo["frase"])
                        if direto:
                            texto, acao = direto
                        else:
                            resp = perguntar(_HIST[:1] + [{"role": "user", "content": passo["frase"]}])
                            texto, acao = interpretar(resp)
                    falar_isto = False
                    if acao:
                        ok, det = executar_acao(acao)
                        texto = aplicar_resultado(acao, ok, det, texto)
                        tipo = acao.get("tipo")
                        if tipo == "whatsapp":
                            if not ok:
                                falar(f"A mensagem não foi enviada: {det} Rotina {r['nome']} interrompida.")
                                return
                            if not zap_esperar(acao, str(det or texto)):
                                return
                            continue
                        if tipo == "noticias" and ok:
                            fim = time.time() + 300
                            time.sleep(1.0)
                            while NOTICIAS["ativo"] and time.time() < fim:
                                time.sleep(0.3)
                            continue
                        falar_isto = (not ok) or tipo in _ROT_INFO_TIPOS or (
                            tipo in ("trello", "todoist") and acao.get("op") in ("resumo", "lista", "ver")) or (
                            tipo == "habito" and acao.get("op") in ("agua_status", "foco_status", "lembretes"))
                    if falar_isto and texto:
                        falar(texto)
                    else:
                        time.sleep(1.2)
                except Exception as e:  # noqa: BLE001
                    falar("Um passo da rotina falhou. " + _erro_claro(e, "rotina"))
            falar(f"Rotina {r['nome']} concluida.")
        finally:
            _ROT_RODANDO[0] = False

    threading.Thread(target=rodar, daemon=True).start()
    return f"Executando a rotina {r['nome']}, {len(passos)} passos."


def rotina_criar(nome: str, passos: list) -> str:
    nome = nome.strip(" .:\"")
    nome = nome[:1].upper() + nome[1:]
    lista = [r for r in _rot_carregar() if _rot_norm(r["nome"]) != _rot_norm(nome)]
    lista.append({"nome": nome, "passos": passos})
    _rot_salvar(lista)
    return f"Rotina {nome} salva com {len(passos)} passo" + ("s." if len(passos) != 1 else ".")


def rotina_salvar_completa(rotina: dict, nome_antigo: str = "") -> str:
    """Salva uma rotina do criador visual (quando + blocos). Editando, substitui a de nome_antigo no mesmo lugar."""
    nome = str(rotina.get("nome", "")).strip(" .:\"")
    nome = nome[:1].upper() + nome[1:]
    blocos = [b for b in rotina.get("blocos") or [] if isinstance(b, dict) and not (ROT and ROT.faltando(b))]
    nova = {"nome": nome, "quando": dict(rotina.get("quando") or {"tipo": "voz", "frase": ""}), "blocos": blocos,
            "passos": [ROT.rotulo(b) for b in blocos] if ROT else [str(b) for b in blocos]}
    lista = _rot_carregar()
    alvos = {_rot_norm(nome), _rot_norm(nome_antigo)} - {""}
    pos = next((i for i, r in enumerate(lista) if _rot_norm(r["nome"]) in alvos), len(lista))
    lista = [r for r in lista if _rot_norm(r["nome"]) not in alvos]
    lista.insert(min(pos, len(lista)), nova)
    _rot_salvar(lista)
    return f"Rotina {nome} salva."


def rotina_apagar(nome: str) -> str:
    r = _rot_achar(_rot_norm(nome))
    if not r:
        return f"Nao achei a rotina {nome}."
    _rot_salvar([x for x in _rot_carregar() if x["nome"] != r["nome"]])
    return f"Rotina {r['nome']} apagada."


def rotina_listar() -> str:
    nomes = [r["nome"] for r in _rot_carregar()]
    if not nomes:
        return "Voce ainda nao tem rotinas. Diga: cria a rotina modo estudo com abrir o Chrome, tocar lofi e iniciar um foco."
    return "Suas rotinas: " + ", ".join(nomes) + "."


def _rotina_atalho(fala: str, t: str, ok: str):
    if _ROT_RODANDO[0] and not re.search(r"\brotina\b", t):
        return None
    if re.search(r"\b(quais|que|lista\w*|mostra\w*|tenho|minhas)\b.*\brotinas\b", t) and not re.search(r"\b(cria\w*|apaga\w*)\b", t):
        return f"{ok}", {"tipo": "rotina", "op": "listar"}
    if re.search(r"\b(apaga\w*|remove\w*|exclui\w*|deleta\w*|tira\w*|esquece\w*)\b.*\brotina\b", t):
        r = _rot_achar(t)
        if r:
            return f"{ok}", {"tipo": "rotina", "op": "apagar", "nome": r["nome"]}
        return f"{ok}", {"tipo": "rotina", "op": "apagar", "nome": t}
    if re.search(r"\b(cria\w*|crie|monta\w*|monte|faz|faca|nova|novo|salva\w*|grava\w*|configura\w*)\b.*\brotina\b", t) or re.match(r"^\s*nova rotina\b", t):
        m = re.search(r"(?is)\brotina\s+(?:chamad[ao]\s+|de\s+|do\s+|da\s+)?[\"“]?(?P<nome>[^:,;\"”]+?)[\"”]?\s*(?::|;|\s+(?:com|que|onde|para|pra|fazendo|faz|executando|abrindo)\s+|,\s*)(?P<passos>.+)$",
                      fala.strip(" .!?"))
        if m:
            passos = _rot_passos(m.group("passos"))
            if passos:
                return f"{ok}", {"tipo": "rotina", "op": "criar", "nome": m.group("nome").strip(), "passos": passos}
        return f"{ok}", {"tipo": "rotina", "op": "ajuda"}
    r = _rot_achar(t)
    if r:
        nome_n = _rot_norm(r["nome"])
        verbo = re.search(r"\b(executa\w*|roda\w*|rode|ativa\w*|inicia\w*|comeca\w*|dispara\w*|liga\w*|faz|faca|chama\w*|vamos|bora|entra\w*|rotina)\b", t)
        if re.search(r"\brotina\b", t) or (nome_n.startswith("modo") and (verbo or t == nome_n)):
            return f"{ok}", {"tipo": "rotina", "op": "executar", "nome": r["nome"]}
    return None



def _zap():
    """Modulo do WhatsApp (mandar/responder com confirmacao), configurado na primeira vez."""
    import jarvis_whatsapp as z
    if not getattr(z, "_ligado", False):
        z.configurar(ui=_ui, config=_config, notifs=NOTIFS_RECENTES)
        z._ligado = True
    return z


def _regiao_da_pessoa(pedida: str = ""):
    """(texto da regiao, (lat, lng) ou None) para procurar lugares perto. Bairro: "meu bairro e X"."""
    c = cidade_do_usuario()
    if not c:
        return "", None
    cidade = c["name"] + (f", {c['admin1']}" if c.get("admin1") else "")
    if pedida:                      # "em Campinas" / "no bairro Y": o lugar dito vale mais que a posicao da cidade
        return f"{pedida} ({cidade})", None
    bairro = str(_config().get("bairro") or "").strip()
    return (f"{bairro}, {cidade}", None) if bairro else (cidade, (c["latitude"], c["longitude"]))


def _chamar_lugares(corpo: dict) -> dict:
    """Funcao "lugares" do servidor do Jarvis (busca do Google Maps, com o login da pessoa)."""
    c = _conta_mod()
    if c is None or not c.logado():
        raise RuntimeError("login")
    req = urllib.request.Request(
        c.URL + "/functions/v1/lugares", data=json.dumps(corpo).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "apikey": c.CHAVE_PUBLICA, "Authorization": "Bearer " + c.token(),
                 "User-Agent": "Jarvis-desktop/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError({401: "login", 429: "cota"}.get(e.code, f"HTTP {e.code}")) from None


def lugares_procurar(pedido: dict):
    import jarvis_lugares as L
    regiao, pos = _regiao_da_pessoa(str(pedido.get("regiao") or ""))
    if not regiao:
        _CIDADE_PEND[0] = time.time()
        return False, "Em que cidade voce esta? Assim eu procuro perto de voce."
    try:
        achados = L.procurar(pedido, regiao, pos, _chamar_lugares)
    except Exception as e:  # noqa: BLE001
        print("[lugares]", str(e)[:120])
        return False, {"login": "Para procurar lugares, entre na sua conta do Jarvis na Central.",
                       "cota": "Voce ja usou os pedidos de hoje da IA do Jarvis. Amanha eu procuro de novo."}.get(
                           str(e), "Nao consegui procurar lugares agora. Tenta de novo daqui a pouco.")
    if not achados:
        return False, f"Nao achei {pedido.get('titulo') or 'esse lugar'} perto de {regiao}."
    _ui("lugares", json.dumps({"gen": L.ESTADO["gen"]}))
    return True, L.resumo_falado()


def lugares_escolher(i: int):
    """Escolheu um lugar: monta a mensagem e pede o ok (nada sai sem o "sim"). Sem telefone, abre a pagina dele no Google."""
    import jarvis_lugares as L
    if not 0 <= i < len(L.ESTADO["lugares"]):
        return False, "Essa opcao nao esta na lista."
    lg = L.ESTADO["lugares"][i]
    L.fechar()
    if not lg["fone"]:
        if lg["link"]:
            _abrir_url(lg["link"])
            return True, f"Nao achei o telefone de {lg['nome']}, entao abri a pagina no Google Maps."
        return False, f"Nao achei o telefone de {lg['nome']}. Quer escolher outro?"
    return _zap().preparar(lg["nome"], L.ESTADO["mensagem"], lg["fone"])


def _ilha_obj():
    m = sys.modules.get("jarvis_ilha")
    return getattr(m, "_ILHA", [None])[0] if m else None


def _card_confirmacao(titulo: str, texto: str, rotulo_sim: str, ao_sim, ao_nao) -> None:
    """Cartao na ilha com Nao / <rotulo_sim>. Sem ilha, vale so a resposta por voz."""
    il = _ilha_obj()
    if il is None or not hasattr(il, "empurrar_aviso"):
        return

    def sim():
        il.aviso = None
        threading.Thread(target=ao_sim, daemon=True).start()

    def nao():
        il.aviso = None
        ao_nao()
    il.avisos = [a for a in getattr(il, "avisos", []) if not a.get("_confirma")]
    il.empurrar_aviso({"app": "Jarvis", "titulo": titulo, "texto": texto, "tipo": "saude", "dur": 30.0, "_confirma": True,
                       "botoes": [("Não", False, nao), (rotulo_sim, True, sim)]})


def _fechar_card_confirmacao() -> None:
    il = _ilha_obj()
    if il is None:
        return
    il.avisos = [a for a in getattr(il, "avisos", []) if not a.get("_confirma")]
    if getattr(il, "aviso", None) and il.aviso.get("_confirma"):
        il.aviso = None


def _recorte_original(fala: str, trecho_sem_acento: str) -> str:
    """Devolve o mesmo trecho no texto original (com acento e maiusculas)."""
    i = _sem_acento(fala).find(trecho_sem_acento)
    return fala[i:i + len(trecho_sem_acento)] if i >= 0 else trecho_sem_acento


def frase_aprender(gatilho: str, resposta: str):
    g = _sem_acento(gatilho).strip(" .!?,;\"'")
    r = resposta.strip(" \"'")
    if not g or not r:
        return "Não entendi a frase. Diga: quando eu disser bom dia, responda bom dia, chefe.", {"tipo": "nada"}
    cfg = _config()
    frases = [x for x in (cfg.get("frases") or []) if _sem_acento(str(x.get("gatilho", ""))) != g][:49]
    frases.append({"gatilho": g, "resposta": r})
    cfg["frases"] = frases
    _salvar_config(cfg)
    return f"Fechado. Quando você disser {g}, eu respondo: {r}", {"tipo": "nada"}


def frase_esquecer(gatilho: str) -> str:
    g = _sem_acento(gatilho).strip(" .!?,;\"'")
    cfg = _config()
    antes = cfg.get("frases") or []
    depois = [x for x in antes if _sem_acento(str(x.get("gatilho", ""))) != g]
    if len(depois) == len(antes):
        return f"Não tinha nenhuma frase {g}."
    cfg["frases"] = depois
    _salvar_config(cfg)
    return f"Esqueci a frase {g}."


_RE_AGENDA = re.compile(r"\b(agenda|compromisso|compromissos|reuniao|reunioes|evento|eventos)\b")
# pedido para CRIAR algo na agenda (ainda nao suportado: a permissao do Google e so de leitura)
_RE_CRIAR_EVENTO = re.compile(r"\b(adiciona\w*|cria|crie|criar|criem|marca|marque|marcar|agendar|agende|agenda uma|agenda um|"
                              r"coloca|coloque|bota|bote|poe|ponha|salva|salve)\b")
_ULTIMA_AGENDA = [0.0]
# "manda mensagem pro Felipe dizendo que marquei o compromisso": e recado, nao pedido de agenda
_RE_RECADO = re.compile(r"\b(manda|mande|envia|envie|whatsapp|zap|mensagem|email|e-mail)\b")


def _agenda_quando(t: str) -> str:
    if re.search(r"\b(proximo|proxima|seguinte)\b", t):
        return "proximo"
    return "amanha" if re.search(r"\b(amanha|pra manha|pramanha)\b", t) else "hoje"


_VERBO_PEDIDO = (r"(abre|abra|abrir|toca|toque|tocar|coloca|coloque|bota|bote|poe|ponha|reproduz\w*|pesquisa|pesquise|faz|faca|"
                 r"procura|busca|pausa|pausar|liga|desliga|manda|mande|envia|aumenta|abaixa|diminui|sobe|muda|troca|"
                 r"cria|crie|adiciona|anota|marca|inicia|comeca|pula|passa|mostra|le|lê|fala|diz|me (?:lembra|fala|diz|mostra))")
_RE_COMPOSTO = re.compile(r"\b(?:e|e depois|depois|e tambem|e ja|e ai|ai|entao)\s+(?:me\s+|ja\s+|tambem\s+)?"
                          + _VERBO_PEDIDO + r"\b")
_RE_COMECA_PEDIDO = re.compile(r"^\s*(?:jarvis\W*\s*)?(?:por favor\s*)?" + _VERBO_PEDIDO + r"\b")


_VERBOS_LONGOS = ("coloca", "coloque", "pesquisa", "pesquise", "procura", "reproduz", "aumenta", "abaixa", "diminui",
                  "adiciona", "inicia", "comeca", "mostra")


def _corrigir_verbos(fala: str) -> str:
    """'abra o Firefox e coloue no modo foco': conserta o verbo digitado errado depois de 'e', 'depois' ou virgula."""
    def troca(m):
        p = _sem_acento(m.group(2)).lower()
        if re.fullmatch(_VERBO_PEDIDO, p):
            return m.group(0)
        perto = difflib.get_close_matches(p, _VERBOS_LONGOS, 1, 0.87)
        return m.group(1) + perto[0] if perto else m.group(0)
    return re.sub(r"(?i)((?:\be\s+|\bdepois\s+|,\s*))(\w{5,})", troca, fala)


def _pedido_composto(t: str) -> bool:
    """'abre o claude e toca iron man' = dois pedidos; 'toca chitaozinho e xororo' = um (depois do 'e' nao vem verbo)."""
    t = _corrigir_verbos(_sem_acento(t).lower())
    if _RE_COMECA_PEDIDO.search(t) and _RE_COMPOSTO.search(t):
        return True
    # "Spotify, toque minha playlist, depois abra o YouTube": comeca pelo app, mas tem um pedido antes do "depois"
    m = re.search(r"(?:,\s*|\b)(?:e depois|depois|em seguida|e tambem|e ai|entao|tambem)\s*,?\s*(?:me\s+|ja\s+)?"
                  + _VERBO_PEDIDO + r"\b", t)
    if m and re.search(r"\b" + _VERBO_PEDIDO + r"\b", t[:m.start()]):
        return True
    return False


# perguntas sobre coisas que mudam (jogo, placar, noticia, preco): a busca responde; o cerebro sozinho nao sabe
_RE_ATUAL = re.compile(r"\b(placar|resultado do jogo|ultimo jogo|proximo jogo|jogo d[oa]s? |quanto (foi|ficou|esta|ta) o jogo|"
                       r"quem ganhou|quem venceu|quem joga|quando joga|que horas joga|tabela do|classificacao do|"
                       r"noticias? (sobre|de|do|da)|o que aconteceu (com|no|na)|lancamento d[oa]|quanto custa|preco d[oa]|"
                       r"cotacao d[oa]|quem morreu|quem e o (atual|novo)|ultimas noticias)")


def _sem_acesso(texto: str) -> bool:
    """O cerebro respondeu que nao sabe coisa atual? Entao a busca tenta."""
    t = _sem_acento((texto or "").lower())
    return bool(re.search(r"(nao tenho acesso|tempo real|nao consigo acessar|nao tenho informac|pesquis\w* no google|"
                          r"nao sei (o|qual) (resultado|placar)|meu conhecimento|nao posso ver)", t))


def _partes_pedido(fala: str) -> list:
    """'abra o Spotify, toque minha playlist, depois abre o YouTube e abre o Claude' -> uma parte por pedido.
    So corta antes de um verbo de pedido que vem depois de virgula ou de 'e / depois / em seguida / entao'."""
    if not _pedido_composto(fala):
        return [fala]
    fala = _corrigir_verbos(fala)
    corte = re.compile(r"(?:\s*,\s*|\s+)(?:(?:e\s+)?depois\s+|em seguida\s+|e\s+tambem\s+|e\s+ai\s+|entao\s+|e\s+)?"
                       r"(?=" + _VERBO_PEDIDO + r"\b)", re.I)
    base = _sem_acento(fala).lower()
    pos = [m.start() for m in corte.finditer(base) if m.start() > 0 and (m.group(0).strip() or "")]
    partes, ini = [], 0
    for p in pos:
        pedaco = fala[ini:p].strip(" ,.;")
        if pedaco:
            partes.append(pedaco)
        ini = p
    resto = re.sub(r"^\s*,?\s*(?:e\s+)?(?:depois|em seguida|tambem|ai|entao|e)?\s+", "", fala[ini:]).strip(" ,.;")
    if resto:
        partes.append(resto)
    # "Spotify, toque minha playlist": a primeira parte e so o app; vai junto com o pedido seguinte
    if len(partes) >= 2 and not re.search(r"\b" + _VERBO_PEDIDO + r"\b", _sem_acento(partes[0]).lower()):
        partes = [partes[1] + " no " + partes[0]] + partes[2:]
    limpas = []
    for pt in partes:
        pt = re.sub(r"^(?:e\s+)?(?:depois|em seguida|e tambem|e ai|entao|e)\s+", "", pt, flags=re.I).strip(" ,.;")
        if pt:
            limpas.append(pt)
    return limpas if len(limpas) >= 2 else [fala]


# ------------------------------------------------------------------ baixar video por link
VIDEO_ESTADO: dict = {}


def _video_ui() -> None:
    _ui("video", json.dumps(VIDEO_ESTADO, ensure_ascii=False))


def video_link(url: str, modo: str = "perguntar"):
    """Link de video colado: mostra o cartao com titulo e miniatura; 'video'/'audio' ja comeca a baixar."""
    if VIDEO is None or not url:
        return False, "Nao consigo baixar videos agora."
    VIDEO_ESTADO.clear()
    VIDEO_ESTADO.update(url=url, titulo="Carregando…", plataforma=VIDEO.plataforma(url), duracao="", img="",
                        fase="escolher", pct=0.0, arquivo="", erro="", audio=False)
    _video_ui()

    def info():
        try:
            d = VIDEO.informacoes(url)
            if VIDEO_ESTADO.get("url") == url:
                VIDEO_ESTADO.update(d)
        except Exception as e:  # noqa: BLE001
            if VIDEO_ESTADO.get("url") == url and VIDEO_ESTADO.get("fase") == "escolher":
                VIDEO_ESTADO.update(titulo="Vídeo do " + (VIDEO_ESTADO.get("plataforma") or "link"))
            print("[video] sem informacoes:", str(e)[:120])
        _video_ui()
    threading.Thread(target=info, daemon=True).start()
    if modo in ("video", "audio"):
        video_baixar(modo == "audio")
        return True, "Baixando " + ("o audio." if modo == "audio" else "o video.")
    return True, "Quer o video ou so o audio?"


def video_baixar(so_audio: bool = False) -> None:
    """Chamado pelos botoes do cartao. Baixa em segundo plano e atualiza a barra de progresso."""
    url = VIDEO_ESTADO.get("url")
    if VIDEO is None or not url or VIDEO_ESTADO.get("fase") == "baixando":
        return
    VIDEO_ESTADO.update(fase="baixando", pct=0.0, audio=bool(so_audio), erro="")
    _video_ui()

    def prog(pct):
        if pct - VIDEO_ESTADO.get("pct", 0) >= 1 or pct >= 100:
            VIDEO_ESTADO["pct"] = pct
            _video_ui()

    def rodar():
        try:
            caminho = VIDEO.baixar(url, so_audio, prog)
            VIDEO_ESTADO.update(fase="pronto", pct=100.0, arquivo=caminho)
            print("[video] salvo em", caminho)
        except Exception as e:  # noqa: BLE001
            VIDEO_ESTADO.update(fase="erro", erro=str(e)[:140])
            print("[video] erro:", str(e)[:160])
        _video_ui()
    threading.Thread(target=rodar, daemon=True).start()


def atalho_direto(fala: str):
    """Pedidos comuns resolvidos sem o modelo (rapido e sem erro). Devolve (fala, acao) ou None."""
    t = _sem_acento(fala).strip(" .!?,;")
    ok = random.choice(["Beleza.", "Fechou.", "Boa.", "Pode deixar.", "Tá na mão."]) if _tom() == "amigo" else f"Pois nao, {NOME}."

    # frase de voz de uma rotina (criador de rotinas): vem antes de tudo, porque a pessoa escolheu essa frase de proposito
    if ROT is not None and not _ROT_RODANDO[0]:
        for r in _rot_carregar():
            if ROT.frase_bate(r, t):
                return f"{ok}", {"tipo": "rotina", "op": "executar", "nome": r["nome"]}

    # link de video colado (YouTube, Instagram, TikTok, X...): cartao "Baixar video / So o audio"
    if VIDEO is not None:
        link = VIDEO.achar_link(fala)
        if link:
            modo = "audio" if re.search(r"\b(audio|mp3|musica|som)\b", t) else (
                "video" if re.search(r"\b(baix\w*|download|salv\w*)\b", t) else "perguntar")
            return f"{ok}", {"tipo": "video", "url": link, "modo": modo}

    # lugares perto: "pede uma pizza aqui perto", "orcamento de pastilha de freio" e a escolha ("o segundo")
    if not _zap().aguardando() and not _zap().esperando_texto():
        import jarvis_lugares as _lug
        i = _lug.escolha_por_voz(fala)
        if i == "nao":
            _lug.fechar()
            return "Beleza, deixa pra lá.", {"tipo": "nada"}
        if i is not None:
            return f"{ok}", {"tipo": "lugares", "op": "escolher", "n": i}
        m_b = re.match(r"^(?:jarvis )?(?:o )?meu bairro (?:agora )?(?:e|eh) (?:o |a )?(.{3,50})$", t)
        if m_b:
            return f"{ok}", {"tipo": "lugares", "op": "bairro", "nome": fala.strip(" .!?")[-len(m_b.group(1)):]}
        ped = _lug.entender(fala)
        if ped:
            return "Vou procurar perto de você.", {"tipo": "lugares", "op": "procurar", "pedido": ped}

    # varios pedidos na mesma frase ("abre o Claude e toca Iron Man no Spotify"): os atalhos so entendem um,
    # entao o cerebro monta a lista de acoes
    if _pedido_composto(t):
        return None

    # calculadora e cambio ("quanto e 100 dolares em reais", "quanto ta o dolar", "23 vezes 47", "15% de 200")
    if CALC is not None and len(t) < 90 and not re.search(
            r"\b(manda\w*|envia\w*|responde\w*|avisa\w*|lembr\w*|anota\w*|escreve\w*|dizendo|pesquis\w*|procura\w*)\b", t):
        try:
            r_calc = CALC.responder(t)
        except Exception:  # noqa: BLE001
            r_calc = None
        try:     # cartao da calculadora com o resultado (o mesmo que foi aparecendo enquanto voce falava)
            viva = CALC.conta_ao_vivo(t) if hasattr(CALC, "conta_ao_vivo") else None
        except Exception:  # noqa: BLE001
            viva = None
        if viva and viva.get("pronta"):
            CALC_MODO[0] = 0.0
            _ui("calc_vivo", json.dumps({**viva, "final": True}, ensure_ascii=False))
            v = viva["valor"]
            r_calc = "Essa conta não dá: divisão por zero." if v == "divisão por zero" else f"Dá {v}."
        if r_calc:
            _ui("ok", "Calculado")
            return r_calc, {"tipo": "nada"}

    # board de referencias: "monta um board da pasta Referencias" (le as imagens e abre um HTML local no navegador)
    if BOARD is not None and "board" in t and len(t) < 100:
        try:
            r_board = BOARD.responder(fala)
        except Exception as e:  # noqa: BLE001
            r_board = f"Não consegui montar o board: {str(e)[:60]}"
        if r_board:
            _ui("ok", "Board")
            return r_board, {"tipo": "nada"}


    # reuniao / OCR / shelf / busca: antes da agenda e do cerebro (senao "reuniao" vira agenda)
    if re.search(r"\bgrav\w*\b.*\b(reuniao|call|conversa)\b|\b(reuniao|call)\b.*\bgrav\w*\b|\b(inicia|comeca|comecar|liga)\b.*\bgravacao\b", t):
        return f"{ok}", {"tipo": "reuniao", "op": "iniciar"}
    if re.search(r"\b(encerra\w*|termina\w*|para\w*|finaliza\w*|acabou)\b.*\b(reuniao|gravacao|call)\b", t):
        return f"{ok}", {"tipo": "reuniao", "op": "encerrar"}
    if re.search(r"\b(manda|envia|cria|joga)\b.*\btrello\b", t) and _REUNIAO_ATA[0]:
        return f"{ok}", {"tipo": "reuniao", "op": "trello"}
    m = re.search(r"https?://\S+", fala)
    if re.search(r"\b(entra|entrar|participa|coloca o bot|bot)\b.*\b(reuniao|call|meet|zoom|teams)\b", t) or (m and re.search(r"\b(entra|reuniao|call)\b", t)):
        return f"{ok}", {"tipo": "reuniao", "op": "entrar", "link": m.group(0) if m else ""}
    if re.search(r"\b(le|ler|leia|ocr|transcreve|transcrever)\b.*\b(tela|arquivo|imagem|print)\b", t):
        return f"{ok}", {"tipo": "ocr", "op": "arquivo" if re.search(r"arquivo|imagem|print", t) else "tela"}
    m = re.search(r"\b(converte|converter|transforma|comprime|compacta|zipa)\b.*\b(pdf|png|jpg|jpeg|webp|zip)\b", t)
    if m:
        return f"{ok}", {"tipo": "shelf", "op": "converter", "formato": m.group(2)}
    if re.search(r"\b(comprime|compacta|zipa)\b", t) and ARQUIVO_ATUAL[0]:
        return f"{ok}", {"tipo": "shelf", "op": "converter", "formato": "zip"}
    if re.match(r"^(o que (e|sao|significa)|quem (e|foi|sao|ganhou|descobriu|inventou)|quando (foi|aconteceu|nasceu)|onde (fica|nasceu)|quanto (custa|vale|e)|qual (e|foi|era) (a|o) |como (se )?(faz|funciona|fazer)|me explica|explica|por que|me fala sobre|fala sobre|conta sobre)", t) and not re.search(r"\b(voce|jarvis|seu nome|minha|meu)\b", t):
        return f"{ok} Um instante.", {"tipo": "responder", "consulta": t}
    # "pergunta pro ChatGPT X": abre o ChatGPT numa janelinha com a pergunta (gratis; a resposta fica la)
    _verbo = r"(?:pergunta|pergunte|perguntar|pesquisa|pesquise|pesquisar|busca|busque|buscar|procura|procure|procurar|ve|veja|ver|abre|abra)"
    _gpt = r"(?:o\s+)?(?:t?chat\s?(?:g\s?p?\s?t|j\s?p\s?t|gp)|gpt)"   # a voz escreve "chat GT", "chat GPT", "chatgpt"...
    m = (re.match(rf"^{_verbo}\s+(?:(?:pro|para o|pra|ao|no|com o|la no)\s+)?{_gpt}\s*(?:sobre\s+|se\s+|por\s+)?(.+)$", t)
         or re.match(rf"^(?:{_verbo}\s+)?(.+?)\s+(?:no|pro|com o|pelo|ao)\s+{_gpt}$", t))
    if m and m.group(1).strip():
        termo = m.group(1).strip()
        orig = unicodedata.normalize("NFC", fala).lower().strip(" .!?,;")
        if len(orig) == len(t):                      # devolve os acentos ("pão", "França") para o ChatGPT
            termo = orig[m.start(1):m.end(1)].strip()
        return f"{ok} Abrindo o ChatGPT.", {"tipo": "pesquisar", "site": "chatgpt", "termo": termo, "popup": True}
    if re.match(rf"^{_verbo}\s+(?:o\s+)?{_gpt}$", t):             # "abre o ChatGPT" sem pergunta
        return f"{ok} Abrindo o ChatGPT.", {"tipo": "abrir_site", "alvo": "https://chatgpt.com"}
    if _RE_ATUAL.search(t) and not re.search(r"\b(voce|jarvis|minha|meu|meus|minhas|lembrete|alarme|timer)\b", t):
        return f"{ok} Um instante.", {"tipo": "responder", "consulta": t}
    m = re.match(r"^(?:pesquisa|pesquisar|busca|buscar|procura|procurar)\s+(.+)$", t)
    if m:
        c = m.group(1)
        site = next((x for x in ("youtube", "grok", "bing", "perplexity", "google") if re.search(rf"\b{x}\b", c)), "")
        popup = bool(re.search(r"\bpop-?up\b", c))
        termo = re.sub(r"\b(no|na|pelo|em)?\s*(youtube|google|bing|grok|perplexity)\b", " ", c)
        termo = _tirar_artigos(re.sub(r"\s+", " ", re.sub(r"\b(em\s+)?pop-?up\b", " ", termo)))
        if site or popup:
            return f"{ok} Pesquisando.", {"tipo": "pesquisar", "site": site or "google", "termo": termo, "popup": popup}
        return f"{ok} Pesquisando.", {"tipo": "responder", "consulta": termo}

    # criar evento na Agenda do Google: ainda nao da (so leitura). Avisa em vez de virar lembrete com a frase inteira
    if _RE_AGENDA.search(t) and _RE_CRIAR_EVENTO.search(t) and not _RE_RECADO.search(t):
        return ("Ainda não consigo criar eventos na sua Agenda do Google, só ler. "
                "Se quiser, diga: me lembra de cortar o cabelo dia 21 às 19 horas, que eu crio um lembrete."), {"tipo": "nada"}

    # frases do seu jeito: "quando eu disser X, responda Y" (guardadas em jarvis_config.json -> "frases")
    m = re.fullmatch(r"(?:jarvis,? )?(?:quando|sempre que|toda vez que|se) eu (?:disser|falar|dizer)\s+(.{2,60}?),?\s+(?:voce |vc )?(?:responde|responda|diz|diga|fala|fale|me responde)\s+(?:que\s+)?(.{2,200})", t)
    if m:
        orig = _recorte_original(fala, m.group(2)) if "_recorte_original" in globals() else m.group(2)
        return frase_aprender(m.group(1), orig)
    m = re.fullmatch(r"(?:jarvis,? )?(?:esquece|esqueca|apaga|apague|tira) a frase\s+(.{2,60})", t)
    if m:
        return frase_esquecer(m.group(1)), {"tipo": "nada"}
    if re.fullmatch(r"(?:jarvis,? )?(?:quais|que) frases (?:voce )?(?:aprendeu|sabe|conhece)|(?:lista|mostra) (?:as )?(?:minhas )?frases", t):
        fr = _config().get("frases") or []
        if not fr:
            return "Ainda não aprendi nenhuma. Diga: quando eu disser bom dia, responda bom dia, chefe.", {"tipo": "nada"}
        return "Aprendi estas: " + "; ".join(f"{x.get('gatilho')}: {x.get('resposta')}" for x in fr[:8]) + ".", {"tipo": "nada"}
    for fr in (_config().get("frases") or []):
        g = _sem_acento(str(fr.get("gatilho", ""))).strip(" .!?,;")
        if g and re.fullmatch(rf"(?:jarvis,?\s+)?{re.escape(g)}(?:,?\s+jarvis)?", t):
            return str(fr.get("resposta", "")).replace("{nome}", NOME), {"tipo": "nada"}

    # "procura atualizacao", "tem atualizacao?", "atualiza o jarvis"
    if len(t) < 60 and re.search(r"\b(procur\w*|verific\w*|ve|olha|busca\w*|tem|checa\w*)\b.*\batualiza(cao|coes|r)\b|"
                                 r"^(?:se )?atualiz\w*(?: o)?(?: jarvis| voce)?(?: agora)?$", t):
        if PROCURAR_ATT[0] is not None:
            PROCURAR_ATT[0]()
            return "Vou olhar o GitHub. Se tiver versão nova, eu baixo e reinicio sozinho.", {"tipo": "nada"}
        return "Agora não consigo procurar atualização. Tente pelo menu da ilha.", {"tipo": "nada"}

    # hora e data: resposta na hora, com o cartao do relogio na ilha
    r_hora = _resposta_hora(t)
    if r_hora:
        return r_hora, {"tipo": "nada"}

    # saude do PC: "faz um diagnostico do PC", "como esta o PC", "o PC ta lento"
    r_saude = _resposta_saude(t)
    if r_saude:
        return r_saude, {"tipo": "nada"}

    # futebol: "placar do flamengo", "como ta o jogo do corinthians", "me avisa dos gols do palmeiras", "jogos de hoje"
    m = re.search(r"\b(?:placar|resultado|como (?:ta|esta|foi) o jogo|quanto (?:ta|esta|ficou) o jogo|avisa (?:dos|os|quando sair) gols?)\s+(?:do|da|de|dos)\s+(.{3,30})", t)
    if m and not re.search(r"\b(eleicao|votos?)\b", t):
        seguir = bool(re.search(r"\bavisa\b", t))
        time_nome = re.sub(r"\s+(hoje|agora|ai|por favor|jarvis)$", "", m.group(1).strip())
        return "Um instante.", {"tipo": "futebol", "time": time_nome, "seguir": seguir}
    if re.search(r"\b(jogos de hoje|jogos de futebol|tem jogo (hoje|agora)|placar dos jogos|jogos ao vivo)\b", t):
        return "Um instante.", {"tipo": "futebol", "time": ""}

    # contagem de dias: "conta os dias para a viagem em 20 de janeiro" / "quantos dias faltam para a viagem"
    m = re.search(r"\b(?:conta|contar|faz|cria|crie|comeca)\s+(?:uma\s+)?(?:contagem|os dias|a contagem)(?:\s+regressiva)?\s+(?:ate|para|pro|pra)\s+(?:o |a |os |as )?(.+?)\s+(?:em|no dia|dia|que e|que cai)\s+(?:dia\s+)?(\d{1,2})(?:\s*(?:/|de)\s*)(\d{1,2}|[a-z]+)(?:\s*(?:/|de)\s*(\d{4}))?", t)
    if m:
        mes_txt = m.group(3)
        mes = int(mes_txt) if mes_txt.isdigit() else _MESES.get(mes_txt, 0)
        if 1 <= mes <= 12:
            return contagem_criar(_recorte_original(fala, m.group(1)), int(m.group(2)), mes, int(m.group(4) or 0)), {"tipo": "nada"}
    m = re.search(r"\bquantos dias (?:faltam|falta)\s+(?:para|pro|pra|ate)\s+(?:o |a |os |as )?(.+)", t)
    if m:
        alvo = m.group(1).strip()
        for c in _config().get("contagens") or []:
            if _sem_acento(c.get("nome", "")).startswith(alvo[:12]) or alvo in _sem_acento(c.get("nome", "")):
                d = (dt.date.fromisoformat(c["data"]) - dt.date.today()).days
                return (f"Faltam {d} dias para {c['nome']}." if d > 1 else "É amanhã!" if d == 1 else "É hoje!"), {"tipo": "nada"}

    # agradecimento: resposta de amigo na hora, sem passar pelo modelo
    if re.fullmatch(r"(?:muito |mto )?(?:obrigad[oa]|brigad[oa]|valeu|vlw|tmj|show)(?: demais| mesmo| viu)?(?: jarvis| cara| mano| amigo)?", t):
        if _tom() == "amigo":
            return random.choice(["Tamo junto!", "Que isso, de boa.", "Tamo junto, cara.", "Imagina, sem stress.", "Tranquilo!"]), {"tipo": "nada"}
        return f"Por nada, {NOME}.", {"tipo": "nada"}

    # fechar programa: so com o "sim" (voz ou botao na ilha); fecha normal, nunca a forca
    try:
        import jarvis_teclas as _TK
    except Exception:  # noqa: BLE001
        _TK = None
    if _TK is not None:
        if _TK.pendente():
            if _TK.eh_sim(t):
                _fechar_card_confirmacao()
                return _TK.confirmar()[1], {"tipo": "nada"}
            if _TK.eh_nao(t):
                _fechar_card_confirmacao()
                return _TK.cancelar(), {"tipo": "nada"}
        _fx = _TK.interpretar_fechar(t)
        if _fx:
            _pode, _frase = _TK.preparar_fechar(*_fx)
            if _pode:
                _card_confirmacao(f"Fechar o {_fx[0]}?", "Fecho do jeito normal; se tiver algo sem salvar, ele pergunta.",
                                  "Fechar", lambda: falar(_TK.confirmar()[1]), lambda: _TK.cancelar())
            return _frase, {"tipo": "nada"}
        # atalhos de teclado por voz ("copia", "nova aba", "aperta control shift n", e os seus em atalhos_voz no config)
        _combo = _TK.interpretar_atalho(t, _config().get("atalhos_voz") or {})
        if _combo:
            if _TK.apertar(_combo):
                _ui("ok", _combo.upper().replace("+", " + "))
                _ui("ocioso")
                return "", {"tipo": "nada"}
            return "Não consegui apertar essas teclas.", {"tipo": "nada"}

    # volume so de um programa ("abaixa o Chrome", "Spotify em 40", "muta o Discord")
    try:
        import jarvis_volapp
        _va = jarvis_volapp.interpretar(t)
    except Exception:  # noqa: BLE001
        _va = None
    if _va:
        return f"{ok}", _va

    # troca de personalidade por voz
    _m = re.fullmatch(r"(?:ativa |muda pra |muda para |coloca |volta pro |volta para )?(?:o )?(?:modo |tom )(sarcastico|mordomo sarcastico|amigo|formal)(?: jarvis)?", t)
    if _m:
        _novo = "sarcastico" if "sarc" in _m.group(1) else _m.group(1)
        definir_tom(_novo)
        return {"sarcastico": "Modo sarcástico ligado. Tente não se arrepender, mano.", "amigo": "Beleza, voltei pro modo amigo.",
                "formal": f"Modo formal ativado, {NOME}."}[_novo], {"tipo": "nada"}

    # ponto de restauracao do Windows: so com o Sim (o Windows ainda pede administrador)
    if len(t) < 70 and re.search(r"\bponto de restauracao\b", t) and re.search(r"\b(cria|criar|crie|faz|fazer|faca|gera)\b", t):
        import jarvis_disco

        def _criar():
            falar(jarvis_disco.criar_ponto_restauracao()[1])
        _card_confirmacao("Criar ponto de restauração?", "O Windows vai pedir permissão de administrador.", "Criar", _criar, lambda: None)
        return "Crio um ponto de restauração? Confirma no cartão da ilha.", {"tipo": "nada"}

    # analise de disco: so le; apagar so com o Aprovar do cartao e vai para a Lixeira
    if len(t) < 60 and re.search(r"\b(analisa|analise|varre|varrer|verifica|confere|limpa|limpar)\b.*\b(disco|armazenamento|espaco)\b|\bespaco (no|do) (disco|pc)\b", t):
        try:
            import jarvis_disco
            jarvis_disco.analisar_e_perguntar(avisar=falar)
        except Exception as e:  # noqa: BLE001
            return f"Não consegui analisar o disco: {_motivo(e)}", {"tipo": "nada"}
        return "Beleza, varrendo Downloads e Área de Trabalho. Só leio, nada some sem o seu Aprovar.", {"tipo": "nada"}

    # bateria dos dispositivos Bluetooth ("qual a bateria do meu fone?")
    if "bateria" in t and len(t) < 70 and re.search(r"\b(fone|mouse|teclado|controle|bluetooth|dispositivo|dispositivos|headset|caixa)\b", t):
        return (bateria_falada(t), {"tipo": "nada"})

    # mutar o proprio Jarvis ("Jarvis, fica mudo", "para de ouvir", "modo reuniao"); o som do PC continua com "mudo"/"silencia"
    if len(t) < 60 and not re.search(r"\b(som|volume|musica|computador|pc|spotify|video)\b", t) and re.search(
            r"\b(muta|mutar|mute|fica mudo|ficar mudo|fique mudo|para de (me )?ouvir|pare de (me )?ouvir|"
            r"nao me escut\w+|nao escuta|modo reuniao|entra em modo reuniao)\b", t):
        return ((f"Fechou, fico mudo. Pra eu voltar a ouvir, clica no microfone da ilha ou usa Control Alt M." if _tom() == "amigo"
                 else f"Ok, {NOME}. Fico mudo. Para eu voltar a ouvir, clique no microfone da ilha ou use Control Alt M."),
                {"tipo": "mutar"})

    # permissao do Claude Code (so quando ha um pedido esperando na ilha)
    if CCL is not None and CCL.pendente() is not None and len(t) < 45:
        if re.search(r"\b(nao permite|nega|negar|nego|recusa|recusar|bloqueia|bloquear|barra)\b", t):
            return f"{ok}", {"tipo": "claude_perm", "decisao": "deny"}
        if re.search(r"\b(permite|permitir|permito|autoriza|autorizar|autorizo|aprova|aprovar|libera|liberar|pode sim|pode executar|pode rodar|pode fazer|manda ver)\b", t):
            return f"{ok}", {"tipo": "claude_perm", "decisao": "allow"}

    # memoria: "guarda na memoria que minha namorada se chama Ana"
    mm = re.search(r"(?is)\b(?:guarda\w*|salva\w*|memoriza\w*|anota\w*|registra\w*|grava\w*)\b(?:\s+(?:isso|ai|a[ií]|tamb[eé]m))?\s+(?:(?:na|em|pra|para)\s+(?:minha\s+|sua\s+)?mem[oó]ria|no\s+(?:meu\s+)?obsidian|no\s+(?:meu\s+)?c[eé]rebro)\s*(?:que|:|,|-)?\s*(?P<fato>.+)$", fala.strip())
    if not mm:
        mm = re.search(r"(?is)^\s*(?:memoriza\w*|guarda\w*)\s+que\s+(?P<fato>.+)$", fala.strip())
    if mm:
        return f"{ok}", {"tipo": "memoria", "op": "guardar", "fato": mm.group("fato").strip()}

    # rotinas
    rr = _rotina_atalho(fala, t, ok)
    if rr:
        return rr

    # versao
    if (len(t) < 50 and re.search(r"\bversao\b", t)
            and not re.search(r"\b(toca|tocar|toque|musica|youtube|spotify|video|cover|ao vivo|japones|ingles|letra|pesquisa|procura)\b", t)
            and (re.search(r"\b(sua|teu|voce|vc|jarvis|ele|esta|estamos|instalada|atual)\b", t)
                 or re.fullmatch(r"(qual|que|me diz|diz|fala|mostra)( a| e a)? versao( dele)?", t.strip(" .?!")))):
        return f"{ok}", {"tipo": "versao"}

    # Todoist por frases curtas: "adicionar na minha lista X para amanha", "adicionar X para hoje", "fazer X para hoje urgente"
    if _todoist_conectado():
        a_td = _todoist_simples(fala, t)
        if a_td:
            return f"{ok}", a_td

    # Todoist: so quando ele diz "todoist" (tarefa sem essa palavra continua sendo cartao do Trello)
    if _RE_TODOIST.search(t):
        if re.search(r"\b(conclu\w*|termin\w*|finaliz\w*|risca\w*|ja fiz|marca\w* como (?:feit|conclu)\w*)\b", t):
            nome_t = re.sub(r"(?i)^\s*(?:jarvis[, ]*)?(?:conclu\w+|termin\w+|finaliz\w+|risca\w*|marca\w* como (?:feit|conclu)\w+|ja fiz)\s+(?:a\s+|o\s+)?(?:tarefa\s+)?", "", fala)
            nome_t = re.sub(r"(?i)\b(?:n[oa]s?|d[oa]s?|pr[oa]|do)?\s*(?:meu\s+|minha\s+)?(?:to-?\s?do-?\s?ist|todoist|tudoist|todois|todoiste|todo ist)\b.*$", "", nome_t)
            return f"{ok}", {"tipo": "todoist", "op": "concluir", "nome": nome_t.strip(" .,:;-")}
        if _RE_CRIAR.search(t) or re.search(r"\b(quero|preciso|vou|queria)\s+(?:de\s+)?(?:criar|adicionar|anotar)\b", t):
            titulo_t, prazo_t = _todoist_extrair(fala)
            return f"{ok}", {"tipo": "todoist", "op": "criar", "titulo": titulo_t, "prazo": prazo_t}
        quando_t = "atrasadas" if re.search(r"\b(atrasad\w*|vencid\w*)\b", t) else "amanha" if "amanha" in t else \
            "semana" if re.search(r"\b(semana|proximos dias)\b", t) else "hoje"
        return f"{ok}", {"tipo": "todoist", "op": "ver", "quando": quando_t}

    # arquivo + Trello: "anexa esse pdf na tarefa X", "cria um cartao com esse briefing"
    _tre = r"\b(trello|trelo|trelho|tarefa|cartao|card)\b"
    if _config().get("trello_key") and (ARQUIVO_ATUAL[0] or _ARQ_CONVERSA["caminho"]) and re.search(_tre, t) and (
            re.search(r"\b(arquivo|pdf|anexo|anexa\w*|briefing|documento|imagem|planilha)\b", t)
            or re.search(r"\b(coloca\w*|poe|manda\w*|envia\w*|sobe|suba|junta\w*|cria\w*|monta\w*)\s+(ele|ela|isso|esse|essa|este|esta)\b", t)):
        anexar = bool(re.search(r"\b(anex\w*|junta\w*|sobe|subir|suba|poe|poem|coloca\w*|colocar|manda\w*|envia\w*|enviar)\b", t)) \
            and not re.search(r"\b(cria\w*|crie|monta\w*|monte|faz|faca|nova|novo)\b", t)
        mc = re.search(r"(?is)\b(?:na|no|ao|a|do|da|de)\s+(?:tarefa|cart[aã]o|card)\s+(?:chamad[ao]\s+|de\s+)?[\"“]?(.+?)[\"”]?\s*(?:do trello|no trello)?\s*$", fala.strip(" .!?"))
        nome_c = (mc.group(1).strip() if mc else "")
        nome_c = re.split(r"[,;]", re.sub(r"(?i)\s*(?:do|no|na)\s+(?:trello|trelo|trelho)\b.*$", "", nome_c))[0].strip()
        if re.fullmatch(r"(?i)(trello|minha area de trabalho|area de trabalho|gente lesa|lesa)", _sem_acento(nome_c).strip()):
            nome_c = ""
        _, lista_c, _ = _separar_cartao(fala) if not anexar else ("", "", "")
        return f"{ok}", {"tipo": "trello", "op": "arquivo", "modo": "anexar" if anexar else "criar", "cartao": nome_c, "lista": lista_c}

    # tarefas = cartoes do Trello (mesmo sem dizer "Trello"). VER e CRIAR sao coisas separadas:
    # so cria quando ha um verbo de criar (cria, adiciona, anota, "quero criar"...); "quero ver minhas tarefas" so mostra.
    if _config().get("trello_key"):
        pend = bool(_TRELLO_PEND[0]) and time.time() - _TRELLO_PEND[0] < 45
        if pend and re.match(r"^\s*(quais|qual|o que|oque|mostra|ver|veja|lista|tenho|tem|abre|como)\b", t):
            _TRELLO_PEND[0] = 0.0            # mudou de ideia: quer ver, nao criar
            pend = False
        if pend:                             # perguntei o titulo, esta e a resposta
            _TRELLO_PEND[0] = 0.0
            if not re.search(r"\b(cancela|cancelar|esquece|deixa pra la|deixa quieto|nao quero)\b", t):
                titulo, lista, prazo = _separar_cartao(fala)
                if titulo:
                    return f"{ok}", {"tipo": "trello", "op": "criar", "titulo": titulo, "lista": lista, "prazo": prazo}
        elif re.search(r"\b(tarefa|tarefas|card|cards|to-?do)\b", t) and not re.search(r"\bnota\b", t):
            if _RE_CRIAR.search(t):
                m = re.search(r"(?is)\b(?:tarefa|card)\b\s*(.*)$", fala)
                resto = m.group(1) if m else ""
                resto = re.sub(r"(?is)\b(?:n[ae]s+[ae]s?|n[ae]ss[ae]|nesta|na|no|em|aqui\s+(?:na|no))?\s*(?:minha\s+)?"
                               r"(?:[aá]rea de trabalho|trello|quadro|lista de tarefas|workspace)\b", " ", resto)
                resto = re.sub(r"(?is)^\s*(?:chamad[ao]|com o nome(?: de)?|de nome|:|de|para|pra)\s*", "", resto.strip(" .,:;-"))
                titulo, lista, prazo = _separar_cartao(resto.strip(" .,:;-"))
                if titulo and len(titulo) > 2 and not re.fullmatch(r"(?i)(uma|a|nova|novo|isso|ai|aqui)", titulo):
                    return f"{ok}", {"tipo": "trello", "op": "criar", "titulo": titulo, "lista": lista, "prazo": prazo}
                return f"{ok}", {"tipo": "trello", "op": "perguntar_titulo"}
            if _RE_VER.search(t) or len(t) < 30:
                quando = ("atrasados" if re.search(r"\b(atrasad\w*|vencid\w*)\b", t) else "amanha" if "amanha" in t
                          else "semana" if "semana" in t else "hoje")
                return f"{ok}", {"tipo": "trello", "op": "resumo", "quando": quando}

    # trello
    if re.search(r"\btrello\b|\b(cartao|cartoes)\b", t):
        if not _config().get("trello_key"):
            return f"{ok}", {"tipo": "trello", "op": "resumo"}
        if _RE_CRIAR.search(t):
            m = re.search(r"(?is)\bcart[aã]o\b\s*(?:chamado|com o nome(?: de)?|de nome|:)?\s*(.+)$", fala)
            if m:
                titulo, lista, prazo = _separar_cartao(m.group(1))
                if titulo:
                    return f"{ok}", {"tipo": "trello", "op": "criar", "titulo": titulo, "lista": lista, "prazo": prazo}
        m = re.search(r"(?is)\b(?:move|mover|mova|passa|passar|passe|coloca|colocar)\b\s+(?:o\s+|a\s+)?cart[aã]o\s+(.+?)\s+\b(?:para|pra|pro)\b\s+(?:a\s+lista\s+|a\s+coluna\s+|o\s+|a\s+)?(.+)$", fala)
        if m:
            return f"{ok}", {"tipo": "trello", "op": "mover", "cartao": m.group(1).strip(" \"'.,"), "lista": m.group(2).strip(" \"'.,")}
        m = re.search(r"(?is)\b(?:conclui|conclua|concluir|finaliza|finalize|finalizar|termina|termine|marca|marque|completa|complete)\b\s+(?:o\s+|a\s+)?(?:cart[aã]o|card)\s+(.+?)(?:\s+como\s+(?:feito|conclu[ií]do|pronto|finalizado))?\s*$", fala.strip(" .!?"))
        if m:
            return f"{ok}", {"tipo": "trello", "op": "concluir", "cartao": m.group(1).strip(" \"'.,")}
        m = re.search(r"(?is)\blista\s+(.+?)(?:\s+(?:do|no)\s+trello)?\s*$", fala.strip(" .!?"))
        if m and re.search(r"\b(o que|quais|mostra|mostrar|le|leia|tem)\b", t):
            return f"{ok}", {"tipo": "trello", "op": "lista", "nome": m.group(1).strip(" \"'.,")}
        if re.search(r"\batrasad", t):
            return f"{ok}", {"tipo": "trello", "op": "resumo", "quando": "atrasados"}
        if re.search(r"\bamanha\b", t):
            return f"{ok}", {"tipo": "trello", "op": "resumo", "quando": "amanha"}
        if re.search(r"\bsemana\b", t):
            return f"{ok}", {"tipo": "trello", "op": "resumo", "quando": "semana"}
        return f"{ok}", {"tipo": "trello", "op": "resumo", "quando": "hoje"}

    # letra da musica na ilha
    if re.search(r"\bletras?\b", t) and not re.search(r"\b(toca|tocar|pesquisa|busca|qual|quem|le|leia)\b", t):
        if re.search(r"\b(para|parar|pare|tira|tirar|desliga|desligar|esconde|esconder|oculta|ocultar|some|chega|nao)\b", t):
            return f"{ok}", {"tipo": "letra_notch", "ligar": False}
        if re.search(r"\b(mostra|mostrar|exibe|exibir|liga|ligar|volta|voltar|coloca|colocar|quero)\b", t):
            return f"{ok}", {"tipo": "letra_notch", "ligar": True}

    # saida de audio (fone, caixas, TV)
    entrada = bool(re.search(r"\b(microfone|entrada)\b", t))
    if re.search(r"\b(qual|que|onde)\b.*\b(saida|dispositivo|som|audio)\b.*\b(esta|ta|tem|usando|atual|ativo)\b", t) or \
       re.search(r"\b(lista|listar|quais|mostra|mostrar)\b.*\b(dispositivos?|saidas?|fones?)\b.*\b(audio|som)\b", t) or \
       re.search(r"\b(lista|listar|quais)\b.*\b(dispositivos?|saidas?) de (audio|som)\b", t):
        return f"{ok}", {"tipo": "audio_status", "entrada": entrada}
    ma = re.search(r"\b(troca|trocar|muda|mudar|passa|passar|coloca|colocar|poe|joga|jogar|manda|mandar|usa|usar|bota|botar|alterna|alternar|volta|voltar)\b(.*)$", t)
    if ma and (re.search(r"\b(audio|som|saida|microfone|entrada)\b", t) or
               re.search(r"\b(fone|fones|headset|headphone|caixa|caixas|alto falantes?)\b", ma.group(2))) and \
       not re.search(r"\b(voz|musica|playlist|timer|volume)\b", t):
        destino = re.sub(r"\b(audio|som|saida|entrada|microfone)\b", " ", ma.group(2)).strip()
        if destino:
            return f"{ok}", {"tipo": "audio_trocar", "destino": destino, "entrada": entrada}

    # habitos: agua, foco, lembretes de horario (remedios etc.)
    if HAB is not None:
        if getattr(HAB, "_TOCANDO", None):          # alarme apitando agora: "ok", "para", "adia 5 minutos"
            m = re.search(r"\b(adia|adiar|soneca|mais|daqui a)\b\D*(\d{1,2})?\s*(min|minuto)", t)
            if m:
                return f"{ok}", {"tipo": "habito", "op": "alarme_adiar", "min": int(m.group(2) or 5)}
            if re.search(r"^(ok|okay|beleza|ta bom|tomei|ja tomei|feito|pronto|sim|ja fiz|fiz|realizei|ja realizei|para|pare|chega|desliga|cala a boca)\b|\b(para|desliga|desligar|parar)\s+(o\s+)?(alarme|apito|barulho)\b", t):
                return f"{ok}", {"tipo": "habito", "op": "alarme_ok"}
        if re.search(r"\b(tomei|ja tomei|acabei de tomar)\b.*\b(remedio|remedios|comprimido|medicacao|vitamina|pilula|insulina|antibiotico)\b", t):
            return f"{ok}", {"tipo": "habito", "op": "tomei"}
        if re.search(r"\bagua\b", t) and re.search(r"\b(lembr\w*|avis\w*)\b", t):
            if re.search(r"\b(para|pare|parar|desliga|desligar|nao precisa|chega|sem)\b", t):
                return f"{ok}", {"tipo": "habito", "op": "agua_intervalo", "min": 0}
            td = _num_digitos(t)
            m = re.search(r"\ba cada\s+(\d+|uma|meia)?\s*(min\w*|hora\w*)", td)
            faixa = re.search(r"\bd[ao]s?\s+(\d{1,2})(?:\s*h\w*)?\s+(?:as|ate|a)\s+(\d{1,2})\b", td)
            if m or faixa or not re.search(r"\b(as|amanha|hoje|daqui|em)\s+\d", td):
                acao = {"tipo": "habito", "op": "agua_intervalo", "min": -1}     # -1 = mantem o intervalo de hoje (ou 1 h)
                if m:
                    q = m.group(1) or "1"
                    n = 1 if q == "uma" else 0.5 if q == "meia" else int(q)
                    acao["min"] = int(n * 60) if m.group(2).startswith("hora") else int(n)
                if faixa and int(faixa.group(1)) < int(faixa.group(2)) <= 24:
                    acao["inicio"], acao["fim"] = int(faixa.group(1)), int(faixa.group(2))
                return f"{ok}", acao
        if re.search(r"\b(agua|copo|copos|garrafa|litro|litros|ml|mililitros)\b", t) or re.search(r"\b(bebi|tomei)\b", t):
            if re.search(r"\b(meta|objetivo)\b", t) and re.search(r"\b(agua|bebida)\b", t):
                ml = HAB.parse_ml(t)
                if ml:
                    return f"{ok}", {"tipo": "habito", "op": "agua_meta", "ml": ml}
            if re.search(r"\b(quanto|quantos|quantas)\b.*\b(bebi|tomei|agua|falta|faltam)\b", t) or re.search(r"\b(como (esta|ta)|status)\b.*\bagua\b", t):
                return f"{ok}", {"tipo": "habito", "op": "agua_status"}
            if re.search(r"\b(bebi|tomei|bebeu|tomou)\b", t) and re.search(r"\b(agua|copo|copos|garrafa|litro|litros|ml)\b", t) and not re.search(
                    r"\b(cafe|suco|cha|cerveja|refri|lembra|lembre|avisa|avise|timer|alarme)\b", t):
                ml = HAB.parse_ml(t)
                tirar = bool(re.search(r"\b(tira|tirar|errei|desfaz|desfazer|remove|apaga)\b", t))
                if ml or re.search(r"\bagua\b", t):
                    return f"{ok}", {"tipo": "habito", "op": "agua_add", "ml": -(ml or 0) if tirar else ml}
        if re.search(r"\b(foco|focar|pomodoro|concentracao|concentrar)\b", t):
            if re.search(r"\b(para|parar|encerra|encerrar|termina|terminar|cancela|cancelar|acabou|chega)\b", t):
                return f"{ok}", {"tipo": "habito", "op": "foco_parar"}
            if re.search(r"\b(como|quanto|falta|status)\b", t):
                return f"{ok}", {"tipo": "habito", "op": "foco_status"}
            seg = parse_duracao(t)
            if not seg:                              # "foco de 5 mintuso": o numero vale como minutos
                m = re.search(r"\b(\d{1,3})\b(?!\s*h)", _num_digitos(t))
                seg = int(m.group(1)) * 60 if m else 0
            return f"{ok}", {"tipo": "habito", "op": "foco_iniciar", "min": max(1, round(seg / 60)) if seg else 25}
        if re.search(r"\b(lembretes|lembrete)\b", t) and re.search(r"\b(quais|lista|listar|mostra|meus|tenho)\b", t) and not re.search(r"\b(cria|criar|me lembra)\b", t):
            return f"{ok}", {"tipo": "habito", "op": "lembretes"}
        if re.search(r"\b(apaga|apagar|remove|remover|cancela|cancelar|deleta|exclui)\b.*\b(lembrete|lembretes)\b", t):
            alvo = re.sub(r".*\b(lembrete|lembretes)\b\s*(de|do|da|para|pra)?\s*", "", t).strip()
            return f"{ok}", {"tipo": "habito", "op": "lembrete_apagar", "texto": alvo}
        r = _lembrete_atalho(fala, t, ok)
        if r:
            return r

    # timers, lembretes e anotacoes
    if re.search(r"\b(cancela|cancelar|para|parar|desliga|apaga)\b.*\b(timer|timers|temporizador|alarme|alarmes|cronometro)\b", t):
        return f"{ok}", {"tipo": "timer_cancelar"}
    if re.search(r"\bquanto (falta|tempo falta)\b", t) and re.search(r"\b(timer|temporizador|alarme|cronometro)\b", t):
        return f"{ok}", {"tipo": "timer_status"}
    tm = parse_timer(t)
    if tm:
        seg, rotulo = tm
        return f"{ok}", {"tipo": "timer", "segundos": seg, "rotulo": rotulo}
    mn = re.match(r"(?is)^\W*(?:anota|anote|anotar|registra|registre)\b[\s:,]*(?:isso|ai|aí|que|uma nota|a nota)?[\s:,]*(.+)$", fala.strip())
    if mn and mn.group(1).strip():
        return f"{ok}", {"tipo": "nota", "texto": mn.group(1).strip()}
    if re.search(r"\b(le|leia|ler|quais|mostra|mostrar)\b.*\b(anotacoes|anotacao|notas rapidas)\b", t):
        return f"{ok}", {"tipo": "notas_ler"}

    # agenda e notificacoes
    if _RE_AGENDA.search(t) and not _RE_CRIAR_EVENTO.search(t) and not _RE_RECADO.search(t):
        _ULTIMA_AGENDA[0] = time.time()
        return f"{ok} Um instante.", {"tipo": "agenda", "quando": _agenda_quando(t)}
    if (time.time() - _ULTIMA_AGENDA[0] < 90 and len(t.split()) <= 6
            and re.search(r"\b(amanha|pra manha|hoje|proximo|proxima)\b", t)):
        _ULTIMA_AGENDA[0] = time.time()        # "e os de amanha?" logo depois de ler a agenda
        return f"{ok} Um instante.", {"tipo": "agenda", "quando": _agenda_quando(t)}
    if re.search(r"\b(notificacao|notificacoes|avisos)\b", t) and re.search(r"\b(le|ler|leia|quais|tenho|fala|mostra|mostrar|ver)\b", t):
        return f"{ok}", {"tipo": "notificacoes"}

    # "bom dia" (so a saudacao) dispara o resumo da manha: clima, agenda e noticias de tech e jogos
    if re.fullmatch(r"(?:(?:oi|ola|e ai|opa)\s+)?(?:jarvis\s+)?bom dia(?:\s+jarvis)?(?:\s+(?:tudo bem|como vai(?: voce)?|chefe|senhor))?",
                    re.sub(r"\s+", " ", re.sub(r"[,.!?;]", " ", t)).strip()):
        return f"{ok} Um instante.", {"tipo": "resumo_dia"}

    # WhatsApp: confirmacao ("sim, manda" / "nao") e novos pedidos ("manda mensagem pro Jose dizendo ...", "responde dizendo ...")
    try:
        z = _zap()
        if z.aguardando():
            r = z.resposta_por_voz(t)
            if r == "sim":
                z.confirmar()
                return f"{ok}", {"tipo": "nada"}
            if r == "nao":
                z.cancelar()
                return "Beleza, não mandei.", {"tipo": "nada"}
            if len(t.split()) <= 3:   # resposta curta que nao e sim nem nao: pergunta de novo (nao vira mensagem nova)
                return "Não entendi. Posso mandar? Diga sim ou não.", {"tipo": "nada"}
        quem = z.esperando_texto()     # "o que eu escrevo?": esta fala e o texto da mensagem
        if quem:
            z.PEDINDO_TEXTO["contato"] = ""
            fone_q = z.PEDINDO_TEXTO.pop("fone", "")
            if re.fullmatch(r"(nada|deixa|deixa pra la|esquece|cancela|cancelar|nao|nao precisa)", t.strip(" .!")):
                return "Beleza, não mando.", {"tipo": "nada"}
            return f"{ok}", {"tipo": "whatsapp", "contato": quem, "fone": fone_q,
                                 "texto": fala.strip()[:1].upper() + fala.strip()[1:]}
        m_ab = re.match(r"^(?:jarvis[, ]*)?(?:abre|abrir|abra|mostra|mostrar|me leva (?:pra|para))\s+(?:o\s+|a\s+|esse\s+|essa\s+|ultimo\s+|ultima\s+)*(conversa|chat|audio|audios|zap|whatsapp)\b\s*(?:do|da|de|com|dele|dela)?\s*(?P<c>.*)$", t)
        if m_ab and m_ab.group(1) in ("conversa", "chat", "audio", "audios") or (m_ab and m_ab.group("c")):
            alvo = (m_ab.group("c") or "").strip()
            if alvo in ("", "dele", "dela", "ultimo", "ultima", "zap", "whatsapp"):
                alvo = z.ultimo_audio() if (m_ab.group(1) in ("audio", "audios") or not z.CAIXA) else (z.CAIXA[-1]["contato"] if z.CAIXA else "")
            if alvo:
                z.abrir_conversa_async(alvo)
                return f"{ok} Abrindo a conversa com {alvo}.", {"tipo": "nada"}
        if ((re.search(_VERBO_ENVIAR, t) or re.search(r"\b(responde|responda|diz|diga|avisa|avise|pergunta|pergunte|fala|fale)\b", t))
                and (re.search(r"\b(dizendo|falando|escrevendo|perguntando|avisando|que|com|se|como|quando|onde)\b", t)
                     or re.search(r"\b(mensagem|msg|zap|whatsapp)\b", t))):
            pedido = z.extrair(fala)
            if pedido:
                return f"{ok}", {"tipo": "whatsapp", "contato": pedido[0], "texto": pedido[1]}
    except Exception as e:  # noqa: BLE001
        print("   WhatsApp: erro no atalho:", str(e)[:80])

    # card de noticias aberto: "proxima noticia", "pula essa", "fecha as noticias"
    if NOTICIAS["ativo"]:
        if re.search(r"\b(fecha|fechar|para|parar|chega|encerra|encerrar|cancela)\b", t) and re.search(r"\b(noticia|noticias|leitura)\b", t):
            noticias_fechar()
            return f"{ok}", {"tipo": "nada"}
        if re.search(r"\b(proxima|proximo|pula|pular|pule|passa|avanca|seguinte)\b", t) and not re.search(
                r"\b(musica|faixa|som|spotify|video)\b", t) and len(t.split()) <= 5:
            noticias_proxima()
            return "", {"tipo": "nada"}           # sem "ta na mao": a proxima noticia ja comeca
    # a cidade da pessoa (para o clima)
    m = re.search(r"\b(?:minha cidade (?:agora )?(?:e|eh|fica em)|(?:eu )?moro (?:em|no|na)|"
                  r"(?:muda|mude|troca|troque|coloca|coloque) (?:a )?(?:minha )?cidade (?:para|pra|em))\s+(.{2,50})$", _sem_acento(fala))
    if m:
        return f"{ok} Um instante.", {"tipo": "minha_cidade", "cidade": fala[m.start(1):].strip(" .!?")}
    if time.time() - _DEEZER_PEND[0] < 60:           # "posso fechar e abrir o Deezer de novo?"
        _DEEZER_PEND[0] = 0.0
        if re.search(r"^(?:sim|pode|claro|isso|ok|beleza|vai|manda|reabre|abre|fecha)\b", t) and len(t.split()) <= 6:
            return f"{ok} Um instante.", _DEEZER_PEND[1]
        if re.search(r"^(?:nao|deixa|cancela|esquece)\b", t) and len(t.split()) <= 6:
            return "Tudo bem, deixei o Deezer como estava.", {"tipo": "nada"}
    if time.time() - _CIDADE_PEND[0] < 90:
        _CIDADE_PEND[0] = 0.0
        resp = re.sub(r"(?i)^\s*(?:(?:eu )?(?:estou|to|tô|tou|fico|é|e) (?:em |no |na )?|em )", "", fala).strip(" .!?")
        if 2 <= len(resp) <= 50 and len(resp.split()) <= 6 and not re.search(
                r"\b(" + _VERBO_PEDIDO + r"|cancela|esquece|deixa|nao|que|qual|quanto|clima|tempo)\b", _sem_acento(resp)):
            return f"{ok} Um instante.", {"tipo": "minha_cidade", "cidade": resp}
    # resumo do dia, clima e noticias
    if re.search(r"\b(resumo do dia|resumo da manha|resumo de hoje|briefing|como esta meu dia|o que tem pra hoje)\b", t):
        return f"{ok} Um instante.", {"tipo": "resumo_dia"}
    if re.search(r"\b(clima|previsao|temperatura|vai chover|vai fazer (frio|calor)|como esta o tempo|que tempo faz|tempo (hoje|amanha|la fora))\b", t):
        quando = "amanha" if "amanha" in t else "hoje"
        m = re.search(r"\b(?:em|de|para|pra)\s+([a-z ]{3,40})$", re.sub(r"\b(hoje|amanha)\b", "", t).strip())
        cidade = ""
        if m and not re.match(r"^(hoje|amanha|agora|la fora)\b", m.group(1).strip()):
            cidade = m.group(1).strip()
        return f"{ok} Um instante.", {"tipo": "clima", "cidade": cidade, "quando": quando}
    if re.search(r"\b(noticia|noticias|manchete|manchetes)\b", t) or (len(t) < 60 and re.search(
            r"\b(novidades (de hoje|do dia)|o que (ta|esta) acontecendo (no mundo|no brasil|hoje)|o que rolou hoje)\b", t)):
        assunto = "geral"
        for chave, palavras in (("jogos", r"jogo|jogos|game|games|videogame"), ("tecnologia", r"tecnologia|tech"), ("economia", r"economia|mercado|financ"),
                                ("esportes", r"esporte|futebol"), ("mundo", r"mundo|internacional")):
            if re.search(palavras, t):
                assunto = chave
                break
        return f"{ok} Um instante.", {"tipo": "noticias", "assunto": assunto}

    # tocar algo no Deezer (o reconhecimento de fala tambem escreve "dizer", "dezer"...)
    m = re.search(r"^(.*?)\s*\b(?:no|na|do|da|pelo|pela|com o)\s+(?:app |aplicativo |programa )?(?:d[ei]e?z+er|diezer|disser)\b(.*)$", t)
    if m and re.search(rf"\b{VERBO_TOCAR}\b", t):
        c = re.sub(rf"^.*?\b{VERBO_TOCAR}\b", " ", t, count=1) if re.search(rf"\b{VERBO_TOCAR}\b", m.group(1)) else \
            re.sub(rf"^.*?\b{VERBO_TOCAR}\b", " ", m.group(2), count=1)
        if m.group(2).strip() and re.fullmatch(rf".*\b{VERBO_TOCAR}\b(?: ai| pra mim| para mim)?", m.group(1).strip()):
            c = m.group(2)                                     # "toca no Deezer Evidencias"
        c = re.sub(r"\b(?:no|na|do|da|pelo|pela|com o)\s+(?:app |aplicativo |programa )?(?:d[ei]e?z+er|diezer|disser)\b.*$", " ", c)
        c = re.sub(r"\b(?:por favor|pra mim|para mim|ai)\b", " ", c)
        c = _tirar_artigos(re.sub(r"\s+", " ", c).strip())
        if re.search(r"\b(?:meu |o )?flow\b", c):
            return f"{ok} Um instante.", {"tipo": "tocar_deezer", "busca": "flow", "consulta": ""}
        if re.search(r"favorit|curtid|mais queridas", c):
            return f"{ok} Um instante.", {"tipo": "tocar_deezer", "busca": "favoritas", "consulta": ""}
        busca = "playlist" if re.search(r"\bplaylist\b", c) else "album" if re.search(r"\b(?:album|disco)\b", c) else \
            "artista" if re.search(r"^(?:musicas? d[aeo]s?|banda|cantora?|artista|grupo|dupla)\b", c) else "musica"
        c = re.sub(r"^(?:minha |a |o )*(?:playlist|album|disco|musicas?|cancao|banda|cantora?|artista|grupo|dupla)\s+(?:chamad[ao] |d[aeo]s? )?"
                   r"(?:(?:banda|cantora?|artista|grupo|dupla)\s+)?", "", c).strip()
        if c:
            return f"{ok} Um instante.", {"tipo": "tocar_deezer", "busca": busca, "consulta": c}

    # musica: favoritas / curtidas no Spotify
    if re.search(rf"\b{VERBO_TOCAR}\b", t) and re.search(r"favorit|curtid", t) and "youtube" not in t:
        return f"{ok} Tocando suas favoritas.", {"tipo": "tocar_spotify", "busca": "favoritas", "consulta": ""}

    # tocar algo no YouTube
    if re.search(rf"\b{VERBO_TOCAR}\b", t) and "youtube" in t:
        c = re.sub(rf"\b{VERBO_TOCAR}\b", " ", t)
        c = re.sub(r"\b(no|na|do|da|pelo)?\s*youtube\b", " ", c)
        playlist = "playlist" in c
        c = re.sub(r"\bplaylist\b", " ", c)
        c = _tirar_artigos(re.sub(r"\s+", " ", c))
        if c:
            return f"{ok} Tocando no YouTube.", {"tipo": "tocar_youtube", "consulta": c, "playlist": playlist}

    # controle de midia e volume
    if re.search(r"\b(pausa|pausar|pause|para a musica|parar a musica|para de tocar)\b", t):
        return f"{ok}", {"tipo": "midia", "alvo": "tocar_pausar"}
    if re.search(r"\b(continua|continuar|retoma|retomar|despausa|despausar)\b", t):
        return f"{ok}", {"tipo": "midia", "alvo": "tocar_pausar"}
    if re.search(r"\b(proxima|proximo|pula|pular|avanca)\b", t):
        return f"{ok}", {"tipo": "midia", "alvo": "proxima"}
    if re.search(r"\b(anterior|volta a musica|voltar a musica)\b", t):
        return f"{ok}", {"tipo": "midia", "alvo": "anterior"}
    if re.search(r"\b(mudo|silencia|silenciar)\b", t):
        return f"{ok}", {"tipo": "midia", "alvo": "mudo"}
    if "volume" in t or re.search(r"\b(aumenta|abaixa|diminui|sobe)\b.*\b(som|volume)\b", t):
        if re.search(r"\b(mais|aumenta|aumentar|sobe|subir|alto)\b", t):
            return f"{ok}", {"tipo": "midia", "alvo": "volume_mais", "vezes": 5}
        if re.search(r"\b(menos|diminui|diminuir|abaixa|abaixar|baixo|reduz)\b", t):
            return f"{ok}", {"tipo": "midia", "alvo": "volume_menos", "vezes": 5}

    if re.search(r"\b(troca|trocar|troque|muda|mudar|mude|usa|usar|use|coloca|volta)\b.*\b(vos|boz)\b", t):
        t = re.sub(r"\b(vos|boz)\b", "voz", t)   # o reconhecimento de fala as vezes escreve "voz" assim

    # mini chat
    if re.search(r"\b(abr\w*|mostr\w*|ve|ver|quero ver)\b", t) and re.search(r"\b(chat|mini chat|historico|nossas conversas|conversas)\b", t):
        return f"{ok}", {"tipo": "chat"}

    # Gmail: responder com rascunho + aprovacao (nada e enviado sem o "enviar")
    _rasc = bool(RASCUNHO) and time.time() - RASCUNHO.get("quando", 0) < 1800
    if _rasc and len(t) < 70 and re.search(r"\b(envia|enviar|envie|manda|mandar|mande|pode enviar|pode mandar|dispara|manda ver)\b", t) \
            and not re.search(r"\bnao\b", t):
        return f"{ok}", {"tipo": "gmail", "op": "enviar"}
    _desc = re.search(r"\b(descart\w*|cancel\w*|esquec\w*|apag\w*|deixa pra la|deixa quieto)\b", t)
    if (_rasc and re.search(r"\bnao (envia|enviar|envie|manda|mandar|mande)\b", t)) or (
            _desc and (re.search(r"\b(rascunho|resposta|e-?mail)\b", t) or (_rasc and len(t) < 30))):
        return f"{ok}", {"tipo": "gmail", "op": "descartar"}
    if _rasc and (re.search(r"\b(mais|menos)\s+(curt\w*|long\w*|formal|informal|direct\w*|direto|simpatic\w*|educad\w*|amigavel|objetiv\w*|seco|caloros\w*)\b", t)
                  or re.search(r"\b(refaz|refaca|reescreve\w*|muda\w*|altera\w*|ajusta\w*|acrescenta\w*|adiciona\w*|inclui\w*|tira|remove\w*|corrige\w*)\b", t)
                  or re.match(r"(e se|coloca|bota|pergunta|diz|fala|avisa)\b", t)):
        return f"{ok}", {"tipo": "gmail", "op": "ajustar", "texto": fala.strip()}
    _mail = re.search(r"\b(e-?mails?|gmail)\b", t)
    _foco_rec = bool(_GMAIL_FOCO["uid"]) and time.time() - _GMAIL_FOCO["quando"] < 900
    if re.search(r"\b(responde\w*|responda|rascunh\w*|redij\w*|redig\w*|escreve\w*|escreva|elabor\w*|monta\w*)\b", t) and (
            _mail or (_foco_rec and re.search(r"\b(ele|ela|esse|essa|isso|dizendo|falando|avisando|confirmando|perguntando|pedindo)\b", t))) \
            and not re.search(r"\b(le|ler|leia)\b", t):
        _m_ins = re.search(r"\b(dizendo|falando|avisando|informando|pedindo|perguntando|confirmando|respondendo|que)\b(.*)$", fala.strip(), re.I | re.S)
        instr = (_m_ins.group(2) if _m_ins else "").strip(" ?.!,")
        _antes = t[:_m_ins.start()] if _m_ins and t else t
        _antes = re.split(r"\s[-–—:,]\s|\?|,", _antes)[0].strip()
        qm = re.search(r"\b(?:e-?mails?|mensagem|gmail|responde\w*|resposta)\s+(?:do|da|de|dos|das)\s+([a-z0-9@._ ]{2,40})$", _antes) or \
            re.search(r"\b(?:do|da|dele|dela)\s+([a-z0-9@._]{2,30})$", _antes)
        quem_r = (qm.group(1).strip() if qm else "")
        if quem_r in ("esse", "essa", "ele", "ela", "ultimo", "ultima", "novo", "nova", "meu", "minha", "mensagem", "gmail", "e-mail", "email", "agora", "hoje"):
            quem_r = ""
        return f"{ok}", {"tipo": "gmail", "op": "rascunho", "de": quem_r, "texto": instr}

    # Gmail
    if re.search(r"\b(e-?mails?|gmail|caixa de entrada|inbox)\b", t):
        if re.search(r"\b(le|ler|leia|resum\w*|abre|mostra)\b", t) and re.search(r"\b(ultimo|novo|nao lido|mais recente|do|da|de)\b", t):
            return f"{ok}", {"tipo": "gmail", "op": "ler", "de": "" if re.search(r"\b(ultimo|novo|nao lido|mais recente)\b", t) and not _quem(t) else _quem(t)}
        if re.search(r"\b(tenho|tem|chegou|novos?|nao lidos?|checa|verifica|confere|olha|alguma|algum)\b", t):
            return f"{ok}", {"tipo": "gmail", "op": "resumo"}

    # conversar sobre o arquivo solto na ilha
    _foco = bool(ARQUIVO_ATUAL[0]) or (_ARQ_CONVERSA["caminho"] and time.time() - _ARQ_CONVERSA["quando"] < 600)
    if _foco and re.search(r"\b(arquivo|pdf|documento|planilha|imagem|foto|texto|contrato|print)\b", t) and re.search(
            r"\b(resum\w*|le|ler|leia|explic\w*|analis\w*|traduz\w*|diz|fala|tem|conta|conclus\w*|pontos|principais|do que|sobre|qual|quais|quanto|quando|quem|onde|que)\b", t):
        resumo = bool(re.search(r"\b(resum\w*|do que (se )?trata|le|ler|leia|principais|sobre o que)\b", t)) and not re.search(
            r"\b(qual|quais|quanto|quando|quem|onde)\b", t)
        return f"{ok}", {"tipo": "arquivo", "pergunta": "" if resumo else t}
    if _ARQ_CONVERSA["caminho"] and time.time() - _ARQ_CONVERSA["quando"] < 180 and re.search(
            r"\b(nele|nela|dele|dela|ai dentro|no mesmo|e (o|a|os|as) )\b", t) and len(t) < 90:
        return f"{ok}", {"tipo": "arquivo", "pergunta": t}

    # trocar de voz pelo nome ou tipo ("usa a voz do Alex", "voz masculina", "volta pra voz padrao", "quais vozes tem")
    if re.search(r"\b(vo[sz]|boz|vozes)\b", t):
        if re.search(r"\b(quais|lista|listar|disponiveis|que vozes)\b", t) and re.search(r"\b(vozes|voz)\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "listar"}
        if re.search(r"\b(troca|trocar|troque|muda|mudar|mude|usa|usar|use|quero|coloca|colocar|poe|ponha|volta|voltar|volte|fica|ativa|ativar|escolhe|seleciona|prefiro|vamos de|bota)\b", t):
            alvo = _voz_por_fala(t)
            if alvo:
                return f"{ok}", {"tipo": "trocar_voz", "modo": "chave", "chave": alvo}

    # trocar / ajustar a propria voz
    if re.search(r"\b(voz|vos|boz|efeito|falando|fala)\b", t) and re.search(r"\b(troca|trocar|muda|mudar|altera|alterar|outra|proxima|ajusta|ajustar|mais|menos|volta|voltar|anterior|tira|tirar|remove|coloca|colocar|poe|aumenta|diminui)\b", t) or re.search(r"\bvoz\s+(numero\s+)?\d", t):
        m = re.search(r"\bvoz\b.*?\b(?:numero\s+)?(\d{1,2})\b", t)
        if m:
            return f"{ok}", {"tipo": "trocar_voz", "modo": "numero", "numero": int(m.group(1))}
        if re.search(r"\bgrave\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "grave"}
        if re.search(r"\b(aguda|fina)\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "aguda"}
        if re.search(r"\befeito\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "efeito_menos" if re.search(r"\b(menos|fraco|leve|tira|remove|reduz)\b", t) else "efeito_mais"}
        if re.search(r"\b(rapido|rapida|depressa)\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "rapida"}
        if re.search(r"\b(devagar|lenta|lento|pausada)\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "lenta"}
        if re.search(r"\b(anterior|volta|voltar)\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "anterior"}
        if re.search(r"\b(troca|trocar|muda|mudar|altera|alterar|outra|proxima)\b", t) and re.search(r"\bvoz\b", t):
            return f"{ok}", {"tipo": "trocar_voz", "modo": "proxima"}

    # perguntas e "pesquisa X": busca, fala e mostra um resumo (sem abrir o navegador)
    quer_navegador = re.search(r"\b(no google|no bing|no grok|no perplexity|no navegador|no chrome|abre|abra|youtube|pop-?up)\b", t)
    if not quer_navegador:
        m = re.match(r"^(?:pesquisa|pesquisar|busca|buscar|procura|procurar|pergunta ao google)\s+(?:sobre\s+|por\s+)?(.+)$", t)
        if m and not re.search(r"\b(voce|jarvis)\b", m.group(1)):
            return f"{ok} Pesquisando.", {"tipo": "responder", "consulta": m.group(1).strip()}
        if re.match(r"^(o que (e|sao|significa)|quem (e|foi|sao|ganhou|descobriu|inventou)|quando (foi|aconteceu|nasceu)|onde (fica|nasceu)|"
                    r"quanto (custa|vale|e)|qual (e|foi|era) (a|o) |como (se )?(faz|funciona|fazer)|me explica|explica|por que)", t) \
                and not re.search(r"\b(voce|jarvis|seu nome|minha|meu|meus|minhas)\b", t):
            return f"{ok} Um instante.", {"tipo": "responder", "consulta": t}

    # pesquisar (abrir no navegador)
    m = re.match(r"^(pesquisa|pesquisar|busca|buscar|procura|procurar)\s+(.+)$", t)
    if m:
        c = m.group(2)
        site = next((s for s in ("youtube", "grok", "bing", "perplexity") if s in c), "google")
        popup = bool(re.search(r"\bpop-?up\b", c))
        c = re.sub(r"\b(no|na|pelo)?\s*(youtube|google|bing|grok|perplexity)\b", " ", c)
        c = re.sub(r"\b(em\s+)?pop-?up\b", " ", c)
        c = re.sub(r"\b(na internet|na web|rapido|rapidamente)\b", " ", c)
        c = _tirar_artigos(re.sub(r"\s+", " ", c))
        if c:
            return f"{ok} Pesquisando.", {"tipo": "pesquisar", "site": site, "termo": c, "popup": popup}

    # abrir um programa simples ("abre o photoshop")
    m = re.match(r"^(abre|abra|abrir|inicia|iniciar|executa|executar)\s+(.+)$", t)
    if m and not re.search(r"\b(e|no|na|nos|nas|com|depois)\b", m.group(2)):
        alvo = _tirar_artigos(m.group(2))
        if alvo and len(alvo.split()) <= 3:
            return f"{ok} Abrindo.", {"tipo": "abrir_app", "alvo": alvo}
    return None


def _ps_codificado(script: str, timeout: int = 20):
    """Roda um script PowerShell sem problemas de aspas (enviado em base64)."""
    import base64

    cod = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return subprocess.run(
        ["powershell", "-NoProfile", "-EncodedCommand", cod],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )


def _tecla_midia(codigo: int, vezes: int = 1) -> None:
    """Simula a tecla de midia de verdade do Windows (play/pause, proxima, volume...)."""
    script = (
        "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
        "public class JK { [DllImport(\"user32.dll\")] public static extern void keybd_event(byte b, byte s, uint f, UIntPtr e); }';"
        f"1..{vezes} | ForEach-Object {{ [JK]::keybd_event({codigo},0,1,[UIntPtr]::Zero); "
        f"[JK]::keybd_event({codigo},0,3,[UIntPtr]::Zero); Start-Sleep -Milliseconds 40 }}"
    )
    _ps_codificado(script)


def _midia_spotify(alvo: str):
    """Controla o player pela conexao oficial. Devolve (ok, texto) ou None se nao der para usar."""
    sp = _spotify_cliente()
    if sp is None:
        return None
    try:
        pb = sp.current_playback()
        if not pb or not pb.get("device"):
            return None
        dev = pb["device"]["id"]
        if alvo == "tocar_pausar":
            if pb.get("is_playing"):
                sp.pause_playback(device_id=dev)
                return True, "pausado"
            sp.start_playback(device_id=dev)
            return True, "continuando"
        if alvo == "proxima":
            sp.next_track(device_id=dev)
            return True, "proxima faixa"
        if alvo == "anterior":
            sp.previous_track(device_id=dev)
            return True, "faixa anterior"
    except Exception as e:  # noqa: BLE001
        print(f"   (Spotify nao conseguiu controlar, usando a tecla de midia: {str(e)[:80]})")
    return None


_SOM_CMD = [None]


def som_comando() -> None:
    """Efeito sonoro de comando executado (como no Kobi): duas notas curtas e suaves, num canal de audio proprio
    (nao corta a voz do Jarvis). Desligar: "som_comando": false no jarvis_config.json."""
    if _config().get("som_comando", True) is False:
        return

    def tocar():
        try:
            taxa = 44100
            if _SOM_CMD[0] is None:
                def nota(freq, dur, amp):
                    tt = np.arange(int(taxa * dur)) / taxa
                    env = np.minimum(1.0, tt / 0.004) * np.exp(-tt * 14.0)
                    return amp * env * (np.sin(2 * np.pi * freq * tt) + 0.25 * np.sin(2 * np.pi * 2 * freq * tt))
                som = np.concatenate([nota(987.8, 0.085, 0.16), nota(1479.98, 0.30, 0.14)])
                _SOM_CMD[0] = np.ascontiguousarray(som.astype(np.float32).reshape(-1, 1))
            with sd.OutputStream(samplerate=taxa, channels=1, dtype="float32") as st:
                st.write(_SOM_CMD[0])
        except Exception as e:  # noqa: BLE001
            print("(som do comando:", str(e)[:60] + ")")
    threading.Thread(target=tocar, daemon=True).start()


def _cartao_musica_depois(espera: float = 0.9) -> None:
    """Depois de um comando de musica, a ilha mostra o cartao com capa e titulo (modelo do Kobi). Espera um pouco
    para o Windows/Spotify trocarem a faixa; o cartao le os dados ao vivo, entao se atualiza sozinho."""
    threading.Timer(espera, lambda: _ui("musica_card", "")).start()


def _resposta_hora(t: str):
    """'que horas sao', 'que dia e hoje': resposta na hora, sem o cerebro, com o cartao do relogio. t sem acento."""
    if len(t) > 60:
        return None   # frase inteira tem que bater: "que horas sao em Toquio" continua com o cerebro
    agora = dt.datetime.now()
    # "aora", "ora": o modelo de voz leve (PC simples) escreve "horas" assim
    if re.fullmatch(r"(?:me )?(?:diz |fala |ve )?(?:que|quais?) (?:a ?)?h?oras? (?:sao|e|tem|ta|esta)(?: agora)?|"
                    r"(?:me )?(?:diz|fala) (?:as|a) horas?(?: agora)?|horas,? por favor", t):
        _ui("hora_card", "")
        return f"São {_hora_falada(agora)}." if agora.hour != 1 else f"É 1 hora{'' if agora.minute == 0 else f' e {agora.minute:02d}'}."
    if re.fullmatch(r"(?:que|qual) (?:dia|data) (?:e|eh) hoje|hoje e que dia|(?:que|qual) (?:e )?a data de hoje", t):
        _ui("hora_card", "")
        dias = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
        meses = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                 "novembro", "dezembro")
        return f"Hoje é {dias[agora.weekday()]}, {agora.day} de {meses[agora.month - 1]}."
    return None


_RE_SAUDE = re.compile(
    r"(?:(?:faz|faca|fazer|roda|rodar|me da|da)\s+(?:um|o)?\s*)?(?:diagnostico|check.?up|checagem|analise|varredura)"
    r"(?:\s+(?:completo|rapido|geral))?(?:\s+(?:do|da|no|na|de)\s+(?:meu |minha )?(?:pc|computador|maquina|sistema|notebook|note))?|"
    r"(?:como|qual)\s+(?:e\s+que\s+)?(?:esta|ta|anda|vai|e)\s+(?:a\s+)?(?:saude\s+do\s+|o\s+|meu\s+|a\s+)?"
    r"(?:pc|computador|maquina|notebook|sistema|memoria|ram|cpu|processador|desempenho)(?:\s+(?:hoje|agora))?|"
    r"(?:saude|status|estado|desempenho)\s+(?:do|da)\s+(?:meu |minha )?(?:pc|computador|maquina|sistema|notebook)|"
    r"(?:o\s+)?(?:pc|computador)\s+(?:ta|esta)\s+(?:lento|travando|pesado|bem)|"
    r"(?:quanto|quanta)\s+(?:de\s+)?(?:memoria|ram)\s+(?:eu\s+)?(?:to|estou|esta|ta)\s+usando")


def _resposta_saude(t: str):
    """'faz um diagnostico do PC', 'como esta o PC', 'o PC ta lento': le RAM, CPU, disco e placa de video na hora,
    responde sem o cerebro e mostra o cartao com Otimizar / Limpar. t sem acento."""
    if len(t) > 70:
        return None
    frase = re.sub(r"^(?:jarvis,?\s+)|(?:,?\s+jarvis)$|(?:,?\s+por favor)$", "", t).strip(" ?.!,")
    if not _RE_SAUDE.fullmatch(frase):
        return None
    try:
        import jarvis_paineis as _JP
    except Exception as e:  # noqa: BLE001
        return f"Não consegui ler o sistema agora: {_motivo(e)}"
    _JP.amostra()
    _JP.top_processos(3)          # dispara a leitura em segundo plano
    time.sleep(0.6)               # a CPU precisa de duas leituras para dar o uso
    _JP._AM["t"] = 0.0
    a = _JP.amostra()
    usada, total, gpu = _JP.vram()
    time.sleep(0.4)
    top = _JP.top_processos(3)
    ram, cpu, disco = a.get("ram_pct", 0.0), a.get("cpu", 0.0), a.get("disco_pct", 0.0)
    livre = a.get("disco_livre", 0.0)
    problemas = []
    if ram >= 85:
        problemas.append("memória")
    if cpu >= 85:
        problemas.append("processador")
    if disco >= 90 or livre < 15:
        problemas.append("disco")
    def _gb(x):
        return f"{x:.1f}".replace(".", ",")
    partes = [f"Memória em {ram:.0f}% ({_gb(a.get('ram_usada', 0))} de {a.get('ram_tot', 0):.0f} GB)",
              f"processador em {cpu:.0f}%", f"disco com {livre:.0f} GB livres"]
    if usada is not None and total:
        partes.append(f"placa de vídeo com {_gb(usada)} de {total:.0f} GB")
    quem = ", ".join(n for n, _ in top[:3]) if top else ""
    if problemas:
        fala = f"Atenção no {' e no '.join(problemas)}. " + ", ".join(partes) + "."
        if quem and "memória" in problemas:
            fala += f" Quem mais usa: {quem}."
    else:
        fala = "Tudo certo com o PC. " + ", ".join(partes) + "."
    card = {"ram": ram, "cpu": cpu, "disco": disco, "livre": livre, "quem": quem, "ok": not problemas,
            "vram": [usada, total] if usada is not None else None}
    _ui("saude_card", json.dumps(card))
    return fala


def controlar_midia(alvo: str, vezes=1):
    codigo = TECLAS_MIDIA.get(alvo)
    if codigo is None:
        return False, "Nao conheco esse comando de midia."
    if alvo in ("tocar_pausar", "proxima", "anterior"):
        r = _midia_spotify(alvo)
        if r is not None:
            return r
    vezes = max(1, min(20, int(vezes or 1)))
    try:
        _tecla_midia(codigo, vezes)
    except Exception as e:  # noqa: BLE001
        return False, f"Nao consegui enviar o comando de midia: {_motivo(e)}"
    return True, ""


def _inteiro(v, padrao: int = 0) -> int:
    """O cerebro as vezes manda "5 minutos", "25" ou nada no lugar do numero."""
    if isinstance(v, (int, float)) and v == v and abs(v) < 1e9:
        return int(v)
    m = re.search(r"-?\d{1,9}", str(v or ""))
    return int(m.group(0)) if m else padrao


def _motivo(e) -> str:
    """O motivo de um erro em palavras comuns, para a tela e a voz. O texto tecnico fica so no log."""
    print("   (erro tecnico:", type(e).__name__, str(e)[:300] + ")", flush=True)
    t = str(e)
    if isinstance(e, RuntimeError) and t and "HTTP" not in t and "Error" not in t and "[" not in t:
        return t[:160].rstrip(".")                       # aviso escrito por nos
    if "CERTIFICATE_VERIFY_FAILED" in t:
        return "o Windows não confirmou que a conexão é segura; confira a data e a hora do PC"
    if isinstance(e, TimeoutError) or "timed out" in t or type(e).__name__ in ("TimeoutExpired", "Timeout", "ReadTimeout"):
        return "demorou demais para responder"
    cod = getattr(e, "code", None) or (re.search(r"HTTP (?:Error )?(\d{3})", t) or [None, None])[1]
    if str(cod) in ("401", "403"):
        return "o acesso foi recusado; conecte de novo em Central > Conexões"
    if str(cod) == "429":
        return "o limite de pedidos foi atingido; tente daqui a pouco"
    if cod:
        return "o serviço respondeu com erro; tente daqui a pouco"
    if isinstance(e, PermissionError):
        return "o Windows não deixou acessar"
    if isinstance(e, FileNotFoundError):
        return "não achei o arquivo ou o programa"
    if isinstance(e, (urllib.error.URLError, ConnectionError)) or "getaddrinfo" in t or "Max retries" in t:
        return "não consegui falar com a internet"
    return "tive um problema interno"


def _erro_claro(e, tipo: str = "") -> str:
    """Um pedido deu erro inesperado: registra tudo no log e devolve uma frase que qualquer pessoa entende."""
    import traceback
    print(f"ERRO na acao '{tipo}':\n" + traceback.format_exc(), flush=True)
    m = _motivo(e)
    return ("Não consegui fazer isso agora. Tenta pedir de outro jeito." if m == "tive um problema interno"
            else f"Não consegui fazer isso agora: {m}.")


def _executar_varias(acoes: list):
    """Varios pedidos na mesma frase, um depois do outro, na ordem falada. Devolve (tudo_ok, texto): o texto junta
    as respostas que precisam ser faladas (clima, conta...) e diz com honestidade o que falhou."""
    falas, falhas, feitas = [], [], 0
    acoes = [a for a in acoes if isinstance(a, dict)]
    # "abre o Spotify" + "toca minha playlist": o tocar ja abre o Spotify e da o play; abrir antes so atrapalhava
    if any(a.get("tipo") == "tocar_spotify" for a in acoes):
        acoes = [a for a in acoes if not (a.get("tipo") == "abrir_app" and "spotify" in str(a.get("alvo", "")).lower())]
    if any(a.get("tipo") == "tocar_deezer" for a in acoes):
        acoes = [a for a in acoes if not (a.get("tipo") == "abrir_app" and "deezer" in str(a.get("alvo", "")).lower())]
    for i, sub in enumerate(acoes[:MAX_ACOES_SEGUIDAS]):
        if not isinstance(sub, dict) or sub.get("tipo") == "varias":
            continue
        try:
            ok, det = executar_acao(sub)
        except Exception as e:  # noqa: BLE001
            ok, det = False, _erro_claro(e, str(sub.get("tipo", "")))
        aplicar_resultado(sub, ok, det, "")          # mesmo efeito na ilha (Abrindo, Anotado...) de um pedido sozinho
        if not ok:
            falhas.append(str(det or "Nao consegui fazer um dos pedidos.").strip())
            continue
        feitas += 1
        if sub.get("tipo") in ACOES_COM_RESPOSTA and det:
            falas.append(str(det).strip())
        if sub.get("tipo") in ("abrir_app", "tocar_spotify", "abrir_site") and i < len(acoes) - 1:
            time.sleep(2.0)                          # da tempo do programa abrir antes do proximo passo
    if falhas:
        inicio = "Fiz parte do que você pediu. " if feitas else ""
        return False, (inicio + " ".join(falas + falhas)).strip()
    return True, " ".join(falas)


def executar_acao(acao):
    """Executa uma das poucas acoes permitidas. Devolve (ok, texto_do_resultado)."""
    if not isinstance(acao, dict):
        return True, ""
    tipo = str(acao.get("tipo", "")).lower()
    if tipo == "varias":
        return _executar_varias(acao.get("acoes") or [])
    try:
        if tipo == "mutar":
            MUDO_PENDENTE[0] = True      # o mudo liga ao fim da fala de confirmacao
            return True, ""
        if tipo == "abrir_app":
            alvo = str(acao.get("alvo", "")).strip()
            if not alvo:
                return False, "Nao entendi qual programa abrir."
            if _sem_acento(alvo).lower() == "deezer":      # aberto por aqui, ele aceita o "toca ... no Deezer" depois
                import jarvis_deezer
                if jarvis_deezer.abrir_programa():
                    return True, "Deezer"
            # lista em cache ou atalho do menu Iniciar: abre na hora, sem PowerShell
            nome_rapido = _abrir_app_rapido(alvo) or _abrir_atalho(alvo)
            if nome_rapido:
                return True, nome_rapido
            try:
                r = _ps(SCRIPT_ABRIR_APP, _APELIDOS_APP.get(_sem_acento(alvo).strip(), alvo), timeout=45)
            except subprocess.TimeoutExpired:
                return False, f"O Windows demorou demais para achar o {alvo}. Tenta de novo em alguns segundos."
            if r.returncode == 0:
                return True, (r.stdout or alvo).strip()
            chave = _sem_acento(alvo).strip()
            if chave in SITES_CONHECIDOS:
                _abrir_url("https://" + SITES_CONHECIDOS[chave])
                return True, SITES_CONHECIDOS[chave]
            return False, f"Nao encontrei um programa chamado {alvo} instalado."
        if tipo == "abrir_site":
            url = _url_segura(str(acao.get("alvo", "")))
            if not url:
                return False, "Esse endereco nao parece valido."
            _abrir_url(url)
            return True, url
        if tipo == "pesquisar":
            base = SITES_BUSCA.get(str(acao.get("site", "google")).lower(), SITES_BUSCA["google"])
            termo = str(acao.get("termo", "")).strip()
            if not termo:
                return False, "Nao entendi o que pesquisar."
            if acao.get("popup") and BUSCA is not None:
                return True, BUSCA.abrir_avancado(termo, str(acao.get("site", "google")), popup=True)
            url = base + urllib.parse.quote_plus(termo)
            _abrir_url(url)
            return True, url
        if tipo == "minha_cidade":
            return definir_cidade(str(acao.get("cidade") or ""))
        if tipo == "clima":
            return obter_clima(str(acao.get("cidade", "")), str(acao.get("quando", "hoje")))
        if tipo == "calc":
            if CALC is None:
                return False, "A calculadora nao carregou."
            r_calc = CALC.responder(str(acao.get("pergunta", "")))
            return (True, r_calc) if r_calc else (False, "Nao entendi a conta. Fala tipo: quanto e 100 dolares em reais.")
        if tipo == "whatsapp":
            fone = re.sub(r"\D", "", str(acao.get("fone") or ""))
            import jarvis_lugares as _lug        # so aceita numero que veio da busca de lugares, nunca um inventado pela IA
            if fone not in [x["fone"] for x in _lug.ESTADO["lugares"]]:
                fone = ""
            return _zap().preparar(str(acao.get("contato", "")), str(acao.get("texto", "")), fone)
        if tipo == "lugares":
            if acao.get("op") == "escolher":
                return lugares_escolher(_inteiro(acao.get("n"), -1))
            if acao.get("op") == "bairro":
                cfg = _config()
                cfg["bairro"] = str(acao.get("nome") or "").strip()
                _salvar_config(cfg)
                return True, f"Anotado: seu bairro e {cfg['bairro']}."
            return lugares_procurar(acao.get("pedido") or {})
        if tipo == "noticias":
            return obter_noticias(str(acao.get("assunto", "geral")), _inteiro(acao.get("quantas"), 5))
        if tipo == "resumo_dia":
            return resumo_dia()
        if tipo == "futebol":
            return placar_futebol(str(acao.get("time", "")), bool(acao.get("seguir")))
        if tipo == "tocar_deezer":
            r = tocar_deezer(acao)
            if r[0]:
                _cartao_musica_depois()
            return r
        if tipo == "tocar_spotify" and not str(_config().get("spotify_client_id", "")).strip():
            import jarvis_deezer
            if jarvis_deezer.executavel():          # quem usa Deezer e nao conectou o Spotify nao precisa dizer "no Deezer"
                return executar_acao({**acao, "tipo": "tocar_deezer"})
        if tipo == "tocar_spotify":
            r = tocar_spotify(acao)
            if r and r[0]:
                _cartao_musica_depois()
            return r
        if tipo == "video":
            return video_link(str(acao.get("url", "")), str(acao.get("modo", "perguntar")))
        if tipo == "tocar_youtube":
            return tocar_youtube(acao)
        if tipo == "timer":
            return criar_timer(_inteiro(acao.get("segundos"), 0), str(acao.get("rotulo", "")))
        if tipo == "timer_cancelar":
            return cancelar_timers()
        if tipo == "timer_status":
            return status_timers()
        if tipo == "nota":
            _ponte_enfileirar("nota", str(acao.get("texto", "")))
            return salvar_nota(str(acao.get("texto", "")))
        if tipo == "notas_ler":
            return ler_notas_voz()
        if tipo == "responder":
            return responder_pergunta(str(acao.get("consulta", "")))
        if tipo == "agenda":
            return falar_agenda(str(acao.get("quando", "hoje")))
        if tipo == "notificacoes":
            return falar_notificacoes()
        if tipo == "memoria":
            return True, memoria_guardar(str(acao.get("fato", "")))
        if tipo == "rotina":
            op = acao.get("op", "")
            if op == "executar":
                return True, rotina_executar(str(acao.get("nome", "")))
            if op == "criar":
                return True, rotina_criar(str(acao.get("nome", "")), [p for p in acao["passos"]] if isinstance(acao.get("passos"), (list, tuple)) else [])
            if op == "apagar":
                return True, rotina_apagar(str(acao.get("nome", "")))
            if op == "listar":
                return True, rotina_listar()
            return True, "Diga assim: cria a rotina modo estudo com abrir o Chrome, tocar lofi e iniciar um foco de 25 minutos."
        if tipo == "habito":
            if HAB is None:
                return False, "O modulo de habitos nao carregou."
            HAB.garantir()
            op = acao.get("op", "")
            if op == "agua_add":
                return HAB.agua_add(_inteiro(acao.get("ml"), 0))
            if op == "agua_status":
                return HAB.agua_status()
            if op == "agua_intervalo":
                return HAB.agua_intervalo(_inteiro(acao.get("min"), 60), acao.get("inicio"), acao.get("fim"))
            if op == "agua_meta":
                return HAB.agua_meta(_inteiro(acao.get("ml"), 0))
            if op == "foco_iniciar":
                return HAB.foco_iniciar(_inteiro(acao.get("min"), 25))
            if op == "foco_parar":
                return HAB.foco_parar()
            if op == "foco_status":
                return HAB.foco_status()
            if op == "lembrete_criar":
                _ponte_enfileirar("lembrete", str(acao.get("fala", "")))
                return HAB.lembrete_criar(str(acao.get("fala", "")))
            if op == "lembrete_em":
                _ponte_enfileirar("lembrete", str(acao.get("texto", "")), {"em_segundos": _inteiro(acao.get("seg"), 0)})
                return HAB.lembrete_em(str(acao.get("texto", "")), _inteiro(acao.get("seg"), 0))
            if op == "lembrete_perguntar":
                _LEMB_PEND.update(texto=str(acao.get("texto", "")), quando=time.time())
                return True, "Claro. Para quando? Pode dizer, por exemplo, daqui a 20 minutos ou amanha as 9."
            if op == "lembretes":
                return HAB.lembretes_listar()
            if op == "lembrete_apagar":
                return HAB.lembrete_apagar(str(acao.get("texto", "")))
            if op == "tomei":
                return HAB.remedio_tomei()
            if op == "alarme_ok":
                ks = list(HAB._TOCANDO)
                r = HAB.alarme_ok(ks[-1]) if ks else (True, "Ok.")
                _ui("alarme_fechar", "")
                return r
            if op == "alarme_adiar":
                ks = list(HAB._TOCANDO)
                _ui("alarme_fechar", "")
                return HAB.alarme_adiar(ks[-1], _inteiro(acao.get("min"), 5)) if ks else (False, "Nenhum alarme tocando.")
            return False, "Nao entendi o que fazer com os habitos."
        if tipo == "chat":
            if ABRIR_CHAT[0]:
                ABRIR_CHAT[0]()
                return True, "Abri o chat."
            return False, "O chat so existe com a ilha ligada."
        if tipo == "gmail":
            return gmail_acao(acao)
        if tipo == "arquivo":
            return arquivo_acao(acao)
        if tipo == "trocar_voz":
            return trocar_voz(acao)
        if tipo == "trello":
            return trello_acao(acao)
        if tipo == "reuniao":
            return reuniao_acao(acao)
        if tipo == "ata_trello":
            return ata_trello_acao(acao)
        if tipo == "ocr":
            return ocr_acao(acao)
        if tipo == "shelf":
            return shelf_acao(acao)
        if tipo == "todoist":
            return todoist_acao(acao)
        if tipo == "claude_perm":
            if CCL is not None and CCL.responder(str(acao.get("decisao", "deny"))):
                return True, "Permitido." if acao.get("decisao") == "allow" else "Negado."
            return True, "Nao ha nenhum pedido de permissao esperando."
        if tipo == "nada":
            return True, ""
        if tipo == "versao":
            num = VERSAO.split(" (")[0].lstrip("v").replace(".", " ponto ")
            return True, f"Estou na versao {num}."
        if tipo == "letra_notch":
            cfg = _config()
            cfg["letra_no_notch"] = bool(acao.get("ligar", True))
            _salvar_config(cfg)
            return True, "Pronto. Vou mostrar a letra na ilha." if cfg["letra_no_notch"] else "Pronto. Parei de mostrar a letra na ilha."
        if tipo == "audio_trocar":
            return trocar_audio(str(acao.get("destino", "")), "Recording" if acao.get("entrada") else "Playback")
        if tipo in ("audio_status", "audio_listar"):
            return status_audio("Recording" if acao.get("entrada") else "Playback")
        if tipo == "midia":
            alvo = str(acao.get("alvo", "")).lower()
            r = controlar_midia(alvo, acao.get("vezes", 1))
            if r and r[0] and alvo in ("proxima", "anterior", "tocar_pausar"):
                _cartao_musica_depois()
            return r
        if tipo == "volume_app":
            import jarvis_volapp
            return jarvis_volapp.executar(acao)
    except Exception as e:  # noqa: BLE001
        return False, _erro_claro(e, tipo)
    return False, "Nao sei fazer essa acao ainda."


MAX_ACOES_SEGUIDAS = 6


def _juntar_acoes(acao):
    """Varios pedidos na mesma frase chegam como lista; viram {"tipo":"varias","acoes":[...]} (o resto do codigo
    espera um dict). Uma lista com uma acao so vira essa acao."""
    if not isinstance(acao, list):
        return acao
    acoes = [a for a in acao if isinstance(a, dict) and a.get("tipo")][:MAX_ACOES_SEGUIDAS]
    if not acoes:
        return None
    return acoes[0] if len(acoes) == 1 else {"tipo": "varias", "acoes": acoes}


def interpretar(resposta_bruta: str):
    """Le o JSON do modelo. Se vier texto solto, trata tudo como fala, sem acao."""
    try:
        dados = json.loads(resposta_bruta)
        fala = str(dados.get("fala", "")).strip()
        return fala, _juntar_acoes(dados.get("acao"))
    except (ValueError, AttributeError):
        achado = re.search(r"\{.*\}", resposta_bruta, re.S)
        if achado:
            try:
                dados = json.loads(achado.group(0))
                return str(dados.get("fala", "")).strip(), _juntar_acoes(dados.get("acao"))
            except (ValueError, AttributeError):
                pass
        return resposta_bruta.strip(), None


# ------------------------------------------------------------------ audio
def gravar() -> np.ndarray:
    """Push-to-talk: Enter inicia, Enter para."""
    input("\n[Enter] para comecar a falar... ")
    blocos = []

    def callback(indata, frames, time, status):
        blocos.append(indata.copy())

    with sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", callback=callback):
        input("Gravando... [Enter] para parar ")
    if not blocos:
        return np.zeros(0, dtype="float32")
    return np.concatenate(blocos)[:, 0]


def _tem_terminal() -> bool:
    try:
        return bool(sys.stdout and sys.stdout.isatty())
    except (AttributeError, ValueError, OSError):
        return False


# Aberto pelo atalho, a saida vai para o jarvis_log.txt: a barra do microfone gravava no disco 10x por segundo
# (o log crescia ~2 MB por hora). So desenha a barra quando ha um terminal de verdade.
_TERMINAL = _tem_terminal()


def _medidor(volume: float, limite: float, falando: bool) -> None:
    """Barra ao vivo do microfone. O '|' marca o nivel a partir do qual conta como fala."""
    if not _TERMINAL:
        return
    largura = 30
    escala = max(limite * 3, 0.03)  # a barra enche quando o volume e ~3x o limite
    cheio = min(largura, int(volume / escala * largura))
    marca = min(largura - 1, int(limite / escala * largura))
    barra = ["#" if i < cheio else "-" for i in range(largura)]
    barra[marca] = "|"
    estado = "GRAVANDO sua fala " if falando else "ouvindo...        "
    sys.stdout.write("\r  mic [" + "".join(barra) + "] " + estado)
    sys.stdout.flush()


NIVEL_MIC = [0.0]        # 0..1: volume atual do microfone (a ilha desenha as barrinhas com isto)
CANCELAR = [False]       # a ilha pede para parar de esperar o seu pedido (botao X)


def cancelar_escuta() -> None:
    CANCELAR[0] = True


FALAR_ATE = [0.0]        # atalho de falar (Ctrl+Alt+O): ate quando vale um pedido sem dizer o nome


def ouvir_agora() -> bool:
    """Atalho de falar: corta a fala em andamento e abre a escuta na hora, sem precisar dizer "Jarvis"."""
    if DITANDO[0]:
        return False
    if _REUNIAO_GRAVADOR[0] is not None:
        _ui("resposta", "Gravando a reunião|||Encerre a gravação (Ctrl+Alt+R) para falar comigo.|||Jarvis")
        return False
    if OUVINTE is None or STT_ATUAL[0] is None:
        _ui("resposta", "Ainda não consigo te ouvir|||A escuta está sendo preparada ou não achei o microfone. Enquanto isso, "
            "me escreva com Ctrl+Alt+J.|||Jarvis")
        return False
    if MUDO[0]:
        definir_mudo(False)
    print("(atalho de falar: ouvindo)", flush=True)
    FALAR_ATE[0] = time.time() + 15
    CANCELAR[0] = False
    if NOTICIAS["ativo"]:
        noticias_fechar()            # senao a leitura seguia para a proxima noticia por cima do pedido
    _CORTE_FALA.set()
    try:
        sd.stop()
    except Exception:  # noqa: BLE001
        pass
    OUVINTE.recomecar = True         # o que o microfone pegou antes do atalho nao entra no pedido
    OUVINTE.limpar()
    _ui("ouvindo")
    return True


def _nome_mic(nome: str) -> str:
    """Nome so com letras e numeros: o mesmo microfone aparece com simbolos diferentes em cada lista do Windows."""
    return re.sub(r"[^a-z0-9]+", " ", _sem_acento(str(nome)).lower()).strip()


def _mic_escolhido():
    """Indice do microfone escolhido no config ("microfone": nome inteiro ou parte dele), ou None (padrao do Windows)."""
    nome = _nome_mic(_config().get("microfone", "") or "")
    if not nome:
        return None
    try:
        apis = [str(a["name"]) for a in sd.query_hostapis()]
        devs = [(i, _nome_mic(d["name"]), apis[d["hostapi"]]) for i, d in enumerate(sd.query_devices())
                if d["max_input_channels"] > 0]
    except Exception:  # noqa: BLE001
        return None
    # a lista MME corta os nomes em 31 letras; se dois ficarem iguais, o DirectSound tem o nome inteiro
    mme = [i for i, n, a in devs if a == "MME" and n and (n == nome or (len(n) >= 12 and nome.startswith(n)))]
    if len(mme) == 1:
        return mme[0]
    for i, n, a in devs:
        if n == nome and "DirectSound" in a:
            return i
    return next((i for i, n, _a in devs if nome in n), mme[0] if mme else None)


def microfones_nomes() -> list:
    """[{nome, padrao}] dos microfones ligados agora, para a Central."""
    try:
        return [{"nome": d["nome"], "padrao": d["padrao"]} for d in listar_audio("Recording", forcar=True)]
    except Exception as e:  # noqa: BLE001
        print("Audio: nao consegui listar os microfones:", str(e)[:120])
        return [{"nome": n, "padrao": False} for n in dict.fromkeys(n for _i, n in microfones())]


def definir_microfone(nome: str) -> None:
    """Escolhe o microfone que o Jarvis escuta ("" = o padrao do Windows). Vale na hora."""
    cfg = _config()
    cfg["microfone"] = str(nome or "")
    _salvar_config(cfg)
    if OUVINTE is not None:
        OUVINTE.trocar = True           # quem troca e a propria escuta, para nao mexer no audio em duas threads


def mic_situacao() -> str:
    """'preparando' (voz ainda carregando), 'sem' (nenhum microfone), 'mudo', 'quieto' (nao chega som) ou 'ouvindo'."""
    if STT_ATUAL[0] is None:
        return "preparando"
    if OUVINTE is None:
        return "sem"
    if MUDO[0]:
        return "mudo"
    return "ouvindo" if time.time() - OUVINTE.t_som < 20 else "quieto"


def microfones():
    """[(indice, nome)] dos microfones disponiveis, para a Central/ilha listarem."""
    try:
        return [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
    except Exception:  # noqa: BLE001
        return []


CALC_MODO = [0.0]     # ate quando qualquer fala vale como conta ("Jarvis, calcule" abre a calculadora)
_RE_SO_CALCULE = re.compile(
    r"(?:(?:me\s+)?(?:ajuda|ajude)\s+(?:a|com)\s+)?(?:(?:abre|abrir|abra|mostra|liga|usa|quero|preciso)\s+(?:de\s+)?(?:a\s+|uma\s+)?)?"
    r"(?:(?:um|uma)\s+)?(?:calcule|calcula|calcular|calculadora|calculo|conta|continha|"
    r"(?:faz|faca|fazer|faça|resolve|resolva)\s+(?:um|uma|uns|umas|essa|esse|a|o)?\s*(?:calculo|calculos|conta|contas|continha|continhas))"
    r"(?:\s+(?:ai|ae|pra mim|para mim|por favor|rapidinho|rapido|ai pra mim))*")


class Ouvinte:
    """Microfone sempre aberto: nada do que voce fala se perde entre uma resposta e outra."""

    def __init__(self):
        self.fila: "queue.Queue[np.ndarray]" = queue.Queue()
        self.mostrar = lambda: True     # a ilha so reage quando isto devolve True (depois de ouvir o nome)
        self.ruido = VOLUME_MINIMO
        self._t_reabriu = 0.0
        self._reaberturas = 0        # reaberturas seguidas sem som (a espera entre elas dobra)
        self._mudos = 0              # quantas vezes seguidas o microfone voltou mudo depois de reabrir
        self.recomecar = False       # atalho de falar: joga fora o que ja foi captado e escuta do zero
        self.trocar = False          # a pessoa escolheu outro microfone na Central
        self.t_som = time.time()     # ultima vez que chegou algum som
        self.dispositivo = _mic_escolhido()  # config "microfone": nome; None = padrao do Windows
        self.stream = self._novo_stream()

    def _novo_stream(self):
        return sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", blocksize=int(TAXA * 0.1), callback=self._callback,
                              device=self.dispositivo)

    def _mic_com_sinal(self):
        """Testa os outros microfones por meio segundo cada e devolve (indice, nome) do primeiro que capta som."""
        try:
            atual = sd.query_devices(self.dispositivo, kind="input")["name"] if self.dispositivo is not None else \
                sd.query_devices(kind="input")["name"]
        except Exception:  # noqa: BLE001
            atual = ""
        vistos = set()
        for i, d in enumerate(sd.query_devices()):
            try:
                nome = str(d.get("name", ""))
                if d.get("max_input_channels", 0) < 1 or nome == atual or nome in vistos:
                    continue
                vistos.add(nome)
                if re.search(r"(?i)mapeador|mapper|mixagem|stereo mix|primary sound|driver de captura", nome):
                    continue
                gravado = sd.rec(int(TAXA * 0.5), samplerate=TAXA, channels=1, dtype="float32", device=i)
                sd.wait()
                if float(np.sqrt(np.mean(gravado ** 2))) > 8e-4:     # tem que captar som de verdade, nao so chiado
                    return i, nome
            except Exception:  # noqa: BLE001
                continue
        return None

    def reabrir(self, motivo: str = "") -> None:
        """Fecha e abre o microfone de novo (dispositivo travou, trocou ou ficou mudo). No maximo 1 vez por minuto."""
        # Microfone mudo de verdade (desligado, headset fora) fazia o Jarvis reabrir o audio a cada minuto por horas;
        # reiniciar o PortAudio tantas vezes derrubava o programa (erro 0xC0000374). Agora espera cada vez mais:
        # 1, 2, 4, 8 min... ate 15 min entre as tentativas, e so reinicia o PortAudio se abrir o microfone falhar.
        espera = min(60 * (2 ** min(self._reaberturas, 4)), 900)
        if time.time() - self._t_reabriu < espera:
            return
        self._t_reabriu = time.time()
        self._reaberturas += 1
        print(f"\n   (microfone sem sinal{': ' + motivo if motivo else ''}; reabrindo)")
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:  # noqa: BLE001
            pass
        for reiniciar in (False, True):
            try:
                if reiniciar:   # atualiza a lista de dispositivos do Windows (microfone USB que caiu e voltou)
                    sd._terminate()
                    sd._initialize()
                self.stream = self._novo_stream()
                self.stream.start()
                self.limpar()
                print("   (microfone reaberto)")
                return
            except Exception as e:  # noqa: BLE001
                if reiniciar:
                    print("   (nao consegui reabrir o microfone:", str(e)[:100], ")")

    def _callback(self, indata, frames, tempo, status):
        if MUDO[0] or DITANDO[0]:
            return          # mudo (ou ditando): nada do microfone e aproveitado pela escuta
        if float(np.abs(indata).max()) > 5e-4:
            self.t_som = time.time()
        self.fila.put(indata[:, 0].copy())

    def _trocar_agora(self) -> None:
        """Passa a escutar pelo microfone que a pessoa escolheu."""
        self.trocar = False
        self.parar()
        try:
            self.dispositivo = _mic_escolhido()
            if self.dispositivo is None:      # microfone ligado depois do Jarvis (ou o padrao mudou): atualiza a lista
                sd._terminate()
                sd._initialize()
                self.dispositivo = _mic_escolhido()
            self.stream = self._novo_stream()
            self.stream.start()
        except Exception as e:  # noqa: BLE001
            print("   (o microfone escolhido nao abriu:", str(e)[:100], ")")
            _ui("resposta", "Esse microfone não abriu|||Voltei para o padrão do Windows. Confira se ele está ligado e tente "
                "de novo em Central > Voz.|||Jarvis")
            cfg = _config()
            cfg["microfone"] = ""
            _salvar_config(cfg)
            self.dispositivo = None
            try:
                self.stream = self._novo_stream()
                self.stream.start()
            except Exception as e2:  # noqa: BLE001
                print("   (nem o padrao abriu:", str(e2)[:100], ")")
        self._mudos = self._reaberturas = 0
        self._t_reabriu = 0.0
        self.t_som = time.time()
        self.limpar()
        print("   (microfone em uso:", _config().get("microfone") or "padrao do Windows", ")")

    def iniciar(self):
        self.stream.start()
        print("Calibrando o ruido do ambiente: fique em silencio por 1 segundo...")
        vols = []
        for _ in range(10):       # microfone que nao manda audio nao trava a abertura: espera 3 s e segue
            try:
                vols.append(float(np.sqrt(np.mean(self.fila.get(timeout=3) ** 2))))
            except queue.Empty:
                print("   (o microfone nao mandou som na abertura; sigo e ajusto depois)")
                break
        self.ruido = max(float(np.mean(vols)), 0.001) if vols else 0.001

    def parar(self):
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:  # noqa: BLE001
            pass

    def limpar(self):
        """Descarta o que foi captado (usado depois que o Jarvis fala, para ele nao ouvir a propria voz)."""
        try:
            while True:
                self.fila.get_nowait()
        except queue.Empty:
            pass

    def _parcial(self, fala: list, est: dict) -> None:
        """Calculadora ao vivo: enquanto voce fala, rele o audio a cada ~0,6 s com o Parakeet (no PC) e, se for
        uma conta, manda para a ilha. So com o Parakeet (o Groq gastaria um pedido por pedaco) e so quando
        voce chamou o Jarvis: conversa em volta nao gasta CPU."""
        if est["parar"] or est["ocupado"] or CALC is None or STT is None or not STT.usar_parakeet():
            return
        if len(fala) < 8 or len(fala) > 150 or time.time() - est["t"] < 0.6:     # de 0,8 s a 15 s de fala
            return
        if _config().get("calc_ao_vivo", True) is False:
            est["parar"] = True
            return
        est["ocupado"], est["t"] = True, time.time()
        audio = np.concatenate(fala).copy()

        def run():
            try:
                texto = STT.transcrever_parakeet(audio) or ""
                ouviu, resto = tirar_chamado(texto)
                if not est["acordado"] and not ouviu:
                    if len(fala) >= 14:          # 1,4 s sem o nome: nao e com o Jarvis, para de reler
                        est["parar"] = True
                    return
                modo = time.time() < CALC_MODO[0]
                r = CALC.conta_ao_vivo(resto if ouviu else texto, modo_calc=modo)
                if r and r.get("expr"):
                    est["conta"] = True
                    if r["expr"] != est.get("ultima"):
                        est["ultima"] = r["expr"]
                        print(f"   [calc] ao vivo: {r['expr']}" + (f" = {r['valor']}" if r.get("valor") else ""))
                        _ui("calc_vivo", json.dumps({**r, "final": False}, ensure_ascii=False))
                elif est.get("conta") is None and len(fala) >= 25 and not modo:
                    est["parar"] = True          # 2,5 s e nada de conta: e outro pedido (com a calculadora aberta, segue tentando)
            except Exception:  # noqa: BLE001
                est["parar"] = True
            finally:
                est["ocupado"] = False

        threading.Thread(target=run, daemon=True).start()

    def frase(self) -> np.ndarray:
        """Espera voce falar e devolve a fala inteira quando voce faz uma pausa longa."""
        parcial = {"t": 0.0, "ocupado": False, "parar": True, "acordado": False}
        antes = []
        fala = []
        silencio = 0
        falando = False
        ativo_ui = None
        t_vivo = time.time()      # ultima vez que o microfone mostrou algum sinal
        t_bloco = time.time()     # ultima vez que chegou audio
        while True:
            if self.trocar:
                self._trocar_agora()
                antes, fala, silencio, falando = [], [], 0, False
                t_vivo = t_bloco = time.time()
            if self.recomecar:
                self.recomecar = False
                antes, fala, silencio, falando, ativo_ui = [], [], 0, False, None
            if not falando:   # acordado (ouviu o nome ou esta na janela de conversa): mostra "Ouvindo" ate expirar
                try:
                    ativo = bool(self.mostrar()) and not MUDO[0] and _REUNIAO_GRAVADOR[0] is None
                except Exception:  # noqa: BLE001
                    ativo = False
                if ativo != ativo_ui:
                    ativo_ui = ativo
                    _ui("ouvindo" if ativo else "ocioso")
            try:
                b = self.fila.get(timeout=0.3)
            except queue.Empty:
                if not MUDO[0] and not DITANDO[0] and time.time() - t_bloco > 5:
                    self.reabrir("nenhum audio chegando")
                    t_bloco = time.time()
                continue
            t_bloco = time.time()
            if _REUNIAO_GRAVADOR[0] is not None:
                continue  # gravando reuniao: mic de comando desligado, so o gravador escuta
            volume = float(np.sqrt(np.mean(b ** 2)))
            limite = max(VOLUME_MINIMO, self.ruido * SENSIBILIDADE)
            NIVEL_MIC[0] = min(1.0, volume / max(limite * 2.5, 1e-6))
            if volume > 3e-4:
                t_vivo = time.time()
                self._mudos = 0
                self._reaberturas = 0
            elif time.time() - t_vivo > 25 and not MUDO[0] and not DITANDO[0]:
                self._mudos += 1
                achado = None
                if self._mudos == 2 and volume < 2e-5 and _config().get("trocar_microfone_sozinho", True) is not False:
                    try:                       # mudo de novo depois de reabrir: procura outro microfone que esteja captando
                        self.stream.stop()
                        self.stream.close()
                    except Exception:  # noqa: BLE001
                        pass
                    achado = self._mic_com_sinal()
                if achado:
                    self.dispositivo = achado[0]
                    self._t_reabriu = 0.0
                    self._mudos = 0
                    print(f"   (troquei para o microfone: {achado[1]})")
                    _ui("resposta", f"Troquei de microfone|||O anterior estava mudo; agora uso: {achado[1]}.|||Jarvis")
                if achado:
                    self._reaberturas = 0
                if self._mudos == 2:
                    self._t_reabriu = 0.0     # a procura acima fechou o microfone: reabre ja
                self.reabrir("microfone mudo ha 25 s")
                t_vivo = time.time()
            _medidor(volume, limite, falando)
            if not falando:
                if volume < limite:  # so aprende o ruido de fundo quando ninguem fala
                    self.ruido = 0.97 * self.ruido + 0.03 * volume
                antes.append(b)
                antes = antes[-5:]
                if volume > limite:
                    falando = True
                    if self.mostrar():
                        _ui("ouvindo")
                    fala = list(antes)
                    silencio = 0
                    parcial = {"t": 0.0, "ocupado": False, "parar": False, "acordado": bool(ativo_ui)}
            else:
                fala.append(b)
                silencio = silencio + 1 if volume < limite * 0.6 else 0
                self._parcial(fala, parcial)
                # fala curta (ex.: so "Jarvis"): termina mais rapido, assim ele responde sem demora
                fim = 6 if (len(fala) <= 22 and not ativo_ui) else int(SILENCIO_FIM * 10)
                if silencio >= fim or len(fala) >= FALA_MAXIMA * 10:
                    break
        if _TERMINAL:
            sys.stdout.write("\r" + " " * 70 + "\r")  # apaga a barra
            sys.stdout.flush()
        # fala longa sem estar acordado = conversa/reuniao ao redor: nao gasta CPU transcrevendo
        if not ativo_ui and len(fala) > 110:
            return np.zeros(0, dtype="float32")
        audio = np.concatenate(fala)
        return audio if audio.size > TAXA * 0.5 else np.zeros(0, dtype="float32")


OUVINTE = None  # preenchido no main (so no modo de escuta continua)


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


# Jeitos que o reconhecimento de voz costuma escrever "Jarvis"
RE_CHAMADO = re.compile(r"\b(jarvis|jarves|jarvi|jarvez|jarbis|jarbas|ja vis|charvis|djarvis|garvis|jervis|jarvs)\b[\s,.!?:;-]*")


def _janela_sem_nome() -> float:
    """Segundos em que ele aceita fala sem o nome depois de uma resposta (0 = sempre exigir 'Jarvis')."""
    try:
        return max(0.0, float(_config().get("janela_sem_nome", 10)))
    except (TypeError, ValueError):
        return 10.0


def nome_ia() -> str:
    """Como a pessoa chama o assistente ("nome_assistente" no config; padrao Jarvis)."""
    return _nome_ia_cfg()


def _re_chamado():
    """Regex do nome. Jarvis tem a lista de grafias conhecidas; um nome proprio aceita "ei/hey/oi" antes."""
    n = _sem_acento(nome_ia())
    if n == "jarvis":
        return RE_CHAMADO, "jarvis"
    partes = [re.escape(x) for x in re.findall(r"\w+", n)]
    if not partes:
        return RE_CHAMADO, "jarvis"
    return re.compile(r"(?:\b(?:ei|ey|hey|oi|o)\b[\s,]*)?\b" + r"[\s,.-]*".join(partes) + r"\b[\s,.!?:;-]*"), n


def tirar_chamado(texto: str):
    """Devolve (ouviu_o_nome, resto_da_frase). Aceita grafias parecidas (Jarvir, Jarves...) e nome personalizado."""
    normal = _sem_acento(texto)
    rx, alvo = _re_chamado()
    m = rx.search(normal)
    if m:
        resto = (texto[: m.start()] + " " + texto[m.end():]).strip(" ,.!?:;-")
        return True, resto
    # Semelhanca com "jarvis" nas primeiras 3 ou ultimas 2 palavras da frase
    palavras = list(re.finditer(r"\w+", normal))
    candidatas = palavras[:3] + palavras[-2:]
    for w in candidatas:
        tok = w.group(0)
        if alvo == "jarvis":
            parece = 5 <= len(tok) <= 8 and tok[0] in "jgch" and difflib.SequenceMatcher(None, tok, "jarvis").ratio() >= 0.75
        else:          # nome personalizado de uma palavra: tolera um erro de grafia (nomes curtos exigem mais)
            parece = (" " not in alvo and len(alvo) >= 3 and abs(len(tok) - len(alvo)) <= 2 and tok[:1] == alvo[:1]
                      and difflib.SequenceMatcher(None, tok, alvo).ratio() >= (0.8 if len(alvo) <= 4 else 0.75))
        if parece:
            resto = (texto[: w.start()] + " " + texto[w.end():]).strip(" ,.!?:;-")
            if alvo != "jarvis":          # "Ei, Maxi, abre..." -> "abre..."
                resto = re.sub(r"^(?:ei|ey|hey|oi)\b[\s,]*", "", resto, flags=re.I).strip(" ,.!?:;-")
            return True, resto
    return False, texto


def _preparar_cuda() -> None:
    """Faz o Windows achar as DLLs do CUDA (cuBLAS/cuDNN) instaladas via pip (pacotes nvidia-*)."""
    try:
        import importlib.util
        spec = importlib.util.find_spec("nvidia")
        pastas = list(spec.submodule_search_locations or []) if spec else []
        for base in pastas:
            for sub_ in os.listdir(base):
                b = os.path.join(base, sub_, "bin")
                if os.path.isdir(b):
                    os.add_dll_directory(b)
                    os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")
    except Exception as e:  # noqa: BLE001
        print("   (cuda: nao achei as bibliotecas nvidia:", str(e)[:80], ")")


# Copia dos modelos de voz (Whisper, licenca MIT) no release "modelos-de-voz" do proprio Jarvis: arquivo -> (bytes, sha256).
# O Hugging Face recusou o download no PC de um cliente ("429 Too Many Requests") e a voz nunca carregava.
WHISPER_URL = "https://github.com/heitormota20-alt/Jarvis/releases/download/modelos-de-voz/whisper-{}-{}"
_WHISPER_COMUM = {
    "tokenizer.json": (2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    "vocabulary.txt": (459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913")}
WHISPER_ARQUIVOS = {
    "small": {"config.json": (2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"), **_WHISPER_COMUM,
              "model.bin": (483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671")},
    "base": {"config.json": (2309, "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a"), **_WHISPER_COMUM,
             "model.bin": (145217532, "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9")}}
_TRAVA_WHISPER = threading.Lock()


def _baixar_conferido(url: str, destino: str, tamanho: int, sha: str) -> None:
    """Baixa para um .parcial, continua de onde parou se a internet cair, e so aceita o arquivo se estiver identico."""
    import hashlib
    parcial, erro, falhas = destino + ".parcial", None, 0
    while falhas < 5:
        ja = os.path.getsize(parcial) if os.path.exists(parcial) else 0
        if ja > tamanho:
            os.remove(parcial)
            ja = 0
        try:
            if ja < tamanho:
                cab = {"User-Agent": "Jarvis-desktop/1.0"}
                if ja:
                    cab["Range"] = f"bytes={ja}-"
                with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=30) as r:
                    with open(parcial, "ab" if ja and r.status == 206 else "wb") as f:
                        while bloco := r.read(1 << 20):
                            f.write(bloco)
            h = hashlib.sha256()
            with open(parcial, "rb") as f:
                while bloco := f.read(1 << 22):
                    h.update(bloco)
            if os.path.getsize(parcial) == tamanho and h.hexdigest() == sha:
                os.replace(parcial, destino)
                return
            if os.path.getsize(parcial) >= tamanho:
                os.remove(parcial)
            erro = RuntimeError("arquivo incompleto")
        except OSError as e:
            erro = e
        depois = os.path.getsize(parcial) if os.path.exists(parcial) else 0
        falhas = 0 if depois > ja else falhas + 1       # avancou um pouco: a internet so esta ruim, continua
        time.sleep(min(10, 2 + falhas * 2))
    raise erro


def modelo_whisper(nome: str) -> str:
    """O que passar ao WhisperModel: a pasta do modelo neste PC (baixando se faltar) ou o nome, para o caminho antigo."""
    arqs = WHISPER_ARQUIVOS.get(nome)
    if not arqs:
        return nome
    pasta = os.path.join(PASTA, "modelos", "whisper-" + nome)

    def completo(p: str, exato: bool) -> bool:
        try:
            return all((os.path.getsize(os.path.join(p, a)) == t) if exato else os.path.getsize(os.path.join(p, a)) > 0
                       for a, (t, _) in arqs.items())
        except OSError:
            return False
    with _TRAVA_WHISPER:                 # a escuta, o ditado e a ata podem pedir ao mesmo tempo
        if completo(pasta, True):
            return pasta
        try:                             # quem ja tinha o modelo do Hugging Face nao baixa de novo
            from faster_whisper.utils import download_model
            velho = download_model(nome, local_files_only=True)
            if completo(velho, False):
                return velho
        except Exception:  # noqa: BLE001
            pass
        t0 = time.time()
        try:
            os.makedirs(pasta, exist_ok=True)
            for a, (tam, sha) in arqs.items():
                alvo = os.path.join(pasta, a)
                if not (os.path.exists(alvo) and os.path.getsize(alvo) == tam):
                    _baixar_conferido(WHISPER_URL.format(nome, a), alvo, tam, sha)
            print(f"   modelo de voz '{nome}' baixado em {time.time() - t0:.0f}s", flush=True)
            return pasta
        except Exception as e:  # noqa: BLE001
            print("   modelo de voz: nosso endereco falhou, tentando o Hugging Face:", type(e).__name__, str(e)[:200], flush=True)
            return nome


def _tem_nvidia() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001
        return True          # na duvida, tenta a placa como antes


def _carregar_stt():
    """Whisper na placa NVIDIA quando possivel (muito mais rapido e alivia a CPU); senao, CPU. Config: stt_dispositivo."""
    global MODELO_STT
    pref = str(_config().get("stt_dispositivo", "auto")).lower()
    if pref == "auto" and not _tem_nvidia():      # sem isto, o PC fraco baixava o modelo grande so para descobrir que nao tem placa
        pref = "cpu"
    if pref in ("auto", "cuda", "gpu"):
        t0 = time.time()
        try:
            _preparar_cuda()
            m = WhisperModel(modelo_whisper(MODELO_STT), device="cuda", compute_type="float16")
            list(m.transcribe(np.zeros(TAXA, dtype="float32"), language="pt", beam_size=1)[0])   # forca o uso da GPU agora
            DISPOSITIVO[0] = "cuda"
            print(f"   voz na placa NVIDIA (cuda) - pronta em {time.time() - t0:.1f}s")
            return m
        except Exception as e:  # noqa: BLE001
            print(f"   GPU indisponivel ({str(e)[:110]}); usando a CPU")
    DISPOSITIVO[0] = "cpu"
    padrao, escolhido = MODELO_STT, _modelo_stt_cpu()
    fios = _fios_stt_cpu()
    print(f"   voz na CPU: modelo '{escolhido}', {fios} nucleo(s)")
    try:
        m = WhisperModel(modelo_whisper(escolhido), device="cpu", compute_type="int8", cpu_threads=fios)
    except Exception as e:  # noqa: BLE001
        if escolhido == padrao:
            raise
        # ex.: PC sem internet na primeira vez com o modelo leve: usa o que ja estava baixado
        print(f"   nao consegui o modelo '{escolhido}' ({str(e)[:90]}); usando '{padrao}'")
        m, escolhido = WhisperModel(modelo_whisper(padrao), device="cpu", compute_type="int8", cpu_threads=fios), padrao
    MODELO_STT = escolhido          # o ditado tambem le este nome para reaproveitar o mesmo modelo
    return m


def _ram_total_gb() -> float:
    try:
        import ctypes

        class _Mem(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("carga", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("livre", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                        ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
        m = _Mem()
        m.len = ctypes.sizeof(m)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.total / 2**30
    except Exception:  # noqa: BLE001
        return 0.0


def _modelo_stt_cpu() -> str:
    """PC fraco sem placa NVIDIA (ate 4 nucleos logicos ou menos de 6 GB de memoria): modelo 'base', ~3x mais leve.
    Config "stt_modelo" ("tiny", "base", "small"...) escolhe na mao."""
    escolhido = str(_config().get("stt_modelo") or "").strip()
    if escolhido:
        return escolhido
    ram = _ram_total_gb()
    if (os.cpu_count() or 4) <= 4 or (0 < ram < 6):
        return "base"
    return MODELO_STT


def _fios_stt_cpu() -> int:
    """Quantos nucleos o reconhecimento de voz usa. Antes usava 4 sempre: num PC de 4 nucleos travava tudo
    enquanto transcrevia. Agora deixa metade livre (no maximo 4). Config "stt_nucleos" muda."""
    try:
        n = int(_config().get("stt_nucleos") or 0)
    except (TypeError, ValueError):
        n = 0
    if n > 0:
        return n
    return max(1, min(4, (os.cpu_count() or 4) // 2))


def _dica_stt() -> str:
    return f"{nome_ia()}, quais são as notícias de hoje? Toca minha playlist no Spotify. Abre o Chrome."


def transcrever(modelo: WhisperModel, audio: np.ndarray) -> str:
    if audio.size < TAXA * 0.4:  # menos de 0,4 s: ignora
        return ""
    if STT is not None and STT.usar_parakeet():          # "quem entende sua voz" = Parakeet (no PC)
        texto = STT.transcrever_parakeet(audio)
        if texto is not None:
            return "" if _eh_fantasma(texto) else texto
    segmentos, _ = modelo.transcribe(
        audio, language="pt", beam_size=1, vad_filter=False,
        initial_prompt=_dica_stt(),
    )
    partes = []
    for s in segmentos:
        # o Whisper "inventa" frase quando ouve silencio ou ruido: descarta o trecho com cara de nao-fala
        if getattr(s, "no_speech_prob", 0) > 0.6 and getattr(s, "avg_logprob", 0) < -0.8:
            continue
        partes.append(s.text.strip())
    texto = " ".join(partes).strip()
    if _eh_fantasma(texto):
        print(f"   (ignorei uma frase que o reconhecimento inventou: {texto!r})")
        return ""
    return texto


# frases que o Whisper costuma inventar em silencio/ruido (vem das legendas de video em que ele foi treinado)
_FANTASMAS = re.compile(
    r"(se inscrev|inscreva-se|ative o sininho|deixe (o )?seu like|obrigad[oa] por assistir|legendas? (pela|por)|"
    r"amara\.org|tchau,? tchau|ate o proximo video|e isso ai,? pessoal|valeu,? galera)")


def _eh_fantasma(texto: str) -> bool:
    t = _sem_acento(texto.lower())
    if not t:
        return False
    return bool(_FANTASMAS.search(t)) and "jarvis" not in t and _sem_acento(nome_ia()) not in t


def _refinar_pedido(audio, fala: str) -> str:
    """Modo Groq: refaz a transcricao do PEDIDO no Whisper grande do Groq (so depois de ouvir o nome).
    Se o Groq falhar (sem internet, limite do dia), fica o texto do PC."""
    if STT is None or not STT.deve_refinar():
        return fala
    t0 = time.time()
    melhor = STT.transcrever_groq(audio, _dica_stt())
    if not melhor or _eh_fantasma(melhor):
        return fala
    ouviu, resto = tirar_chamado(melhor)
    melhor = (resto if ouviu else melhor).strip()
    if melhor:
        print(f"   (Groq {time.time() - t0:.1f}s: {melhor})")
    return melhor or fala


# -------------------------------------------------------------------- Claude
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
MODELO_CLAUDE_PADRAO = "claude-haiku-5-5"  # rapido e barato; para respostas mais profundas use "claude-sonnet-5-5"
EXTRA_CLAUDE = (
    "\n\nVoce esta rodando com o cerebro do Claude: pode usar todo o seu conhecimento para responder perguntas, "
    "em ate 3 frases curtas (a resposta e falada em voz alta). Mantenha SEMPRE o formato JSON descrito."
)


def _chave_claude() -> str:
    return str(_config().get("anthropic_api_key", "")).strip() or os.environ.get("ANTHROPIC_API_KEY", "").strip()


def _usar_claude() -> bool:
    return cerebro_atual() == "claude"


def _modelo_claude() -> str:
    return str(_config().get("modelo_claude", "")).strip() or MODELO_CLAUDE_PADRAO


def _chamar_claude(mensagens, tokens: int = 400, extra=None) -> str:
    sistema = next((m["content"] for m in mensagens if m["role"] == "system"), "") + (EXTRA_CLAUDE if extra is None else extra)
    conversa = [m for m in mensagens if m["role"] != "system"]
    corpo = {"model": _modelo_claude(), "max_tokens": tokens, "system": sistema, "messages": conversa}
    req = urllib.request.Request(
        ANTHROPIC_URL,
        data=json.dumps(corpo).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": _chave_claude(),
            "anthropic-version": "2023-06-01",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            _registrar_limite(ANTHROPIC_URL, r.headers, r.status)
            dados = json.load(r)
    except urllib.error.HTTPError as e:
        _registrar_limite(ANTHROPIC_URL, e.headers, e.code)
        try:
            detalhe = json.load(e).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            detalhe = ""
        raise RuntimeError(f"HTTP {e.code} {detalhe}".strip()) from None
    return "".join(b.get("text", "") for b in dados.get("content", []) if b.get("type") == "text").strip()


def conectar_claude() -> None:
    """Salva a chave da API da Anthropic: jarvis --conectar-claude"""
    chave = getpass.getpass("Cole a chave da API da Anthropic (nao aparece enquanto voce cola): ").strip().strip("\"'")
    if not chave.startswith("sk-ant-"):
        print("Essa chave nao parece valida (deveria comecar com sk-ant-). Nada foi salvo.")
        return
    cfg = _config()
    cfg["anthropic_api_key"] = chave
    cfg.setdefault("modelo_claude", MODELO_CLAUDE_PADRAO)
    _salvar_config(cfg)
    print("Testando a chave...")
    try:
        r = _chamar_claude([{"role": "system", "content": "Responda apenas: ok"}, {"role": "user", "content": "teste"}])
        print(f"Claude respondeu: {r[:60]!r}. Conectado com o modelo {_modelo_claude()}.")
    except Exception as e:  # noqa: BLE001
        print(f"A chave foi salva, mas o teste falhou: {e}")
        print("Confira se a conta tem creditos em console.anthropic.com e rode de novo.")


# ---------------------------------------------------------- Cerebro: qual IA o Jarvis usa
_PROVS = {
    "gemini": {"nome": "Gemini", "chave": "gemini_api_key", "url": "https://aistudio.google.com/apikey", "prefixo": ("AIza", "AQ.")},
    "openai": {"nome": "ChatGPT", "chave": "openai_api_key", "url": "https://platform.openai.com/api-keys", "prefixo": ("sk-",)},
    "claude": {"nome": "Claude", "chave": "anthropic_api_key", "url": "https://console.anthropic.com/settings/keys", "prefixo": ("sk-ant-",)},
    "groq": {"nome": "Groq", "chave": "groq_api_key", "url": "https://console.groq.com/keys", "prefixo": ("gsk_",)},
}
CEREBRO_ESTADO = ["", ""]      # [fase ("", "conectando", "erro"), mensagem]


def _chave_prov(prov: str) -> str:
    if prov == "claude":
        return _chave_claude()
    return str(_config().get(_PROVS[prov]["chave"], "")).strip() if prov in _PROVS else ""


GRATIS = ("groq", "gemini")       # "Automatico gratis": as IAs com plano gratis, nesta ordem (o Groq e o mais rapido)


def cerebro_modo() -> str:
    """O que a pessoa escolheu: 'auto' (Automatico gratis) ou o mesmo que cerebro_atual()."""
    atual = cerebro_atual()
    if atual == "jarvis":
        return "jarvis"
    if "--local" not in sys.argv and _config().get("cerebro") == "auto":
        return "auto"
    return atual


def cerebro_escolher(prov: str) -> None:
    """Central/primeiro uso: a pessoa escolheu este cerebro. 'jarvis' = IA do Jarvis (sem chave)."""
    c = _config()
    c["cerebro"] = prov
    c["ia_jarvis_escolha"] = prov != "jarvis"
    _salvar_config(c)


def cerebro_atual() -> str:
    """'local' (Gemma no Ollama), 'gemini', 'openai', 'claude' ou 'groq'. Sem escolha salva, chave da Anthropic = Claude
    (como antes). No 'auto' devolve a primeira IA gratis com chave; se ela falhar, _nuvens_em_ordem passa para a outra."""
    if "--local" in sys.argv:
        return "local"
    c = _config().get("cerebro")
    if c == "jarvis" or (c in (None, "", "auto", "groq", "gemini") and not _config().get("ia_jarvis_escolha")):
        # IA do Jarvis (sem chave) e o padrao; quem escolher outra IA na Central marca "ia_jarvis_escolha"
        if ia_jarvis_disponivel():
            return "jarvis"
    if c == "local":
        return "local"
    if c == "auto":
        for p in GRATIS + ("openai", "claude"):
            if _chave_prov(p):
                return p
        return "local"
    if c in _PROVS and _chave_prov(c):
        return c
    if not c and _chave_claude():
        return "claude"
    return "local"


# ------------------------------------------------ uso e limite de cada cerebro (Central > Cerebro)
LIMITES: dict = {}            # prov -> {"dia", "pedidos", "erros_limite", "ultimo_limite", "lim", "rest", "janela", "tok_lim", "tok_rest", "t"}
_ARQ_LIMITES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_limites.json")
_HOSTS_IA = {"api.groq.com": "groq", "generativelanguage.googleapis.com": "gemini", "api.openai.com": "openai",
             "api.anthropic.com": "claude"}
_LIM_TRAVA = threading.Lock()
_LIM_SALVO = [0.0]


def _limites_carregar() -> None:
    try:
        with open(_ARQ_LIMITES, encoding="utf-8-sig") as f:
            d = json.load(f)
        if isinstance(d, dict):
            LIMITES.update(d)
    except (OSError, ValueError):
        pass


def _registrar_limite(url: str, cab, status: int) -> None:
    """Guarda quantos pedidos cada IA recebeu hoje e o que ela informa de limite nos cabecalhos da resposta."""
    try:
        host = urllib.parse.urlparse(url).hostname or ""
        prov = _HOSTS_IA.get(host)
        if not prov:
            return
        hoje = dt.date.today().isoformat()
        h = {str(k).lower(): str(v) for k, v in (cab.items() if cab else [])}
        with _LIM_TRAVA:
            if not LIMITES:
                _limites_carregar()
            d = LIMITES.setdefault(prov, {})
            if d.get("dia") != hoje:
                d.clear()
                d["dia"] = hoje
            d["pedidos"] = int(d.get("pedidos", 0)) + 1
            d["status"], d["status_t"] = int(status or 0), time.time()   # a Central mostra se a ultima resposta deu certo
            if status == 429:
                d["erros_limite"] = int(d.get("erros_limite", 0)) + 1
                d["ultimo_limite"] = time.time()
            pref = "anthropic-ratelimit-" if prov == "claude" else "x-ratelimit-"
            lim = h.get(pref + "requests-limit") or h.get(pref + "limit-requests")
            rest = h.get(pref + "requests-remaining") or h.get(pref + "remaining-requests")
            if lim and rest:
                d["lim"], d["rest"] = int(float(lim)), int(float(rest))
                d["janela"] = "dia" if prov == "groq" else "minuto"
            tl = h.get(pref + "tokens-limit") or h.get(pref + "limit-tokens")
            tr = h.get(pref + "tokens-remaining") or h.get(pref + "remaining-tokens")
            if tl and tr:
                d["tok_lim"], d["tok_rest"] = int(float(tl)), int(float(tr))
            d["t"] = time.time()
            if time.time() - _LIM_SALVO[0] > 5:
                _LIM_SALVO[0] = time.time()
                with open(_ARQ_LIMITES, "w", encoding="utf-8") as f:
                    json.dump(LIMITES, f, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        pass


def limite_info(prov: str) -> dict:
    """O que se sabe do uso de hoje dessa IA (vazio se ela nao foi usada hoje)."""
    with _LIM_TRAVA:
        if not LIMITES:
            _limites_carregar()
        d = dict(LIMITES.get(prov) or {})
    return d if d.get("dia") == dt.date.today().isoformat() else {}


def limite_conferir(prov: str) -> None:
    """Faz um pedido minimo (1 pedido da cota) so para a IA informar o limite atual."""
    try:
        if prov == "groq":
            _http_json("https://api.groq.com/openai/v1/chat/completions",
                       {"model": _modelo_nuvem("groq"), "messages": [{"role": "user", "content": "oi"}], "max_tokens": 1},
                       {"Authorization": "Bearer " + _chave_prov("groq")}, timeout=20)
        elif prov in ("gemini", "openai", "claude"):
            _chamar_nuvem(prov, [{"role": "user", "content": "Responda so: ok"}], 5, False) if prov != "claude" else \
                _chamar_claude([{"role": "user", "content": "Responda so: ok"}], 5, "")
    except Exception:  # noqa: BLE001
        pass


def _http_json(url, corpo=None, cab=None, timeout=45):
    req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8") if corpo is not None else None,
                                 # sem User-Agent o urllib se apresenta como "Python-urllib" e a protecao do Groq
                                 # (Cloudflare) devolve 403 mesmo com a chave certa; o teste da chave tinha, por isso passava
                                 headers={"content-type": "application/json", "User-Agent": "Jarvis-desktop/1.0", **(cab or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if corpo is not None:
                _registrar_limite(url, r.headers, r.status)
            return json.load(r)
    except urllib.error.HTTPError as e:
        if corpo is not None:
            _registrar_limite(url, e.headers, e.code)
        try:
            det = json.load(e)
            det = (det.get("error") or {}).get("message", "") if isinstance(det.get("error"), dict) else str(det.get("error", ""))
        except Exception:  # noqa: BLE001
            det = ""
        raise RuntimeError(f"HTTP {e.code} {det}".strip()[:200]) from None


def _versao_num(txt: str) -> float:
    try:
        return float(txt)
    except ValueError:
        return 0.0


def _descobrir_modelo(prov: str, chave: str = "") -> str:
    """Acha o modelo rapido mais novo da conta (os nomes mudam toda hora)."""
    chave = chave or _chave_prov(prov)
    try:
        if prov == "gemini":
            d = _http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", cab={"x-goog-api-key": chave})
            cand = []
            for m in d.get("models", []):
                mm = re.match(r"^models/gemini-(\d+(?:\.\d+)?)-flash$", m.get("name", ""))
                if mm and "generateContent" in m.get("supportedGenerationMethods", []):
                    cand.append((_versao_num(mm.group(1)), "gemini-" + mm.group(1) + "-flash"))
            return max(cand)[1] if cand else "gemini-flash-latest"
        if prov == "openai":
            d = _http_json("https://api.openai.com/v1/models", cab={"Authorization": "Bearer " + chave})
            cand = []
            for m in d.get("data", []):
                mm = re.match(r"^gpt-(\d+(?:\.\d+)?)-mini$", m.get("id", ""))
                if mm:
                    cand.append((_versao_num(mm.group(1)), m["id"]))
            return max(cand)[1] if cand else "gpt-4o-mini"
        if prov == "groq":
            d = _http_json("https://api.groq.com/openai/v1/models", cab={"Authorization": "Bearer " + chave})
            ids = [m.get("id", "") for m in d.get("data", [])]
            for pref in ("llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama-3.1-8b-instant"):
                if pref in ids:
                    return pref
            llama = sorted(i for i in ids if "llama" in i and "guard" not in i)
            return llama[-1] if llama else "llama-3.3-70b-versatile"
    except Exception:  # noqa: BLE001
        pass
    return {"gemini": "gemini-flash-latest", "openai": "gpt-4o-mini", "groq": "llama-3.3-70b-versatile"}.get(prov, "")


def _modelo_nuvem(prov: str) -> str:
    cfg = _config()
    m = str(cfg.get("modelo_" + prov, "")).strip()
    if prov == "claude":
        return _modelo_claude()
    if not m:
        m = _descobrir_modelo(prov)
        c = _config()
        c["modelo_" + prov] = m
        _salvar_config(c)
    return m


_GEMINI_ESPERA = 7                        # s; o Gemini normal responde em 1-3 s (15 s deixava a resposta em ~17 s)
_GEMINI_LEVE = "gemini-flash-lite-latest"  # reserva quando o modelo principal esta lotado
_GEMINI_LOTADO_ATE = [0.0]                 # ate quando pular o principal (lotou ha menos de 10 min)


def _chamar_gemini(mensagens, tokens=400, json_modo=True) -> str:
    sistema = "\n".join(m["content"] for m in mensagens if m["role"] == "system")
    conteudo = [{"role": "model" if m["role"] == "assistant" else "user",
                 "parts": [{"text": m["content"]}] + [{"inline_data": {"mime_type": _mime_b64(b), "data": b}}
                                                     for b in (m.get("images") or [])]}
                for m in mensagens if m["role"] != "system"]
    ger = {"maxOutputTokens": tokens + 1024, "temperature": 0.3}
    if json_modo:
        ger["responseMimeType"] = "application/json"
    corpo = {"contents": conteudo, "generationConfig": ger}
    if sistema:
        corpo["system_instruction"] = {"parts": [{"text": sistema}]}
    cab = {"x-goog-api-key": _chave_prov("gemini")}
    espera = 60 if _tem_imagens(mensagens) else _GEMINI_ESPERA     # paginas de PDF demoram mais que um "oi"

    def pedir(modelo):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
        ger["thinkingConfig"] = {"thinkingBudget": 0}
        try:   # tenta sem "pensar" (rapido); se o modelo nao aceitar, repete normal
            return _http_json(url, corpo, cab, timeout=espera)
        except RuntimeError as e:
            if "HTTP 400" not in str(e):
                raise
            ger.pop("thinkingConfig", None)
            return _http_json(url, corpo, cab, timeout=espera)

    principal = _modelo_nuvem("gemini")
    if time.time() < _GEMINI_LOTADO_ATE[0] and principal != _GEMINI_LEVE:
        try:   # o principal lotou ha pouco: vai direto no leve, sem esperar 15 s de novo
            d = pedir(_GEMINI_LEVE)
            partes = (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
            return "".join(x.get("text", "") for x in partes if not x.get("thought")).strip()
        except Exception:  # noqa: BLE001
            pass
    try:
        d = pedir(principal)
        _GEMINI_LOTADO_ATE[0] = 0.0
    except Exception as e:  # noqa: BLE001
        # modelo lotado ("high demand", 503/429) ou sem resposta: o Flash-Lite costuma seguir rapido.
        # Melhor que cair direto no Gemma local, que leva quase um minuto.
        lotado = isinstance(e, (TimeoutError, OSError)) or any(f"HTTP {c}" in str(e) for c in (429, 500, 503, 504))
        if not lotado or principal == _GEMINI_LEVE:
            raise
        print(f"(Gemini {principal} lotado ou lento: {str(e)[:60]}; tentando o {_GEMINI_LEVE})")
        _GEMINI_LOTADO_ATE[0] = time.time() + 600
        d = pedir(_GEMINI_LEVE)
    partes = (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    return "".join(x.get("text", "") for x in partes if not x.get("thought")).strip()


def _chamar_openai(mensagens, tokens=400, json_modo=True) -> str:
    modelo = _modelo_nuvem("openai")
    mensagens = [{"role": m["role"], "content": [{"type": "text", "text": m["content"]}] + [
                     {"type": "image_url", "image_url": {"url": f"data:{_mime_b64(b)};base64,{b}"}} for b in m["images"]]}
                 if m.get("images") else m for m in mensagens]
    corpo = {"model": modelo, "messages": mensagens, "max_completion_tokens": tokens + 600}
    if json_modo:
        corpo["response_format"] = {"type": "json_object"}
    if modelo.startswith("gpt-5"):
        corpo["reasoning_effort"] = "minimal"
    cab = {"Authorization": "Bearer " + _chave_prov("openai")}
    try:
        d = _http_json("https://api.openai.com/v1/chat/completions", corpo, cab)
    except RuntimeError as e:
        if "HTTP 400" not in str(e) or "reasoning_effort" not in corpo:
            raise
        corpo.pop("reasoning_effort")
        d = _http_json("https://api.openai.com/v1/chat/completions", corpo, cab)
    return ((d.get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()


def _chamar_groq(mensagens, tokens=400, json_modo=True) -> str:
    """Groq: compativel com a API da OpenAI, gratis com limite e muito rapido."""
    corpo = {"model": _modelo_nuvem("groq"), "messages": mensagens, "max_tokens": tokens + 200, "temperature": 0.3}
    if json_modo:
        corpo["response_format"] = {"type": "json_object"}
    d = _http_json("https://api.groq.com/openai/v1/chat/completions", corpo, {"Authorization": "Bearer " + _chave_prov("groq")})
    return ((d.get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()


_AVISO_TROCA = [0.0]


_DESCANSO: dict = {}   # prov -> ate quando pular (chave recusada: 30 min; lotada/limite: 2 min)


def _fim_chave(prov: str) -> str:
    return (_chave_prov(prov) or "")[-6:]


def _chave_recusada(prov: str) -> bool:
    """A chave salva dessa IA ja foi recusada (401/403)? Fica de fora ate a pessoa trocar a chave."""
    fim = _fim_chave(prov)
    return bool(fim) and (_config().get("ia_chave_recusada") or {}).get(prov) == fim


def _por_de_descanso(prov: str, e: BaseException) -> None:
    if prov == "jarvis":           # a IA do Jarvis cuida da propria fila (cota/login em _chamar_jarvis)
        return
    t = str(e).lower()
    cod = getattr(e, "code", None)
    if (cod in (401, 403) or " 401" in t or " 403" in t) and ("invalid" in t or "key" in t or cod == 401 or " 401" in t):
        _DESCANSO[prov] = time.time() + 1800
        try:     # lembra entre aberturas: nao tenta de novo a cada pedido (cada tentativa atrasava a resposta)
            c = _config()
            rec = dict(c.get("ia_chave_recusada") or {})
            if rec.get(prov) != _fim_chave(prov):
                rec[prov] = _fim_chave(prov)
                c["ia_chave_recusada"] = rec
                _salvar_config(c)
                nome = _PROVS.get(prov, {}).get("nome", prov)
                _ui("resposta", f"Chave do {nome} recusada|||O {nome} não aceitou a chave salva. Gere uma nova e troque em "
                                f"Central > Cérebro. Enquanto isso, uso as outras IAs.|||Cérebro")
        except Exception:  # noqa: BLE001
            pass
    elif cod in (401, 403) or " 401" in t or " 403" in t:
        _DESCANSO[prov] = time.time() + 1800
    elif cod in (429, 503) or " 429" in t or " 503" in t or "high demand" in t:
        _DESCANSO[prov] = time.time() + 120


def _nuvens_em_ordem(principal: str) -> list:
    """O cerebro escolhido primeiro; se ele falhar, as outras IAs com chave salva (troca automatica).
    Quem acabou de recusar a chave ou estava lotado fica de fora por um tempo, para nao atrasar cada pedido."""
    ordem = [principal] if (principal in _PROVS or principal == "jarvis") else []
    if principal != "jarvis" and ia_jarvis_disponivel() and _config().get("trocar_ia_sozinho", True) is not False:
        ordem.append("jarvis")          # quem usa a propria chave tem a IA do Jarvis de reserva
    if _config().get("trocar_ia_sozinho", True) is not False:
        ordem += [p for p in ("gemini", "groq", "openai", "claude") if p not in ordem and _chave_prov(p)]
    ordem = [p for p in ordem if not _chave_recusada(p)] or ordem
    agora = time.time()
    livres = [p for p in ordem if _DESCANSO.get(p, 0) < agora]
    return livres or ordem


def _nuvem_com_reserva(mensagens, tokens, json_modo, principal: str) -> str:
    """Tenta as nuvens em ordem; devolve "" se nenhuma respondeu (quem chama cai no Gemma local)."""
    ordem = _nuvens_em_ordem(principal)
    if _tem_imagens(mensagens):          # com imagem, so as que enxergam (o Groq e o Claude daqui nao recebem imagem)
        ordem = [p for p in ordem if p in ("jarvis", "gemini", "openai")]
        if principal in ("jarvis", "gemini", "openai") and principal not in ordem:
            ordem.insert(0, principal)
        if not ordem and ia_jarvis_disponivel():
            ordem = ["jarvis"]
    for p in ordem:
        try:
            if p == "claude":
                r = _chamar_claude(mensagens, tokens, None if json_modo else "\n\nResponda em portugues do Brasil, direto ao ponto.")
            else:
                r = _chamar_nuvem(p, mensagens, tokens, json_modo)
            if r:
                if p != principal and time.time() - _AVISO_TROCA[0] > 600:
                    _AVISO_TROCA[0] = time.time()
                    print(f"({_nome_prov(principal)} falhou: respondi com o {_nome_prov(p)})")
                return r
        except Exception as e:  # noqa: BLE001
            print(f"({_nome_prov(p)} indisponivel: {str(e)[:80]})")
            _ERROS_CEREBRO.append(f"{_nome_prov(p)}: {_motivo_curto(e)}")
            if p != "jarvis":
                _por_de_descanso(p, e)
            elif "cota" not in str(e):
                _DESCANSO["jarvis"] = time.time() + 60     # servidor fora: tenta de novo em 1 min
    return ""


_ERROS_CEREBRO: list = []      # por que cada IA falhou no ultimo pedido (para avisar a pessoa em vez de ficar calado)


def _motivo_curto(e: BaseException) -> str:
    t = str(e).lower()
    cod = getattr(e, "code", None)
    if cod == 429 or "429" in t or "quota" in t or "rate" in t:
        return "limite de uso atingido"
    if cod in (401, 403) or "401" in t or "403" in t or "api key" in t or "chave" in t:
        return "chave recusada"
    if "timed out" in t or "timeout" in t:
        return "demorou demais"
    if "getaddrinfo" in t or "urlopen error" in t or "connection" in t:
        return "sem internet"
    return str(e)[:60]


def aviso_cerebro_falhou() -> str:
    """Frase para quando nenhuma IA respondeu (antes o Jarvis so ficava calado)."""
    motivos = list(dict.fromkeys(_ERROS_CEREBRO))[:3]
    _ERROS_CEREBRO.clear()
    base = "Nao consegui falar com o meu cerebro agora"
    if motivos:
        base += " (" + "; ".join(motivos) + ")"
    return base + ". Tente de novo daqui a pouco ou confira a chave na Central, em Cerebro."


# ------------------------------------------------ IA do Jarvis (22/12/2026): sem chave, pelo servidor do Jarvis
IA_JARVIS = {"usados": None, "limite": None, "t": 0.0, "estado": "", "provedor": ""}
_AVISOS_IA = {}            # aviso -> dia ja mostrado (cota acabou / sem login): uma vez por dia


def _conta_mod():
    try:
        import jarvis_conta
        return jarvis_conta
    except Exception:  # noqa: BLE001
        return None


def ia_jarvis_disponivel() -> bool:
    """A IA do Jarvis vale para quem entrou na conta do Jarvis (e nao desligou "ia_jarvis" no config)."""
    if _config().get("ia_jarvis", True) is False:
        return False
    c = _conta_mod()
    try:
        return bool(c and c.logado())
    except Exception:  # noqa: BLE001
        return False


def _aviso_ia_uma_vez(chave: str, titulo: str, texto: str) -> None:
    hoje = dt.date.today().isoformat()
    if _AVISOS_IA.get(chave) == hoje:
        return
    _AVISOS_IA[chave] = hoje
    _ui("resposta", f"{titulo}|||{texto}|||Cérebro")


def _amanha_meia_noite() -> float:
    a = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time(0, 1))
    return a.timestamp()


_TIPO_PEDIDO = threading.local()   # "rapido" | "pensar" | "longo": o servidor escolhe a IA por isso


def tipo_pedido(tipo: str):
    """Marca o tipo do proximo pedido ao cerebro nesta thread (o servidor manda cada tipo para a IA certa)."""
    _TIPO_PEDIDO.v = tipo


def _chamar_jarvis(mensagens, tokens=400, json_modo=True) -> str:
    """Pede ao servidor do Jarvis (Supabase, funcao "cerebro"). Ele confere o login e a cota do dia e usa as IAs
    gratis do dono (Groq, Gemini, OpenRouter), trocando sozinho se uma estiver lotada."""
    c = _conta_mod()
    if c is None:
        raise RuntimeError("conta indisponivel")
    try:
        tok = c.token()
    except Exception as e:  # noqa: BLE001
        IA_JARVIS["estado"] = "login"
        _aviso_ia_uma_vez("login", "Entre na sua conta", "A IA do Jarvis precisa do login do Jarvis. Abra a Central > Conta.")
        raise RuntimeError("HTTP 401 sem login") from e
    req = urllib.request.Request(
        c.URL + "/functions/v1/cerebro",
        data=json.dumps({"mensagens": mensagens, "tokens": int(tokens), "json": bool(json_modo),
                         "tipo": "imagem" if _tem_imagens(mensagens) else
                                 "longo" if int(tokens) >= 1500 else (getattr(_TIPO_PEDIDO, "v", "") or "rapido")}
                        ).encode("utf-8"),
        headers={"Content-Type": "application/json", "apikey": c.CHAVE_PUBLICA, "Authorization": "Bearer " + tok,
                 "User-Agent": "Jarvis-desktop/1.0"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90 if _tem_imagens(mensagens) else 40) as r:
            d = json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read().decode("utf-8", "replace") or "{}")
        except ValueError:
            d = {}
        if e.code == 429 and d.get("erro") == "cota":
            IA_JARVIS.update(usados=d.get("limite"), limite=d.get("limite"), t=time.time(), estado="cota")
            _DESCANSO["jarvis"] = _amanha_meia_noite()
            _aviso_ia_uma_vez("cota", "IA do Jarvis volta amanhã",
                              f"Você usou os {d.get('limite')} pedidos de hoje. Amanhã a IA do Jarvis volta sozinha.")
        elif e.code == 401:
            IA_JARVIS["estado"] = "login"
            _aviso_ia_uma_vez("login", "Entre na sua conta", "A IA do Jarvis precisa do login do Jarvis. Abra a Central > Conta.")
        else:
            IA_JARVIS["estado"] = "fora"
        raise RuntimeError(f"HTTP {e.code} IA do Jarvis: {d.get('erro', '')}") from None
    texto = str(d.get("texto") or "").strip()
    IA_JARVIS.update(usados=d.get("usados"), limite=d.get("limite"), t=time.time(),
                     estado="ok" if texto else "fora", provedor=str(d.get("provedor") or ""))
    if not texto:
        raise RuntimeError("IA do Jarvis sem resposta")
    return texto


def ia_jarvis_cota(atualizar: bool = False) -> dict:
    """{"usados", "limite", "estado"} para a Central. atualizar=True pergunta ao servidor (sem gastar pedido)."""
    if atualizar and ia_jarvis_disponivel():
        c = _conta_mod()
        try:
            req = urllib.request.Request(
                c.URL + "/functions/v1/cerebro", data=json.dumps({"so_cota": True}).encode("utf-8"), method="POST",
                headers={"Content-Type": "application/json", "apikey": c.CHAVE_PUBLICA,
                         "Authorization": "Bearer " + c.token(), "User-Agent": "Jarvis-desktop/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode("utf-8", "replace") or "{}")
            IA_JARVIS.update(usados=d.get("usados"), limite=d.get("limite"), t=time.time())
            if IA_JARVIS.get("estado") in (None, "", "fora"):    # o servidor respondeu: nao esta fora do ar
                IA_JARVIS["estado"] = "ok"
        except Exception:  # noqa: BLE001
            pass
    return dict(IA_JARVIS)


def _nome_prov(p: str) -> str:
    if p == "jarvis":
        return "IA do Jarvis"
    return _PROVS.get(p, {}).get("nome", "Gemma local") if p else "Gemma local"


def _chamar_nuvem(prov, mensagens, tokens=400, json_modo=True) -> str:
    if prov == "jarvis":
        return _chamar_jarvis(mensagens, tokens, json_modo)
    if prov == "groq":
        return _chamar_groq(mensagens, tokens, json_modo)
    if prov == "gemini":
        return _chamar_gemini(mensagens, tokens, json_modo)
    if prov == "openai":
        return _chamar_openai(mensagens, tokens, json_modo)
    if prov == "claude":
        return _chamar_claude(mensagens, tokens, None if json_modo else "\n\nResponda em portugues do Brasil, direto ao ponto.")
    raise RuntimeError("cerebro desconhecido")


def cerebro_conectar(prov: str, chave: str) -> str:
    """Testa a chave, descobre o modelo, salva e liga esse cerebro. Devolve a mensagem (tambem em CEREBRO_ESTADO)."""
    info = _PROVS.get(prov)
    chave = (chave or "").strip().strip("\"'")
    if not info:
        return ""
    if not chave.startswith(tuple(info["prefixo"])) or len(chave) < 20:
        CEREBRO_ESTADO[:] = ["erro", f"Essa chave não parece do {info['nome']} (começa com {' ou '.join(info['prefixo'])}…). Copie inteira."]
        return CEREBRO_ESTADO[1]
    CEREBRO_ESTADO[:] = ["conectando", f"Testando a chave do {info['nome']}..."]
    cfg = _config()
    antigo = {k: cfg.get(k) for k in (info["chave"], "modelo_" + prov)}
    cfg[info["chave"]] = chave
    cfg.pop("modelo_" + prov, None)
    if prov != "claude":
        cfg["modelo_" + prov] = _descobrir_modelo(prov, chave)
    _salvar_config(cfg)
    try:
        r = _chamar_nuvem(prov, [{"role": "system", "content": "Responda apenas: ok"}, {"role": "user", "content": "teste"}], 20, False)
        if not r:
            raise RuntimeError("resposta vazia")
    except Exception as e:  # noqa: BLE001
        cfg = _config()
        for k, v in antigo.items():
            if v is None:
                cfg.pop(k, None)
            else:
                cfg[k] = v
        _salvar_config(cfg)
        t = str(e)
        if "429" in t or "quota" in t.lower() or "billing" in t.lower() or "credit" in t.lower():
            msg = f"A chave é válida, mas a conta {info['nome']} está sem saldo ou cota. Veja o plano na página da chave."
        elif "HTTP 400" in t or "HTTP 401" in t or "HTTP 403" in t:
            msg = f"O {info['nome']} recusou a chave. Confira se copiou inteira e se ela está ativa."
        elif "HTTP" in t:
            msg = f"O {info['nome']} respondeu com erro: {t[:70]}"
        else:
            msg = f"Não consegui falar com o {info['nome']}: {t[:60]}"
        CEREBRO_ESTADO[:] = ["erro", msg]
        return msg
    cfg = _config()
    if not (cfg.get("cerebro") == "auto" and prov in GRATIS):      # no Automatico gratis a chave nova so entra no rodizio
        cfg["cerebro"] = prov
        cfg["ia_jarvis_escolha"] = True        # escolheu a propria chave: a IA do Jarvis vira reserva
    _salvar_config(cfg)
    CEREBRO_ESTADO[:] = ["", ""]
    ganhar_xp(10, "cerebro")
    if cfg.get("cerebro") == "auto":
        return f"Conectado. O {info['nome']} entrou no Automático grátis."
    return f"Conectado. Agora o cérebro é o {info['nome']}."


def cerebro_usar(prov: str) -> str:
    """Troca o cerebro ativo ('local' sempre pode; as nuvens precisam de chave salva; 'auto' precisa de uma gratis)."""
    if prov == "jarvis":
        if not ia_jarvis_disponivel():
            return "Entre na sua conta do Jarvis para usar a IA do Jarvis."
    elif prov == "auto":
        if not any(_chave_prov(p) for p in GRATIS):
            return "Falta a chave do Groq ou do Gemini."
    elif prov != "local" and not _chave_prov(prov):
        return "Falta a chave desse cérebro."
    cfg = _config()
    cfg["cerebro"] = prov
    cfg["ia_jarvis_escolha"] = prov != "jarvis"
    _salvar_config(cfg)
    CEREBRO_ESTADO[:] = ["", ""]
    return "Cérebro trocado."


def cerebro_remover(prov: str) -> str:
    info = _PROVS.get(prov)
    if not info:
        return ""
    cfg = _config()
    cfg.pop(info["chave"], None)
    cfg.pop("modelo_" + prov, None)
    if cfg.get("cerebro") == "auto":
        if not any(str(cfg.get(_PROVS[p]["chave"], "")).strip() for p in GRATIS):
            cfg["cerebro"] = "local"
    elif cfg.get("cerebro") == prov or (prov == "claude" and not cfg.get("cerebro")):
        cfg["cerebro"] = "local"
    _salvar_config(cfg)
    CEREBRO_ESTADO[:] = ["", ""]
    return "Chave removida."


# -------------------------------------------------------------------- LLM
_OLLAMA_LOCK = threading.Lock()


def garantir_ollama(espera: float = 90.0) -> bool:
    """Liga o servidor do Ollama (o cerebro local) se ele nao estiver rodando. Devolve True quando responde."""
    import shutil
    import subprocess

    def vivo() -> bool:
        try:
            with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2) as r:
                r.read()
            return True
        except Exception:  # noqa: BLE001
            return False

    with _OLLAMA_LOCK:
        if vivo():
            return True
        exe = shutil.which("ollama")
        if not exe:
            for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")):
                cand = os.path.join(base, "Programs" if base == os.environ.get("LOCALAPPDATA") else "", "Ollama", "ollama.exe")
                if os.path.exists(cand):
                    exe = cand
                    break
        if not exe:            # versao portatil baixada pelo Jarvis (sem instalar, sem bandeja)
            cand = os.path.join(PASTA, "ollama", "ollama.exe")
            if os.path.exists(cand):
                exe = cand
        if not exe:
            print("   nao achei o Ollama instalado neste PC")
            return False
        print("   ligando o Ollama (cerebro local)...")
        try:
            env = {**os.environ, "OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0",   # menos memoria de video
                   "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NUM_PARALLEL": "1"}
            if os.path.normcase(exe) == os.path.normcase(os.path.join(PASTA, "ollama", "ollama.exe")):
                env["OLLAMA_MODELS"] = os.path.join(PASTA, "ollama", "models")    # portatil: tudo na pasta do Jarvis
            subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                             stdin=subprocess.DEVNULL, creationflags=0x08000000 | 0x00000200 | 0x00004000)  # prioridade baixa
        except Exception as e:  # noqa: BLE001
            print("   nao consegui ligar o Ollama:", e)
            return False
        fim = time.time() + espera
        while time.time() < fim:
            if vivo():
                return True
            time.sleep(1)
        return False


GEMMA_GPU = [None]     # % do Gemma que esta na placa de video (None = ainda nao medido)
GEMMA_PRONTO = threading.Event()     # o cerebro local terminou de carregar (o ditado grande espera por isso)


def vram_livre_mb() -> int:
    """Memoria de video livre agora (nvidia-smi). -1 se nao der para medir."""
    try:
        import subprocess
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True,
                           text=True, timeout=6, creationflags=0x08000000)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:  # noqa: BLE001
        return -1

LLM_STATS = {}         # ultima chamada: carga / prompt / geracao (para achar gargalo)


def _stats_ollama(d: dict) -> None:
    try:
        ns = 1e9
        LLM_STATS.update(carga=d.get("load_duration", 0) / ns, p_tok=d.get("prompt_eval_count", 0),
                         p_seg=d.get("prompt_eval_duration", 0) / ns, g_tok=d.get("eval_count", 0),
                         g_seg=d.get("eval_duration", 0) / ns)
    except Exception:  # noqa: BLE001
        pass


def diagnosticar_gemma() -> None:
    """Descobre quanto do Gemma esta na GPU. Se parte foi para a CPU/RAM, cada resposta demora varios segundos."""
    try:
        with urllib.request.urlopen("http://localhost:11434/api/ps", timeout=3) as r:
            ms = json.load(r).get("models", [])
        for m in ms:
            if str(m.get("name", "")).startswith(MODELO_LLM.split(":")[0]):
                tam, vram = float(m.get("size", 0)) or 1.0, float(m.get("size_vram", 0))
                GEMMA_GPU[0] = int(round(100 * vram / tam))
                gb = tam / 2**30
                if GEMMA_GPU[0] >= 95:
                    print(f"   Gemma inteiro na placa de video ({gb:.1f} GB)")
                else:
                    print(f"   ATENCAO: so {GEMMA_GPU[0]}% do Gemma esta na placa ({gb:.1f} GB no total); o resto roda na CPU e deixa as respostas lentas")
                return
    except Exception as e:  # noqa: BLE001
        print("   (nao consegui medir o uso da placa pelo Ollama:", str(e)[:60] + ")")
    GEMMA_GPU[0] = GEMMA_GPU[0] if GEMMA_GPU[0] is not None else -1


def reparar_atalhos() -> None:
    """Conserta atalhos do Jarvis (inicializacao, area de trabalho, chave Run) que apontam para uma pasta antiga que nao existe mais
    (ex.: Downloads\\Jarvis-main). Passam a apontar para o Jarvis.vbs desta pasta. So mexe no que aponta para um Jarvis.vbs inexistente."""
    if sys.platform != "win32":
        return
    vbs = os.path.join(PASTA, "Jarvis.vbs")
    if not os.path.exists(vbs):
        return
    ps = r"""
$ErrorActionPreference = "SilentlyContinue"
$vbs = "@@VBS@@"; $pasta = Split-Path -Parent $vbs
$ws = New-Object -ComObject WScript.Shell
$feitos = @(); $temInicio = $false
foreach ($d in @([Environment]::GetFolderPath("Startup"), [Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("CommonDesktopDirectory"), [Environment]::GetFolderPath("CommonStartup"))) {
  if (-not $d -or -not (Test-Path $d)) { continue }
  foreach ($f in Get-ChildItem -Path $d -Filter *.lnk) {
    $l = $ws.CreateShortcut($f.FullName)
    $alvo = ($l.Arguments + " " + $l.TargetPath)
    if ($alvo -match 'Jarvis\.vbs') {
      if ($d -like "*Startup*") { $temInicio = $true }
      $m = [regex]::Match($alvo, '[A-Za-z]:\\[^"]*?Jarvis\.vbs')
      if ($m.Success -and -not (Test-Path $m.Value)) {
        $l.TargetPath = "$env:WINDIR\System32\wscript.exe"; $l.Arguments = '"' + $vbs + '"'; $l.WorkingDirectory = $pasta
        $l.Save(); $feitos += $f.FullName
      }
    }
  }
}
foreach ($k in @("HKCU:\Software\Microsoft\Windows\CurrentVersion\Run", "HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKLM:\Software\Microsoft\Windows\CurrentVersion\Run")) {
  $props = Get-ItemProperty $k
  foreach ($n in $props.PSObject.Properties) {
    if ($n.Value -is [string] -and $n.Value -match 'Jarvis\.vbs') {
      if ($k -like "*Run") { $temInicio = $true }
      $m = [regex]::Match($n.Value, '[A-Za-z]:\\[^"]*?Jarvis\.vbs')
      if ($m.Success -and -not (Test-Path $m.Value)) { Set-ItemProperty $k $n.Name ('"' + $env:WINDIR + '\System32\wscript.exe" "' + $vbs + '"'); $feitos += "Run:" + $n.Name }
    }
  }
}
foreach ($t in Get-ScheduledTask) {
  foreach ($a in $t.Actions) {
    $txt = ($a.Execute + " " + $a.Arguments)
    if ($txt -match 'Jarvis\.vbs') {
      $m = [regex]::Match($txt, '[A-Za-z]:\\[^"]*?Jarvis\.vbs')
      if ($m.Success -and -not (Test-Path $m.Value)) {
        $a.Arguments = '"' + $vbs + '"'
        Set-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -Action $t.Actions | Out-Null
        $feitos += "Tarefa:" + $t.TaskName
      }
    }
  }
}
if (-not $temInicio -and "@@INICIO@@" -eq "1") {
  $ini = [Environment]::GetFolderPath("Startup")
  if ($ini -and (Test-Path $ini)) {
    $l = $ws.CreateShortcut((Join-Path $ini "Jarvis.lnk"))
    $l.TargetPath = "$env:WINDIR\System32\wscript.exe"; $l.Arguments = '"' + $vbs + '"'; $l.WorkingDirectory = $pasta
    $ico = Join-Path $pasta "jarvis.ico"; if (Test-Path $ico) { $l.IconLocation = $ico }
    $l.Description = "Jarvis"; $l.Save(); $feitos += "Inicio com o Windows criado"
  }
}
$feitos -join "; "
"""
    try:
        import subprocess
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand",
                            base64.b64encode(ps.replace("@@VBS@@", vbs.replace('"', "")).replace("@@INICIO@@", "0" if _config().get("iniciar_com_windows") is False else "1").encode("utf-16-le")).decode()],
                           capture_output=True, text=True, timeout=30, creationflags=0x08000000)
        if (r.stdout or "").strip():
            print("Atalhos antigos do Jarvis corrigidos:", r.stdout.strip()[:300])
    except Exception as e:  # noqa: BLE001
        print("reparar_atalhos:", str(e)[:100])


def _ram_pct() -> float:
    """Memoria do PC em uso (%). 0 se nao der para medir."""
    try:
        import ctypes

        class _M(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("carga", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("livre", ctypes.c_ulonglong),
                        ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong),
                        ("e", ctypes.c_ulonglong)]
        m = _M()
        m.len = ctypes.sizeof(m)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return float(m.carga)
    except Exception:  # noqa: BLE001
        return 0.0


def _keep_alive() -> str:
    """Quanto tempo o Gemma fica na memoria depois do ultimo pedido (liberta RAM/VRAM). Config: llm_keep_alive."""
    try:
        v = str(_config().get("llm_keep_alive") or "4m")
        return v if re.fullmatch(r"\d+[smh]", v) else "4m"
    except Exception:  # noqa: BLE001
        return "4m"


def _llm_ctx() -> int:
    """Contexto do Gemma. Tem que ser IGUAL em todas as chamadas: se mudar, o Ollama recarrega o modelo e
    o cache de contexto (KV) ocupa mais RAM/VRAM. Config: llm_ctx (2048 a 8192, padrao 4096)."""
    try:
        return max(2048, min(8192, int(_config().get("llm_ctx") or 4096)))
    except Exception:  # noqa: BLE001
        return 4096


def _chamar_ollama(mensagens, com_think: bool, tokens: int = 140, ctx: int = 0) -> str:
    corpo = {
        "model": MODELO_LLM, "messages": mensagens, "stream": False, "format": "json",
        "keep_alive": _keep_alive(),
        # contexto folgado: com o prompt (~2000 tokens) + historico + notas, 3072 estourava e o Ollama
        # reprocessava tudo a cada pedido (perdia o cache do inicio do prompt)
        "options": {"num_ctx": ctx or _llm_ctx(), "num_predict": tokens, "temperature": 0.3},
    }
    if com_think:
        corpo["think"] = False  # nao gastar tempo "pensando" em conversa por voz
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.load(r)
    except urllib.error.URLError as e:
        if isinstance(e, urllib.error.HTTPError) or not garantir_ollama(60):
            raise
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.load(r)
    _stats_ollama(d)
    return d["message"]["content"].strip()


def perguntar_longo(mensagens, tokens: int = 2500) -> str:
    """Igual ao perguntar, mas deixa a resposta ser longa (ata de reuniao). O perguntar normal corta em 400
    tokens na nuvem e 140 no Gemma, o que partia o JSON da ata no meio e a ata nunca saia."""
    _ERROS_CEREBRO.clear()
    _prov = cerebro_atual()
    if _prov != "local":
        r = _nuvem_com_reserva(mensagens, tokens, True, _prov)
        if r:
            return r
    try:
        # contexto maior so para a ata (o Ollama recarrega uma vez; a conversa normal continua com o de sempre)
        return _chamar_ollama(mensagens, com_think=True, tokens=tokens, ctx=_CTX_ATA)
    except Exception:  # noqa: BLE001
        if _prov == "local":
            r = _nuvem_com_reserva(mensagens, tokens, True, "")
            if r:
                return r
        raise


def _texto_de_json(resp: str, chaves=("traducao", "translation", "texto", "text", "resposta")) -> str:
    """O cerebro responde em JSON (modo dos comandos). Tira o texto de dentro: {"traducao": "..."} -> "..."."""
    r = (resp or "").strip()
    r = re.sub(r"^```(?:json)?\s*|\s*```$", "", r).strip()
    try:
        d = json.loads(r)
    except Exception:  # noqa: BLE001
        m = re.search(r'"(?:%s)"\s*:\s*"((?:[^"\\]|\\.)*)' % "|".join(chaves), r, re.S)
        if not m:
            return r
        try:
            return json.loads('"' + m.group(1) + '"').strip()
        except Exception:  # noqa: BLE001
            return m.group(1).replace("\\n", "\n").replace('\\"', '"').strip()
    if isinstance(d, str):
        return d.strip()
    if isinstance(d, dict):
        for k in chaves:
            if isinstance(d.get(k), str):
                return d[k].strip()
        for v in d.values():
            if isinstance(v, str) and v.strip():
                return v.strip()
    return r


def traduzir_texto(texto: str, idioma: str = "portugues do Brasil") -> str:
    """Traducao limpa (sem o JSON do cerebro) e sem cortar texto longo."""
    msgs = [{"role": "system", "content": f"Traduza o texto do usuario para {idioma}. Mantenha as quebras de linha. "
                                          'Responda so em JSON: {"traducao": "<o texto traduzido>"}'},
            {"role": "user", "content": texto}]
    return _texto_de_json(perguntar_longo(msgs, tokens=min(3000, 200 + len(texto))))


_IDIOMAS = {"pt": "portugues do Brasil", "en": "ingles", "es": "espanhol"}
_IDIOMA_NOME = {"pt": "Português", "en": "Inglês", "es": "Espanhol"}


def traduzir_detectar(texto: str, destino: str = "pt") -> dict:
    """Caixa de traducao lado a lado: descobre o idioma do texto e traduz para o destino (pt, en ou es).
    Se o texto ja estiver no idioma de destino, traduz para o ingles (ou para o portugues, se o destino for ingles).
    Devolve {"origem": "Inglês", "destino": "pt", "traducao": "..."}."""
    destino = destino if destino in _IDIOMAS else "pt"
    reserva = "en" if destino != "en" else "pt"
    msgs = [{"role": "system", "content":
             f"Voce e um tradutor. Descubra o idioma do texto do usuario e traduza para {_IDIOMAS[destino]}. "
             f"Se o texto ja estiver em {_IDIOMAS[destino]}, traduza para {_IDIOMAS[reserva]}. "
             "Mantenha as quebras de linha e o tom. Responda so em JSON: "
             '{"origem": "<nome do idioma do texto, em portugues>", "destino": "<pt, en ou es>", "traducao": "<texto traduzido>"}'},
            {"role": "user", "content": texto}]
    bruto = perguntar_longo(msgs, tokens=min(3000, 200 + len(texto)))
    saida = {"origem": "", "destino": destino, "traducao": _texto_de_json(bruto)}
    try:
        d = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", (bruto or "").strip()))
        if isinstance(d, dict):
            saida["origem"] = str(d.get("origem", "")).strip().capitalize()[:20]
            if str(d.get("destino", "")).lower() in _IDIOMAS:
                saida["destino"] = str(d["destino"]).lower()
    except Exception:  # noqa: BLE001 - JSON cortado: fica so com a traducao
        pass
    return saida


def perguntar(mensagens) -> str:
    _ERROS_CEREBRO.clear()
    _prov = cerebro_atual()
    if _prov != "local":
        r = _nuvem_com_reserva(mensagens, 400, True, _prov)
        if r:
            return r
    try:
        try:
            return _chamar_ollama(mensagens, com_think=True)
        except urllib.error.HTTPError:
            return _chamar_ollama(mensagens, com_think=False)
    except Exception:  # noqa: BLE001
        if _prov == "local":            # Gemma fora do ar: tenta as IAs da nuvem que tiverem chave
            r = _nuvem_com_reserva(mensagens, 400, True, "")
            if r:
                return r
        raise


# ------------------------------------------------ acentuacao (as frases do codigo sao escritas sem acento)
_ACENTOS = {
    "remedio": "remédio", "remedios": "remédios", "medicacao": "medicação", "pilula": "pílula", "antibiotico": "antibiótico",
    "agua": "água", "cafe": "café", "reuniao": "reunião", "ligar": "ligar", "academia": "academia",
    "nao": "não", "voce": "você", "voces": "vocês", "ate": "até", "sao": "são", "amanha": "amanhã",
    "musica": "música", "musicas": "músicas", "proxima": "próxima", "proximo": "próximo", "proximos": "próximos",
    "proximas": "próximas", "previsao": "previsão", "noticia": "notícia", "noticias": "notícias", "ceu": "céu",
    "maxima": "máxima", "minima": "mínima", "sensacao": "sensação", "termica": "térmica", "conexao": "conexão",
    "configuracao": "configuração", "configuracoes": "configurações", "acao": "ação", "acoes": "ações",
    "notificacao": "notificação", "notificacoes": "notificações", "memoria": "memória", "cerebro": "cérebro",
    "disponivel": "disponível", "disponiveis": "disponíveis", "possivel": "possível", "instavel": "instável",
    "numero": "número", "midia": "mídia", "audio": "áudio", "endereco": "endereço", "informacao": "informação",
    "ruido": "ruído", "rapido": "rápido", "rapida": "rápida", "ultimo": "último", "ultima": "última",
    "tambem": "também", "ja": "já", "ha": "há", "so": "só", "sera": "será", "tres": "três", "titulo": "título",
    "autorizacao": "autorização", "opcao": "opção", "botao": "botão", "reproducao": "reprodução",
    "periodo": "período", "inicio": "início", "esporte": "esporte", "publico": "público", "pais": "país",
    "agenda": "agenda", "reuniao": "reunião", "reunioes": "reuniões", "inteira": "inteira", "proprio": "próprio",
    "propria": "própria", "duvida": "dúvida", "tecnologia": "tecnologia", "mantem": "mantém", "tem": "tem",
    "alo": "alô", "ola": "olá", "ontem": "ontem", "cafe": "café", "sera": "será", "voltar": "voltar",
    "confirmacao": "confirmação", "execucao": "execução", "geracao": "geração", "atencao": "atenção",
    "excelencia": "excelência", "calendario": "calendário", "horario": "horário", "ultimas": "últimas",
    "ultimos": "últimos", "util": "útil", "facil": "fácil", "dificil": "difícil", "exito": "êxito",
    "versao": "versão", "versoes": "versões", "atualizacao": "atualização", "atualizacoes": "atualizações", "conexoes": "conexões", "instalacao": "instalação", "funcao": "função", "funcoes": "funções", "cartao": "cartão", "cartoes": "cartões", "saida": "saída", "saidas": "saídas", "padrao": "padrão", "area": "área", "pagina": "página"
}
_FRASES = [
    (r"\b(compromisso|resposta|previsao|maxima|minima|chance de chuva|dia|hora) e (de|um|uma|o|a|que)\b", r"\1 é \2"),
    (r"\b(Aqui|aqui|ainda nao|programa|Spotify|agora|hoje|ja) esta\b", r"\1 está"),
    (r"\bnao esta\b", "não está"),
    (r"\bcompromisso e (?=\S)", "compromisso é "),
    (r"\b(Ha|ha) (\d+) por cento", r"Há \2 por cento"),
    (r"\bEstas sao\b", "Estas são"),
    (r"\b([Aa])s (\d)", lambda m: ("Às" if m.group(1) == "A" else "às") + " " + m.group(2)),
    (r"\b(Voce|voce) esta\b", lambda m: m.group(1) + " está"),
]


def acentuar(texto: str) -> str:
    """Poe acentos nas frases escritas sem eles (para a fala e a tela ficarem em portugues correto)."""
    if not texto:
        return texto
    for padrao, troca in _FRASES:
        texto = re.sub(padrao, troca, texto)

    def palavra(m):
        w = m.group(0)
        novo = _ACENTOS.get(w.lower())
        if not novo or novo == w.lower():
            return w
        if w.isupper() and len(w) > 1:
            return novo.upper()
        return novo[0].upper() + novo[1:] if w[0].isupper() else novo

    return re.sub(r"\w+", palavra, texto)


def limpar_para_fala(texto: str) -> str:
    texto = re.sub(r"[*_`#>~]", "", texto)
    texto = re.sub(r"[^\w\s.,!?;:()%/\-]", "", texto)
    return texto.strip()


_edge_ok = True
ULTIMA_GERACAO = [0.0]
ESPERA_VOZ = [0.0]          # do pedido de fala ate o som comecar (o que a pessoa sente)
ARQ_CACHE_EDGE = os.path.join(PASTA, "cache_voz_edge")


def _falar_windows(texto: str) -> None:
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", SCRIPT_FALA],
        env={**os.environ, "JARVIS_TTS": texto},
        check=False,
    )


def _gerar_edge(texto: str):
    import asyncio
    import tempfile

    import edge_tts
    import soundfile as sf

    caminho = os.path.join(tempfile.gettempdir(), "jarvis_fala.mp3")
    cfg = _config()
    voz = str(cfg.get("voz_edge") or VOZ_EDGE)
    vel = str(cfg.get("velocidade_edge") or VOZ_RATE)
    tom = str(cfg.get("tom_edge") or VOZ_PITCH)

    import hashlib
    arq = None
    if len(texto) <= 220:           # frases que se repetem (saudacoes, confirmacoes) saem do disco na hora
        h = hashlib.sha1(f"{voz}|{vel}|{tom}|{texto}".encode("utf-8")).hexdigest()[:20]
        arq = os.path.join(ARQ_CACHE_EDGE, h + ".flac")
        if os.path.exists(arq):
            try:
                ULTIMA_GERACAO[0] = 0.0
                return sf.read(arq, dtype="float32")
            except Exception:  # noqa: BLE001
                pass

    primeiro = [0.0]

    async def gerar():
        with open(caminho, "wb") as f:
            async for c in edge_tts.Communicate(texto, voz, rate=vel, pitch=tom).stream():
                if c.get("type") == "audio":
                    if not primeiro[0]:
                        primeiro[0] = time.time() - t0
                    f.write(c["data"])

    t0 = time.time()
    asyncio.run(gerar())
    ULTIMA_GERACAO[0] = time.time() - t0
    if threading.current_thread().name != "voz_pre":
        print(f"   [voz] Microsoft: 1o pedaco em {primeiro[0]:.1f}s, frase inteira em {ULTIMA_GERACAO[0]:.1f}s ({len(texto)} letras)")
    dados, taxa = sf.read(caminho, dtype="float32")
    if arq:
        try:
            os.makedirs(ARQ_CACHE_EDGE, exist_ok=True)
            sf.write(arq, dados, taxa)
            arqs = sorted((os.path.join(ARQ_CACHE_EDGE, f) for f in os.listdir(ARQ_CACHE_EDGE)), key=os.path.getmtime)
            for velho in arqs[:-400]:       # guarda as 400 mais recentes
                os.remove(velho)
        except Exception:  # noqa: BLE001
            pass
    return dados, taxa


KOKORO_MODELO = os.path.join(PASTA, "modelos", "kokoro-v1.0.onnx")
KOKORO_VOZES = os.path.join(PASTA, "modelos", "voices-v1.0.bin")
_kokoro = None
_kokoro_ok = True


def _gerar_kokoro(texto: str, voz: str, velocidade: float, tom: float):
    """Voz local (sem internet). Config: voz_kokoro, velocidade_kokoro, tom_kokoro (<1 = mais grave)."""
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro

        _kokoro = Kokoro(KOKORO_MODELO, KOKORO_VOZES)
    t0 = time.time()
    audio, taxa = _kokoro.create(texto, voice=voz, speed=velocidade, lang="pt-br")
    ULTIMA_GERACAO[0] = time.time() - t0
    return audio, int(taxa * tom)


# ---- efeito de voz "futurista" (aplicado por cima de qualquer voz)
# robo: mistura de modulacao em anel (zumbido robotico) | metal: ressonancia curta | eco: ambiente/reverb
PRESETS_EFEITO = {
    "nenhum": (0.0, 0.0, 0.0),
    "leve": (0.08, 0.10, 0.10),
    "jarvis": (0.16, 0.22, 0.16),
    "forte": (0.28, 0.32, 0.22),
    "ciborgue": (0.45, 0.40, 0.28),
}


def aplicar_efeito(audio, taxa: int, nivel: str):
    robo, metal, eco = PRESETS_EFEITO.get(str(nivel).lower(), PRESETS_EFEITO["nenhum"])
    if not (robo or metal or eco):
        return audio
    x = np.asarray(audio, dtype=np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = np.concatenate([x, np.zeros(int(taxa * 0.5), dtype=np.float32)])  # espaco para o eco terminar
    t = np.arange(x.size, dtype=np.float32) / taxa
    seco = x.copy()
    if robo:
        x = (1 - robo) * x + robo * x * np.sin(2 * np.pi * 75 * t)
    if metal:
        for ms, ganho in ((5.5, 1.0), (11.0, 0.6), (17.0, 0.35)):
            d = int(taxa * ms / 1000)
            atrasado = np.zeros_like(x)
            atrasado[d:] = seco[:-d]
            x = x + metal * ganho * atrasado * 0.6
    if eco:
        rng = np.random.default_rng(7)
        n_ir = int(taxa * 0.45)
        ir = rng.standard_normal(n_ir).astype(np.float32) * np.exp(-np.arange(n_ir, dtype=np.float32) / (taxa * 0.11))
        ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
        n = x.size + n_ir - 1
        nfft = 1 << (n - 1).bit_length()
        molhado = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: x.size]
        x = x + eco * molhado * (np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(molhado ** 2)) + 1e-9)) * 1.4
    pico = float(np.max(np.abs(x))) or 1.0
    return (x / pico * 0.92).astype(np.float32)


_CACHE_VOZ: dict = {}

# ------------------------------------------------ ElevenLabs (voz estilo J.A.R.V.I.S., igual a do video do Kobi)
# Config: elevenlabs_api_key, elevenlabs_voz (id da voz), elevenlabs_modelo, voz_motor ("local" desliga)
ELEVEN_VOZ_PADRAO = "onwK4e9ZLuTAKqWW03F9"      # "Daniel": grave, britanico, formal (voz da biblioteca da ElevenLabs)
ELEVEN_MODELO_PADRAO = "eleven_multilingual_v2"
_ELEVEN_PAUSA = [0.0]                           # ate quando ficar so na voz local (erro, sem creditos, sem internet)
ARQ_CACHE_VOZ = os.path.join(PASTA, "cache_voz")


def _eleven_chave() -> str:
    return str(_config().get("elevenlabs_api_key", "")).strip() or os.environ.get("ELEVENLABS_API_KEY", "").strip()


def _eleven_ativo() -> bool:
    return bool(_eleven_chave()) and str(_config().get("voz_motor", "")).lower() != "local" and time.time() >= _ELEVEN_PAUSA[0]


def _gerar_elevenlabs(texto: str):
    """Voz da ElevenLabs. Frases ate 140 caracteres ficam guardadas em disco (cache_voz) para nao gastar creditos de novo."""
    import hashlib
    import soundfile as sf

    cfg = _config()
    voz = str(cfg.get("elevenlabs_voz") or ELEVEN_VOZ_PADRAO)
    modelo = str(cfg.get("elevenlabs_modelo") or ELEVEN_MODELO_PADRAO)
    arq = None
    if len(texto) <= 140:
        h = hashlib.sha1(f"{voz}|{modelo}|{texto}".encode("utf-8")).hexdigest()[:20]
        arq = os.path.join(ARQ_CACHE_VOZ, h + ".flac")
        if os.path.exists(arq):
            dados, taxa = sf.read(arq, dtype="float32")
            return dados, taxa
    corpo = {"text": texto, "model_id": modelo,
             "voice_settings": {"stability": float(cfg.get("elevenlabs_estabilidade", 0.45)),
                                "similarity_boost": float(cfg.get("elevenlabs_similaridade", 0.8)),
                                "style": float(cfg.get("elevenlabs_estilo", 0.3)), "use_speaker_boost": True}}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voz}?output_format=pcm_24000",
        data=json.dumps(corpo).encode("utf-8"),
        headers={"xi-api-key": _eleven_chave(), "Content-Type": "application/json", "Accept": "audio/pcm"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            bruto = r.read()
    except urllib.error.HTTPError as e:
        detalhe = ""
        try:
            detalhe = e.read().decode("utf-8", "replace")[:160]
        except Exception:  # noqa: BLE001
            pass
        _ELEVEN_PAUSA[0] = time.time() + (600 if e.code in (401, 402, 429) else 120)
        raise RuntimeError(f"ElevenLabs HTTP {e.code} {detalhe}")
    except Exception as e:  # noqa: BLE001
        _ELEVEN_PAUSA[0] = time.time() + 120
        raise RuntimeError(f"ElevenLabs sem resposta: {str(e)[:80]}")
    ULTIMA_GERACAO[0] = time.time() - t0
    dados = np.frombuffer(bruto, dtype="<i2").astype("float32") / 32768.0
    if dados.size < 2400:
        raise RuntimeError("ElevenLabs devolveu audio vazio")
    if arq:
        try:
            os.makedirs(ARQ_CACHE_VOZ, exist_ok=True)
            sf.write(arq, dados, 24000)
        except Exception:  # noqa: BLE001
            pass
    return dados, 24000


def conectar_elevenlabs() -> None:
    """Cole a chave da ElevenLabs uma vez (jarvis.cmd --conectar-voz); ele testa e liga a voz."""
    print("Voz J.A.R.V.I.S. (ElevenLabs)\n")
    print("1. Crie a conta em elevenlabs.io  2. Perfil > API Keys > crie uma chave  3. Cole abaixo.\n")
    chave = input("Chave da ElevenLabs: ").strip()
    if not chave:
        print("Nada colado. Cancelado.")
        return
    cfg = _config()
    cfg["elevenlabs_api_key"] = chave
    cfg.pop("voz_motor", None)
    _salvar_config(cfg)
    _ELEVEN_PAUSA[0] = 0.0
    try:
        dados, taxa = _gerar_elevenlabs("Às suas ordens, senhor. Sistemas online.")
        print("Funcionou! Tocando a voz...")
        sd.play(dados, taxa)
        sd.wait()
        print("Pronto: abra o Jarvis normalmente. Para trocar a voz, mude elevenlabs_voz no jarvis_config.json.")
    except Exception as e:  # noqa: BLE001
        print("Nao deu certo:", e)
        print("Confira a chave (e se a conta tem creditos) e rode de novo.")
    input("\nEnter para fechar.")


_VOZ_ANDAMENTO = {}            # texto -> Event: a mesma frase ja esta sendo gerada em outra thread
_VOZ_TRAVA = threading.Lock()


def gerar_voz(texto: str):
    """Como _gerar_voz_real, mas lembra as frases curtas e nao pede a mesma frase duas vezes ao mesmo tempo
    (a fala adiantada durante a acao e a fala de verdade): a segunda espera a primeira e pega do cache."""
    with _VOZ_TRAVA:
        ev = _VOZ_ANDAMENTO.get(texto)
        dono = ev is None
        if dono:
            ev = _VOZ_ANDAMENTO[texto] = threading.Event()
    if not dono:
        ev.wait(15)
    try:
        return _gerar_voz_cache(texto)
    finally:
        if dono:
            with _VOZ_TRAVA:
                _VOZ_ANDAMENTO.pop(texto, None)
            ev.set()


def adiantar_voz(texto: str) -> None:
    """Comeca a gerar a fala enquanto a acao roda; quando falar() pedir a mesma frase, ela ja esta pronta."""
    t = acentuar(limpar_para_fala(texto or ""))
    if t and not MUDO[0] and len(t) <= 220:
        threading.Thread(target=lambda: _silencioso(gerar_voz, t), daemon=True, name="voz_adiantada").start()


def _silencioso(f, *a):
    try:
        f(*a)
    except Exception:  # noqa: BLE001
        pass


def _gerar_voz_cache(texto: str):
    cfg = _config()
    chave = None
    if len(texto) <= 40:
        chave = (texto, str(cfg.get("voz_kokoro")), str(cfg.get("velocidade_kokoro")), str(cfg.get("tom_kokoro")), str(cfg.get("voz_edge")))
        if chave in _CACHE_VOZ:
            return _CACHE_VOZ[chave]
    r = _gerar_voz_real(texto)
    if chave is not None and r is not None and r is not _SO_TEXTO and not _eleven_ativo():
        if len(_CACHE_VOZ) > 24:
            _CACHE_VOZ.clear()
        _CACHE_VOZ[chave] = r
    return r


_SO_TEXTO = object()          # resposta so em texto (VoiceStudio fechado)


def _vs_ativo() -> bool:
    return str(_config().get("voz_motor", "")).lower() == "voicestudio"


def _avisar_voz_fora(msg: str) -> None:
    _ui("resposta", f"Voz|||{msg}|||Jarvis")


def _gerar_voz_real(texto: str):
    """Devolve (audio, taxa) com o melhor motor disponivel, ou None se so a voz do Windows funcionar."""
    global _edge_ok, _kokoro_ok
    cfg = _config()
    if "--voz-windows" in sys.argv:
        return None
    if _vs_ativo():
        # VoiceStudio e o unico motor: fora do ar = so texto (sem cair para outra voz)
        try:
            import jarvis_vozstudio
            return jarvis_vozstudio.gerar(texto, cfg, avisar=_avisar_voz_fora)
        except Exception as e:  # noqa: BLE001
            print(f"(VoiceStudio indisponivel, respondendo so em texto: {str(e)[:90]})")
            return _SO_TEXTO
    if _eleven_ativo():
        try:
            return _gerar_elevenlabs(texto)
        except Exception as e:  # noqa: BLE001
            print(f"(ElevenLabs indisponivel, usando a voz local por alguns minutos: {e})")
    if _kokoro_ok and cfg.get("voz_kokoro") and os.path.exists(KOKORO_MODELO):
        try:
            return _gerar_kokoro(texto, str(cfg["voz_kokoro"]), float(cfg.get("velocidade_kokoro", 1.0)),
                                 float(cfg.get("tom_kokoro", 1.0)))
        except Exception as e:  # noqa: BLE001
            _kokoro_ok = False
            print(f"(voz Kokoro indisponivel, tentando a neural da Microsoft: {e})")
    if _edge_ok:
        try:
            return _gerar_edge(texto)
        except Exception as e:  # noqa: BLE001
            _edge_ok = False
            print(f"(voz neural indisponivel, usando a do Windows: {e})")
    return None


# ------------------------------------------------ vozes trocaveis (catalogo)
# Para ADICIONAR uma voz sua, copie uma linha e mude. Formato:
# "chave": ("Nome falado", motor, voz, velocidade, tom, efeito)
#   motor "kokoro": voz pf_dora | pm_alex | pm_santa ; velocidade 1.0 ; tom 1.0 (menor = mais grave)
#   motor "edge":   voz pt-BR-AntonioNeural | pt-BR-FranciscaNeural | pt-BR-ThalitaMultilingualNeural
#                   velocidade "+0%" ; tom "+0Hz" (negativo = mais grave)
#   efeito: nenhum | leve | jarvis | forte | ciborgue
VOZES = {
    # presets de personalidade (sem instalar nada: Edge/Kokoro ja embutidos)
    "parceiro": ("Parceiro", "edge", "pt-BR-AntonioNeural", "+8%", "-2Hz", "leve"),
    "formal": ("Formal", "edge", "pt-BR-AntonioNeural", "-6%", "-12Hz", "leve"),
    "robo": ("Robo", "edge", "pt-BR-AntonioNeural", "+0%", "-6Hz", "ciborgue"),
    "calmo": ("Calmo", "edge", "pt-BR-FranciscaNeural", "-8%", "-2Hz", "nenhum"),
    "dora-ciborgue": ("Dora ciborgue", "kokoro", "pf_dora", 1.0, 1.0, "ciborgue"),
    "dora-jarvis": ("Dora Jarvis", "kokoro", "pf_dora", 1.0, 1.0, "jarvis"),
    "dora-natural": ("Dora natural", "kokoro", "pf_dora", 1.0, 1.0, "nenhum"),
    "alex-jarvis": ("Alex Jarvis", "kokoro", "pm_alex", 1.0, 0.95, "jarvis"),
    "alex-ciborgue": ("Alex ciborgue", "kokoro", "pm_alex", 1.0, 0.92, "ciborgue"),
    "santa-grave": ("Santa grave", "kokoro", "pm_santa", 0.95, 0.93, "jarvis"),
    "mordomo-alex": ("Mordomo Alex", "kokoro", "pm_alex", 0.93, 0.9, "jarvis"),
    "mordomo-brian": ("Mordomo Brian", "edge", "en-US-BrianMultilingualNeural", "-6%", "-8Hz", "leve"),
    "mordomo-andrew": ("Mordomo Andrew", "edge", "en-US-AndrewMultilingualNeural", "-6%", "-8Hz", "leve"),
    "mordomo-antonio": ("Mordomo Antonio", "edge", "pt-BR-AntonioNeural", "-8%", "-22Hz", "jarvis"),
    "thalita": ("Thalita", "edge", "pt-BR-ThalitaMultilingualNeural", "+0%", "+0Hz", "nenhum"),
    "antonio": ("Antonio", "edge", "pt-BR-AntonioNeural", "-3%", "-10Hz", "nenhum"),
    "antonio-ciborgue": ("Antonio ciborgue", "edge", "pt-BR-AntonioNeural", "-3%", "-10Hz", "ciborgue"),
    "francisca": ("Francisca", "edge", "pt-BR-FranciscaNeural", "+0%", "+0Hz", "nenhum"),
}
NIVEIS_EFEITO = ["nenhum", "leve", "jarvis", "forte", "ciborgue"]


def _lista_vozes():
    return list(VOZES.keys())


def voz_atual() -> str:
    cfg = _config()
    chave = cfg.get("voz")
    return chave if chave in VOZES else ""


def aplicar_preset(chave: str) -> str:
    """Grava a voz escolhida no config (vale na hora, ate para a proxima fala). Devolve o nome falado."""
    nome, motor, voz, vel, tom, efeito = VOZES[chave]
    cfg = _config()
    cfg["voz"] = chave
    cfg["efeito"] = efeito
    if motor == "kokoro":
        cfg["voz_kokoro"], cfg["velocidade_kokoro"], cfg["tom_kokoro"] = voz, vel, tom
    else:
        cfg["voz_kokoro"] = ""  # vazio = usa a voz da Microsoft
        cfg["voz_edge"], cfg["velocidade_edge"], cfg["tom_edge"] = voz, vel, tom
    _salvar_config(cfg)
    return nome


def _pct(valor: str) -> int:
    m = re.search(r"-?\d+", str(valor))
    return int(m.group()) if m else 0


def ajustar_voz(modo: str):
    """Ajustes finos sobre a voz atual. Devolve a frase de confirmacao, ou None se modo desconhecido."""
    cfg = _config()
    kokoro = bool(cfg.get("voz_kokoro"))
    if modo in ("proxima", "anterior"):
        lista = _lista_vozes()
        if voz_atual() not in lista or VOZES[voz_atual()][1] == "kokoro":
            lista = [k for k in lista if VOZES[k][1] == "kokoro"]   # as vozes da Microsoft so por pedido, pelo nome
        i = lista.index(voz_atual()) if voz_atual() in lista else -1
        i = (i + (1 if modo == "proxima" else -1)) % len(lista)
        return f"Voz alterada para {aplicar_preset(lista[i])}. Assim que estou soando agora."
    if modo in ("efeito_mais", "efeito_menos"):
        n = NIVEIS_EFEITO.index(cfg.get("efeito", "nenhum")) if cfg.get("efeito", "nenhum") in NIVEIS_EFEITO else 0
        novo = min(len(NIVEIS_EFEITO) - 1, max(0, n + (1 if modo == "efeito_mais" else -1)))
        cfg["efeito"] = NIVEIS_EFEITO[novo]
        msg = f"Efeito {NIVEIS_EFEITO[novo]}."
    elif modo in ("grave", "aguda"):
        d = -1 if modo == "grave" else 1
        if kokoro:
            cfg["tom_kokoro"] = round(min(1.2, max(0.8, float(cfg.get("tom_kokoro", 1.0)) + 0.04 * d)), 2)
        else:
            cfg["tom_edge"] = f"{max(-30, min(20, _pct(cfg.get('tom_edge', '+0Hz')) + 5 * d)):+d}Hz"
        msg = "Voz mais grave." if d < 0 else "Voz mais aguda."
    elif modo in ("rapida", "lenta"):
        d = 1 if modo == "rapida" else -1
        if kokoro:
            cfg["velocidade_kokoro"] = round(min(1.4, max(0.7, float(cfg.get("velocidade_kokoro", 1.0)) + 0.1 * d)), 2)
        else:
            cfg["velocidade_edge"] = f"{max(-40, min(40, _pct(cfg.get('velocidade_edge', '+0%')) + 10 * d)):+d}%"
        msg = "Falando mais rapido." if d > 0 else "Falando mais devagar."
    else:
        return None
    cfg.pop("voz", None)  # virou uma voz personalizada
    _salvar_config(cfg)
    return msg


_NUM_PALAVRA = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
                "oito": 8, "nove": 9, "dez": 10}


def _voz_por_fala(t: str) -> str:
    """Descobre qual voz do catalogo a pessoa pediu (por nome, tipo ou numero). Devolve a chave ou ''."""
    lista = _lista_vozes()
    m = re.search(r"\bvo[sz]\b.*?\b(?:numero\s+)?(\d{1,2}|" + "|".join(_NUM_PALAVRA) + r")\b", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM_PALAVRA[m.group(1)]
        return lista[n - 1] if 1 <= n <= len(lista) else ""
    cfg = _config()
    atual_kokoro = str(cfg.get("voz_kokoro", ""))
    fam_atual = "alex" if "alex" in atual_kokoro else ("santa" if "santa" in atual_kokoro else "dora")
    efeito = ""
    if re.search(r"\b(cibor\w*|cyborg\w*|sibor\w*)\b", t):
        efeito = "ciborgue"
    elif re.search(r"\bjarvis\b", t):
        efeito = "jarvis"
    elif re.search(r"\b(natural|normal|sem efeito)\b", t):
        efeito = "natural"
    if re.search(r"\b(padrao|original|inicial|de antes|de sempre|favorita)\b", t):
        return "dora-ciborgue"
    if re.search(r"\b(santa|santo)\b", t):
        return "santa-grave"
    if re.search(r"\b(thalita|talita|talita)\b", t):
        return "thalita"
    if re.search(r"\b(francisca|fransisca)\b", t):
        return "francisca"
    if re.search(r"\b(antonio|antonio)\b", t):
        return "antonio-ciborgue" if efeito == "ciborgue" else "antonio"
    if re.search(r"\b(alex|alecs|aleks|alex)\b", t) or re.search(r"\b(masculin\w*|homem)\b", t):
        return "alex-ciborgue" if efeito == "ciborgue" else "alex-jarvis"
    if re.search(r"\b(dora|dura|dora)\b", t) or re.search(r"\b(feminin\w*|mulher)\b", t):
        return {"jarvis": "dora-jarvis", "natural": "dora-natural"}.get(efeito, "dora-ciborgue")
    if efeito:   # so o efeito: mantem a voz atual
        if fam_atual == "alex":
            return "alex-ciborgue" if efeito == "ciborgue" else "alex-jarvis"
        return {"jarvis": "dora-jarvis", "natural": "dora-natural"}.get(efeito, "dora-ciborgue")
    return ""


def trocar_voz(acao):
    modo = str(acao.get("modo", "proxima"))
    if modo == "listar":
        nomes = [VOZES[k][0] for k in _lista_vozes()]
        atual = VOZES[voz_atual()][0] if voz_atual() else "personalizada"
        return True, "Tenho " + ", ".join(nomes[:-1]) + " e " + nomes[-1] + f". A atual e {atual}."
    if modo in ("chave", "nome"):
        chave = acao.get("chave") or _voz_por_fala(_sem_acento(str(acao.get("nome", ""))).lower())
        if chave not in VOZES:
            return False, "Nao achei essa voz. Pergunte quais vozes eu tenho."
        return True, f"Voz alterada para {aplicar_preset(chave)}. Assim que estou soando agora."
    if modo == "numero":
        lista = _lista_vozes()
        try:
            chave = lista[int(acao.get("numero")) - 1]
        except (TypeError, ValueError, IndexError):
            return False, f"Nao tenho essa voz. Tenho de 1 a {len(lista)}."
        return True, f"Voz alterada para {aplicar_preset(chave)}. Assim que estou soando agora."
    msg = ajustar_voz(modo)
    return (True, msg) if msg else (False, "Nao entendi qual ajuste fazer na voz.")


def menu_vozes() -> None:
    """jarvis --voz : escolhe e testa vozes, ajusta fino e salva na hora."""
    print("\n=== Escolha da voz do Jarvis ===")
    while True:
        atual = voz_atual()
        print("\nVozes disponiveis:")
        for n, (chave, dados) in enumerate(VOZES.items(), 1):
            marca = "  <- atual" if chave == atual else ""
            print(f"  {n:>2}. {dados[0]}{marca}")
        cfg = _config()
        if not atual:
            print(f"  (voz personalizada: efeito {cfg.get('efeito', 'nenhum')})")
        print("\nDigite o NUMERO para testar uma voz | e = efeito mais forte | f = efeito mais fraco")
        print("g = mais grave | a = mais aguda | r = mais rapida | l = mais lenta | Enter = terminar")
        r = input("> ").strip().lower()
        if not r:
            print("Voz salva. Pronto.")
            return
        mapa = {"e": "efeito_mais", "f": "efeito_menos", "g": "grave", "a": "aguda", "r": "rapida", "l": "lenta"}
        if r.isdigit():
            ok, msg = trocar_voz({"modo": "numero", "numero": int(r)})
        elif r in mapa:
            ok, msg = trocar_voz({"modo": mapa[r]})
        else:
            print("Nao entendi. Use um numero ou uma das letras.")
            continue
        print(msg)
        if ok:
            falar(f"E aí, {NOME}! É essa a minha voz. Curtiu?" if _tom() == "amigo" else f"Olá, {NOME}. Sistemas online. Esta é a minha voz.")


_FALA_LOCK = threading.Lock()


def falar(texto: str) -> None:
    texto = acentuar(limpar_para_fala(texto))
    if not texto or MUDO[0]:
        return
    with _FALA_LOCK:
        try:
            _falar_sem_trava(texto)
        except Exception as e:  # noqa: BLE001
            # PC sem caixa de som, saida trocada no meio...: o texto ja apareceu na ilha, e o Jarvis segue aberto
            print("[voz] nao consegui tocar a fala:", str(e)[:160])


def _dividir_fala(texto: str) -> list:
    """Quebra um texto longo em pedacos (a 1a frase sai curta, para comecar a falar logo)."""
    frases = [f for f in re.split(r"(?<=[.!?])\s+", texto.strip()) if f]
    partes, atual = [], ""
    for f in frases:
        atual = (atual + " " + f).strip()
        if len(atual) >= (35 if not partes else 110):
            partes.append(atual)
            atual = ""
    if atual:
        if partes and len(atual) < 30:
            partes[-1] += " " + atual
        else:
            partes.append(atual)
    return partes


def _tocar_gerada(gerada, texto: str) -> None:
    if gerada is _SO_TEXTO:
        time.sleep(min(5.0, 0.8 + len(texto) * 0.035))      # sem voz: deixa o texto aparecer na ilha
        return
    if gerada is not None:
        audio, taxa = gerada
        if not (_vs_ativo() or (_eleven_ativo() and taxa == 24000 and ARQ_CACHE_VOZ)):   # voz do VoiceStudio/ElevenLabs ja e natural: sem efeito
            audio = aplicar_efeito(audio, taxa, _config().get("efeito", "nenhum"))
        sd.play(audio, taxa)
        sd.wait()
    else:
        _falar_windows(texto)


def _falar_sem_trava(texto: str) -> None:
    if time.time() < FALAR_ATE[0]:      # a pessoa apertou o atalho e esta falando: nao fala por cima dela
        return
    _CORTE_FALA.clear()
    t_fala = time.time()
    _ui("pensando", texto)  # enquanto a voz e gerada
    partes = _dividir_fala(texto) if len(texto) > 120 else [texto]
    if len(partes) <= 1:
        gerada = gerar_voz(texto)
        ESPERA_VOZ[0] = time.time() - t_fala
        if not _CORTE_FALA.is_set():
            _ui("falando", texto)
            _tocar_gerada(gerada, texto)
    else:
        # texto longo: gera a proxima frase enquanto a anterior toca (a 1a sai em ~1 s, nao depois de gerar tudo)
        fila = queue.Queue(maxsize=2)
        parar = threading.Event()

        def produtor():
            for p in partes:
                if parar.is_set():
                    break
                try:
                    g = gerar_voz(p)
                except Exception:  # noqa: BLE001
                    g = None
                while not parar.is_set():
                    try:
                        fila.put((p, g), timeout=0.5)
                        break
                    except queue.Full:
                        pass
            try:
                fila.put(None, timeout=1)
            except queue.Full:
                pass

        threading.Thread(target=produtor, daemon=True).start()
        primeira = True
        while True:
            item = fila.get()
            if item is None:
                break
            p, g = item
            if MUDO[0] or _CORTE_FALA.is_set():
                parar.set()
                break
            if primeira:
                ESPERA_VOZ[0] = time.time() - t_fala
                _ui("falando", texto)
                primeira = False
            _tocar_gerada(g, p)
        parar.set()
    _ui("ocioso")
    if OUVINTE is not None and time.time() >= FALAR_ATE[0]:
        OUVINTE.limpar()
    if MUDO_PENDENTE[0]:
        definir_mudo(True)


def _frase_chamado() -> str:
    """O que ele diz quando voce chama so "Jarvis"."""
    if _tom() != "amigo":
        return f"Sim, {NOME}?"
    if not NOME or NOME == "amigo":                 # ainda sem nome cadastrado
        return "Fala!"
    return random.choice([f"Fala, {NOME}!", f"Diga, {NOME}!", f"Opa, {NOME}! Fala aí.", f"Tô aqui, {NOME}."])


def saudacao() -> str:
    h = time.localtime().tm_hour
    periodo = "Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite"
    if _tom() == "amigo":
        return random.choice([f"{periodo}, {NOME}! Tô na área.", f"E aí, {NOME}! Tô aqui, pode falar.", f"Fala, {NOME}! Já tô de pé."])
    if _eleven_ativo():
        return f"{periodo}, senhor {NOME}. Todos os sistemas online. Às suas ordens."
    return f"{periodo}, {NOME}. Sistemas online. Estou ouvindo."


# ------------------------------------------------ mini chat (historico das conversas + digitar)
_RE_CRIAR = re.compile(r"\b(cria|criar|crie|criando|adiciona|adicionar|adicione|anota|anotar|add|nova tarefa|tarefa nova|novo cartao|cartao novo|novo card|nova card)\b"
                       r"|\b(quero|preciso|vou|gostaria de|queria|pode|podia|favor)\s+(?:de\s+|que\s+voce\s+)?(?:criar|cria|adicionar|adiciona|anotar|anota)\b")
_RE_VER = re.compile(r"\b(ver|veja|mostra|mostrar|mostre|quais|qual|o que|oque|tenho|tem|lista|listar|liste|consulta|consultar|abre|resumo|resume|"
                     r"pendente|pendentes|atrasad\w*|vencid\w*|de hoje|pra hoje|para hoje|amanha|semana|checa|confere|olha|como esta|status|me fala|me diz)\b")
_TRELLO_PEND = [0.0]      # instante em que perguntei o titulo de uma tarefa

ARQ_CHAT = os.path.join(PASTA, "jarvis_chat.json")
CHAT_CB = [None]              # a ilha coloca aqui a funcao que atualiza a janela do chat
ABRIR_CHAT = [None]           # ... e a que abre a janela
FALAR_TEXTO = [True]          # respostas a mensagens digitadas tambem sao faladas?
_PROC_LOCK = threading.Lock()
_HIST = [{"role": "system", "content": SISTEMA}]   # memoria curta da conversa com o cerebro
try:
    _CHAT = json.load(open(ARQ_CHAT, encoding="utf-8-sig"))[-200:]
except Exception:  # noqa: BLE001
    _CHAT = []


def _reagir(fala: str) -> None:
    """O robozinho reage ao que voce diz (obrigado -> apaixonado, oi -> piscadinha, boa noite -> bocejo)."""
    t = _sem_acento(fala or "").lower()
    if re.search(r"\b(voce e (demais|o melhor|incrivel|lindo|fofo)|parabens|mandou bem|arrasou|que orgulho)\b", t):
        _ui("humor", "envergonhado")
    elif re.search(r"\b(obrigad[oa]|brigad[oa]|valeu|te amo|gosto de voce)\b", t):
        _ui("humor", "apaixonado")
    elif re.search(r"\b(sera que|o que voce acha|me ajuda a decidir|qual e melhor|estou pensando)\b", t):
        _ui("humor", "pensativo")
    elif str(_config().get("tom", "")).lower() == "sarcastico" and random.random() < 0.3:
        _ui("humor", "desconfiado")
    elif re.search(r"\b(boa noite|tchau|ate (logo|amanha)|vou dormir|ate mais)\b", t):
        _ui("humor", "bocejo")
    elif re.search(r"^(oi|ola|e ai|opa|bom dia|boa tarde)\b", t.strip()) or re.search(r"\b(bom dia|boa tarde)\b", t):
        _ui("humor", "piscadinha")


_ANEXO_MOSTRADO = [""]     # arquivo que ja apareceu numa mensagem (a etiqueta de baixo some depois de enviar)


def registrar_chat(papel: str, texto: str, origem: str = "voz") -> None:
    """papel: 'voce' ou 'jarvis'. Guarda no historico (ultimas 200 mensagens) e avisa a janela."""
    texto = (texto or "").strip()
    if not texto:
        return
    if papel == "voce":
        _reagir(texto)
        ganhar_xp(2, "conversa")
    msg = {"papel": papel, "texto": texto, "origem": origem, "quando": time.time()}
    arq = str(ARQUIVO_ATUAL[0] or "") if papel == "voce" else ""
    if arq and arq != _ANEXO_MOSTRADO[0] and os.path.isfile(arq):
        msg["arquivo"] = arq           # a 1a mensagem depois de soltar o arquivo leva a previa dele
        _ANEXO_MOSTRADO[0] = arq
    _CHAT.append(msg)
    del _CHAT[:-200]
    try:
        with open(ARQ_CHAT, "w", encoding="utf-8") as f:
            json.dump(_CHAT, f, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        pass
    if CHAT_CB[0]:
        try:
            CHAT_CB[0]()
        except Exception:  # noqa: BLE001
            pass


def limpar_chat() -> None:
    _CHAT.clear()
    try:
        os.remove(ARQ_CHAT)
    except OSError:
        pass
    if CHAT_CB[0]:
        CHAT_CB[0]()


def processar_texto(fala: str, rapido: bool = False) -> None:
    """Mesmo caminho da voz, mas para uma mensagem digitada na janela do chat.
    rapido=True (pergunta rapida, Ctrl+Alt+J): a resposta sai escrita num cartao da ilha, sem falar."""
    fala = (fala or "").strip()
    if not fala:
        return
    with _PROC_LOCK:
        registrar_chat("voce", fala, "texto")
        if _ATA_PENDENTE[0] is not None:
            msg = ata_definir_cliente(fala)
            registrar_chat("jarvis", msg, "reuniao")
            falar(msg)
            return
        _ui("pensando")
        try:
            direto = atalho_direto(fala)
            if direto:
                texto_fala, acao = direto
            else:
                partes = _partes_pedido(fala)
                tipo_pedido("pensar" if len(partes) >= 2 or len(fala) > 160 else "rapido")
                conteudo = fala
                if len(partes) >= 2:
                    conteudo += ("\n\n(Este pedido tem " + str(len(partes)) + " partes. Responda com \"acao\" como LISTA, "
                                 "uma acao para cada parte, nesta ordem: " + " | ".join(f"{i + 1}) {pt}" for i, pt in enumerate(partes)) + ")")
                resposta = perguntar(_HIST[:1] + _HIST[1:][-6:] + [{"role": "user", "content": conteudo}])
                texto_fala, acao = interpretar(resposta)
                if not acao and _sem_acesso(texto_fala):
                    acao = {"tipo": "responder", "consulta": fala}
                _HIST.extend([{"role": "user", "content": fala}, {"role": "assistant", "content": resposta}])
            if acao:
                ok, detalhe = executar_acao(acao)
                texto_fala = aplicar_resultado(acao, ok, detalhe, texto_fala)
        except Exception as e:  # noqa: BLE001
            texto_fala = aviso_cerebro_falhou() if _ERROS_CEREBRO else _erro_claro(e)
        texto_fala = acentuar(texto_fala or "")
        registrar_chat("jarvis", texto_fala, "texto")
    if rapido:
        _ui("ocioso")
        tit = fala if len(fala) <= 60 else fala[:57].rstrip() + "..."
        _ui("resposta", f"{tit[:1].upper() + tit[1:]}|||{texto_fala}|||Pergunta rápida")
    elif FALAR_TEXTO[0]:
        falar(texto_fala)
    else:
        _ui("ocioso")


# ------------------------------------------------------------------- main
def diagnostico_inicio() -> int:
    """jarvis --diagnostico : confere o que o Jarvis precisa para abrir. Usado no fim da instalacao. 0 = tudo certo."""
    problemas = []
    print("== Diagnostico do Jarvis ==")
    print("Python:", sys.version.split()[0], "| pasta:", PASTA)
    try:
        dev = sd.query_devices(kind="input")["name"]
        print("Microfone: OK -", dev)
    except Exception as e:  # noqa: BLE001
        print("Microfone: NAO ENCONTRADO -", e)
        problemas.append("microfone")
    try:
        from PySide6.QtWidgets import QApplication  # noqa: F401
        print("Tela (PySide6): OK")
    except Exception as e:  # noqa: BLE001
        print("Tela (PySide6): ERRO -", e)
        problemas.append("tela")
    try:
        import faster_whisper  # noqa: F401
        print("Reconhecimento de voz: OK")
    except Exception as e:  # noqa: BLE001
        print("Reconhecimento de voz: ERRO -", e)
        problemas.append("voz")
    try:
        import ctypes
        class _M(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                        ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]
        m = _M()
        m.dwLength = ctypes.sizeof(_M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        print(f"Memoria: {m.ullTotalPhys / 1024**3:.1f} GB")
    except Exception:  # noqa: BLE001
        pass
    print("Cerebro:", cerebro_atual())
    print("RESULTADO:", "tudo certo" if not problemas else "problemas: " + ", ".join(problemas))
    return 0 if not problemas else 2


def _ligar_servicos() -> None:
    """Agua, foco, lembretes, timers, rotinas e avisos da agenda. Nao dependem da voz: ligam assim que o Jarvis abre.
    (Antes so ligavam depois do modelo de voz e do microfone; sem eles, 'modo foco' dava erro e nenhum timer apitava.)"""
    threading.Thread(target=_vigia_timers, daemon=True).start()
    if HAB is not None:
        _td_ligar_habitos()
        HAB.init(_ui, falar, NOME, acentuar)
    if ROT is not None:                    # rotinas de horario e "ao ligar o PC"
        def _rot_auto(nome):
            _ui("ok", "Rotina")
            print(rotina_executar(nome))
        ROT.iniciar_agendador(_rot_carregar, _rot_auto)
    threading.Thread(target=_vigia_agenda, daemon=True).start()
    threading.Thread(target=_vigia_rotinas_conta, daemon=True).start()

    def _jarvis_exe():       # nome e icone proprios no Gerenciador de Tarefas (vale a partir da proxima abertura)
        time.sleep(60)
        try:
            import jarvis_exe
            jarvis_exe.garantir()
        except Exception as e:  # noqa: BLE001
            print("Jarvis.exe:", str(e)[:100])
    threading.Thread(target=_jarvis_exe, daemon=True).start()


def main() -> None:
    global SISTEMA
    SISTEMA = _montar_sistema(NOME)          # aplica o nivel de humor ("sarcasmo" no config: nenhum, leve, medio)
    _HIST[0]["content"] = SISTEMA
    if "--conectar-spotify" in sys.argv:
        conectar_spotify()
        return
    if "--voz" in sys.argv or "--vozes" in sys.argv:
        menu_vozes()
        return
    if "--conectar-claude" in sys.argv:
        conectar_claude()
        return
    if "--conectar-voz" in sys.argv:
        conectar_elevenlabs()
        return
    if "--conectar-agenda" in sys.argv:
        conectar_agenda()
        return
    if "--conectar-gmail" in sys.argv:
        conectar_gmail()
        return
    if "--conectar-trello" in sys.argv:
        conectar_trello()
        return
    if "--entrar-conta" in sys.argv:      # liga este PC a conta e sobe as configuracoes (para o outro PC puxar)
        import jarvis_conta
        if not jarvis_conta.logado():
            print("Abrindo o navegador para entrar com o Google...")
            jarvis_conta.entrar_com("google")
        print("Configuracoes na conta:", config_sincronizar())
        print("Rotinas na conta:", rotinas_sincronizar())
        return
    if "--conectar-todoist" in sys.argv:
        conectar_todoist()
        return
    if "--conectar-whatsapp" in sys.argv:
        import jarvis_waha
        print("WhatsApp conectado pelo WAHA." if jarvis_waha.dialogo() else "WhatsApp não conectado.")
        return
    if "--ligar-claude-code" in sys.argv:
        conectar_claude_code()
        return
    if "--desligar-claude-code" in sys.argv:
        conectar_claude_code(remover=True)
        return
    if "--testar-notificacoes" in sys.argv:
        diagnostico_notificacoes()
        return
    if "--testar-bluetooth" in sys.argv:
        diagnostico_bluetooth()
        return
    if "--diagnostico" in sys.argv:
        sys.exit(diagnostico_inicio())
    if PONTE is not None:
        PONTE.AVISO_CB[0] = lambda tit, txt: _ui("resposta", f"{tit}|||{txt}|||Lume")
        PONTE.iniciar_se_ligado(_config())
    usar_memoria = "--sem-memoria" not in sys.argv
    threading.Thread(target=reparar_atalhos, daemon=True).start()
    if cerebro_atual() == "local":
        threading.Thread(target=garantir_ollama, daemon=True).start()   # liga o cerebro enquanto o resto carrega
    # com Gemini/OpenAI/Claude o Ollama so liga se for preciso (reserva ou polir ditado): poupa RAM na abertura

    _ligar_servicos()

    avisou_mic = False
    while True:     # sem microfone o Jarvis NAO fecha: avisa uma vez e fica tentando de novo (a ilha continua aberta)
        try:
            print("Microfone:", sd.query_devices(kind="input")["name"])
            if avisou_mic:
                _ui("resposta", "Microfone encontrado|||Pode falar comigo: diga 'Jarvis'.|||Jarvis")
            break
        except Exception as e:  # noqa: BLE001
            if not avisou_mic:
                print("Nao encontrei microfone:", e)
                _ui("resposta", "Não achei o microfone|||Ligue um microfone ou libere o acesso em Configurações do Windows "
                    "› Privacidade e segurança › Microfone (ative 'Permitir que aplicativos da área de trabalho acessem o "
                    "microfone'). Eu fico tentando sozinho.|||Jarvis")
                avisou_mic = True
            time.sleep(10)
            try:
                sd._terminate()
                sd._initialize()       # o PortAudio so enxerga microfone novo depois de reiniciar
            except Exception:  # noqa: BLE001
                pass

    memoria = abrir_memoria() if usar_memoria else None
    print("Memoria do Obsidian:", "ligada" if memoria is not None else "desligada")

    print(f"Carregando o modelo de voz '{MODELO_STT}' (na primeira vez baixa o arquivo)...")
    stt, espera = None, 30
    def _avisar_preparo():   # na primeira vez o arquivo de voz e baixado: sem este aviso parecia que o Jarvis nao ouvia
        time.sleep(25)
        if STT_ATUAL[0] is None and espera == 30:
            _ui("resposta", "Preparando a escuta|||Na primeira vez isso leva alguns minutos. Enquanto isso, pode me "
                "escrever: a conversa e a ilha já funcionam.|||Jarvis")
    threading.Thread(target=_avisar_preparo, daemon=True).start()
    while stt is None:       # sem o modelo de voz (download caiu, antivirus...) a ilha continua aberta e ele tenta de novo
        try:
            stt = _carregar_stt()
            if espera > 30:
                _ui("resposta", "Voz pronta|||Pode falar comigo: diga 'Jarvis'.|||Jarvis")
        except Exception as e:  # noqa: BLE001
            print("Reconhecimento de voz nao carregou agora:", type(e).__name__, str(e)[:300])
            if espera == 30:
                _ui("resposta", "Ainda não consigo te ouvir|||Não consegui preparar o reconhecimento de fala. O resto do "
                    "Jarvis funciona normal, e eu continuo tentando sozinho.|||Jarvis")
            time.sleep(espera)
            espera = min(600, espera * 2)
    STT_ATUAL[0] = stt
    if STT is not None:      # Parakeet em segundo plano (se escolhido); ate ficar pronto, o Whisper atende
        STT.iniciar(lambda tit, txt: _ui("resposta", f"{tit}|||{txt}|||Voz"))
    global OUVINTE
    modo_enter = "--enter" in sys.argv
    if not modo_enter:
        # O Jarvis nao depende do microfone para abrir: se ele nao abrir agora (headset desligado, sem permissao),
        # a ilha, os atalhos e o chat seguem funcionando e a escuta tenta de novo a cada 30 s, sem travar nada.
        avisou = False
        while True:
            try:
                OUVINTE = Ouvinte()
                OUVINTE.iniciar()
                if avisou:
                    _ui("resposta", "Microfone de volta|||Pode falar comigo: diga 'Jarvis'.|||Jarvis")
                break
            except Exception as e:  # noqa: BLE001
                print("Microfone nao abriu agora:", str(e)[:120])
                if not avisou:
                    _ui("resposta", "Sem microfone por enquanto|||O resto do Jarvis funciona normal. Quando o microfone "
                        "voltar, eu volto a ouvir sozinho.|||Jarvis")
                    avisou = True
                time.sleep(30)
    _cfgv = _config()
    _motor = ("ElevenLabs" if _eleven_ativo() else "VoiceStudio" if _vs_ativo()
              else "Kokoro (no PC)" if _cfgv.get("voz_kokoro") else f"Microsoft {_cfgv.get('voz_edge') or VOZ_EDGE}")
    print(f"Jarvis {VERSAO} (voz: {_motor})")
    if modo_enter:
        print("Pronto. Modo Enter: Enter para falar, Enter para parar.")
    else:
        print("Pronto. Diga 'Jarvis' e depois o pedido (ex.: 'Jarvis, abre o Chrome').")
        print("Depois de uma resposta, voce pode continuar falando por alguns segundos sem repetir o nome.")

    if cerebro_atual() != "local":
        print(f"Cerebro: {_nome_prov(cerebro_atual())} - Gemma local como reserva")
    else:
        print("Cerebro: Gemma local. Aquecendo (so na inicializacao)...")
        def _aquecer():
            t0 = time.time()
            garantir_ollama(240)   # no boot do Windows ele demora; espera ate 4 min sem travar o resto
            if _ram_pct() >= float(_config().get("aquecer_ate_ram", 90) or 90):
                # o PC ja esta cheio: nao carrega o Gemma agora (ele entra sozinho no primeiro pedido)
                print(f"   memoria em {_ram_pct():.0f}%: o cerebro carrega no primeiro pedido")
                GEMMA_PRONTO.set()
                return
            try:
                _chamar_ollama([{"role": "system", "content": SISTEMA}, {"role": "user", "content": "oi"}], True)
                print(f"   cerebro pronto em {time.time() - t0:.1f}s")
                diagnosticar_gemma()
            except Exception as e:  # noqa: BLE001
                print("   nao consegui aquecer o cerebro:", e)
            finally:
                GEMMA_PRONTO.set()

        threading.Thread(target=_aquecer, daemon=True).start()
    try:
        import jarvis_ditado
        jarvis_ditado.iniciar(sys.modules[__name__])
    except Exception as e:  # noqa: BLE001
        print("ditado indisponivel:", str(e)[:100])
    falar(saudacao())
    def _pre_gerar():
        """Deixa no disco/memoria as frases curtas que mais se repetem: depois disso elas saem na hora."""
        if _eleven_ativo():
            return
        frases = [_frase_chamado(), "Tamo junto!", "Que isso, de boa.", "Tamo junto, cara.", "Imagina, sem stress.", "Tranquilo!",
                  "Beleza.", "Fechou.", "Boa.", "Pode deixar.", "Tá na mão.", "Um instante.", "Falou! Até mais.",
                  f"Bom dia, {NOME}! Bora ver como tá o dia.", f"Boa tarde, {NOME}! Bora ver como tá o dia.",
                  f"Boa noite, {NOME}! Bora ver como tá o dia."]
        # respostas dos comandos diretos ("toca minhas favoritas", "abre o Chrome"...): "<ok> <o que faz>"
        oks = ["Beleza.", "Fechou.", "Boa.", "Pode deixar.", "Tá na mão."] if _tom() == "amigo" else [f"Pois nao, {NOME}."]
        for fim in ("Um instante.", "Pesquisando.", "Tocando suas favoritas.", "Tocando no YouTube.", "Abrindo.",
                    "Abrindo o ChatGPT."):
            frases += [f"{ok} {fim}" for ok in oks]
        threading.current_thread().name = "voz_pre"
        for f in frases:
            try:
                gerar_voz(acentuar(limpar_para_fala(f)))
            except Exception:  # noqa: BLE001
                break
    threading.Thread(target=_pre_gerar, daemon=True).start()
    historico = _HIST
    # depois das boas-vindas ("pode falar!") o microfone ja fica aberto: pode pedir sem dizer "Jarvis" por um tempo
    conversa_ate = time.time() + max(_janela_sem_nome(), float(_config().get("janela_boas_vindas", 20)))
    esperando_ate = 0.0  # voce disse so "Jarvis": ate quando ele espera o pedido (expira sozinho)
    if OUVINTE is not None:
        OUVINTE.mostrar = lambda: time.time() < max(esperando_ate, conversa_ate, FALAR_ATE[0]) and not CANCELAR[0]
    try:
        while True:
            _ui("ocioso")
            try:
                audio = gravar() if modo_enter else OUVINTE.frase()
            except (KeyboardInterrupt, EOFError):
                break
            except Exception as e:  # noqa: BLE001
                print("ERRO ao ouvir o microfone (tentando de novo):", type(e).__name__, str(e)[:200], flush=True)
                time.sleep(2)
                continue
            try:
                # quando a fala COMECOU: uma frase longa que comecou dentro da janela sem "Jarvis" vale,
                # mesmo terminando depois (antes a mensagem ditada era descartada como "nao era comigo")
                inicio_fala = time.time() - (getattr(audio, "size", 0) or 0) / TAXA
                if CANCELAR[0]:            # clicou no X da ilha: esquece que estava esperando o pedido
                    esperando_ate = conversa_ate = FALAR_ATE[0] = 0.0
                    CANCELAR[0] = False
                esperando_ate = max(esperando_ate, FALAR_ATE[0])
                if modo_enter or time.time() < max(esperando_ate, conversa_ate):
                    _ui("pensando")        # sem o nome, a ilha fica quieta: ele so transcreve para procurar "Jarvis"
                t_ini = time.time()
                fala = transcrever(stt, audio)
                t_stt = time.time() - t_ini
                if not fala:
                    if modo_enter:
                        print("(nao entendi nada, tente de novo)")
                    continue

                if not modo_enter:
                    ouviu, resto = tirar_chamado(fala)
                    ativo = ouviu or inicio_fala < max(esperando_ate, conversa_ate)
                    if not ativo:
                        print(f"   (ouvi, mas nao era comigo: {fala})")
                        continue
                    FALAR_ATE[0] = 0.0
                    if ouviu and not resto:
                        print("Voce: Jarvis")
                        esperando_ate = time.time() + 14
                        _ui("ouvindo")
                        falar(_frase_chamado())
                        esperando_ate = time.time() + 10
                        continue
                    _ui("pensando")
                    esperando_ate = 0.0
                    fala = resto if ouviu else fala
                fala = _refinar_pedido(audio, fala)

                # "Jarvis, calcule" / "abre a calculadora": abre o cartao vazio e o microfone para voce ditar a conta
                if CALC is not None and _RE_SO_CALCULE.fullmatch(_sem_acento(fala.lower()).strip(" .!?,")):
                    print(f"Voce: {fala}")
                    CALC_MODO[0] = time.time() + 20
                    _ui("calc_vivo", json.dumps({"expr": "", "valor": "", "pronta": False, "final": False}))
                    falar(random.choice(["Pode falar a conta.", "Manda a conta.", "Fala os números."]))
                    esperando_ate = time.time() + 15
                    _ui("ouvindo")
                    continue

                print(f"Voce: {fala}")
                registrar_chat("voce", fala, "voz")
                if re.sub(r"[^\w]", "", fala.lower()) in {"sair", "tchau", "encerrar"}:
                    if not modo_enter and not ouviu:
                        # sem o nome, e conversa com outra pessoa ou o Whisper inventando "Tchau." num ruido: nao fecha o Jarvis
                        print("   (so fecho com o nome: 'Jarvis, tchau')")
                        esperando_ate = conversa_ate = 0.0
                        continue
                    falar(random.choice(["Falou! Até mais.", "Valeu, até mais!"]) if _tom() == "amigo" else f"Ate logo, {NOME}.")
                    break

                if _ATA_PENDENTE[0] is not None and re.search(r"\bcliente\b", fala, re.I):
                    msg = ata_definir_cliente(fala)
                    registrar_chat("jarvis", msg, "reuniao")
                    falar(msg)
                    continue

                direto = atalho_direto(fala)
                if direto:
                    texto_fala, acao = direto
                    print(f"(atalho direto: {acao})")
                    t_stt_llm = 0.0
                    if acao.get("tipo") in ACOES_COM_RESPOSTA and acao.get("tipo") not in SEM_ESPERA and acao.get("op") != "perguntar_titulo":
                        falar(texto_fala)  # "Um instante." enquanto busca na internet
                    adiantar_voz(texto_fala)
                    ok, detalhe = executar_acao(acao)
                    if not ok:
                        print(f"(falhou: {detalhe})")
                    elif acao.get("tipo") not in ("conversa",):
                        som_comando()
                    texto_fala = aplicar_resultado(acao, ok, detalhe, texto_fala)
                    print(f"Jarvis: {acentuar(texto_fala)}")
                    registrar_chat("jarvis", acentuar(texto_fala), "voz")
                    falar(texto_fala)
                    print(f"   (tempos: transcrever {t_stt:.1f}s | sem modelo | voz comecou em {ESPERA_VOZ[0]:.1f}s)")
                    conversa_ate = time.time() + _janela_sem_nome()
                    continue

                t_ini = time.time()
                notas = buscar_notas(memoria, fala) if _precisa_notas(fala) else ""
                t_notas = time.time() - t_ini
                if notas:
                    print("(consultei suas notas)")
                    conteudo = f"{fala}\n\nNotas do Obsidian (use so se forem relevantes):\n{notas}"
                else:
                    conteudo = fala
                partes = _partes_pedido(fala)
                tipo_pedido("pensar" if len(partes) >= 2 or len(fala) > 160 else "rapido")
                if len(partes) >= 2:   # o cerebro costumava fazer so o primeiro: lista as partes para ele nao pular nenhuma
                    conteudo += ("\n\n(Este pedido tem " + str(len(partes)) + " partes. Responda com \"acao\" como LISTA, "
                                 "uma acao para cada parte, nesta ordem: " + " | ".join(f"{i + 1}) {pt}" for i, pt in enumerate(partes)) + ")")

                # No historico fica so a fala; as notas vao apenas na pergunta atual.
                t_ini = time.time()
                try:
                    recente = historico[:1] + historico[1:][-4:]  # so as ultimas 2 trocas (prompt menor = resposta mais rapida)
                    resposta = perguntar(recente + [{"role": "user", "content": conteudo}])
                except Exception as e:  # noqa: BLE001
                    print("Erro ao falar com o cerebro:", e)
                    if cerebro_atual() == "local" and not _ERROS_CEREBRO:
                        _ERROS_CEREBRO.append("Gemma local: " + _motivo_curto(e))
                    aviso = acentuar(aviso_cerebro_falhou())
                    _ui("humor", "triste")
                    registrar_chat("jarvis", aviso, "voz")
                    falar(aviso)
                    conversa_ate = time.time() + _janela_sem_nome()
                    continue
                t_llm = time.time() - t_ini
                texto_fala, acao = interpretar(resposta)
                if not acao and _sem_acesso(texto_fala):
                    acao = {"tipo": "responder", "consulta": fala}
                t_ini = time.time()
                if acao:
                    print(f"(acao: {acao})")
                    adiantar_voz(texto_fala)
                    ok, detalhe = executar_acao(acao)
                    if not ok:
                        print(f"(falhou: {detalhe})")
                    elif str(acao.get("tipo", "")).lower() not in ("", "nada", "conversa", "responder"):
                        som_comando()
                    texto_fala = aplicar_resultado(acao, ok, detalhe, texto_fala)
                historico.append({"role": "user", "content": fala})
                historico.append({"role": "assistant", "content": resposta})
                t_acao = time.time() - t_ini
                print(f"Jarvis: {acentuar(texto_fala)}")
                registrar_chat("jarvis", acentuar(texto_fala), "voz")
                falar(texto_fala)
                print(f"   (tempos: transcrever {t_stt:.1f}s | notas {t_notas:.1f}s | pensar {t_llm:.1f}s | acao {t_acao:.1f}s | "
                      f"voz comecou em {ESPERA_VOZ[0]:.1f}s)")
                if LLM_STATS and cerebro_atual() == "local":
                    print("   (gemma: carga {carga:.1f}s | prompt {p_tok} tok em {p_seg:.1f}s | resposta {g_tok} tok em {g_seg:.1f}s)".format(**LLM_STATS))
                conversa_ate = time.time() + _janela_sem_nome()  # janela para continuar sem dizer "Jarvis"
            except Exception:  # noqa: BLE001
                # um pedido que da erro nao pode derrubar a escuta (antes, qualquer erro aqui fechava o Jarvis inteiro, sem aviso)
                import traceback
                print("ERRO neste pedido (o Jarvis continua aberto):\n" + traceback.format_exc(), flush=True)
                aviso = "Tive um erro nesse pedido. Pode tentar de novo."
                _ui("resposta", f"Não consegui|||{aviso}|||Jarvis")
                falar(aviso)
                time.sleep(1)
    finally:
        if OUVINTE is not None:
            OUVINTE.parar()
        if memoria is not None and hasattr(memoria, "close"):
            memoria.close()


def _mostrar_erro_fatal(e: BaseException) -> None:
    """O Jarvis roda escondido: se quebrar ao abrir, mostra uma janela com o erro em vez de sumir sem dizer nada."""
    import traceback
    det = "".join(traceback.format_exception(type(e), e, e.__traceback__))[-1500:]
    print("ERRO FATAL:\n" + det)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            None, "O Jarvis encontrou um erro e não conseguiu abrir.\n\n" + str(e)[:300] +
            "\n\nO detalhe completo está em:\n" + os.path.join(PASTA, "jarvis_log.txt") +
            "\n\nMande esse arquivo para o suporte (ou tente reinstalar).", "Jarvis", 0x10)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__" and "--diagnostico" in sys.argv:
    sys.exit(diagnostico_inicio())

if __name__ == "__main__":
    try:   # roda em prioridade abaixo do normal: o Jarvis nunca deve atrapalhar o resto do PC
        import ctypes
        _prio = {"baixa": 0x4000, "normal": 0x20, "alta": 0x8000}.get(str(_config().get("jarvis_prioridade", "normal")).lower(), 0x20)
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), _prio)
    except Exception:  # noqa: BLE001
        pass
    try:
        if "--ilha" in sys.argv:
            sys.modules["jarvis_voz"] = sys.modules["__main__"]  # a ilha precisa falar com ESTA copia, nao com outra
            try:   # primeira vez neste computador: tela de configuracao (nome, voz, cerebro)
                import jarvis_setup
                if jarvis_setup.precisa() and "--sem-setup" not in sys.argv:
                    jarvis_setup.executar()
                    NOME = _nome_inicial()
                    SISTEMA = _montar_sistema(NOME)
                    _HIST[0]["content"] = SISTEMA
                    if jarvis_setup.falta_cerebro():
                        # fechou a escolha do cerebro sem conectar: sem cerebro a ilha so ouve e fica muda
                        print("Sem cerebro conectado (chave de uma IA ou o Gemma local): o Jarvis fecha ate conectar um.")
                        sys.exit(0)
            except SystemExit:
                raise
            except Exception as e:  # noqa: BLE001
                print("Tela de configuracao indisponivel:", e)
            if "--sem-setup" not in sys.argv:
                try:   # WhatsApp pelo WAHA: continua a conexao que parou para reiniciar o PC, ou deixa o Docker de pe
                    import jarvis_waha
                    if jarvis_waha.pendente():
                        jarvis_waha.dialogo(iniciar=True)
                    elif jarvis_waha.ativo():
                        threading.Thread(target=jarvis_waha.manter_ligado, daemon=True).start()
                except Exception as e:  # noqa: BLE001
                    print("WhatsApp (WAHA):", e)
            try:
                import jarvis_ilha
            except ImportError as e:
                print("Nao consegui abrir a ilha (falta o PySide6?):", e)
                main()
            else:
                jarvis_ilha.iniciar(main)
        else:
            main()
    except SystemExit:
        raise
    except BaseException as _e:  # noqa: BLE001
        _mostrar_erro_fatal(_e)
        sys.exit(3)          # 3 = erro ja mostrado na tela (o lancador nao mostra de novo)
