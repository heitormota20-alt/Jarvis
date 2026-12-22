"""Calculadora e cambio por voz.

    responder(fala) -> str | None     resposta falada, ou None se a fala nao e conta nem cambio

Exemplos: "quanto e 100 dolares em reais", "converte 50 euros pra reais", "quanto ta o dolar",
"quanto e 23 vezes 47", "15 por cento de 200", "raiz quadrada de 144", "2 elevado a 10".
Cotacao: AwesomeAPI (economia.awesomeapi.com.br), gratis e sem chave; guarda por 10 min.
Teste offline: python jarvis_calc.py --autoteste
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
import unicodedata
import urllib.request

MOEDAS = {   # codigo: (palavras que a pessoa fala, nome no singular, nome no plural)
    "USD": (r"dolar(?:es)?|dolares americanos|usd|us\$", "dólar", "dólares"),
    "EUR": (r"euros?|eur", "euro", "euros"),
    "BRL": (r"reais|real|brl|r\$", "real", "reais"),
    "GBP": (r"libras?(?: esterlinas?)?|gbp", "libra", "libras"),
    "JPY": (r"ienes?|yens?|jpy", "iene", "ienes"),
    "ARS": (r"pesos? argentinos?|ars", "peso argentino", "pesos argentinos"),
    "CAD": (r"dolar(?:es)? canadenses?|cad", "dólar canadense", "dólares canadenses"),
    "BTC": (r"bitcoins?|btc", "bitcoin", "bitcoins"),
}
_ORDEM = ["CAD", "ARS", "USD", "EUR", "BRL", "GBP", "JPY", "BTC"]   # canadense antes de dolar
_CACHE: dict = {}
_BAIXAR = [None]       # o autoteste troca por uma funcao falsa


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def _num(txt: str) -> float | None:
    """'1.500,50' / '1500.5' / '2,5' / '100' -> float."""
    s = txt.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


_RE_N = r"\d[\d.,]*"
_MIL = {"mil": 1e3, "milhao": 1e6, "milhoes": 1e6, "bilhao": 1e9, "bilhoes": 1e9}


def _fmt(v: float, casas: int = 2) -> str:
    if abs(v - round(v)) < 1e-9 and abs(v) < 1e15:
        s = f"{int(round(v)):,}"
    else:
        s = f"{v:,.{casas}f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _moeda(trecho: str) -> str | None:
    for cod in _ORDEM:
        if re.search(rf"\b(?:{MOEDAS[cod][0]})(?=\W|$)", trecho):
            return cod
    return None


def cotacao(de: str, para: str) -> float:
    """Quanto vale 1 'de' em 'para'. Levanta excecao se nao conseguir."""
    if de == para:
        return 1.0
    chave = f"{de}-{para}"
    c = _CACHE.get(chave)
    if c and time.time() - c[0] < 600:
        return c[1]
    baixar = _BAIXAR[0] or _baixar
    try:
        d = baixar(f"https://economia.awesomeapi.com.br/json/last/{chave}")
        v = float(d[chave.replace("-", "")]["bid"])
    except Exception:  # noqa: BLE001
        if "BRL" in (de, para):     # par direto nao existe: tenta o inverso
            inv = f"{para}-{de}"
            d = baixar(f"https://economia.awesomeapi.com.br/json/last/{inv}")
            v = 1.0 / float(d[inv.replace("-", "")]["bid"])
        else:                        # cruza pelo real: EUR->USD = EUR->BRL / USD->BRL
            v = cotacao(de, "BRL") / cotacao(para, "BRL")
    _CACHE[chave] = (time.time(), v)
    return v


def _baixar(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis"})
    with urllib.request.urlopen(req, timeout=8) as r:   # noqa: S310
        return json.loads(r.read().decode("utf-8"))


def _nome(cod: str, v: float) -> str:
    return MOEDAS[cod][1] if abs(v - 1) < 1e-9 else MOEDAS[cod][2]


def _cambio(t: str) -> str | None:
    # sem numero: "quanto ta o dolar", "quantos sao os dolares em reais", "cotacao do euro", "dolar hoje",
    # "como ta o bitcoin", "quanto vale o euro em dolar"
    if not re.search(r"\d", t) and re.search(
            r"\b(quant[oa]s?|cotac\w*|cambio|preco|valor|vale|valendo|custa|como (?:ta|esta)|hoje|agora|em (?:reais|real))\b", t):
        achadas = []
        for cod in _ORDEM:
            m = re.search(rf"\b(?:{MOEDAS[cod][0]})(?=\W|$)", t)
            if m and not any(a[1] <= m.start() < a[2] for a in achadas):
                achadas.append((cod, m.start(), m.end()))
        achadas.sort(key=lambda a: a[1])
        cods = [a[0] for a in achadas]
        if len(cods) == 1 and cods[0] != "BRL":
            de, para = cods[0], "BRL"
        elif len(cods) == 2 and cods[0] != cods[1]:
            de, para = cods
            if de == "BRL" and not re.search(r"\b(?:em|para|pra|no|na)\s+\S+$", t):
                de, para = para, de          # "quantos reais e o dolar" -> dolar em reais
        else:
            de = para = ""
        if de:
            v = cotacao(de, para)
            if para == "BRL":
                return f"Um {MOEDAS[de][1]} está valendo R$ {_fmt(v, 2 if v >= 0.1 else 4)}."
            return f"Um {MOEDAS[de][1]} está valendo {_fmt(v, 2 if v >= 0.1 else 6)} {_nome(para, v)}."
    # "100 dolares em reais" / "converte 50 euros pra dolar"
    m = re.search(rf"(?P<n>{_RE_N})\s*(?P<mil>mil|milhoes|milhao|bilhoes|bilhao)?\s*(?:de\s+)?(?P<a>[a-z$ ]+?)\s+(?:em|para|pra|pro|no|na|ao)\s+(?P<b>[a-z$ ]+?)\??$", t)
    if not m:
        return None
    de, para = _moeda(m.group("a")), _moeda(m.group("b"))
    n = _num(m.group("n"))
    if not de or not para or n is None:
        return None
    n *= _MIL.get(m.group("mil") or "", 1)
    total = n * cotacao(de, para)
    simb = "R$ " if para == "BRL" else ""
    fim = "" if para == "BRL" else " " + _nome(para, total)
    return f"{_fmt(n)} {_nome(de, n)} dão {simb}{_fmt(total)}{fim}."


_OPS = [(r"\bmais\b|\+", "+"), (r"\bmenos\b|(?<=\d)\s*-\s*(?=\d)", "-"), (r"\bvezes\b|\bx\b|\*|×", "*"),
        (r"\bdividido (?:por|pra)\b|/|÷", "/"), (r"\belevado (?:a|ao)\b|\^", "**")]


# so na calculadora ao vivo: operador falado pela metade ("667 dividido", "3 multiplicado por")
_OPS_FALA = [(r"\bdivid(?:ido|e|ir|a)\b", "/"), (r"\bmultiplicad[oa](?: (?:por|pra))?\b", "*"), (r"\belevado\b", "**"),
             (r"\b(?:\+|-|\*|/|\*\*)\s+(?:por|pra|a|ao)\b", lambda m: m.group(0).split()[0])]


def _conta(t: str) -> str | None:
    t = re.sub(r"^(?:jarvis,? )?(?:quanto (?:e|da|fica|sao)|calcula|calcule|faz a conta|qual (?:e )?o resultado de)\s*", "", t).strip(" ?=")
    # porcentagem: "15 por cento de 200" / "15% de 200"
    m = re.fullmatch(rf"(?P<p>{_RE_N})\s*(?:%|por cento)\s+de\s+(?P<v>{_RE_N})", t)
    if m:
        p, v = _num(m.group("p")), _num(m.group("v"))
        if p is not None and v is not None:
            return f"{_fmt(p)}% de {_fmt(v)} é {_fmt(p * v / 100)}."
    m = re.fullmatch(rf"raiz quadrada de (?P<v>{_RE_N})", t)
    if m:
        v = _num(m.group("v"))
        if v is not None and v >= 0:
            return f"A raiz quadrada de {_fmt(v)} é {_fmt(math.sqrt(v), 4)}."
    expr = t
    for pad, op in _OPS:
        expr = re.sub(pad, f" {op} ", expr)
    toks = expr.split()
    if len(toks) < 3 or not any(x in toks for x in ("+", "-", "*", "/", "**")):
        return None
    saida = []
    for x in toks:
        if x in ("+", "-", "*", "/", "**", "(", ")"):
            saida.append(x)
            continue
        n = _num(x)
        if n is None:
            return None              # tem palavra no meio: nao e conta
        saida.append(repr(n))
    if "**" in saida:
        i = saida.index("**")
        if i + 1 < len(saida) and abs(float(saida[i + 1])) > 100:
            return None
    try:
        v = eval(" ".join(saida), {"__builtins__": {}}, {})   # noqa: S307 (so numeros e + - * / **)
    except (ZeroDivisionError, OverflowError):
        return "Essa conta não dá: divisão por zero."
    except Exception:  # noqa: BLE001
        return None
    return f"Dá {_fmt(v, 4)}."


_PALAVRA_NUM = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
                "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14,
                "catorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
                "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "cem": 100}
_SIMBOLO = {"+": "+", "-": "−", "*": "×", "/": "÷", "**": "^", "(": "(", ")": ")"}
_UNID = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
         "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14,
         "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30,
         "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100,
         "cento": 100, "duzentos": 200, "duzentas": 200, "trezentos": 300, "trezentas": 300, "quatrocentos": 400,
         "quatrocentas": 400, "quinhentos": 500, "quinhentas": 500, "seiscentos": 600, "seiscentas": 600,
         "setecentos": 700, "setecentas": 700, "oitocentos": 800, "oitocentas": 800, "novecentos": 900,
         "novecentas": 900}
_GRANDE = {"mil": 1000, "milhao": 10 ** 6, "milhoes": 10 ** 6, "bilhao": 10 ** 9, "bilhoes": 10 ** 9}


def extenso_para_digitos(t: str) -> str:
    """'seiscentos e sessenta e sete mil trezentos e cinquenta e quatro mais dois' -> '667354 mais 2'.
    O 'e' so vira parte do numero quando fica entre duas palavras de numero."""
    pal = t.split()
    out, i = [], 0
    while i < len(pal):
        w = pal[i]
        if w in _UNID or (w in _GRANDE and w == "mil"):
            total, atual, j = 0, 0, i
            while j < len(pal):
                x = pal[j]
                if x in _UNID:
                    atual += _UNID[x]
                elif x in _GRANDE:
                    total += max(atual, 1) * _GRANDE[x]
                    atual = 0
                elif x == "e" and j + 1 < len(pal) and (pal[j + 1] in _UNID or pal[j + 1] in _GRANDE) and j > i:
                    pass
                else:
                    break
                j += 1
            out.append(str(total + atual))
            i = j
        else:
            out.append(w)
            i += 1
    return " ".join(out)


_ENCHIMENTO = {"e", "para", "pra", "mim", "por", "favor", "igual", "a", "o", "da", "de", "do", "ai", "entao", "quanto",
               "fica", "isso", "tudo", "resultado", "conta", "jarvis", "ne", "eh", "hum", "ahn", "tipo"}
_RE_INICIO_CONTA = re.compile(r"^(?:jarvis,? )?(?:quanto (?:e|da|fica|sao)|calcula|calcule|faz a conta|"
                              r"qual (?:e )?o resultado de|soma|some|multiplica|multiplique)\b")


def conta_ao_vivo(fala: str, modo_calc: bool = False) -> dict | None:
    """Para a calculadora que aparece enquanto a pessoa fala (texto ainda incompleto).
    {"expr": "2.535 + 365 ÷ 3", "valor": "2.656,67" ou "", "pronta": bool}; None se nao parece conta."""
    t = _norm(fala).rstrip(".!?=")
    t = re.sub(r"^jarvis[, ]+", "", t)
    if _cambio_parece(t):
        return None
    comeco = modo_calc or bool(_RE_INICIO_CONTA.match(t))   # modo_calc: abriu a calculadora antes
    t = re.sub(r"^(?:quanto (?:e|da|fica|sao)|calcula|calcule|faz a conta|qual (?:e )?o resultado de)\s*", "", t)
    # "soma 2535 com 365 e divide por 3" = (2535 + 365) / 3: a ordem falada vale
    agrupa = bool(re.search(r"\be (?:divide|divida|dividir|multiplica|multiplique|vezes)\b", t))
    t = re.sub(r"^(?:soma|some)\s+", "", t)
    t = re.sub(r"\b(\d[\d.,]*)\s+(?:com|e)\s+(?=\d)", r"\1 mais ", t)
    t = re.sub(r"\be (?:divide|divida|dividir)(?: (?:por|pra|tudo por))?\b", " ) dividido por", t)
    t = re.sub(r"\be (?:multiplica|multiplique)(?: (?:por|tudo por))?\b|\be vezes\b", " ) vezes", t)
    t = extenso_para_digitos(t)
    expr = t
    for pad, op in _OPS + _OPS_FALA:
        expr = re.sub(pad, f" {op} ", expr)
    toks = [x for x in expr.replace("(", " ( ").replace(")", " ) ").split() if x]
    saida, vis = [], []
    for k, x in enumerate(toks):
        if x in _SIMBOLO:
            if saida and saida[-1] in ("+", "-", "*", "/", "**") and x in ("+", "-", "*", "/", "**"):
                saida[-1], vis[-1] = x, _SIMBOLO[x]      # "dividido... vezes": vale o ultimo operador
                continue
            saida.append(x)
            vis.append(_SIMBOLO[x])
            continue
        n = _num(x)
        if n is None:
            if modo_calc and (x in _ENCHIMENTO or not re.search(r"\d", x)):
                continue                 # calculadora aberta: palavra solta ("para mim", "hum") nao atrapalha
            if k == len(toks) - 1 and saida:
                continue                 # fala ainda pela metade: a ultima palavra pode estar sendo dita
            return None                  # palavra no meio: nao e conta
        saida.append(repr(n))
        vis.append(_fmt(n, 4))
    nums = [x for x in saida if x not in _SIMBOLO]
    ops = [x for x in saida if x in ("+", "-", "*", "/", "**")]
    if not nums or (not ops and not comeco):
        return None
    if agrupa:
        fecha = saida.count(")")
        saida = ["("] * fecha + saida
        vis = ["("] * fecha + vis
    texto = " ".join(vis).replace("( ", "(").replace(" )", ")")
    # so calcula o que ja esta completo (sem operador sobrando no fim)
    calc = list(saida)
    while calc and calc[-1] in ("+", "-", "*", "/", "**", "("):
        calc.pop()
    calc += [")"] * max(0, calc.count("(") - calc.count(")"))
    valor = ""
    if any(x in ("+", "-", "*", "/", "**") for x in calc) and calc[-1] not in ("+", "-", "*", "/", "**", "("):
        try:
            v = eval(" ".join(calc), {"__builtins__": {}}, {})   # noqa: S307 (so numeros e + - * / **)
            valor = _fmt(v, 2)
        except ZeroDivisionError:
            valor = "divisão por zero"
        except Exception:  # noqa: BLE001
            valor = ""
    pronta = bool(valor) and saida[-1] not in ("+", "-", "*", "/", "**", "(")
    return {"expr": texto, "valor": valor if ops else "", "pronta": pronta and bool(ops)}


def _cambio_parece(t: str) -> bool:
    return any(re.search(rf"\b(?:{MOEDAS[c][0]})(?=\W|$)", t) for c in MOEDAS) or "cotacao" in t


def responder(fala: str) -> str | None:
    t = _norm(fala).rstrip(".!")
    t = re.sub(r"^jarvis[, ]+", "", t)
    try:
        r = _cambio(t)
        if r:
            return r
    except Exception:  # noqa: BLE001
        return "Não consegui pegar a cotação agora. Confere a internet e tenta de novo."
    return _conta(t)


def _autoteste() -> int:
    falso = {"USDBRL": 5.0, "EURBRL": 6.0, "BTCBRL": 500000.0}

    def baixar(url):
        par = url.rsplit("/", 1)[1].replace("-", "")
        if par not in falso:
            raise KeyError(par)
        return {par: {"bid": str(falso[par])}}
    _BAIXAR[0] = baixar
    casos = [
        ("Jarvis, quanto é 100 dólares em reais?", "100 dólares dão R$ 500."),
        ("converte 50 euros pra reais", "50 euros dão R$ 300."),
        ("quanto é 1.000 reais em dólares", "1.000 reais dão 200 dólares."),
        ("quanto é 60 euros em dólares", "60 euros dão 72 dólares."),
        ("2 mil dólares em reais", "2.000 dólares dão R$ 10.000."),
        ("quanto tá o dólar?", "Um dólar está valendo R$ 5."),
        ("cotação do bitcoin", "Um bitcoin está valendo R$ 500.000."),
        ("quantos são os dólares em reais", "Um dólar está valendo R$ 5."),
        ("quanto tá o dólar hoje", "Um dólar está valendo R$ 5."),
        ("dólar hoje", "Um dólar está valendo R$ 5."),
        ("como tá o euro?", "Um euro está valendo R$ 6."),
        ("qual o valor do euro em dólar", "Um euro está valendo 1,2 dólares."),
        ("quantos reais vale um dólar", "Um dólar está valendo R$ 5."),
        ("toca a música real love", None),
        ("quanto é 23 vezes 47", "Dá 1.081."),
        ("quanto é 10 dividido por 4", "Dá 2,5."),
        ("15 por cento de 200", "15% de 200 é 30."),
        ("quanto é 15% de 80", "15% de 80 é 12."),
        ("raiz quadrada de 144", "A raiz quadrada de 144 é 12."),
        ("2 elevado a 10", "Dá 1.024."),
        ("quanto é 7 mais 8 menos 3", "Dá 12."),
        ("10 dividido por 0", "Essa conta não dá: divisão por zero."),
        ("abre o chrome", None),
        ("quanto é a passagem para são paulo", None),
        ("toca 2 músicas do queen", None),
    ]
    falhas = 0
    for fala, esperado in casos:
        r = responder(fala)
        ok = r == esperado
        falhas += not ok
        print(("ok   " if ok else "FALHA"), fala, "->", r)
    print("tudo certo" if not falhas else f"{falhas} falha(s)")
    return 1 if falhas else 0


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        sys.exit(_autoteste())
    print(responder(" ".join(sys.argv[1:]) or "quanto ta o dolar"))
