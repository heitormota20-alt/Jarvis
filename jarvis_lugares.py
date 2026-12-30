# -*- coding: utf-8 -*-
"""Achar um lugar perto e pedir por mensagem: "pede uma pizza de calabresa aqui perto", "orçamento de pastilha de freio".

1. `entender` separa o que procurar e a mensagem;
2. `procurar` pergunta à função "lugares" do Supabase (busca do Google Maps dentro do Gemini, sem chave no PC);
3. a pessoa escolhe por voz ("o segundo") ou no cartão, e a mensagem vai para a confirmação normal do WhatsApp.
Nada é enviado aqui: o envio é sempre do jarvis_whatsapp, depois do "sim".

Telefone errado manda mensagem para um desconhecido. Por isso só vale número que veio num trecho com fonte do Google;
sem isso o lugar aparece sem telefone e o Jarvis abre a página dele.

    python jarvis_lugares.py --autoteste
"""
from __future__ import annotations

import re
import sys
import time
import unicodedata

ESTADO = {"ativo": False, "etapa": "", "busca": "", "regiao": "", "lugares": [], "mensagem": "", "t": 0.0, "gen": 0}
VALE_ESCOLHER = 90        # segundos com o cartão na tela
VALE_LISTA = 900          # "manda pro segundo também" ainda vale depois do primeiro envio


def _norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


# ------------------------------------------------------------------ entender o pedido
_PERTO = (r"(?:(?:que (?:fica|fique|seja) |mais )?(?:aqui |bem )?(?:perto|pertinho|proxim[oa]s?)(?: (?:de mim|daqui|de casa|de onde eu (?:estou|moro)))?"
          r"|(?:aqui )?(?:na|da) (?:minha )?regiao|por aqui|aqui)")
_COMIDAS = (r"pizzas?|lanches?|hamburguer(?:es)?|hamburgers?|sushi|temaki|comida(?: \w+)?|marmitas?|marmitex|esfihas?|"
            r"pasteis|pastel|acai|bolos?|salgados?|agua|gas|galao de agua|botijao(?: de gas)?|remedios?|flores")
_ONDE = {"pizza": "pizzaria", "lanche": "lanchonete", "hamburguer": "hamburgueria", "hamburger": "hamburgueria",
         "sushi": "restaurante japonês", "temaki": "restaurante japonês", "comida": "restaurante", "marmita": "marmitaria",
         "marmitex": "marmitaria", "esfiha": "esfiharia", "pastel": "pastelaria", "pasteis": "pastelaria", "acai": "açaiteria",
         "bolo": "confeitaria", "salgado": "casa de salgados", "agua": "distribuidora de água", "galao": "distribuidora de água",
         "gas": "distribuidora de gás", "botijao": "distribuidora de gás", "remedio": "farmácia", "flores": "floricultura"}
_NEGOCIO = (r"\w*(?:aria|eria|oria)s?|restaurantes?|farmacias?|mecanic[oa]s?|oficinas?|autopecas|auto pecas|lojas?|mercados?|"
            r"supermercados?|bares|bar|hotel|hoteis|dentistas?|eletricistas?|encanador(?:es)?|chaveiros?|salao|saloes|"
            r"academias?|pet ?shops?|veterinari[oa]s?|graficas?|floriculturas?|postos?|guinchos?|distribuidoras?|clinicas?|"
            r"medicos?|pintor(?:es)?|pedreiros?|marceneir[oa]s?|costureiras?|fornecedor(?:es)?")
_RE_ORCAMENTO = re.compile(
    r"^(?:quero |preciso |queria |pode |consegue |me )*(?:pedir |pede |peca |fazer |faz |faca |solicitar |solicita |solicite |ver |"
    r"cotar |de |um |uns )*(?:orcamentos?|cotacao|cotacoes)\s+(?:de |do |da |para |pra |pro |dum |duma )+(?P<o>.+)$")
_RE_PEDIDO = re.compile(
    r"^(?:quero |preciso |queria |pode |consegue |me )*(?:pedir|pede|peca|encomendar|encomenda|encomende|solicitar|solicita|solicite)\s+"
    r"(?:para mim |pra mim )?(?:uma?s? |duas |dois |tres |\d+ )?(?P<o>(?:" + _COMIDAS + r")\b.*)$")
_RE_ACHAR = re.compile(
    r"^(?:quero |preciso |queria |pode |consegue |me )*(?:procurar?|procure|acha|ache|achar|encontrar?|encontre|busca|busque|buscar|"
    r"ver|veja|indica|indique|recomenda|recomende|qual(?: e)?|quais(?: sao)?|tem)\s+(?:para mim |pra mim )?"
    r"(?:algum |alguma |um |uma |uns |umas |o |a |os |as )*(?P<o>(?:melhor(?:es)? |boas? |bons? |bom )?(?:" + _NEGOCIO + r")\b.*)$")
_RE_FORA = re.compile(r"\b(dolar|euro|libra|bitcoin|moeda|youtube|spotify|chatgpt|google|arquivo|pasta|planilha|trello|todoist|"
                      r"email|e-mail|noticias?|musica|lembrete|agenda|receita)\b")


def _palavras(fala: str):
    return [(m.group(), _norm(m.group())) for m in re.finditer(r"\S+", fala or "")]


def _original(fala: str, parte: str) -> str:
    """O mesmo trecho com os acentos da fala (as regras rodam no texto sem acento)."""
    pal, alvo = _palavras(fala), parte.split()
    for i in range(len(pal)):
        junto, j = [], i
        while j < len(pal) and len(junto) < len(alvo):
            junto += pal[j][1].split()
            j += 1
        if junto == alvo:
            return " ".join(p for p, _ in pal[i:j]).strip(" ,.;:!?")
    return parte


def entender(fala: str):
    """{"busca", "mensagem", "regiao"} quando é pedido de lugar perto; senão None."""
    t = re.sub(r"^(?:(?:ei|hey|oi) )?jarvis ", "", _norm(fala))
    t = re.sub(r"\b(?:por favor|por gentileza)\b", "", t).strip()
    t = re.sub(r"\s+", " ", t)
    if not t or len(t) > 180 or _RE_FORA.search(t):
        return None
    perto = bool(re.search(r"\b" + _PERTO + r"\b", t))
    regiao = ""
    m = re.search(r"\b(?:no bairro|no centro de|perto d[oae]|proximo (?:a|ao|d[oae])|em)\s+(?P<r>(?!mim\b|casa\b|onde\b)[\w ]{3,50})$", t)
    if m:
        regiao = _original(fala, ("centro de " if "centro de" in m.group() else "") + m.group("r"))
        if "centro de" in m.group():
            regiao = "centro de " + _original(fala, m.group("r"))
        t = t[:m.start()].strip()
    t = re.sub(r"\s+", " ", re.sub(r"\b" + _PERTO + r"\b", " ", t)).strip()
    t = re.sub(r"\s+(?:para mim|pra mim|e (?:me )?(?:manda|mande|envia|envie)(?: uma)? mensagem.*|(?:pelo|no) (?:whatsapp|zap))$", "", t).strip()

    m = _RE_ORCAMENTO.match(t)
    if m:
        o = _original(fala, m.group("o"))
        return {"busca": f"loja ou serviço que faz ou vende: {o}", "titulo": o, "regiao": regiao,
                "mensagem": f"Olá! Gostaria de um orçamento de {o}. Vocês têm disponível? Qual o valor?"}
    m = _RE_PEDIDO.match(t)
    if m:
        o = _original(fala, m.group("o"))
        primeira = m.group("o").split()[0]
        onde = _ONDE.get(primeira) or _ONDE.get(primeira.rstrip("s")) or f"lugar que vende {o}"
        return {"busca": f"{onde} que entrega", "titulo": onde, "regiao": regiao,
                "mensagem": f"Olá! Gostaria de fazer um pedido: {o}. Vocês entregam? Qual o valor e o tempo de entrega?"}
    m = _RE_ACHAR.match(t)
    if m and (perto or regiao):          # "procura oficina" sozinho pode ser qualquer busca: só com "perto" ou o bairro
        o = _original(fala, m.group("o"))
        return {"busca": o, "titulo": o, "regiao": regiao, "mensagem": ""}
    return None


# ------------------------------------------------------------------ ler a resposta do servidor
_DDD = {11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 27, 28, 31, 32, 33, 34, 35, 37, 38, 41, 42, 43, 44, 45, 46, 47, 48, 49,
        51, 53, 54, 55, 61, 62, 63, 64, 65, 66, 67, 68, 69, 71, 73, 74, 75, 77, 79, 81, 82, 83, 84, 85, 86, 87, 88, 89, 91, 92, 93,
        94, 95, 96, 97, 98, 99}


def fone_br(txt: str) -> str:
    """'(11) 98765-4321' -> '5511987654321'. "" se não for um número brasileiro completo, com DDD (0800 e 4004 ficam fora)."""
    d = re.sub(r"\D", "", str(txt or ""))
    if d.startswith("55") and len(d) in (12, 13):
        d = d[2:]
    if d.startswith("0") and len(d) in (11, 12):
        d = d[1:]
    if len(d) not in (10, 11) or int(d[:2]) not in _DDD:
        return ""
    if (len(d) == 11 and d[2] != "9") or (len(d) == 10 and d[2] not in "2345"):
        return ""
    return "55" + d


def fone_bonito(fone: str) -> str:
    d = fone[2:]
    return f"({d[:2]}) {d[2:-4]}-{d[-4:]}" if len(d) >= 10 else ""


def _mesmo(a: str, b: str) -> bool:
    a, b = _norm(a), _norm(b)
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 5 and (a in b or b in a)))


def _fone_com_fonte(d: dict, nome: str, txt: str) -> str:
    """O telefone, só se um trecho com fonte traz os mesmos números junto do nome do lugar."""
    fone = fone_br(txt)
    if not fone:
        return ""
    for tr in d.get("trechos") or []:
        if tr.get("fontes") and fone[2:] in re.sub(r"\D", "", tr.get("texto", "")) and _norm(nome) in _norm(tr.get("texto", "")):
            return fone
    return ""


def ler_lugares(d: dict) -> list:
    """Lista de lugares da resposta. Só entra quem tem uma fonte do Google Maps com o mesmo nome."""
    saida = []
    for linha in str(d.get("texto") or "").splitlines():
        p = [x.strip(" *`") for x in linha.strip().strip("|").split("|")]
        if len(p) < 6:
            continue
        nome = re.sub(r"^(?:\d+[.)]|[-•*])\s*", "", p[0])
        fonte = next((f for f in d.get("fontes") or [] if _mesmo(f.get("titulo", ""), nome)), None)
        if not nome or not fonte or any(_mesmo(nome, x["nome"]) and _norm(nome) == _norm(x["nome"]) for x in saida):
            continue
        try:
            nota = float(p[1].replace(",", "."))
        except ValueError:
            nota = 0.0
        qtd = re.sub(r"\D", "", p[2])
        link = str(fonte.get("link") or "")
        saida.append({"nome": nome, "nota": nota if 0 < nota <= 5 else 0.0, "avaliacoes": int(qtd) if qtd else 0,
                      "fone": _fone_com_fonte(d, nome, p[3]), "horario": p[4], "endereco": "" if p[5] in ("-", "") else p[5],
                      "link": link if link.startswith("https://") else ""})
    # nota 5 com 2 avaliações não ganha de 4,7 com 900: puxa quem tem poucas para a média
    saida.sort(key=lambda x: -((x["nota"] * x["avaliacoes"] + 4.0 * 30) / (x["avaliacoes"] + 30) if x["nota"] else 0))
    return saida


def situacao(horario: str, agora=None):
    """'18:00-00:00' -> (True, 'Fecha 00:00') na hora do PC. (None, "") quando o horário não veio num formato claro."""
    faixas = [(int(a) * 60 + int(b), int(c) * 60 + int(d)) for a, b, c, d in
              re.findall(r"(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})", horario or "")]
    if re.fullmatch(r"(?i)\s*24\s*h.*", horario or ""):
        return True, "24 horas"
    if re.fullmatch(r"(?i)\s*(?:closed|fechado)\s*", horario or ""):
        return False, "hoje não abre"
    if not faixas:
        return None, ""
    n = agora or time.localtime()
    m = n.tm_hour * 60 + n.tm_min
    for ini, fim in faixas:
        if ini <= m < (fim if fim > ini else fim + 1440):
            return True, f"Fecha {fim // 60 % 24:02d}:{fim % 60:02d}"
    prox = [ini for ini, _ in faixas if ini > m]
    return False, (f"Abre {min(prox) // 60:02d}:{min(prox) % 60:02d}" if prox else "")


_FIGURAS = (("pizz", "🍕"), ("lanch|hamburg", "🍔"), ("japon|sushi", "🍣"), ("acai|sorvet", "🍧"), ("confeit|bolo", "🍰"),
            ("esfih|pastel|salgad|restaur|marmit|comida", "🍽️"), ("farmac|remed", "💊"), ("flor", "💐"), ("agua", "💧"), ("gas", "🔥"),
            ("mecan|oficina|peca|freio|pneu|carro|moto|guincho", "🔧"), ("mercado", "🛒"), ("dent|medic|clinic", "🩺"), ("pet|veter", "🐾"))


def figura(busca: str) -> str:
    b = _norm(busca)
    return next((f for r, f in _FIGURAS if re.search(r, b)), "📍")


def ler_telefones(d: dict, lugares: list) -> None:
    for linha in str(d.get("texto") or "").splitlines():
        p = [x.strip(" *`") for x in linha.strip().strip("|").split("|")]
        if len(p) < 2:
            continue
        for lg in lugares:
            if not lg["fone"] and _mesmo(lg["nome"], re.sub(r"^(?:\d+[.)]|[-•*])\s*", "", p[0])):
                lg["fone"] = _fone_com_fonte(d, p[0], p[1])


def procurar(pedido: dict, regiao: str, pos, chamar) -> list:
    """Até 3 lugares. `chamar(corpo)` fala com o servidor; pos = (lat, lng) ou None."""
    corpo = {"busca": pedido["busca"], "regiao": regiao}
    if pos:
        corpo.update(lat=pos[0], lng=pos[1])
    lugares = ler_lugares(chamar(corpo))[:3]
    faltam = [lg["nome"] for lg in lugares if not lg["fone"]]
    if faltam:
        try:
            ler_telefones(chamar({"telefones": faltam, "regiao": regiao}), lugares)
        except Exception as e:  # noqa: BLE001
            print("[lugares] sem telefones:", str(e)[:80])
    ESTADO.update({"ativo": bool(lugares), "etapa": "escolhendo" if lugares else "", "busca": pedido.get("titulo", ""),
                   "regiao": regiao, "lugares": lugares, "mensagem": pedido.get("mensagem", ""), "t": time.time(),
                   "gen": ESTADO["gen"] + 1})
    return lugares


# ------------------------------------------------------------------ escolher
_ORDEM = {"primeiro": 0, "primeira": 0, "um": 0, "1": 0, "segundo": 1, "segunda": 1, "dois": 1, "2": 1,
          "terceiro": 2, "terceira": 2, "tres": 2, "3": 2}


def aguardando() -> bool:
    if ESTADO["ativo"] and time.time() - ESTADO["t"] > VALE_ESCOLHER:
        fechar()
    return bool(ESTADO["ativo"])


def fechar() -> None:
    """Tira o cartão, mas guarda a lista para "manda pro segundo também"."""
    ESTADO.update({"ativo": False, "etapa": ""})


def escolha_por_voz(fala: str):
    """Índice do lugar, "nao" (desistiu) ou None (a fala é outra coisa)."""
    t = re.sub(r"^jarvis ", "", _norm(fala))
    aberto = aguardando()
    if not ESTADO["lugares"] or time.time() - ESTADO["t"] > VALE_LISTA:
        return None
    if aberto and re.fullmatch(r"(?:nao|nenhum|nenhuma|nenhum deles|nenhuma delas|cancela|cancelar|deixa|deixa pra la|esquece|fecha)(?: obrigad[oa])?", t):
        return "nao"
    n = re.fullmatch(r"(?P<v>(?:pode ser |quero |escolho |escolhe |manda |mande |envia |fala )?(?:mensagem )?(?:tambem )?(?:com |pra |para |pro )?)"
                     r"(?:o |a )?(?:numero |opcao )?(?P<n>" + "|".join(_ORDEM) + r")(?: (?:opcao|lugar|tambem|mesmo|por favor))*", t)
    if n and (aberto or re.match(r"(?:manda|mande|envia)", n.group("v"))):
        i = _ORDEM[n.group("n")]
        return i if i < len(ESTADO["lugares"]) else None
    if aberto:
        limpo = re.sub(r"^(?:pode ser|quero|escolho|escolhe|manda|mande|envia|fala)?\s*(?:mensagem )?(?:com|pra|para|pro)?\s*(?:o |a )?", "", t)
        achou = [i for i, lg in enumerate(ESTADO["lugares"]) if len(limpo) >= 4 and limpo in _norm(lg["nome"])]
        if len(achou) == 1:
            return achou[0]
    return None


def resumo_falado() -> str:
    lg = ESTADO["lugares"]
    if not lg:
        return ""

    def nota(x):
        return f", nota {x['nota']:.1f}".replace(".", ",") if x["nota"] else ""
    if len(lg) == 1:
        return f"Achei {lg[0]['nome']}{nota(lg[0])}. É esse?"
    return f"Achei {len(lg)} opções. A mais bem avaliada é {lg[0]['nome']}{nota(lg[0])}. Qual você quer?"


# ------------------------------------------------------------------ autoteste
def _autoteste() -> int:
    erros = []

    def ok(cond, nome):
        if not cond:
            erros.append(nome)
    for f, b, msg in (
        ("Jarvis, pede uma pizza de calabresa aqui perto", "pizzaria que entrega", "pizza de calabresa"),
        ("pede uma pizza", "pizzaria que entrega", "um pedido: pizza."),
        ("quero pedir um lanche na região", "lanchonete que entrega", "lanche"),
        ("Pede orçamento de pastilha de freio pro Gol 2015", "pastilha de freio pro Gol 2015", "orçamento de pastilha de freio pro Gol 2015."),
        ("preciso de um orçamento de peças mecânicas perto de mim", "peças mecânicas", "peças mecânicas."),
        ("procura uma oficina mecânica perto de mim", "oficina mecânica", ""),
        ("qual a melhor pizzaria aqui perto?", "melhor pizzaria", ""),
        ("solicita uma pizza de calabresa e manda mensagem", "pizzaria que entrega", "pizza de calabresa."),
    ):
        r = entender(f)
        ok(r and b in r["busca"] and msg in r["mensagem"], f"entender: {f} -> {r}")
    r = entender("acha uma farmácia no bairro Rudge Ramos")
    ok(r and r["regiao"] == "Rudge Ramos" and r["busca"] == "farmácia", f"bairro: {r}")
    for f in ("procura o arquivo do contrato", "pede para o João me ligar", "toca uma música aqui", "qual a cotação do dólar",
              "procura uma oficina", "abre a pasta aqui", "manda mensagem pra Ana dizendo que estou perto", "que horas são aqui",
              "tem reunião hoje", "faz um orçamento", "pede desculpa pra Ana", "qual a previsão do tempo aqui"):
        ok(entender(f) is None, f"não era pedido: {f} -> {entender(f)}")
    for a, b in (("(11) 98765-4321", "5511987654321"), ("+55 11 4123-4567", "551141234567"), ("011 4123-4567", "551141234567"),
                 ("0800 123 4567", ""), ("98765-4321", ""), ("4004-1234", ""), ("(20) 98765-4321", ""), ("-", "")):
        ok(fone_br(a) == b, f"fone {a} -> {fone_br(a)}")
    linha1 = "Pizza Boa | 4.7 | 900 | (11) 98765-4321 | 18:00-00:00 | Rua A, 10"
    d1 = {"texto": linha1 + "\nNova | 5.0 | 2 | (11) 91111-2222 | - | Rua B, 20\nInventada | 4.9 | 100 | (11) 93333-4444 | - | Rua C",
          "fontes": [{"titulo": "Pizza Boa", "link": "https://maps.google.com/?cid=1"}, {"titulo": "Nova", "link": "https://maps.google.com/?cid=2"}],
          "trechos": [{"texto": linha1, "fontes": [0]}]}
    d2 = {"texto": "Nova | 11 4123-4567", "fontes": [], "trechos": [{"texto": "Nova | 11 4123-4567", "fontes": [0]}]}
    def h(x):
        return time.strptime(x, "%H:%M")
    ok(situacao("18:00-00:00", h("21:30")) == (True, "Fecha 00:00"), "aberto")
    ok(situacao("18:00-02:00", h("12:00")) == (False, "Abre 18:00"), "ainda fechado")
    ok(situacao("08:00-12:00, 13:00-18:00", h("19:00")) == (False, ""), "ja fechou")
    ok(situacao("-") == (None, "") and situacao("Closed")[0] is False, "sem horario")
    pedidos = []

    def chamar(c):
        pedidos.append(c)
        return d2 if c.get("telefones") else d1
    lg = procurar(entender("pede uma pizza"), "Centro, São Paulo", (-23.5, -46.6), chamar)
    ok([x["nome"] for x in lg] == ["Pizza Boa", "Nova"], f"lista/ordem: {lg}")
    ok(lg[0]["fone"] == "5511987654321", "telefone com fonte")
    ok(pedidos[1] == {"telefones": ["Nova"], "regiao": "Centro, São Paulo"}, "sem fonte: procura o telefone de novo")
    ok(lg[1]["fone"] == "551141234567", "telefone da segunda busca")
    ok(escolha_por_voz("a segunda") == 1 and escolha_por_voz("pizza boa") == 0 and escolha_por_voz("nenhuma") == "nao", "escolher")
    ok(escolha_por_voz("o terceiro") is None and escolha_por_voz("que horas são") is None, "outra fala")
    fechar()
    ok(escolha_por_voz("o segundo") is None and escolha_por_voz("manda pro segundo também") == 1, "depois de fechado")
    ESTADO["t"] -= VALE_LISTA + 1
    ok(escolha_por_voz("manda pro segundo também") is None, "lista vencida")
    for e in erros:
        print("FALHOU:", e)
    print("jarvis_lugares:", "OK" if not erros else f"{len(erros)} falhas")
    return 1 if erros else 0


if __name__ == "__main__" and "--autoteste" in sys.argv:
    sys.exit(_autoteste())
