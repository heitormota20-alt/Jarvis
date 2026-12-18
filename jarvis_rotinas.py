"""Rotinas no modelo da Alexa: QUANDO acontece + O QUE o Jarvis faz, montadas com blocos prontos (sem digitar comando).

Uma rotina salva em jarvis_rotinas.json fica assim:
  {"nome": "Bom dia",
   "quando": {"tipo": "voz", "frase": "bom dia"}            # ou {"tipo": "horario", "hora": "07:30", "dias": [0,1,2,3,4]}
                                                            # ou {"tipo": "ligar"} (ao ligar o PC, uma vez por dia)
   "blocos": [{"tipo": "clima"}, {"tipo": "whatsapp", "contato": "Mae", "texto": "Bom dia!"}],
   "passos": ["Clima de hoje", "WhatsApp para Mae: Bom dia!"]}   # texto para mostrar (e para versoes antigas)

Rotinas antigas (so "passos" em texto) continuam funcionando: cada passo vira um pedido falado ao Jarvis.
Regra do projeto: mandar mensagem sempre pede confirmacao. O bloco de WhatsApp mostra o rascunho na ilha e so envia
depois do "sim", mesmo quando a rotina roda sozinha no horario.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
import unicodedata

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_ESTADO = os.path.join(PASTA, "jarvis_rotinas_estado.json")   # ultima vez que cada rotina automatica rodou

DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]          # 0 = segunda (igual ao weekday() do Python)

# Catalogo de blocos: (id, rotulo, icone, campos). Campo = (chave, placeholder, tipo) com tipo "texto" ou "numero".
CATALOGO = [
    ("falar", "Falar uma frase", "❝", [("texto", "O que o Jarvis diz (ex.: Bom dia, vamos nessa!)", "texto")]),
    ("resumo_dia", "Bom dia completo", "☀", []),
    ("clima", "Clima de hoje", "☁", []),
    ("agenda", "Agenda de hoje", "▦", []),
    ("tarefas", "Tarefas de hoje", "✓", []),
    ("noticias", "Notícias", "▤", []),
    ("agua", "Quanta água bebi", "💧", []),
    ("musica", "Tocar música", "♪", [("consulta", "O que tocar (ex.: minhas favoritas, lofi)", "texto")]),
    ("pausar", "Pausar a música", "❚❚", []),
    ("volume_app", "Volume de um programa", "🔊", [("app", "Programa (ex.: Spotify)", "texto"), ("nivel", "Volume de 0 a 100", "numero")]),
    ("abrir_app", "Abrir programa", "⊞", [("alvo", "Programa (ex.: Chrome, Photoshop)", "texto")]),
    ("abrir_site", "Abrir site", "🌐", [("alvo", "Site (ex.: youtube.com)", "texto")]),
    ("foco", "Iniciar foco", "◔", [("min", "Minutos (ex.: 25)", "numero")]),
    ("whatsapp", "Mandar WhatsApp", "✉", [("contato", "Para quem (ex.: Mãe)", "texto"), ("texto", "Mensagem", "texto")]),
    ("esperar", "Esperar", "⏱", [("seg", "Segundos (ex.: 5)", "numero")]),
    ("comando", "Pedido livre", "✦", [("texto", "Peça como falaria (ex.: abaixa o volume)", "texto")]),
]
_POR_ID = {c[0]: c for c in CATALOGO}


def info(tipo: str):
    return _POR_ID.get(tipo)


def _sa(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", _sa(t))).strip()


def _num(v, padrao: int) -> int:
    try:
        return int(float(str(v).replace(",", ".").strip()))
    except (TypeError, ValueError):
        return padrao


def faltando(bloco: dict) -> str:
    """Nome do primeiro campo vazio do bloco ("" = completo)."""
    c = info(bloco.get("tipo", ""))
    if not c:
        return "tipo"
    for chave, _ph, _t in c[3]:
        if not str(bloco.get(chave, "")).strip():
            return chave
    return ""


def rotulo(bloco: dict) -> str:
    """Texto curto do bloco para a lista (ex.: "WhatsApp para Mãe: Bom dia!")."""
    t = bloco.get("tipo", "")
    g = lambda k: str(bloco.get(k, "")).strip()  # noqa: E731
    if t == "falar":
        return f"Falar: \"{g('texto')}\""
    if t == "musica":
        return f"Tocar {g('consulta')}"
    if t == "volume_app":
        return f"{g('app')} em {_num(g('nivel'), 50)}%"
    if t == "abrir_app":
        return f"Abrir {g('alvo')}"
    if t == "abrir_site":
        return f"Abrir {g('alvo')}"
    if t == "foco":
        return f"Foco de {_num(g('min'), 25)} min"
    if t == "whatsapp":
        return f"WhatsApp para {g('contato')}: {g('texto')}"
    if t == "esperar":
        return f"Esperar {_num(g('seg'), 5)} s"
    if t == "comando":
        return g("texto")
    c = info(t)
    return c[1] if c else t


def passo(bloco: dict) -> dict:
    """Como o Jarvis executa o bloco: {"acao": {...}} direto, {"frase": "..."} como pedido falado,
    {"falar": "..."} ou {"esperar": s}."""
    t = bloco.get("tipo", "")
    g = lambda k: str(bloco.get(k, "")).strip()  # noqa: E731
    if t == "falar":
        return {"falar": g("texto")}
    if t == "esperar":
        return {"esperar": max(1, min(600, _num(g("seg"), 5)))}
    if t == "resumo_dia":
        return {"acao": {"tipo": "resumo_dia"}}
    if t == "clima":
        return {"acao": {"tipo": "clima", "cidade": "", "quando": "hoje"}}
    if t == "noticias":
        return {"acao": {"tipo": "noticias", "assunto": "geral"}}
    if t == "tarefas":
        return {"acao": {"tipo": "todoist", "op": "ver", "quando": "hoje"}}
    if t == "volume_app":
        return {"acao": {"tipo": "volume_app", "app": g("app"), "nivel": max(0, min(100, _num(g("nivel"), 50)))}}
    if t == "abrir_app":
        return {"acao": {"tipo": "abrir_app", "alvo": g("alvo")}}
    if t == "abrir_site":
        return {"acao": {"tipo": "abrir_site", "alvo": g("alvo")}}
    if t == "whatsapp":
        return {"acao": {"tipo": "whatsapp", "contato": g("contato"), "texto": g("texto")}}
    if t == "agenda":
        return {"frase": "o que tenho na agenda hoje"}
    if t == "agua":
        return {"frase": "quanta agua eu bebi hoje"}
    if t == "musica":
        return {"frase": f"toca {g('consulta')}"}
    if t == "pausar":
        return {"frase": "pausa a musica"}
    if t == "foco":
        return {"frase": f"inicia um foco de {max(1, _num(g('min'), 25))} minutos"}
    return {"frase": g("texto")}


def passos_da_rotina(r: dict) -> list:
    """Lista de passos executaveis. Rotina nova: dos blocos; antiga: cada texto vira um pedido falado."""
    blocos = r.get("blocos")
    if isinstance(blocos, list) and blocos:
        return [passo(b) for b in blocos if isinstance(b, dict) and not faltando(b)]
    return [{"frase": str(p)} for p in r.get("passos") or [] if str(p).strip()]


def quando_texto(r: dict) -> str:
    """Resumo do gatilho para o cartao (ex.: "07:30 · Seg a Sex")."""
    q = r.get("quando") or {}
    tipo = q.get("tipo") or "voz"
    if tipo == "horario":
        return f"{q.get('hora', '--:--')} · {dias_texto(q.get('dias'))}"
    if tipo == "ligar":
        return "Ao ligar o PC"
    frase = str(q.get("frase") or "").strip()
    return f"\"Jarvis, {frase}\"" if frase else f"\"Jarvis, rotina {r.get('nome', '')}\""


def dias_texto(dias) -> str:
    d = sorted({int(x) for x in (dias if isinstance(dias, list) else range(7)) if str(x).isdigit() and 0 <= int(x) <= 6})
    if len(d) == 7 or not d:
        return "Todo dia"
    if d == [0, 1, 2, 3, 4]:
        return "Seg a Sex"
    if d == [5, 6]:
        return "Fim de semana"
    return ", ".join(DIAS[i] for i in d)


def hora_valida(h: str) -> str:
    """"7:5", "0730", "7h30" -> "07:30"; invalida -> ""."""
    m = re.match(r"^\s*(\d{1,2})\s*(?:[:hH.]\s*(\d{1,2})?|(\d{2}))?\s*$", str(h or ""))
    if not m:
        return ""
    hh, mm = int(m.group(1)), int(m.group(2) or m.group(3) or 0)
    if hh > 23 or mm > 59:
        return ""
    return f"{hh:02d}:{mm:02d}"


def frase_bate(r: dict, fala_norm: str) -> bool:
    """A fala (ja sem acento e minuscula) e a frase de voz da rotina, com ou sem "Jarvis" na frente."""
    q = r.get("quando") or {}
    if (q.get("tipo") or "voz") != "voz":
        return False
    frase = norm(q.get("frase") or "")
    if not frase:
        return False
    f = re.sub(r"^(?:jarvis|ei jarvis|oi jarvis)\s+", "", norm(fala_norm))
    return f == frase or (f.startswith(frase) and len(f) - len(frase) <= 12)


# ------------------------------------------------------------------ agendador (horario e ao ligar o PC)
def _estado() -> dict:
    try:
        with open(ARQ_ESTADO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _salvar_estado(d: dict) -> None:
    try:
        with open(ARQ_ESTADO, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def devidas(rotinas: list, agora: dt.datetime, ao_ligar: bool, estado: dict) -> list:
    """Rotinas que devem rodar agora (e ainda nao rodaram nesta ocasiao). Marca no estado."""
    hoje = agora.date().isoformat()
    saida = []
    for r in rotinas:
        q = r.get("quando") or {}
        chave = norm(r.get("nome", ""))
        if q.get("tipo") == "horario":
            hora = hora_valida(q.get("hora", ""))
            dias = q.get("dias") if isinstance(q.get("dias"), list) and q.get("dias") else list(range(7))
            if not hora or agora.weekday() not in [int(x) for x in dias]:
                continue
            alvo = dt.datetime.combine(agora.date(), dt.time(int(hora[:2]), int(hora[3:])))
            # roda no minuto certo; se o PC estava ocupado/dormindo, ainda vale ate 10 min depois
            if alvo <= agora <= alvo + dt.timedelta(minutes=10) and estado.get(chave) != f"{hoje} {hora}":
                estado[chave] = f"{hoje} {hora}"
                saida.append(r)
        elif q.get("tipo") == "ligar" and ao_ligar and estado.get(chave) != hoje:
            estado[chave] = hoje
            saida.append(r)
    return saida


def iniciar_agendador(carregar, executar, atraso_ligar: float = 40.0) -> None:
    """Thread que confere a cada 20 s as rotinas de horario e, uma vez por dia, as "ao ligar o PC".
    carregar() -> lista de rotinas; executar(nome) roda uma."""
    def laco():
        inicio = time.time()
        ligou = False
        while True:
            try:
                ao_ligar = not ligou and time.time() - inicio >= atraso_ligar
                est = _estado()
                antes = dict(est)
                for r in devidas(carregar(), dt.datetime.now(), ao_ligar, est):
                    executar(r["nome"])
                    time.sleep(2)
                if ao_ligar:
                    ligou = True
                if est != antes:
                    _salvar_estado(est)
            except Exception as e:  # noqa: BLE001
                print("(agendador de rotinas:", str(e)[:100], ")")
            time.sleep(20)

    threading.Thread(target=laco, daemon=True, name="rotinas").start()


# ------------------------------------------------------------------ autoteste
def _autoteste() -> None:
    assert hora_valida("7:5") == "07:05" and hora_valida("0730") == "07:30" and hora_valida("7h30") == "07:30"
    assert hora_valida("25:00") == "" and hora_valida("abc") == ""
    assert dias_texto([0, 1, 2, 3, 4]) == "Seg a Sex" and dias_texto(list(range(7))) == "Todo dia"
    r = {"nome": "Bom dia", "quando": {"tipo": "voz", "frase": "Bom dia!"},
         "blocos": [{"tipo": "clima"}, {"tipo": "whatsapp", "contato": "Mãe", "texto": "Bom dia!"}, {"tipo": "musica"}]}
    ps = passos_da_rotina(r)
    assert ps[0] == {"acao": {"tipo": "clima", "cidade": "", "quando": "hoje"}}
    assert ps[1]["acao"]["tipo"] == "whatsapp" and len(ps) == 2, ps     # bloco sem campo preenchido fica de fora
    assert frase_bate(r, "jarvis bom dia") and frase_bate(r, "bom dia") and not frase_bate(r, "boa noite")
    assert passos_da_rotina({"nome": "x", "passos": ["toca lofi"]}) == [{"frase": "toca lofi"}]
    h = {"nome": "Acordar", "quando": {"tipo": "horario", "hora": "07:30", "dias": [0, 1, 2, 3, 4]}, "blocos": [{"tipo": "clima"}]}
    seg = dt.datetime(2026, 12, 21, 7, 31)          # segunda
    est: dict = {}
    assert devidas([h], seg, False, est) == [h]
    assert devidas([h], seg, False, est) == []       # nao repete
    assert devidas([h], dt.datetime(2026, 12, 19, 7, 31), False, {}) == []   # sabado fora dos dias
    assert devidas([h], dt.datetime(2026, 12, 21, 7, 45), False, {}) == []   # passou da janela de 10 min
    lg = {"nome": "Ligar", "quando": {"tipo": "ligar"}, "blocos": [{"tipo": "clima"}]}
    est = {}
    assert devidas([lg], seg, True, est) == [lg] and devidas([lg], seg, True, est) == []
    assert rotulo({"tipo": "volume_app", "app": "Spotify", "nivel": "40"}) == "Spotify em 40%"
    print("rotinas: autoteste ok")


if __name__ == "__main__":
    import sys
    if "--autoteste" in sys.argv:
        _autoteste()
