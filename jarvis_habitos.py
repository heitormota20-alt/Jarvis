# -*- coding: utf-8 -*-
"""Habitos do Jarvis: agua, modo foco e lembretes (remedios etc.). Tudo fica no PC, em jarvis_habitos.json."""
import datetime as dt
import json
import os
import re
import sys
import threading
import time
import unicodedata

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(PASTA, "jarvis_habitos.json")
_L = threading.RLock()
_CB = {"ui": lambda *a, **k: None, "falar": lambda t: None, "nome": "amigo", "acentuar": lambda s: s}

D: dict = {}
FOCO = {"fase": None, "inicio": 0.0, "dur": 0}      # fase: None | "foco" | "pausa"
_ALERTAS: dict = {}                                  # id do lembrete de remedio -> {"quando", "renag"}
_TD: dict = {}                                       # ponte com o Todoist (preenchida pelo jarvis_voz): ativo, criar, pendentes, apagar, concluir
_TD_ESTADO = {"ult": 0.0, "rodando": False}
_ERRO_TICK: dict = {}
_AGUA_LEMB = {"ult": time.time(), "adiado": 0.0}     # ultimo lembrete de agua (ou ultimo copo) e "depois" ate quando
_DIAS_EN = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def init(ui, falar, nome, acentuar):
    _CB.update(ui=ui, falar=falar, nome=nome, acentuar=acentuar)
    garantir()
    threading.Thread(target=_vigia, daemon=True).start()


def garantir() -> None:
    """Os dados precisam estar carregados antes de qualquer pedido, mesmo que o Jarvis ainda esteja abrindo."""
    with _L:
        if not D:
            _carregar()


def _sa(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _hoje() -> str:
    return dt.date.today().isoformat()


# ------------------------------------------------------------------ armazenamento
def _padrao() -> dict:
    return {"agua": {"meta_ml": 2000, "copo_ml": 250, "dias": {}}, "foco": {"dias": {}, "ativo": None},
            "lembretes": [], "disparos": {}, "tomadas": {}, "prox_id": 1, "ultima_checagem": time.time()}


def _carregar() -> None:
    global D
    try:
        with open(ARQ, encoding="utf-8-sig") as f:
            D = json.load(f)
    except Exception:  # noqa: BLE001
        D = {}
    base = _padrao()
    for k, v in base.items():
        D.setdefault(k, v)
    for k, v in base["agua"].items():
        D["agua"].setdefault(k, v)
    D["foco"].setdefault("dias", {})
    D["foco"].setdefault("ativo", None)
    a = D["foco"].get("ativo")                         # restaura o foco se o Jarvis reiniciou no meio
    if a and a.get("inicio", 0) + a.get("dur", 0) > time.time():
        FOCO.update(fase=a["fase"], inicio=a["inicio"], dur=a["dur"])
    if "td_filtro_v" not in D:
        # antes desta versao, toda tarefa com horario do Todoist virava lembrete do Jarvis. Quem ja usava assim
        # (migrado_td) continua igual, para nao perder lembretes antigos criados sem a etiqueta "jarvis".
        D["td_legado"] = bool(D.get("migrado_td"))
        D["td_filtro_v"] = 1
    _salvar()


def _salvar() -> None:
    try:
        tmp = ARQ + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(D, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARQ)
    except OSError:
        pass


# ------------------------------------------------------------------ agua
_NUMS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
         "nove": 9, "dez": 10, "onze": 11, "doze": 12, "meio": 0.5, "meia": 0.5}


def parse_ml(t: str) -> int:
    """'um copo', 'dois copos', '500 ml', 'meio litro', '1 litro e meio', 'uma garrafa' -> ml (0 se nao achou)."""
    t = _sa(t)
    for w, n in _NUMS.items():
        t = re.sub(rf"\b{w}\b", str(n), t)
    total = 0.0
    if re.search(r"\b0\.5\s*litros?\b", t):
        total += 500
        t = re.sub(r"\b0\.5\s*litros?\b", " ", t)
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(ml|mililitros?|l|litros?|copos?|garrafas?|garrafinhas?|goles?)\b", t):
        n = float(m.group(1).replace(",", "."))
        u = m.group(2)
        if u.startswith(("ml", "mili")):
            total += n
        elif u in ("l",) or u.startswith("litro"):
            total += n * 1000
        elif u.startswith("copo"):
            total += n * D["agua"]["copo_ml"]
        elif u.startswith("garrafinha"):
            total += n * 500
        elif u.startswith("garrafa"):
            total += n * 500
        else:
            total += n * 50
    if re.search(r"\blitros? e meio\b|\bum litro e meio\b", t) and total < 1500:
        total += 500
    return int(total)


def agua_hoje() -> int:
    return int(D["agua"]["dias"].get(_hoje(), 0))


def agua_sequencia() -> int:
    """Dias seguidos com a meta batida (hoje conta se ja bateu; senao conta a partir de ontem)."""
    meta = D["agua"]["meta_ml"]
    dia = dt.date.today()
    if D["agua"]["dias"].get(dia.isoformat(), 0) < meta:
        dia -= dt.timedelta(days=1)
    n = 0
    while D["agua"]["dias"].get(dia.isoformat(), 0) >= meta:
        n += 1
        dia -= dt.timedelta(days=1)
    return n


def _litros(ml: float) -> str:
    return (f"{ml / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " litros") if ml >= 1000 else f"{int(ml)} mililitros"


def agua_add(ml: int):
    with _L:
        if ml == 0:
            ml = D["agua"]["copo_ml"]
        antes = agua_hoje()
        if ml > 0:
            _AGUA_LEMB["ult"] = time.time()
        novo = max(0, antes + ml)
        D["agua"]["dias"][_hoje()] = novo
        for k in sorted(D["agua"]["dias"])[:-60]:
            del D["agua"]["dias"][k]
        _salvar()
    meta = D["agua"]["meta_ml"]
    if ml < 0:
        return True, f"Tirei. Hoje: {_litros(novo)} de {_litros(meta)}."
    if antes < meta <= novo:
        _CB["ui"]("humor", "comemorando")
        return True, f"Meta batida, {_CB['nome']}! Voce bebeu {_litros(novo)} hoje. Sequencia de {agua_sequencia()} dia{'s' if agua_sequencia() != 1 else ''}."
    falta = meta - novo
    return True, f"Anotado. Hoje: {_litros(novo)} de {_litros(meta)}." + (f" Faltam {_litros(falta)}." if falta > 0 else "")


def agua_status():
    ml, meta = agua_hoje(), D["agua"]["meta_ml"]
    if ml >= meta:
        return True, f"Voce ja bateu a meta: {_litros(ml)} de {_litros(meta)}. Sequencia de {agua_sequencia()} dias."
    return True, f"Hoje voce bebeu {_litros(ml)} de {_litros(meta)}. Faltam {_litros(meta - ml)}."


def agua_intervalo(minutos: int, inicio=None, fim=None):
    """'me lembra de beber agua a cada 40 minutos', 'lembre-me de tomar agua das 8 as 20' (-1 = intervalo atual
    ou 1 h) / 'para de me lembrar de beber agua' (0)."""
    jv = sys.modules.get("jarvis_voz")
    try:
        c = jv._config()
        minutos = int(minutos)
        if minutos < 0:
            minutos = int(float(c.get("agua_lembrete_min", 60) or 60))
        if minutos and minutos < 10:
            minutos = 10
        c["agua_lembrete_min"] = minutos
        if inicio is not None and fim is not None:
            c["agua_inicio"], c["agua_fim"] = int(inicio), int(fim)
        jv._salvar_config(c)
    except Exception:  # noqa: BLE001
        return False, "Nao consegui salvar o lembrete de agua."
    _AGUA_LEMB["ult"] = time.time()
    if not minutos:
        return True, "Beleza, parei de te lembrar de beber agua."
    ini, fi = int(c.get("agua_inicio", 8)), int(c.get("agua_fim", 22))
    q = f"{minutos} minutos" if minutos < 60 or minutos % 60 else ("hora" if minutos == 60 else f"{minutos // 60} horas")
    return True, f"Combinado. Te lembro de beber agua a cada {q}, das {ini} as {fi}."


def agua_meta(ml: int):
    if not 500 <= ml <= 8000:
        return False, "Escolha uma meta entre meio litro e 8 litros."
    with _L:
        D["agua"]["meta_ml"] = int(ml)
        _salvar()
    return True, f"Combinado. Sua meta de agua agora e {_litros(ml)} por dia."


# ------------------------------------------------------------------ foco
def foco_iniciar(minutos: int = 25):
    minutos = max(1, min(180, int(minutos)))
    with _L:
        FOCO.update(fase="foco", inicio=time.time(), dur=minutos * 60)
        D["foco"]["ativo"] = dict(FOCO)
        _salvar()
    return True, f"Foco de {minutos} minutos iniciado. Vou te avisar quando acabar."


def foco_parar():
    with _L:
        if not FOCO["fase"]:
            return True, "Nao ha nenhum foco rodando."
        fase = FOCO["fase"]
        dec = (time.time() - FOCO["inicio"]) / 60
        FOCO.update(fase=None, inicio=0.0, dur=0)
        D["foco"]["ativo"] = None
        if fase == "foco" and dec >= 5:               # blocos parciais (5 min+) contam
            _registrar_bloco(int(dec))
        _salvar()
    return True, "Foco encerrado." if fase == "foco" else "Pausa encerrada."


def foco_restante() -> int:
    if not FOCO["fase"]:
        return 0
    return max(0, int(FOCO["inicio"] + FOCO["dur"] - time.time()))


def foco_status():
    if not FOCO["fase"]:
        n, mins = foco_hoje()
        return True, f"Nenhum foco rodando. Hoje voce fez {n} bloco{'s' if n != 1 else ''}, {mins} minutos no total."
    r = foco_restante()
    return True, f"{'Foco' if FOCO['fase'] == 'foco' else 'Pausa'}: faltam {max(1, round(r / 60))} minutos."


def _registrar_bloco(min_: int) -> None:
    D["foco"]["dias"].setdefault(_hoje(), []).append({"fim": time.time(), "min": int(min_)})
    for k in sorted(D["foco"]["dias"])[:-60]:
        del D["foco"]["dias"][k]


def foco_hoje():
    bl = D["foco"]["dias"].get(_hoje(), [])
    return len(bl), sum(b["min"] for b in bl)


def foco_semana():
    """Minutos de foco dos ultimos 7 dias (do mais antigo ao de hoje): [(rotulo, minutos)]."""
    saida = []
    for i in range(6, -1, -1):
        d = dt.date.today() - dt.timedelta(days=i)
        mins = sum(b["min"] for b in D["foco"]["dias"].get(d.isoformat(), []))
        saida.append((["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"][d.weekday()], mins))
    return saida


# ------------------------------------------------------------------ lembretes (horario fixo, unicos ou todo dia)
_DIAS = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}
_NUM_H = {"uma": 1, "um": 1, "duas": 2, "dois": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
          "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "quinze": 15, "dezesseis": 16,
          "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20}
_RE_HORA = re.compile(
    r"(?:\b(?:as|a|ao|pelas|para as)\s+(\d{1,2})(?:\s*[:h]\s*(\d{2}))?(?:\s*horas?)?\b(?!\s*(?:minutos?|min\b|segundos?|dias?|vezes|reais))|\b(\d{1,2})\s*[:h]\s*(\d{2})\b|\b(\d{1,2})\s*(?:h|horas?)\b)"
    r"(\s+e meia)?(\s+(?:da|de)\s+(?:manha|tarde|noite|madrugada))?")


def _norm_horas(t: str) -> str:
    t = _sa(t)
    t = re.sub(r"\bmeio[- ]dia\b", "12:00", t)
    t = re.sub(r"\bmeia[- ]noite\b", "00:00", t)
    nums = "|".join(sorted(_NUM_H, key=len, reverse=True))
    return re.sub(r"\b(as|a|ao|pelas|para as)\s+(" + nums + r")\b", lambda m: f"{m.group(1)} {_NUM_H[m.group(2)]}", t)


def parse_horas(t: str):
    """Devolve ([ 'HH:MM', ...], [(ini, fim) trechos usados]). Entende 'as 8 e as 20', '8h30', '8 da noite', 'meio dia'."""
    t = _norm_horas(t)
    horas, spans = [], []
    for m in re.finditer(r"\b(\d{1,2}):(\d{2})\b", t):      # meio-dia/meia-noite ja normalizados
        pass
    for m in _RE_HORA.finditer(t):
        h = int(m.group(1) or m.group(3) or m.group(5))
        mi = int(m.group(2) or m.group(4) or 0)
        if m.group(6):
            mi = 30
        per = (m.group(7) or "").strip()
        if "noite" in per or "tarde" in per:
            h = h + 12 if h < 12 else h
        elif "madrugada" in per and h == 12:
            h = 0
        if 0 <= h < 24 and 0 <= mi < 60:
            s = f"{h:02d}:{mi:02d}"
            if s not in horas:
                horas.append(s)
            spans.append((m.start(), m.end()))
    for m in re.finditer(r"\b(12|00):00\b", t):
        s = m.group(0)
        if s not in horas:
            horas.append(s)
        spans.append((m.start(), m.end()))
    return horas, spans


def parse_data(fala: str):
    """'amanha', 'depois de amanha', 'sexta', 'dia 15', '15/12' -> date (ou None). Dia da semana sem 'toda' = proxima ocorrencia."""
    t = _sa(fala)
    hoje = dt.date.today()
    if re.search(r"\bdepois de amanha\b", t):
        return hoje + dt.timedelta(days=2)
    if re.search(r"\bamanha\b", t):
        return hoje + dt.timedelta(days=1)
    meses = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    d = mes = None
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b", t)
    if m:
        d, mes = int(m.group(1)), int(m.group(2))
    else:
        m = re.search(r"\bdia (\d{1,2})(?: de (\w+))?\b", t)
        if m:
            d = int(m.group(1))
            mes = meses.index(m.group(2)) + 1 if m.group(2) in meses else None
    if d:
        try:
            if mes:
                alvo = dt.date(hoje.year, mes, d)
                return alvo if alvo >= hoje else dt.date(hoje.year + 1, mes, d)
            alvo = dt.date(hoje.year, hoje.month, d)
            if alvo >= hoje:
                return alvo
            return dt.date(hoje.year + (hoje.month == 12), hoje.month % 12 + 1, d)
        except ValueError:
            pass
    for nome, wd in _DIAS.items():
        if re.search(rf"\b{nome}(?:-feira)?\b", t):
            return hoje + dt.timedelta(days=(wd - hoje.weekday()) % 7 or 7)
    if re.search(r"\bhoje\b", t):
        return hoje
    return None


_RE_PRIORIDADE = re.compile(r"(?i)\b(com\s+|de\s+)?(alarme\s+de\s+)?(prioridade\s+(maxima|máxima|alta|total)|urgente|urg[eê]ncia|muito importante|sem falta|alarme (forte|de verdade))\b")
_RE_REMEDIO = re.compile(r"(?i)\b(rem[eé]dio|comprimido|vitamina|medicamento|medica[cç][aã]o|pilula|p[ií]lula|insulina|suplemento|antibi[oó]tico)\b")


def _falado_rel(seg: int) -> str:
    seg = int(seg)
    if seg < 90:
        return f"em {seg} segundos"
    if seg < 3600:
        return f"em {round(seg / 60)} minutos"
    h, resto = divmod(seg, 3600)
    m = round(resto / 60)
    return f"em {h} hora{'s' if h > 1 else ''}" + (f" e {m} minutos" if m else "")


def _lembrete_em_local(texto: str, segundos: int):
    """Lembrete para daqui a N segundos (fica na lista e sobrevive a reinicio)."""
    texto = texto.strip() or "Lembrete"
    prioridade = bool(_RE_PRIORIDADE.search(_sa(texto)))
    if prioridade:
        texto = re.sub(r"\s+", " ", _RE_PRIORIDADE.sub(" ", texto)).strip(" .,!?:;-")
        texto = re.sub(r"(?i)^(?:de|para|pra|que)\s+", "", texto).strip() or "Alarme"
    alvo = time.time() + max(5, int(segundos))
    quando = dt.datetime.fromtimestamp(alvo)
    with _L:
        lid = D["prox_id"]
        D["prox_id"] += 1
        D["lembretes"].append({"id": lid, "texto": texto, "horas": [quando.strftime("%H:%M")], "recorrente": False, "dias": None,
                               "ativo": True, "criado": time.time(), "em": alvo, "data": quando.date().isoformat(),
                               "remedio": bool(_RE_REMEDIO.search(texto)), "prioridade": prioridade})
        _salvar()
    return True, f"Combinado. Te aviso {_falado_rel(segundos)}" + (" com alarme de prioridade máxima" if prioridade else "") + f": {texto}."


def _lembrete_criar_local(fala: str):
    """'me lembra de tomar remedio as 8 e as 20 todo dia' -> cria o lembrete."""
    t = _sa(fala)
    prioridade = bool(_RE_PRIORIDADE.search(t))          # "com prioridade maxima", "urgente": alarme que apita ate clicar
    urgente = bool(re.search(r"\b(urgente|tela (toda|inteira|cheia)|sem falta)\b", t))
    if prioridade:
        fala = re.sub(r"\s+", " ", _RE_PRIORIDADE.sub(" ", fala)).strip()
        t = _sa(fala)
    horas, spans = parse_horas(fala)
    data = None if re.search(r"\b(todo dia|todos os dias|diariamente|toda|todas|todos|todo)\b", t) else parse_data(fala)
    if not horas and data:
        horas = ["09:00"]                       # so a data: avisa as 9h
    if not horas:
        return False, "Nao entendi o horario. Diga por exemplo: me lembra de tomar o remedio as 8 e as 20 todo dia."
    todo_dia = bool(re.search(r"\b(todo dia|todos os dias|diariamente|todo santo dia|cada dia)\b", t))
    dias = sorted({v for k, v in _DIAS.items() if re.search(rf"\b{k}s?\b", t)}) if re.search(r"\b(toda|todas|todo|todos|as|nas)\s+(segunda|terca|quarta|quinta|sexta|sabado|domingo)", t) else []
    # texto do lembrete: tira o pedido, os horarios e a recorrencia (trabalha no texto sem acento e acentua no fim)
    texto = _norm_horas(fala)
    for ini, fim in sorted(spans, reverse=True):
        texto = texto[:ini] + " " + texto[fim:]
    texto = re.sub(r"\b(me\s+)?(lembra|lembre|lembrar|avisa|avise|avisar)(\s+me)?\b", " ", texto)
    texto = re.sub(r"\b(todo dia|todos os dias|diariamente|todo santo dia|cada dia)\b", " ", texto)
    texto = re.sub(r"\b(depois de amanha|amanha|hoje|dia \d{1,2}(?: de [a-z]+)?|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b", " ", texto)
    _d = r"(?:segunda|terca|quarta|quinta|sexta|sabado|domingo)s?"
    texto = re.sub(rf"\b(?:toda|todas|todo|todos|nas|as|na|no|aos|de)?\s*{_d}(?:\s*(?:e|,)\s*{_d})*", " ", texto)
    soltos = r"(?:jarvis|por favor|pfv|me|eu|cria\w*|crie|pon\w+|poe|faz|fazer|agenda\w*|anota\w*|um|uma|lembrete\w*|lembrar|lembra\w*|lembre|avisar|avisa\w*|avise|chamar|chama\w*|chame|coloca\w*|coloque|bota|programa\w*|alarme|despertador|que|de|do|da|das|dos|para|pra|ai|entao|e|a|as|o|na|no)"
    for _ in range(10):
        novo = re.sub(rf"^\W*{soltos}\b\W*", "", texto.strip())
        if novo == texto.strip():
            break
        texto = novo
    for _ in range(3):
        texto = re.sub(r"\b(e|as|a|de|da|do|por favor|pfv|hoje|amanha)\s*$", " ", texto.strip(" .,!?:;"))
    texto = re.sub(r"\s+", " ", texto).strip(" .,!?:;-")
    if texto:                                        # tenta recuperar acentos e maiusculas do que foi dito
        i = _sa(fala).find(texto)
        texto = fala[i:i + len(texto)] if i >= 0 else _CB["acentuar"](texto)
    texto = texto or "Lembrete"
    if not texto:
        texto = "Lembrete"
    recorrente = todo_dia or bool(dias)
    agora = dt.datetime.now()
    with _L:
        lid = D["prox_id"]
        D["prox_id"] += 1
        lem = {"id": lid, "texto": texto, "horas": horas, "recorrente": recorrente, "dias": dias if dias else None,
               "ativo": True, "criado": time.time(),
               "remedio": bool(_RE_REMEDIO.search(texto)), "prioridade": prioridade, "urgente": urgente}
        if not recorrente:
            # unico: se o horario de hoje ja passou, vai para amanha
            alvo = min((dt.datetime.combine(agora.date(), dt.time(*map(int, h.split(":")))) for h in horas), default=None)
            lem["data"] = (data or (agora.date() if (alvo and alvo > agora) else agora.date() + dt.timedelta(days=1))).isoformat()
        D["lembretes"].append(lem)
        _salvar()
    qdo = " e ".join(horas) if len(horas) < 3 else ", ".join(horas)
    if todo_dia:
        quando = "todo dia"
    elif dias:
        quando = "nos dias escolhidos"
    else:
        d = dt.date.fromisoformat(lem["data"])
        delta = (d - dt.date.today()).days
        quando = "hoje" if delta == 0 else "amanha" if delta == 1 else f"dia {d.day:02d}/{d.month:02d}"
    extra = (" Com alarme de prioridade máxima" + (", na tela toda" if urgente else "") + ": apita até você clicar.") if prioridade else ""
    if texto == "Lembrete" and prioridade:
        return True, f"Combinado. Alarme marcado para as {qdo}, {quando}.{extra}"
    return True, f"Combinado. Vou te lembrar de {texto} as {qdo}, {quando}.{extra}"


# ------------------------------------------------------------------ Todoist como lugar dos lembretes
def _td_on() -> bool:
    try:
        return bool(_TD) and bool(_TD["ativo"]())
    except Exception:  # noqa: BLE001
        return False


def _td_todos() -> bool:
    """True: toda tarefa com horario do Todoist vale como lembrete (jeito antigo). False (padrao em instalacao nova):
    so as que o Jarvis criou (etiqueta "jarvis") e as de remedio. Config: "lembretes_todoist": "jarvis" | "todos"."""
    modo = str(_cfg().get("lembretes_todoist") or "").strip().lower()
    if modo in ("todos", "jarvis"):
        return modo == "todos"
    return bool(D.get("td_legado"))


def _td_meus(tarefas: list) -> list:
    """Tira as tarefas que a pessoa criou direto no Todoist (nao sao lembretes do Jarvis)."""
    if _td_todos():
        return list(tarefas)
    return [t for t in tarefas if t.get("do_jarvis")]


def _td_enviar(l: dict) -> bool:
    """Cria no Todoist uma tarefa (com hora) para o lembrete l. Uma tarefa por horario. True se tudo foi criado."""
    try:
        for h in l["horas"]:
            corpo = {"content": l["texto"], "labels": ["jarvis"]}     # etiqueta: so estes viram alarme no Jarvis
            if l.get("em"):
                corpo["due_datetime"] = dt.datetime.fromtimestamp(l["em"]).strftime("%Y-%m-%dT%H:%M:%S")
            elif l.get("recorrente"):
                if l.get("dias"):
                    quais = ",".join(_DIAS_EN[d] for d in sorted(l["dias"]))
                    corpo.update({"due_string": f"every {quais} at {h}", "due_lang": "en"})
                else:
                    corpo.update({"due_string": f"every day at {h}", "due_lang": "en"})
            else:
                corpo["due_datetime"] = f"{l['data']}T{h}:00"
            if l.get("remedio"):
                corpo["labels"].append("remedio")
            _TD["criar"](corpo)
        return True
    except Exception:  # noqa: BLE001
        return False


def _td_mover_ultimo() -> None:
    """Pega o lembrete que acabou de ser criado aqui e passa para o Todoist (se falhar, continua local)."""
    with _L:
        if not D["lembretes"]:
            return
        l = D["lembretes"][-1]
    if l.get("prioridade"):
        return          # alarme de prioridade maxima fica aqui: o Todoist nao apita ate a pessoa clicar
    if _td_enviar(l):
        with _L:
            D["lembretes"] = [x for x in D["lembretes"] if x["id"] != l["id"]]
            _salvar()


def lembrete_em(texto: str, segundos: int):
    r = _lembrete_em_local(texto, segundos)
    if _td_on():
        _td_mover_ultimo()
    return r


def lembrete_criar(fala: str):
    r = _lembrete_criar_local(fala)
    if r[0] and _td_on():
        _td_mover_ultimo()
    return r


def _td_lembretes() -> list:
    try:
        return _td_meus([t for t in _TD["pendentes"](True) if t.get("hora")])
    except Exception:  # noqa: BLE001
        return []


def migrar_para_todoist() -> int:
    """Uma vez so: passa os lembretes locais ativos para o Todoist (guarda uma copia do arquivo antes)."""
    if D.get("migrado_td") or not _td_on():
        return 0
    try:
        import shutil
        shutil.copyfile(ARQ, ARQ.replace(".json", "_antes_todoist.json"))
    except OSError:
        pass
    n = 0
    with _L:
        ativos = [l for l in D["lembretes"] if l.get("ativo")]
    for l in ativos:
        if l.get("em") and l["em"] < time.time():
            continue
        if _td_enviar(l):
            n += 1
            with _L:
                l["ativo"] = False
    with _L:
        D["lembretes"] = [l for l in D["lembretes"] if l.get("ativo")]
        D["migrado_td"] = True
        _salvar()
    return n


def lembretes_listar():
    ativos = [l for l in D["lembretes"] if l.get("ativo")]
    if _td_on():
        tds = _td_lembretes()
        if tds:
            partes = [f"{t['nome']} as {t['hora']}{' todo dia' if t.get('recorrente') else ''}" for t in tds[:5]]
            return True, f"Voce tem {len(tds) + len(ativos)} lembrete{'s' if len(tds) + len(ativos) > 1 else ''}. " + ". ".join(partes) + "."
    if not ativos:
        return True, "Voce nao tem lembretes marcados."
    partes = [f"{l['texto']} as {' e '.join(l['horas'])}{' todo dia' if l.get('recorrente') and not l.get('dias') else ''}" for l in ativos[:5]]
    return True, f"Voce tem {len(ativos)} lembrete{'s' if len(ativos) > 1 else ''}. " + ". ".join(partes) + "."


def lembrete_apagar(trecho: str = ""):
    trecho = _sa(trecho or "")
    if _td_on():
        apagados = 0
        for t in _td_lembretes():
            if not trecho or trecho in _sa(t["nome"]):
                try:
                    _TD["apagar"](t["id"])
                    apagados += 1
                except Exception:  # noqa: BLE001
                    pass
        if apagados:
            return True, "Lembrete apagado." if apagados == 1 else f"Apaguei {apagados} lembretes."
    with _L:
        alvo = [l for l in D["lembretes"] if l.get("ativo") and (not trecho or trecho in _sa(l["texto"]))]
        for l in alvo:
            l["ativo"] = False
        D["lembretes"] = [l for l in D["lembretes"] if l.get("ativo")]
        _salvar()
    if not alvo:
        return False, "Nao achei esse lembrete."
    return True, "Lembrete apagado." if len(alvo) == 1 else f"Apaguei {len(alvo)} lembretes."


def lembrete_apagar_id(lid: int):
    with _L:
        antes = len(D["lembretes"])
        D["lembretes"] = [l for l in D["lembretes"] if l["id"] != lid]
        _salvar()
    return antes != len(D["lembretes"]), "Lembrete apagado."


def remedio_tomei():
    """'tomei o remedio': confirma o ultimo lembrete de remedio que tocou hoje."""
    with _L:
        pend = [(v["quando"], k) for k, v in _ALERTAS.items() if not v.get("ok")]
        if not pend:
            return True, "Nao havia nenhum remedio esperando confirmacao. Anotei assim mesmo."
        _, k = max(pend)
        _ALERTAS[k]["ok"] = True
        if _TOCANDO.pop(str(k), None) is not None:
            _CB["ui"]("alarme_fechar", str(k))
        D["tomadas"].setdefault(_hoje(), []).append({"id": str(k), "quando": time.time()})
        _salvar()
    if isinstance(k, str) and _TD:
        try:
            _TD["concluir"](k.split("|")[0])           # tarefa recorrente: o Todoist ja passa para a proxima ocorrencia
        except Exception:  # noqa: BLE001
            pass
    _CB["ui"]("humor", "apaixonado")
    return True, "Confirmado. Obrigado por se cuidar, " + _CB["nome"] + "."


# ------------------------------------------------------------------ vigia (foco, lembretes, o que venceu enquanto o PC dormia)
_SINO = [None]


def _sino_suave() -> None:
    """Fim do foco/pausa: tres notas de sino, macias e baixas (o apito do Windows era estridente).
    Config "som_foco": "suave" (padrao), "apito" (o antigo) ou "nenhum"."""
    modo = str(_cfg().get("som_foco", "suave") or "suave").lower()
    if modo == "nenhum":
        return
    if modo == "apito":
        _beep()
        return
    try:
        import numpy as np
        import sounddevice as sd
        taxa = 44100
        if _SINO[0] is None:
            def nota(freq, dur, amp):
                t = np.arange(int(taxa * dur)) / taxa
                env = np.minimum(1.0, t / 0.02) * np.exp(-t * 7.5)          # entra macio e some rapido
                onda = np.sin(2 * np.pi * freq * t) + 0.18 * np.sin(2 * np.pi * 2 * freq * t) \
                    + 0.06 * np.sin(2 * np.pi * 3.01 * freq * t)
                return amp * env * onda
            total = int(taxa * 0.95)
            som = np.zeros(total)
            for atraso, freq in ((0.0, 523.25), (0.11, 659.25), (0.22, 783.99)):   # do, mi, sol (acorde maior)
                n = nota(freq, 0.7, 0.09)
                i = int(taxa * atraso)
                som[i:i + len(n)] += n[: total - i]
            som *= 0.9 / max(1e-6, np.abs(som).max()) * 0.25                     # volume baixo
            _SINO[0] = np.ascontiguousarray(som.astype(np.float32).reshape(-1, 1))
        with sd.OutputStream(samplerate=taxa, channels=1, dtype="float32") as st:
            st.write(_SINO[0])
    except Exception:  # noqa: BLE001 - sem placa de som/numpy: nao apita alto, so segue
        pass


def _beep() -> None:
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(1100, 150)
            time.sleep(0.05)
    except Exception:  # noqa: BLE001
        pass


def _gota() -> None:
    """Som do lembrete de agua: duas notas curtas e baixas (uma 'gota'), bem mais leve que o apito."""
    try:
        import numpy as np
        import sounddevice as sd
        sr = 24000
        parte = []
        for f, d in ((880, 0.09), (1320, 0.14)):
            t = np.arange(int(sr * d)) / sr
            parte.append(np.sin(2 * np.pi * f * t) * np.exp(-t * 28))
        onda = (np.concatenate(parte) * 0.12).astype(np.float32)
        sd.play(onda, sr)
    except Exception:  # noqa: BLE001
        pass


def _vigia() -> None:
    while True:
        time.sleep(5)
        # cada verificacao separada: um erro no Todoist (sem internet, token vencido) nao pode calar a agua e o foco
        for tick in (_tick_foco, _tick_lembretes, _tick_confirmar, _tick_todoist, _tick_agua):
            try:
                tick()
            except Exception as e:  # noqa: BLE001
                if time.time() - _ERRO_TICK.get(tick.__name__, 0) > 600:      # no log no maximo a cada 10 min
                    _ERRO_TICK[tick.__name__] = time.time()
                    print(f"   (habitos: {tick.__name__} falhou: {str(e)[:80]})")


def _cfg() -> dict:
    try:
        return sys.modules["jarvis_voz"]._config()
    except Exception:  # noqa: BLE001
        return {}


def precisa_lembrar_agua(agora: float, ml: int, meta: int, cfg: dict) -> bool:
    """Lembra de beber agua a cada N minutos (config "agua_lembrete_min", padrao 60; 0 desliga), das 8h as 22h,
    contando do ultimo copo ou lembrete, ate bater a meta do dia. Cartao na ilha com um som leve, sem falar."""
    try:
        intervalo = float(cfg.get("agua_lembrete_min", 60) or 0) * 60
    except (TypeError, ValueError):
        intervalo = 60 * 60
    if intervalo <= 0 or ml >= meta:
        return False
    hora = time.localtime(agora)
    h = hora.tm_hour + hora.tm_min / 60
    try:
        ini, fim = float(cfg.get("agua_inicio", 8)), float(cfg.get("agua_fim", 22))
    except (TypeError, ValueError):
        ini, fim = 8.0, 22.0
    if not (ini <= h < fim):
        return False
    if agora - _AGUA_LEMB["ult"] < intervalo or agora < _AGUA_LEMB["adiado"]:
        return False
    return True


def _tick_agua() -> None:
    agora = time.time()
    with _L:
        ml, meta, copo = agua_hoje(), int(D["agua"]["meta_ml"]), int(D["agua"]["copo_ml"])
    if not precisa_lembrar_agua(agora, ml, meta, _cfg()):
        return
    _AGUA_LEMB["ult"] = agora
    copos = f"{ml // max(1, copo)}/{max(1, round(meta / max(1, copo)))} copos hoje"
    il = None
    m = sys.modules.get("jarvis_ilha")
    if m is not None:
        il = getattr(m, "_ILHA", [None])[0]
    if il is None or not hasattr(il, "empurrar_aviso"):
        _CB["ui"]("resposta", f"Hora de beber água|||{copos}. Diga: bebi um copo.|||Água")
        return

    def bebi():
        il.aviso = None
        _ok, _txt = agua_add(0)
        _CB["ui"]("ok", f"+{copo} ml")

    def depois():
        il.aviso = None
        _AGUA_LEMB["adiado"] = time.time() + 30 * 60
    if _cfg().get("agua_som", True) is not False:
        threading.Thread(target=_gota, daemon=True).start()
    il.empurrar_aviso({"app": "Água", "titulo": "Hora de beber água", "texto": copos, "tipo": "saude", "dur": 20.0,
                       "botoes": [("Daqui a pouco", False, depois), ("Bebi um copo", True, bebi)]})


def _tick_todoist() -> None:
    """A cada ~30 s olha as tarefas com horario do Todoist e avisa as que chegaram na hora (em segundo plano)."""
    if _TD_ESTADO["rodando"] or time.time() - _TD_ESTADO["ult"] < 30 or not _td_on():
        return
    _TD_ESTADO["rodando"] = True

    def rodar():
        try:
            if not D.get("migrado_td"):
                migrar_para_todoist()
            if not D.get("td_desde"):
                # primeira vez com o Todoist ligado: o que venceu antes disso nao e "enquanto voce estava fora"
                with _L:
                    D["td_desde"] = time.time()
                    _salvar()
            agora = dt.datetime.now()
            no_prazo, perdidos = [], []
            for t in _td_meus(_TD["pendentes"](False)):
                if not t.get("quando"):
                    continue
                alvo = dt.datetime.fromisoformat(t["quando"])
                if agora < alvo or alvo.date() != agora.date() or alvo.timestamp() < D["td_desde"]:
                    continue
                chave = f"td|{t['id']}|{alvo.isoformat()}"
                if chave in D["disparos"]:
                    continue
                D["disparos"][chave] = time.time()
                (no_prazo if (agora - alvo).total_seconds() <= 150 else perdidos).append(t)
            if no_prazo or perdidos:
                with _L:
                    _salvar()
            for t in no_prazo:
                _disparar({"id": t["id"], "texto": t["nome"], "remedio": bool(t.get("remedio")), "td": True,
                           "recorrente": bool(t.get("recorrente")),
                           "prioridade": t.get("prioridade") == 4 or t.get("priority") == 4}, "")
            if perdidos:
                itens = "; ".join(f"{t['nome']} ({t['hora']})" for t in perdidos)
                _CB["ui"]("resposta", f"Enquanto voce estava fora|||Venceram: {itens}.|||Lembretes")
                _beep()
                _CB["falar"](f"{_CB['nome']}, enquanto voce estava fora, venceram estes lembretes: " + itens.replace("(", "as ").replace(")", "") + ".")
                for t in perdidos:
                    if t.get("remedio"):
                        _ALERTAS[t["id"]] = {"quando": time.time(), "renag": True, "ok": False}
        except Exception:  # noqa: BLE001
            pass
        finally:
            _TD_ESTADO.update(ult=time.time(), rodando=False)
    threading.Thread(target=rodar, daemon=True).start()


def _tick_foco() -> None:
    if not FOCO["fase"] or foco_restante() > 0:
        return
    with _L:
        fase = FOCO["fase"]
        if fase == "foco":
            _registrar_bloco(int(FOCO["dur"] / 60))
            n, _ = foco_hoje()
            pausa = 15 if n % 4 == 0 else 5
            FOCO.update(fase="pausa", inicio=time.time(), dur=pausa * 60)
            D["foco"]["ativo"] = dict(FOCO)
            msg = f"Bloco de foco concluido, {_CB['nome']}. Esse foi o numero {n} de hoje. Pausa de {pausa} minutos."
        else:
            FOCO.update(fase=None, inicio=0.0, dur=0)
            D["foco"]["ativo"] = None
            msg = "A pausa acabou. Quando quiser, e so pedir outro bloco de foco."
        _salvar()
    _CB["ui"]("alarme", _CB["acentuar"](msg.split(".")[0] + "."))
    _CB["ui"]("humor", "comemorando" if fase == "foco" else "bocejo")
    _sino_suave()
    _CB["falar"](msg)


def _tick_lembretes() -> None:
    agora = dt.datetime.now()
    hoje = agora.date()
    no_prazo, perdidos = [], []
    with _L:
        for l in D["lembretes"]:
            if not l.get("ativo"):
                continue
            if l.get("em"):                                   # "daqui a N minutos"
                if time.time() >= l["em"]:
                    (no_prazo if time.time() - l["em"] <= 150 else perdidos).append((l, l["horas"][0]))
                    l["ativo"] = False
                continue
            if l.get("dias") is not None and hoje.weekday() not in l["dias"]:
                continue
            data_l = dt.date.fromisoformat(l["data"]) if (not l.get("recorrente") and l.get("data")) else None
            if data_l is not None and data_l > hoje:
                continue
            for h in l["horas"]:
                dia = data_l or hoje
                alvo = dt.datetime.combine(dia, dt.time(*map(int, h.split(":"))))
                chave = f"{l['id']}|{h}|{dia.isoformat()}"
                if agora < alvo or chave in D["disparos"] or alvo.timestamp() < l.get("criado", 0):
                    continue
                D["disparos"][chave] = time.time()
                (no_prazo if (agora - alvo).total_seconds() <= 150 else perdidos).append((l, h))
            if data_l is not None and all(
                    f"{l['id']}|{h}|{data_l.isoformat()}" in D["disparos"]
                    or dt.datetime.combine(data_l, dt.time(*map(int, h.split(":")))).timestamp() < l.get("criado", 0)
                    for h in l["horas"]):
                l["ativo"] = False
        D["lembretes"] = [l for l in D["lembretes"] if l.get("ativo") or l.get("recorrente")]
        for k in list(D["disparos"])[:-400]:
            del D["disparos"][k]
        D["ultima_checagem"] = time.time()
        if no_prazo or perdidos:
            _salvar()
    for l, h in no_prazo:
        _disparar(l, h)
    if perdidos:
        itens = "; ".join(f"{l['texto']} ({h})" for l, h in perdidos)
        _CB["ui"]("resposta", f"Enquanto voce estava fora|||Venceram: {itens}.|||Lembretes")
        _beep()
        _CB["falar"](f"{_CB['nome']}, enquanto voce estava fora, venceram estes lembretes: " + itens.replace("(", "as ").replace(")", "") + ".")
        for l, h in perdidos:
            if l.get("remedio"):
                _ALERTAS[l["id"]] = {"quando": time.time(), "renag": True, "ok": False}
    # reaviso unico de remedio nao confirmado (20 min)
    for k, v in list(_ALERTAS.items()):
        if not v.get("ok") and not v.get("renag") and time.time() - v["quando"] > 1200:
            v["renag"] = True
            _CB["falar"](f"{_CB['nome']}, voce ja tomou o remedio? Se sim, diga: tomei o remedio.")


# ------------------------------------------------------------------ alarme de prioridade maxima
_TOCANDO: dict = {}          # chave -> {"texto", "remedio", "urgente", "ate"}: apita ate a pessoa clicar
_CONFIRMAR: dict = {}        # "conf:<id>|<dia>|<hora>" -> {"texto","remedio","td","lid","hora","quando","aberto"}


def _cfg_bool(chave: str, padrao: bool) -> bool:
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_config.json"), encoding="utf-8-sig") as f:
            v = json.load(f).get(chave)
        return padrao if v is None else bool(v)
    except Exception:  # noqa: BLE001
        return padrao


def _apitar(chave: str, limite_s: float = 15 * 60) -> None:
    """Apita de 2 em 2 s ate confirmar/adiar (no maximo 15 min, para nao apitar a noite toda com o PC sozinho)."""
    fim = time.time() + limite_s
    while chave in _TOCANDO and time.time() < fim:
        try:
            import winsound
            for f in (1320, 990, 1320):
                if chave not in _TOCANDO:
                    return
                winsound.Beep(f, 140)
                time.sleep(0.04)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.6)


def alarme_max(l: dict) -> None:
    chave = str(l.get("id"))
    texto = _CB["acentuar"](l["texto"][:1].upper() + l["texto"][1:])
    _TOCANDO[chave] = {"texto": l["texto"], "remedio": bool(l.get("remedio")), "urgente": bool(l.get("urgente"))}
    _CB["ui"]("alarme_max", json.dumps({"id": chave, "texto": texto, "hora": time.strftime("%H:%M"), "remedio": bool(l.get("remedio")),
                                        "tela_cheia": bool(l.get("urgente")) or _cfg_bool("alarme_tela_cheia", False)}))
    threading.Thread(target=_apitar, args=(chave,), daemon=True).start()


def alarme_ok(chave: str):
    """Botao 'Ok, tomei' / 'Ok' do alarme (ou 'tomei o remedio' por voz)."""
    if str(chave).startswith("conf:"):
        return confirmar_feito(str(chave))
    a = _TOCANDO.pop(str(chave), None)
    if a and a.get("remedio"):
        return remedio_tomei()
    return True, "Ok."


def alarme_adiar(chave: str, minutos: int = 5):
    """Botao '+5 min': para de apitar e toca de novo daqui a N minutos, com a mesma prioridade."""
    if str(chave).startswith("conf:"):
        return confirmar_adiar(str(chave), minutos)
    a = _TOCANDO.pop(str(chave), None)
    if not a:
        return False, "Esse alarme ja tinha sido fechado."
    ok, msg = _lembrete_em_local(a["texto"], int(minutos) * 60)
    with _L:
        if D["lembretes"]:
            D["lembretes"][-1]["prioridade"] = True
            D["lembretes"][-1]["urgente"] = a.get("urgente", False)
            _salvar()
    return ok, f"Te chamo de novo em {minutos} minutos."


def alarme_parar_todos() -> bool:
    """'para o alarme' / 'ok' por voz: fecha os que estao apitando."""
    tinha = bool(_TOCANDO)
    for k in list(_TOCANDO):
        alarme_ok(k)
    if tinha:
        _CB["ui"]("alarme_fechar", "")
    return tinha


# ------------------------------------------------------------------ "voce ja realizou a tarefa?" (lembretes que se repetem)
def _min_confirmar() -> int:
    """Minutos depois do horario para perguntar se a tarefa foi feita (config "lembrete_confirmar_min", 0 desliga)."""
    try:
        return max(0, int(_cfg().get("lembrete_confirmar_min", 5)))
    except (TypeError, ValueError):
        return 5


def _agendar_confirmacao(l: dict, h: str) -> None:
    """Lembrete diario (ou em dias da semana, local ou do Todoist) tocou: daqui a 5 min pergunta se foi feito."""
    mins = _min_confirmar()
    if not mins or not (l.get("recorrente") or l.get("dias") is not None):
        return
    chave = f"conf:{l['id']}|{_hoje()}|{h or time.strftime('%H:%M')}"
    _CONFIRMAR[chave] = {"texto": l["texto"], "remedio": bool(l.get("remedio")), "td": bool(l.get("td")), "lid": l["id"],
                         "hora": h or time.strftime("%H:%M"), "quando": time.time() + mins * 60, "aberto": False}
    if l.get("remedio") and l["id"] in _ALERTAS:
        _ALERTAS[l["id"]]["renag"] = True        # a pergunta com botoes substitui o reaviso falado de 20 min


def _tick_confirmar() -> None:
    agora = time.time()
    for chave, c in list(_CONFIRMAR.items()):
        if c["aberto"] or agora < c["quando"]:
            continue
        if c["remedio"] and _ALERTAS.get(c["lid"], {}).get("ok"):
            _CONFIRMAR.pop(chave, None)          # ja confirmou ("Ok, tomei" no alarme ou "tomei o remedio")
            continue
        c["aberto"] = True
        _TOCANDO[chave] = {"texto": c["texto"], "remedio": c["remedio"], "urgente": False, "confirmar": True}
        texto = _CB["acentuar"](c["texto"][:1].upper() + c["texto"][1:])
        _CB["ui"]("alarme_max", json.dumps({"id": chave, "modo": "confirmar", "texto": texto, "hora": c["hora"],
                                            "remedio": c["remedio"], "tela_cheia": False}))
        threading.Thread(target=_apitar, args=(chave, 60.0), daemon=True).start()   # alerta: apita 1 min, a janela fica
        _CB["falar"](f"{_CB['nome']}, voce ja realizou a tarefa: {c['texto']}?")


def confirmar_feito(chave: str):
    """'Sim, realizei a tarefa': fecha a pergunta e anota (remedio: conta como tomado; Todoist: conclui a ocorrencia)."""
    c = _CONFIRMAR.pop(chave, None)
    _TOCANDO.pop(chave, None)
    if not c:
        return True, "Ok."
    if c["remedio"]:
        with _L:
            a = _ALERTAS.get(c["lid"])
            if not (a and a.get("ok")):             # ja contado pelo "Ok, tomei" do alarme: nao conta duas vezes
                if a is not None:
                    a["ok"] = True
                D["tomadas"].setdefault(_hoje(), []).append({"id": c["lid"], "quando": time.time()})
                _salvar()
    if c["td"] and _TD:
        try:
            _TD["concluir"](c["lid"])
        except Exception:  # noqa: BLE001
            pass
    with _L:
        D.setdefault("feitos", {}).setdefault(_hoje(), []).append({"id": c["lid"], "texto": c["texto"], "quando": time.time()})
        for k in sorted(D["feitos"])[:-60]:
            del D["feitos"][k]
        _salvar()
    _CB["ui"]("humor", "apaixonado" if c["remedio"] else "feliz")
    return True, "Boa! Anotado como feito."


def confirmar_adiar(chave: str, minutos: int = 5):
    """'Adiar alarme para daqui 5 min': fecha agora e pergunta de novo depois."""
    c = _CONFIRMAR.get(chave)
    _TOCANDO.pop(chave, None)
    if not c:
        return False, "Esse lembrete ja tinha sido fechado."
    c.update(aberto=False, quando=time.time() + int(minutos) * 60)
    return True, f"Te pergunto de novo em {minutos} minutos."


def _disparar(l: dict, h: str) -> None:
    _agendar_confirmacao(l, h)
    texto = l["texto"]
    if l.get("prioridade") or (l.get("remedio") and _cfg_bool("alarme_remedio_max", True)):
        alarme_max(l)
    else:
        _CB["ui"]("alarme", _CB["acentuar"](texto[:1].upper() + texto[1:]))
        _beep()
    if l.get("remedio"):
        _ALERTAS[l["id"]] = {"quando": time.time(), "renag": False, "ok": False}
        _CB["falar"](f"{_CB['nome']}, hora de {texto}. Quando tomar, diga: tomei o remedio.")
    else:
        _CB["falar"](f"{_CB['nome']}, lembrete: {texto}.")


# ------------------------------------------------------------------ para a ilha
def snapshot() -> dict:
    garantir()
    with _L:
        n, mins = foco_hoje()
        return {
            "agua": {"ml": agua_hoje(), "meta": D["agua"]["meta_ml"], "copo": D["agua"]["copo_ml"], "seq": agua_sequencia()},
            "foco": {"fase": FOCO["fase"], "restante": foco_restante(), "dur": FOCO["dur"], "blocos": n, "min": mins,
                     "semana": foco_semana()},
            "lembretes": [{"id": l["id"], "em": l.get("em"), "data": l.get("data"), "dias": l.get("dias"), "texto": l["texto"], "horas": list(l["horas"]), "recorrente": bool(l.get("recorrente")), "remedio": bool(l.get("remedio"))}
                          for l in D["lembretes"] if l.get("ativo")][:12],
            "tomadas_hoje": len(D["tomadas"].get(_hoje(), [])),
        }
