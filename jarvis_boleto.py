"""Boleto pelo WhatsApp: acha um boleto que JA EXISTE (pasta do computador ou anexo do Gmail) e manda para o cliente.

"manda o boleto da Maria", "envia o boleto de janeiro pro Joao", "manda o boleto do Joao que chegou no e-mail".
O Jarvis nao cria boleto nem mexe em banco. Boleto para a pessoa errada e o erro grave aqui, entao:
  - le o PDF e confere se o nome pedido aparece nele (se nao aparecer, o cartao avisa);
  - achou mais de um, pergunta qual; nunca escolhe sozinho;
  - o numero vem do que a pessoa salvou ou acabou de dizer, e aparece no cartao antes do ok;
  - so sai depois do "Enviar" (botao ou voz), pelo mesmo cartao das mensagens do WhatsApp.
Os PDFs sao lidos aqui no computador; nada deles vai para IA ou servidor.

Teste offline: python jarvis_boleto.py --autoteste
"""
from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import os
import re
import sys
import time
import unicodedata

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_EMAIL = os.path.join(PASTA, "boletos_recebidos")      # anexos baixados (fora do git)
# ligados pelo jarvis_voz
LIG: dict = {"config": lambda: {}, "salvar": lambda k, v: None, "ui": lambda e, t="": None, "gmail": None, "zap": None}
ESTADO: dict = {"etapa": "", "quem": "", "para": "", "itens": [], "item": None, "ate": 0.0, "gen": 0, "pedido": None}

_MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
_PALAVRA = re.compile(r"boleto|cobranca|fatura|carne\b|mensalidade|2a? ?via|segunda via")
_VAZIAS = {"de", "da", "do", "das", "dos", "e", "o", "a", "ltda", "me", "sa", "eireli", "senhor", "senhora", "seu", "dona", "cliente", "empresa"}


def norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ o que a pessoa pediu
_RE_PEDIDO = re.compile(
    r"^(?:(?:ei|oi|hey) )?(?:jarvis[ ,]+)?(?:por favor[ ,]+)?(?:(?:voce )?(?:pode|consegue|quero|preciso)(?: que voce)? )?"
    r"(?:manda|mande|mandar|envia|envie|enviar|encaminha|encaminhe|encaminhar|dispara)"
    r"(?P<antes> (?:pra|para|pro|ao|a|o)(?: [oa])? (?!boleto|segunda|ultimo).{2,40}?)? (?:o |a |um |esse |este )?(?:ultimo |novo )?(?:(?:2a?|segunda) via (?:do |da )?)?"
    r"(?:boleto|fatura|cobranca)\b(?P<resto>.*)$")


def entender(fala: str):
    """{"quem", "para", "mes" (1 a 12 ou 0), "onde" ("", "pasta", "email")} ou None."""
    t = norm(re.sub(r"[.!?;:\"“”]", " ", fala or ""))
    m = _RE_PEDIDO.match(t)
    if not m or re.search(r"\b(?:por|pelo|via) (?:e-?mail|correio)\b|\blembr", t):
        return None
    r = " " + m.group("resto").strip(" ,") + " "
    onde, mes = "", 0
    m2 = re.search(r" (?:que )?(?:(?:esta|ta|chegou|veio|recebi|tem|ficou)(?: la)? )?(?:n[oa]|d[oa]|pelo)s? (?:meus? |minha )?(e-?mails?|gmail|caixa de entrada|pasta|computador|pc|downloads)(?: dele| dela)? ", r)
    if m2:
        onde = "email" if re.match(r"e-?mail|gmail|caixa", m2.group(1)) else "pasta"
        r = r[:m2.start()] + " " + r[m2.end():]
    r = re.sub(r" (?:no|pelo|via|por) (?:whats\w*|zap\w*|wpp|mensagem) ", " ", r)
    m2 = re.search(r" (?:d[eo] |deste |desse |do mes (?:de )?)(?:mes de )?(" + "|".join(_MESES) + r") ", r)
    if m2:
        mes = _MESES.index(m2.group(1)) + 1
        r = r[:m2.start()] + " " + r[m2.end():]
    elif re.search(r" (?:deste|desse|do) mes ", r):
        mes = dt.date.today().month
        r = re.sub(r" (?:deste|desse|do) mes ", " ", r)
    quem = para = ""
    m2 = re.search(r" (?:pra|para|pro|ao|aos)(?: [oa])? (.+)$", r)
    if m2:
        para, r = m2.group(1), r[:m2.start()] + " "
    elif m.group("antes"):
        para = re.sub(r"^ (?:pra|para|pro|ao|a|o)(?: [oa])? ", "", m.group("antes"))
    m2 = re.search(r" d[eoa] (.+)$", r)
    if m2:
        quem = m2.group(1)

    def lim(x):
        return re.sub(r"^(?:cliente|senhor|senhora|seu|dona|[oa]) ", "", re.sub(r"\b(?:por favor|agora|jarvis)\b", " ", x).strip(" ,")).strip(" ,")
    quem, para = lim(quem), lim(para)
    if para in ("ele", "ela", "o cliente", "cliente", "mim", "eu"):
        if para in ("mim", "eu"):
            return None
        para = ""
    quem = "" if quem in ("dele", "dela", "ele", "ela") else quem
    quem = quem or para
    return {"quem": quem, "para": para or quem, "mes": mes, "onde": onde}


# ------------------------------------------------------------------ ler o boleto
def _mod10(campo: str) -> int:
    s = 0
    for i, c in enumerate(reversed(campo)):
        n = int(c) * (2 if i % 2 == 0 else 1)
        s += n - 9 if n > 9 else n
    return -s % 10


_RE_LINHA = re.compile(r"(?<!\d)(\d{5})[ .]*(\d{5})[ .]*(\d{5})[ .]*(\d{6})[ .]*(\d{5})[ .]*(\d{6})[ .]*(\d)[ .]*(\d{14})(?!\d)")
_RE_ARREC = re.compile(r"(?<!\d)(8\d{10})[ -]*(\d)[ .]*(\d{11})[ -]*(\d)[ .]*(\d{11})[ -]*(\d)[ .]*(\d{11})[ -]*(\d)(?!\d)")


def linha_digitavel(texto: str, hoje: dt.date | None = None):
    """{"linha", "valor", "vence"} do codigo de pagamento impresso (com os digitos de controle conferidos) ou None."""
    hoje = hoje or dt.date.today()
    for m in _RE_LINHA.finditer(re.sub(r"\s+", " ", texto or "")):
        d = "".join(m.groups())
        if any(_mod10(c[:-1]) != int(c[-1]) for c in (d[:10], d[10:21], d[21:32])):
            continue
        fator, valor = int(d[33:37]), int(d[37:]) / 100
        vence = None
        if fator >= 1000:       # o contador do banco zerou em 22/02/2025: das duas datas possiveis, a mais perto de hoje
            datas = (dt.date(1997, 10, 7) + dt.timedelta(fator), dt.date(2025, 2, 22) + dt.timedelta(fator - 1000))
            vence = min(datas, key=lambda x: abs((x - hoje).days))
        return {"linha": f"{d[:5]}.{d[5:10]} {d[10:15]}.{d[15:21]} {d[21:26]}.{d[26:32]} {d[32]} {d[33:]}", "valor": valor, "vence": vence}
    for m in _RE_ARREC.finditer(re.sub(r"\s+", " ", texto or "")):
        g = m.groups()
        cod = g[0] + g[2] + g[4] + g[6]
        return {"linha": " ".join(f"{g[i]}-{g[i + 1]}" for i in (0, 2, 4, 6)), "valor": int(cod[4:15]) / 100 if cod[2] in "68" else 0.0, "vence": None}
    return None


def _texto_pdf(arq: str) -> str:
    try:
        import logging
        logging.getLogger("pypdf").setLevel(logging.ERROR)
        from pypdf import PdfReader
        r = PdfReader(arq)
        if r.is_encrypted and not r.decrypt(""):
            return ""
        return "\n".join((p.extract_text() or "") for p in r.pages[:2])
    except Exception as e:  # noqa: BLE001
        print("[boleto] nao li", os.path.basename(arq), type(e).__name__)
        return ""


_LIDOS: dict = {}


def ler(arq: str) -> dict:
    """O que da para saber do arquivo: texto, valor, vencimento, codigo e se parece boleto."""
    st = os.stat(arq)
    chave = (arq, st.st_mtime_ns, st.st_size)
    if chave not in _LIDOS:
        texto = _texto_pdf(arq) if arq.lower().endswith(".pdf") and st.st_size < 15_000_000 else ""
        d = linha_digitavel(texto) or {"linha": "", "valor": 0.0, "vence": None}
        if not d["vence"]:
            m = re.search(r"vencimento\D{0,40}(\d{2})/(\d{2})/(\d{4})", norm(texto))
            try:
                d["vence"] = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
            except ValueError:
                pass
        m = re.search(r"(?im)^\s*(?:pagador|sacado)\b[^\n:]*:?[ \t]*(?:\n\s*)?([A-ZÀ-Ü][^\n\d/:]{4,60})", texto)
        d.update(texto=norm(texto), pagador=re.sub(r"(?i)\s*(?:cpf|cnpj|-).*$", "", m.group(1)).strip().title() if m else "")
        _LIDOS[chave] = d
        if len(_LIDOS) > 600:
            _LIDOS.pop(next(iter(_LIDOS)))
    return _LIDOS[chave]


def _palavras(nome: str) -> list:
    return [p for p in re.findall(r"[a-z0-9]+", norm(nome)) if p not in _VAZIAS and len(p) > 1]


def tem_nome(nome: str, texto: str) -> bool:
    """Todas as palavras do nome aparecem no texto (aceita a voz trocar uma letra: Sousa/Souza)."""
    ps, tx = _palavras(nome), set(re.findall(r"[a-z0-9]+", norm(texto)))
    return bool(ps) and all(p in tx or (len(p) >= 5 and any(
        abs(len(x) - len(p)) <= 1 and difflib.SequenceMatcher(None, p, x).ratio() >= 0.8 for x in tx)) for p in ps)


def _item(arq: str, quem: str, origem: str, extra: str = ""):
    """O arquivo como opcao, ou None se nao for um boleto dessa pessoa."""
    try:
        d = ler(arq)
    except OSError:
        return None
    nome = os.path.basename(arq)
    lugar = norm(re.sub(r"[\\/_.\-]+", " ", (os.path.relpath(arq, extra) if origem == "pasta" and extra else nome + " " + extra)))
    if not (d["linha"] or _PALAVRA.search(lugar) or _PALAVRA.search(d["texto"])):
        return None
    dentro = tem_nome(quem, d["texto"])
    if not dentro and not tem_nome(quem, lugar):
        return None
    return {"arq": arq, "nome": nome, "origem": origem, "valor": d["valor"], "vence": d["vence"], "linha": d["linha"],
            "pagador": d["pagador"] if tem_nome(quem, d["pagador"]) else "", "confere": dentro, "lido": bool(d["texto"]),
            "quando": os.path.getmtime(arq)}


# ------------------------------------------------------------------ onde procurar
def pastas() -> list:
    p = str(LIG["config"]().get("boletos_pasta") or "").strip()
    if p and os.path.isdir(p):
        return [p]
    casa = os.path.expanduser("~")
    saida = []
    for base in (casa, os.environ.get("OneDrive", "")):
        for n in ("Downloads", "Documents", "Documentos", "Desktop", "Área de Trabalho"):
            c = os.path.join(base, n) if base else ""
            if c and os.path.isdir(c) and os.path.realpath(c) not in [os.path.realpath(x) for x in saida]:
                saida.append(c)
    return saida


def na_pasta(quem: str, limite: float = 15.0) -> list:
    fim, arqs = time.time() + limite, []
    escolhida = bool(str(LIG["config"]().get("boletos_pasta") or "").strip())
    for raiz in pastas():
        for d, subs, nomes in os.walk(raiz):
            fundo = os.path.relpath(d, raiz).count(os.sep)
            subs[:] = [s for s in subs if not s.startswith((".", "$")) and s.lower() not in ("node_modules", "appdata", "__pycache__")] if fundo < 5 else []
            for n in nomes:
                if n.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")) and not n.startswith("~"):
                    c = os.path.join(d, n)
                    try:
                        rel = norm(re.sub(r"[\\/_.\-]+", " ", os.path.relpath(c, raiz)))
                        arqs.append((0 if tem_nome(quem, rel) else 1 if _PALAVRA.search(rel) else 2, -os.path.getmtime(c), c, raiz))
                    except OSError:
                        pass
            if len(arqs) > 6000 or time.time() > fim:
                break
    arqs.sort(key=lambda a: a[:2])
    saida, lidos = [], 0
    for ordem, _q, c, raiz in arqs:         # primeiro os que ja tem o nome; depois abre os outros PDFs, do mais novo para o mais velho
        if time.time() > fim or (lidos >= (400 if escolhida else 120)):
            break
        if ordem and not c.lower().endswith(".pdf"):
            continue
        lidos += 1
        it = _item(c, quem, "pasta", raiz)
        if it:
            saida.append(it)
    return saida


def no_email(quem: str) -> list:
    """PDFs anexados em e-mails do Gmail (a permissao de hoje ja le anexos). So le: nao marca nem apaga nada."""
    conectar = LIG["gmail"]
    if conectar is None:
        return []
    import email as _email
    from email.header import decode_header, make_header
    m = conectar()
    saida = []
    try:
        try:         # "Todos os e-mails" tem nome diferente em cada idioma: acha pela etiqueta \All
            for linha in m.list()[1] or []:
                li = linha.decode("utf-8", "ignore") if isinstance(linha, bytes) else str(linha)
                if "\\All" in li:
                    m.select('"' + re.search(r'"([^"]+)"\s*$', li).group(1) + '"', readonly=True)
        except Exception as e:  # noqa: BLE001
            print("[boleto] todos os e-mails:", str(e)[:80])
            m.select("INBOX", readonly=True)
        nomes = " ".join(re.sub(r"[^a-z0-9]", "", p) for p in _palavras(quem))
        base = "has:attachment filename:pdf newer_than:200d {boleto fatura cobranca vencimento}"
        vistos: set = set()
        for busca, quantos in ((f"{base} {nomes}", 8), (base, 12)):      # 2a volta: o nome pode estar so dentro do PDF
            ok, dados = m.uid("search", None, "X-GM-RAW", f'"{busca}"')
            if ok != "OK":
                raise RuntimeError(str(dados)[:80])
            for u in [x for x in (dados[0] or b"").split()[::-1] if x not in vistos][:quantos]:
                vistos.add(u)
                _t, parte = m.uid("fetch", u, "(RFC822.SIZE BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
                tam = re.search(rb"RFC822\.SIZE (\d+)", b" ".join(x[0] if isinstance(x, tuple) else x for x in parte if x))
                if tam and int(tam.group(1)) > 20_000_000:
                    continue
                _t, parte = m.uid("fetch", u, "(BODY.PEEK[])")
                msg = _email.message_from_bytes(next(x[1] for x in parte if isinstance(x, tuple)))
                assunto = str(make_header(decode_header(msg.get("Subject", "") or "")))
                de = str(make_header(decode_header(msg.get("From", "") or "")))
                for p in msg.walk():
                    nome = p.get_filename()
                    nome = str(make_header(decode_header(nome))) if nome else ""
                    if not nome.lower().endswith(".pdf"):
                        continue
                    corpo = p.get_payload(decode=True) or b""
                    if not corpo.startswith(b"%PDF"):
                        continue
                    pasta = os.path.join(PASTA_EMAIL, hashlib.sha1(corpo).hexdigest()[:10])
                    os.makedirs(pasta, exist_ok=True)
                    arq = os.path.join(pasta, re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", os.path.basename(nome)).strip()[-100:] or "boleto.pdf")
                    if not os.path.exists(arq):
                        with open(arq, "wb") as f:
                            f.write(corpo)
                    it = _item(arq, quem, "email", f"{assunto} {de}")
                    if it:
                        it["de"] = de
                        try:
                            it["quando"] = _email.utils.parsedate_to_datetime(msg.get("Date", "")).timestamp()
                        except Exception:  # noqa: BLE001
                            pass
                        saida.append(it)
            if saida:
                break
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass
    return saida


def procurar(ped: dict) -> tuple:
    """(boletos achados, aviso). Junta pasta e e-mail; o mesmo boleto nos dois lugares conta uma vez."""
    achados, aviso = [], ""
    if ped["onde"] != "email":
        achados += na_pasta(ped["quem"])
    if ped["onde"] != "pasta" and LIG["gmail"] is not None:
        try:
            achados += no_email(ped["quem"])
        except Exception as e:  # noqa: BLE001
            print("[boleto] e-mail:", str(e)[:160])
            if re.search(r"invalid_grant|AUTHENTICATIONFAILED|Invalid credentials|recusou", str(e)):
                aviso = "O Google desligou o acesso ao seu e-mail. Enquanto o Jarvis esta em teste no Google isso acontece a cada 7 dias. Reconecte em Central, Conexoes, Gmail."
            else:
                aviso = "Nao consegui olhar o seu e-mail agora."
    elif ped["onde"] == "email":
        aviso = "O seu e-mail ainda nao esta conectado. Conecte em Central, Conexoes, Gmail."
    if ped["mes"]:
        do_mes = [a for a in achados if (a["vence"] and a["vence"].month == ped["mes"]) or (
            not a["vence"] and _MESES[ped["mes"] - 1] in norm(a["arq"]))]
        achados = do_mes
    if any(a["confere"] for a in achados):       # um boleto com o nome dentro vale mais que um arquivo que so tem o nome por fora
        achados = [a for a in achados if a["confere"] or not a["lido"]]
    unicos: dict = {}
    for a in sorted(achados, key=lambda a: -a["quando"]):
        if a["linha"]:
            chave = a["linha"]
        else:
            with open(a["arq"], "rb") as f:
                chave = hashlib.sha1(f.read()).hexdigest()
        unicos.setdefault(chave, a)
    hoje = dt.date.today()
    lista = sorted(unicos.values(), key=lambda a: (bool(a["vence"] and a["vence"] < hoje), abs((a["vence"] - hoje).days) if a["vence"] else 9999, -a["quando"]))
    return lista, aviso


# ------------------------------------------------------------------ numero do cliente
_NUM = {"zero": "0", "um": "1", "uma": "1", "dois": "2", "duas": "2", "tres": "3", "quatro": "4", "cinco": "5", "seis": "6", "meia": "6",
        "sete": "7", "oito": "8", "nove": "9"}


def fone(fala: str) -> str:
    """Numero brasileiro com DDD dito ou digitado ("11 98765-4321", "onze..." nao) -> "5511987654321", ou ""."""
    t = re.sub(r"[a-z]+", lambda m: _NUM.get(m.group(0), " "), norm(fala))
    d = re.sub(r"\D", "", t).lstrip("0")
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11) or d[0] == "0" or d[1] == "0" or (len(d) == 11 and d[2] != "9"):
        return ""
    return "55" + d


def fone_bonito(f: str) -> str:
    d = re.sub(r"\D", "", f or "")
    d = d[2:] if len(d) in (12, 13) and d.startswith("55") else d
    return f"({d[:2]}) {d[2:-4]}-{d[-4:]}" if len(d) in (10, 11) else d


def contato(nome: str) -> tuple:
    """(nome salvo, numero) do cliente; ("", "") se nao tem; ("+", "") se tem mais de um parecido (nao escolhe sozinho)."""
    mapa = {str(k): re.sub(r"\D", "", str(v)) for k, v in (LIG["config"]().get("contatos_whatsapp") or {}).items()}
    for k, v in mapa.items():
        if norm(k) == norm(nome) and v:
            return k, v
    iguais = [(k, v) for k, v in mapa.items() if v and tem_nome(nome, k)]
    if len({v for _k, v in iguais}) > 1:
        return "+", ""
    return iguais[0] if iguais else ("", "")


# ------------------------------------------------------------------ conversa: qual boleto, qual numero, posso mandar?
def reais(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


def resumo(it: dict) -> str:
    p = ([reais(it["valor"])] if it["valor"] else []) + ([("venceu " if it["vence"] < dt.date.today() else "vence ") + it["vence"].strftime("%d/%m/%Y")] if it["vence"] else [])
    return "  ·  ".join(p) or "Sem valor nem data para ler"


def mensagem(it: dict, para: str) -> str:
    empresa = bool(re.search(r"(?i)\b(ltda|s/?a|eireli|mei|epp|oficina|loja|mercado|empresa|com[eé]rcio|servi[cç]os)\b", para))
    oi = "Olá!" if empresa or not para else f"Olá, {para.split()[0].title()}!"
    tx = f"{oi} Segue o boleto" + (f" de {reais(it['valor'])}" if it["valor"] else "")
    if it["vence"]:
        tx += (", com vencimento em " if it["vence"] >= dt.date.today() else ", que venceu em ") + it["vence"].strftime("%d/%m/%Y")
    return tx + "." + (f"\nCódigo para pagar: {it['linha']}" if it["linha"] else "")


def _mostrar() -> None:
    ESTADO["gen"] += 1
    LIG["ui"]("boleto", str(ESTADO["gen"]))


def fechar() -> None:
    ESTADO.update(etapa="", itens=[], item=None, pedido=None)


def aguardando() -> str:
    if ESTADO["etapa"] and time.time() > ESTADO["ate"]:
        fechar()
    return ESTADO["etapa"]


def comecar(ped: dict):
    """(ok, fala) para o pedido de entender()."""
    fechar()
    if not ped.get("quem"):
        ESTADO.update(etapa="quem", ate=time.time() + 40, pedido=ped)
        return True, "De qual cliente e o boleto?"
    LIG["ui"]("pensando", "Procurando o boleto...")
    itens, aviso = procurar(ped)
    quem = ped["quem"].title()
    if not itens:
        mes = f" de {_MESES[ped['mes'] - 1]}" if ped["mes"] else ""
        ESTADO.update(etapa="nada", ate=time.time() + 25, quem=quem, para=ped["para"], pedido=ped)
        _mostrar()
        return False, f"Nao achei boleto{mes} de {quem}. " + (aviso or "Confira o nome, ou me mostre em qual pasta os boletos ficam.")
    ESTADO.update(quem=quem, para=ped["para"].title(), itens=itens[:4], pedido=ped)
    if len(itens) > 1:
        ESTADO.update(etapa="qual", ate=time.time() + 60)
        _mostrar()
        return True, f"Achei {len(itens)} boletos de {quem}. Qual deles? Diga o numero."
    ok, fala = escolher(0)
    return ok, fala + (" " + aviso if aviso else "")


def escolher(i: int):
    if not 0 <= i < len(ESTADO["itens"]):
        return False, "Esse boleto nao esta na lista."
    it = ESTADO["itens"][i]
    ESTADO["item"] = it
    para = ESTADO["para"] or ESTADO["quem"]
    if norm(para) == norm(ESTADO["quem"]) and it["pagador"]:       # "Maria" -> "Maria Souza", como esta no boleto
        nome, num = contato(it["pagador"])
        if num:
            return _pedir_ok(it, nome, num)
    nome, num = contato(para)
    if num:
        return _pedir_ok(it, nome, num)
    ESTADO.update(etapa="fone", ate=time.time() + 120)
    _mostrar()
    if nome == "+":
        return True, f"Tenho mais de um {para} salvo. Me diga o numero do WhatsApp com DDD."
    return True, f"Qual e o WhatsApp de {para}? Diga ou digite o numero com DDD."


def _pedir_ok(it: dict, nome: str, num: str):
    avisos = []
    if it["lido"] and not it["confere"]:
        avisos.append("O nome não aparece dentro do boleto")
    elif not it["lido"]:
        avisos.append("Não consegui ler o boleto por dentro")
    elif norm(nome) != norm(ESTADO["quem"]) and not tem_nome(nome, ler(it["arq"])["texto"]):
        avisos.append(f"O boleto é de {it['pagador'] or ESTADO['quem']}")
    if it["vence"] and it["vence"] < dt.date.today():
        avisos.append("Boleto vencido")
    fechar()
    return LIG["zap"]().preparar_arquivo(nome, num, mensagem(it, nome), it["arq"], resumo(it),
                                         "do e-mail" if it["origem"] == "email" else "da pasta", " · ".join(avisos))


def resposta(fala: str):
    """Trata a fala quando ha uma pergunta pendente. (ok, fala) ou None (nao era para ca)."""
    etapa = aguardando()
    if not etapa:
        return None
    t = norm(re.sub(r"[.,!?;]", " ", fala))
    t = re.sub(r"^jarvis ", "", t)
    if re.fullmatch(r"(?:nao|cancela|cancelar|deixa(?: pra la)?|esquece|para|nenhum|fecha)(?: (?:precisa|quero|deles|isso|manda|nao)){0,2}", t):
        fechar()
        return True, "Beleza, nao mando."
    if etapa == "quem" and len(t.split()) <= 5:
        ped = dict(ESTADO["pedido"], quem=re.sub(r"^(?:e |eh )?(?:d[aoe] |[ao] )?", "", t))
        ped["para"] = ped["para"] or ped["quem"]
        return comecar(ped)
    if etapa == "qual":
        m = re.fullmatch(r"(?:e )?(?:[oa] )?(?:numero |boleto )?(?:([1-4])|(um|dois|tres|quatro)|(primeir|segund|terceir|quart|ultim)[oa])(?: boleto)?", t)
        if m:
            n = int(m.group(1)) if m.group(1) else int(_NUM[m.group(2)]) if m.group(2) else {
                "primeir": 1, "segund": 2, "terceir": 3, "quart": 4, "ultim": len(ESTADO["itens"])}[m.group(3)]
            return escolher(n - 1)
    if etapa == "fone":
        num = fone(fala)
        if num:
            para = ESTADO["para"] or ESTADO["quem"]
            it = ESTADO["item"]
            if norm(para) == norm(ESTADO["quem"]) and it["pagador"]:
                para = it["pagador"]
            return _pedir_ok(it, para, num)
        if len(re.sub(r"\D", "", fala)) >= 6:
            return False, "Esse numero parece incompleto. Diga de novo com o DDD, por exemplo 11 9 e o resto."
    return None


# ------------------------------------------------------------------ teste
def _linha_teste(vence: dt.date, valor: float, livre: str = "1234567890123456789012345") -> str:
    """Linha digitavel de mentira, com os digitos de controle dos campos certos (banco 999, que nao existe)."""
    a, b, c = "9999" + livre[:5], livre[5:15], livre[15:25]
    return f"{a[:5]}.{a[5:]}{_mod10(a)} {b[:5]}.{b[5:]}{_mod10(b)} {c[:5]}.{c[5:]}{_mod10(c)} 1 {(vence - dt.date(2025, 2, 22)).days + 1000:04d}{int(round(valor * 100)):010d}"


def _pdf_teste(arq: str, linhas: list) -> None:
    corpo = "BT /F1 11 Tf 50 780 Td 16 TL " + " ".join(
        "(" + x.replace("\\", "").replace("(", "").replace(")", "") + ") Tj T*" for x in linhas) + " ET"
    dados = corpo.encode("latin-1", "replace")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Length %d >>\nstream\n" % len(dados) + dados + b"\nendstream"]
    out, pos = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        pos.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % p for p in pos)
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, x)
    with open(arq, "wb") as f:
        f.write(out)


def _boleto_teste(arq: str, pagador: str, vence: dt.date, valor: float, livre: str) -> None:
    _pdf_teste(arq, ["Banco Exemplo   " + _linha_teste(vence, valor, livre), "Beneficiário: Oficina Exemplo LTDA",
                     "Vencimento " + vence.strftime("%d/%m/%Y"), "Valor do documento " + reais(valor), "Pagador: " + pagador, "CPF 000.000.000-00"])


def _autoteste() -> None:
    import tempfile
    from email.message import EmailMessage
    casos = {
        "Jarvis, manda o boleto da Maria Souza.": ("maria souza", "maria souza", 0, ""),
        "envia o boleto pro João": ("joao", "joao", 0, ""), "manda o boleto de janeiro pro João da Silva": ("joao da silva", "joao da silva", 1, ""),
        "manda o boleto do João que chegou no e-mail": ("joao", "joao", 0, "email"),
        "envia o boleto da oficina exemplo para a Ana no WhatsApp": ("oficina exemplo", "ana", 0, ""),
        "manda pro João o boleto dele": ("joao", "joao", 0, ""), "pode mandar a segunda via do boleto da Maria?": ("maria", "maria", 0, ""),
        "manda o boleto": ("", "", 0, ""), "manda o boleto da Maria que está na pasta": ("maria", "maria", 0, "pasta"),
    }
    for f, r in casos.items():
        e = entender(f)
        assert e and (e["quem"], e["para"], e["mes"], e["onde"]) == r, (f, e)
    for f in ("manda mensagem pro João dizendo que o boleto venceu", "me lembra de pagar o boleto", "manda o boleto da Maria por e-mail",
              "abre o boleto", "faz um boleto de 350 pro João", "manda o relatório pro João"):
        assert entender(f) is None, (f, entender(f))
    hoje = dt.date(2026, 12, 31)
    d = linha_digitavel("x " + _linha_teste(dt.date(2027, 1, 10), 350.0) + " y", hoje)
    assert d and d["valor"] == 350 and d["vence"] == dt.date(2027, 1, 10), d
    ruim = _linha_teste(dt.date(2027, 1, 10), 350.0)
    assert linha_digitavel(ruim[:10] + str((int(ruim[10]) + 1) % 10) + ruim[11:], hoje) is None
    assert fone("11 98765-4321") == fone("onze? 0 11 nove 8765 4321") == fone("+55 (11) 98765-4321") == "5511987654321" and fone("98765-4321") == ""
    assert fone_bonito("5511987654321") == "(11) 98765-4321"
    futuro, passado = dt.date.today() + dt.timedelta(12), dt.date.today() - dt.timedelta(20)
    cfg: dict = {}
    pedidos = []

    class Zap:
        @staticmethod
        def preparar_arquivo(*a):
            pedidos.append(a)
            return True, "Posso enviar?"
    global PASTA_EMAIL
    with tempfile.TemporaryDirectory() as raiz:
        PASTA_EMAIL = os.path.join(raiz, "mail")
        pasta = os.path.join(raiz, "boletos")
        os.makedirs(os.path.join(pasta, "Clientes", "Ana Paula"))
        cfg["boletos_pasta"] = pasta
        LIG.update(config=lambda: cfg, zap=lambda: Zap, gmail=None)
        _boleto_teste(os.path.join(pasta, "doc 0091.pdf"), "MARIA SOUZA", futuro, 350.0, "1111111111111111111111111")
        _boleto_teste(os.path.join(pasta, "boleto joao.pdf"), "JOAO PEREIRA", futuro, 120.0, "2222222222222222222222222")
        _boleto_teste(os.path.join(pasta, "boleto joao antigo.pdf"), "JOAO PEREIRA", passado, 120.0, "3333333333333333333333333")
        _boleto_teste(os.path.join(pasta, "Clientes", "Ana Paula", "boleto.pdf"), "CARLOS LIMA", futuro, 99.0, "4444444444444444444444444")
        _pdf_teste(os.path.join(pasta, "contrato maria souza.pdf"), ["Contrato de Maria Souza"])
        ok, f = comecar(entender("manda o boleto da Maria Sousa"))            # a voz trocou z por s; o contrato nao entra
        assert ok and aguardando() == "fone" and "Maria" in f, f
        assert resposta("que horas são") is None and resposta("11 98765")[0] is False and aguardando() == "fone"
        ok, f = resposta("11 98765 4321")
        a = pedidos.pop()
        assert ok and a[0] == "Maria Souza" and a[1] == "5511987654321" and a[3].endswith("doc 0091.pdf") and a[6] == "" and "R$ 350,00" in a[2], a
        cfg["contatos_whatsapp"] = {"João Pereira": "5511900000001", "João Lima": "5511900000002", "Ana Paula": "5511900000003"}
        ok, f = comecar(entender("manda o boleto do João"))
        assert aguardando() == "qual" and len(ESTADO["itens"]) == 2 and ESTADO["itens"][0]["vence"] == futuro, ESTADO
        assert resposta("o segundo")[0]
        a = pedidos.pop()
        assert a[1] == "5511900000001" and "vencido" in a[6] and "venceu em" in a[2], a
        comecar(entender("manda o boleto da Ana Paula"))                      # pasta da Ana com boleto do Carlos: avisa
        assert "não aparece dentro" in pedidos.pop()[6]
        comecar(entender("manda o boleto da Maria Souza pra Ana Paula"))      # de uma para outra: avisa de quem e
        a = pedidos.pop()
        assert a[1] == "5511900000003" and "Maria Souza" in a[6], a
        assert comecar(entender("manda o boleto do Pedro"))[0] is False and aguardando() == "nada"
        assert comecar(entender("manda o boleto"))[0] and resposta("da Maria Souza")[0] and aguardando() == "fone"
        assert resposta("cancela")[0] and not aguardando()
        # e-mail: anexo com nome generico e o mesmo boleto da pasta (nao duplica)
        def carta(assunto, arq):
            e = EmailMessage()
            e["Subject"], e["From"], e["Date"] = assunto, "Financeiro <f@exemplo.com>", "Wed, 30 Dec 2026 10:00:00 -0300"
            e.set_content("segue")
            with open(arq, "rb") as fh:
                e.add_attachment(fh.read(), maintype="application", subtype="pdf", filename="cobrança.pdf")
            return e.as_bytes()
        novo = os.path.join(raiz, "x.pdf")
        _boleto_teste(novo, "MARIA SOUZA", futuro + dt.timedelta(30), 351.0, "5555555555555555555555555")
        cartas = {b"7": carta("Cobrança", novo), b"8": carta("Cobrança", os.path.join(pasta, "doc 0091.pdf"))}
        buscas = []

        class Imap:
            def list(self): return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Todos os e-mails"']
            def select(self, *a, **k): assert k.get("readonly")
            def logout(self): pass
            def uid(self, op, *a):
                if op == "search":
                    buscas.append(a[-1])
                    return "OK", [b"" if "maria" in a[-1] else b"7 8"]
                return "OK", [(b"1 (UID RFC822.SIZE 900 BODY[] {9}", cartas[a[0]]), b")"]
        LIG["gmail"] = Imap
        ok, f = comecar(entender("manda o boleto da Maria Souza"))
        assert aguardando() == "qual" and [i["origem"] for i in ESTADO["itens"]].count("email") >= 1 and len(ESTADO["itens"]) == 2 and len(buscas) == 2, (f, ESTADO["itens"])

        def caiu():
            raise RuntimeError("O Google recusou o acesso (invalid_grant).")
        LIG["gmail"] = caiu
        ok, f = comecar(entender("manda o boleto do Pedro que está no e-mail"))
        assert not ok and "7 dias" in f, f
    print("autoteste OK: pedidos, leitura do boleto, pasta, e-mail, nomes parecidos, numero e avisos")


if __name__ == "__main__":
    if "--autoteste" in sys.argv:
        _autoteste()
