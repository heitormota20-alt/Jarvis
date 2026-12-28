"""Municipios do Brasil com a posicao de cada um: a pessoa comeca a digitar a cidade e escolhe na lista, sem internet.

Dados: github.com/kelvins/municipios-brasileiros (licenca MIT, Copyright (c) 2016 Kelvin S. do Prado).
Teste: python jarvis_cidades.py --autoteste
"""
import difflib
import re
import sys
import unicodedata

ESTADOS = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AM": "Amazonas",
    "AP": "Amapá",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MG": "Minas Gerais",
    "MS": "Mato Grosso do Sul",
    "MT": "Mato Grosso",
    "PA": "Pará",
    "PB": "Paraíba",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "PR": "Paraná",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RO": "Rondônia",
    "RR": "Roraima",
    "RS": "Rio Grande do Sul",
    "SC": "Santa Catarina",
    "SE": "Sergipe",
    "SP": "São Paulo",
    "TO": "Tocantins",
}


def norm(t: str) -> str:
    """Minusculas, sem acento, sem virgula nem espaco sobrando."""
    t = "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", t.replace("'", "").replace("’", "")).strip()


_LISTA: list = []


def _carregar() -> list:
    if not _LISTA:
        nova = []
        for uf, dados in _DADOS.items():
            est = norm(ESTADOS[uf])
            for item in dados.replace("\n", "").split(";"):
                p = item.split(",")
                nova.append({"name": p[0], "uf": uf, "admin1": ESTADOS[uf], "latitude": float(p[1]), "longitude": float(p[2]),
                             "_n": norm(p[0]), "_e": est, "_u": uf.lower(), "_c": 0 if len(p) > 3 else 1})
        _LISTA[:] = nova
    return _LISTA


def _limpar(texto: str) -> str:
    q = re.sub(r"^(?:(?:a )?cidade de|municipio de) ", "", norm(texto))
    return re.sub(r" (?:no |na |em )?(?:estado )(?:de |do |da )?", " ", q).strip()


def buscar(texto: str, n: int = 6) -> list:
    """Cidades que combinam com o que foi digitado ate agora, da mais provavel para a menos."""
    q = _limpar(texto)
    if not q:
        return []
    achados = []
    palavras = q.split()
    for c in _carregar():
        com_estado, com_uf = f"{c['_n']} {c['_e']}", f"{c['_n']} {c['_u']}"
        if q in (c["_n"], com_estado, com_uf):
            nota = 0
        elif com_estado.startswith(q) or com_uf.startswith(q):
            nota = 1
        elif len(q) < 3:
            continue
        elif f" {q}" in f" {com_uf}" or f" {q}" in f" {c['_n']}":
            nota = 2
        else:
            do_nome, todas = c["_n"].split(), com_estado.split() + [c["_u"]]
            if not all(any(w.startswith(p) for w in todas) for p in palavras) or not any(w.startswith(palavras[0]) for w in do_nome):
                continue
            nota = 3
        achados.append((nota, c["_c"], len(c["_n"]), c["_n"], c["_u"], c))
    if not achados and len(q) >= 4:            # erro de digitacao: "salmorao", "sao bernado"
        nomes: dict = {}
        for c in _carregar():
            for chave in (c["_n"], f"{c['_n']} {c['_u']}", f"{c['_n']} {c['_e']}"):
                nomes.setdefault(chave, c)
        vistos = set()
        for k in difflib.get_close_matches(q, list(nomes), n * 2, 0.78):
            c = nomes[k]
            if id(c) not in vistos:
                vistos.add(id(c))
                achados.append((4, 0, len(vistos), "", "", c))
    achados.sort(key=lambda a: a[:5])
    return [a[-1] for a in achados[:n]]


def exata(texto: str):
    """A cidade com exatamente esse nome (com ou sem o estado, de qualquer jeito que se escreva), ou None."""
    q = _limpar(texto)
    return next((c for c in buscar(texto, 1) if q in (c["_n"], f"{c['_n']} {c['_e']}", f"{c['_n']} {c['_u']}")), None)


def _autoteste() -> None:
    def um(t):
        r = buscar(t)
        return f"{r[0]['name']}, {r[0]['uf']}" if r else None
    assert len(_carregar()) > 5500
    for t in ("Salmourão São Paulo ", "salmourao sp", "SALMOURÃO, SP", "salmourão - são paulo", "Salmourão", "salmo", "salm",
              "salmourao sao p", "cidade de salmourão", "salmourão no estado de são paulo", "salmorao", "salmourão/sp"):
        assert um(t) == "Salmourão, SP", (t, um(t))
    for t, c in (("sao paulo", "São Paulo, SP"), ("São Paulo SP", "São Paulo, SP"), ("rio de janeiro", "Rio de Janeiro, RJ"),
                 ("sao bernado do campo", "São Bernardo do Campo, SP"), ("santo andre sp", "Santo André, SP"),
                 ("campo grande ms", "Campo Grande, MS"), ("bom jesus pb", "Bom Jesus, PB"), ("olho dagua das flores", "Olho d'Água das Flores, AL"),
                 ("bernardo do campo", "São Bernardo do Campo, SP"), ("belo", "Belo Horizonte, MG"), ("parana", None)):
        assert c is None or um(t) == c, (t, um(t))
    assert len(buscar("bom jesus")) == 6 and exata("bom jesus rn")["uf"] == "RN"
    assert exata("santo") is None and buscar("") == [] and buscar("xqzw") == [] and exata("Paris") is None
    import time
    t0 = time.time()
    for t in ("s", "sa", "sal", "salm", "salmxxxx"):
        buscar(t)
    assert time.time() - t0 < 3, time.time() - t0
    print("autoteste OK: acha a cidade com ou sem virgula, acento, estado e com erro de digitacao")


_DADOS = {
    "AC": """Acrelândia,-9.83,-66.90;Assis 
Brasil,-10.93,-69.57;Brasiléia,-10.99,-68.75;Bujari,-9.82,-67.95;Capixaba,-10.57,-67.69;Cruzeiro do 
Sul,-7.63,-72.68;Epitaciolândia,-11.02,-68.73;Feijó,-8.17,-70.35;Jordão,-9.19,-71.95;Mâncio Lima,-7.62,-72.90;Manoel 
Urbano,-8.83,-69.27;Marechal Thaumaturgo,-8.94,-72.80;Plácido de Castro,-10.28,-67.14;Porto Acre,-9.58,-67.55;Porto 
Walter,-8.26,-72.75;Rio Branco,-9.97,-67.82,c;Rodrigues Alves,-7.74,-72.66;Santa Rosa do Purus,-9.45,-70.49;Sena 
Madureira,-9.07,-68.66;Senador Guiomard,-10.15,-67.74;Tarauacá,-8.16,-70.77;Xapuri,-10.65,-68.50""",
    "AL": """Água Branca,-9.26,-37.94;Anadia,-9.68,-36.31;Arapiraca,-9.75,-36.66;Atalaia,-9.51,-36.01;Barra de Santo 
Antônio,-9.40,-35.51;Barra de São Miguel,-9.84,-35.91;Batalha,-9.67,-37.13;Belém,-9.57,-36.49;Belo Monte,-9.82,-37.28;Boca 
da Mata,-9.64,-36.21;Branquinha,-9.23,-36.02;Cacimbinhas,-9.40,-36.99;Cajueiro,-9.40,-36.16;Campestre,-8.85,-35.57;Campo 
Alegre,-9.78,-36.35;Campo Grande,-9.96,-36.79;Canapi,-9.12,-37.60;Capela,-9.42,-36.08;Carneiros,-9.48,-37.38;Chã 
Preta,-9.26,-36.30;Coité do Nóia,-9.63,-36.58;Colônia Leopoldina,-8.92,-35.72;Coqueiro 
Seco,-9.64,-35.80;Coruripe,-10.13,-36.17;Craíbas,-9.62,-36.77;Delmiro Gouveia,-9.39,-38.00;Dois Riachos,-9.38,-37.10;Estrela
 de Alagoas,-9.39,-36.76;Feira Grande,-9.90,-36.68;Feliz Deserto,-10.29,-36.30;Flexeiras,-9.27,-35.71;Girau do 
Ponciano,-9.88,-36.83;Ibateguara,-8.98,-35.94;Igaci,-9.54,-36.64;Igreja Nova,-10.12,-36.66;Inhapi,-9.23,-37.75;Jacaré dos 
Homens,-9.64,-37.21;Jacuípe,-8.84,-35.46;Japaratinga,-9.09,-35.26;Jaramataia,-9.66,-37.00;Jequiá da 
Praia,-10.01,-36.01;Joaquim Gomes,-9.13,-35.75;Jundiá,-8.93,-35.57;Junqueiro,-9.91,-36.48;Lagoa da 
Canoa,-9.83,-36.74;Limoeiro de Anadia,-9.74,-36.51;Maceió,-9.67,-35.73,c;Major Isidoro,-9.53,-36.99;Mar 
Vermelho,-9.45,-36.39;Maragogi,-9.01,-35.23;Maravilha,-9.23,-37.35;Marechal Deodoro,-9.71,-35.90;Maribondo,-9.58,-36.30;Mata
 Grande,-9.12,-37.73;Matriz de Camaragibe,-9.15,-35.52;Messias,-9.39,-35.84;Minador do 
Negrão,-9.31,-36.87;Monteirópolis,-9.60,-37.25;Murici,-9.31,-35.94;Novo Lino,-8.94,-35.66;Olho d'Água das 
Flores,-9.54,-37.30;Olho d'Água do Casado,-9.50,-37.83;Olho d'Água Grande,-10.06,-36.81;Olivença,-9.52,-37.20;Ouro 
Branco,-9.16,-37.36;Palestina,-9.67,-37.34;Palmeira dos Índios,-9.41,-36.63;Pão de 
Açúcar,-9.74,-37.44;Pariconha,-9.26,-38.00;Paripueira,-9.46,-35.55;Passo de Camaragibe,-9.25,-35.47;Paulo 
Jacinto,-9.37,-36.37;Penedo,-10.29,-36.58;Piaçabuçu,-10.41,-36.43;Pilar,-9.60,-35.95;Pindoba,-9.47,-36.29;Piranhas,-9.62,-37.76;Poço
 das Trincheiras,-9.31,-37.29;Porto Calvo,-9.05,-35.40;Porto de Pedras,-9.16,-35.30;Porto Real do 
Colégio,-10.18,-36.84;Quebrangulo,-9.32,-36.47;Rio Largo,-9.48,-35.84;Roteiro,-9.84,-35.98;Santa Luzia do 
Norte,-9.60,-35.82;Santana do Ipanema,-9.37,-37.25;Santana do Mundaú,-9.17,-36.22;São Brás,-10.11,-36.85;São José da 
Laje,-9.01,-36.05;São José da Tapera,-9.56,-37.38;São Luís do Quitunde,-9.32,-35.56;São Miguel dos Campos,-9.78,-36.10;São 
Miguel dos Milagres,-9.26,-35.38;São Sebastião,-9.93,-36.56;Satuba,-9.57,-35.82;Senador Rui Palmeira,-9.47,-37.46;Tanque 
d'Arca,-9.53,-36.44;Taquarana,-9.65,-36.49;Teotônio Vilela,-9.92,-36.35;Traipu,-9.96,-37.01;União dos 
Palmares,-9.16,-36.02;Viçosa,-9.37,-36.24""",
    "AM": """Alvarães,-3.23,-64.80;Amaturá,-3.37,-68.20;Anamã,-3.57,-61.40;Anori,-3.75,-61.66;Apuí,-7.19,-59.90;Atalaia do 
Norte,-4.37,-70.20;Autazes,-3.59,-59.13;Barcelos,-0.98,-62.93;Barreirinha,-2.80,-57.07;Benjamin 
Constant,-4.38,-70.03;Beruri,-3.90,-61.36;Boa Vista do Ramos,-2.97,-57.59;Boca do 
Acre,-8.74,-67.39;Borba,-4.39,-59.59;Caapiranga,-3.32,-61.22;Canutama,-6.53,-64.40;Carauari,-4.88,-66.91;Careiro,-3.77,-60.37;Careiro
 da Várzea,-3.31,-59.56;Coari,-4.09,-63.14;Codajás,-3.83,-62.07;Eirunepé,-6.66,-69.87;Envira,-7.44,-70.03;Fonte 
Boa,-2.52,-66.09;Guajará,-7.54,-72.59;Humaitá,-7.51,-63.03;Ipixuna,-7.05,-71.69;Iranduba,-3.27,-60.19;Itacoatiara,-3.14,-58.44;Itamarati,-6.44,-68.24;Itapiranga,-2.74,-58.03;Japurá,-1.88,-66.93;Juruá,-3.48,-66.07;Jutaí,-2.76,-66.76;Lábrea,-7.26,-64.79;Manacapuru,-3.29,-60.62;Manaquiri,-3.44,-60.46;Manaus,-3.12,-60.02,c;Manicoré,-5.80,-61.29;Maraã,-1.85,-65.57;Maués,-3.39,-57.71;Nhamundá,-2.21,-56.71;Nova
 Olinda do Norte,-3.90,-59.09;Novo Airão,-2.64,-60.94;Novo 
Aripuanã,-5.13,-60.37;Parintins,-2.64,-56.73;Pauini,-7.71,-66.99;Presidente Figueiredo,-2.03,-60.02;Rio Preto da 
Eva,-2.70,-59.69;Santa Isabel do Rio Negro,-0.41,-65.01;Santo Antônio do Içá,-3.10,-67.95;São Gabriel da 
Cachoeira,-0.12,-67.08;São Paulo de Olivença,-3.47,-68.96;São Sebastião do 
Uatumã,-2.56,-57.87;Silves,-2.82,-58.25;Tabatinga,-4.24,-69.94;Tapauá,-5.62,-63.18;Tefé,-3.37,-64.72;Tonantins,-2.87,-67.79;Uarini,-3.00,-65.11;Urucará,-2.53,-57.75;Urucurituba,-3.13,-58.15""",
    "AP": """Amapá,2.05,-50.80;Calçoene,2.50,-50.95;Cutias,0.97,-50.80;Ferreira Gomes,0.86,-51.18;Itaubal,0.60,-50.70;Laranjal do 
Jari,-0.80,-52.45;Macapá,0.03,-51.07,c;Mazagão,-0.11,-51.29;Oiapoque,3.84,-51.83;Pedra Branca do Amapari,0.78,-51.95;Porto 
Grande,0.71,-51.42;Pracuúba,1.75,-50.79;Santana,-0.05,-51.17;Serra do Navio,0.90,-52.00;Tartarugalzinho,1.51,-50.91;Vitória 
do Jari,-0.94,-52.42""",
    "BA": """Abaíra,-13.25,-41.66;Abaré,-8.72,-39.12;Acajutiba,-11.66,-38.02;Adustina,-10.54,-38.11;Água 
Fria,-11.86,-38.76;Aiquara,-14.13,-39.89;Alagoinhas,-12.13,-38.42;Alcobaça,-17.52,-39.20;Almadina,-14.71,-39.64;Amargosa,-13.02,-39.60;Amélia
 Rodrigues,-12.39,-38.76;América 
Dourada,-11.44,-41.44;Anagé,-14.62,-41.14;Andaraí,-12.80,-41.33;Andorinha,-10.35,-39.84;Angical,-12.01,-44.70;Anguera,-12.15,-39.25;Antas,-10.39,-38.34;Antônio
 Cardoso,-12.43,-39.12;Antônio 
Gonçalves,-10.58,-40.28;Aporá,-11.66,-38.08;Apuarema,-13.85,-39.75;Araças,-12.22,-38.20;Aracatu,-14.43,-41.46;Araci,-11.33,-38.96;Aramari,-12.09,-38.50;Arataca,-15.27,-39.42;Aratuípe,-13.07,-39.00;Aurelino
 Leal,-14.32,-39.33;Baianópolis,-12.30,-44.54;Baixa Grande,-11.95,-40.17;Banzaê,-10.58,-38.62;Barra,-11.09,-43.15;Barra da 
Estiva,-13.62,-41.33;Barra do Choça,-14.87,-40.58;Barra do Mendes,-11.81,-42.06;Barra do 
Rocha,-14.20,-39.60;Barreiras,-12.14,-45.00;Barro Alto,-11.76,-41.91;Barro 
Preto,-14.79,-39.48;Barrocas,-11.53,-39.08;Belmonte,-15.86,-38.88;Belo Campo,-15.03,-41.27;Biritinga,-11.61,-38.81;Boa 
Nova,-14.36,-40.21;Boa Vista do Tupim,-12.65,-40.61;Bom Jesus da Lapa,-13.25,-43.41;Bom Jesus da 
Serra,-14.37,-40.51;Boninal,-12.71,-41.83;Bonito,-11.97,-41.26;Boquira,-12.82,-42.73;Botuporã,-13.38,-42.52;Brejões,-13.10,-39.80;Brejolândia,-12.48,-43.97;Brotas
 de 
Macaúbas,-11.99,-42.63;Brumado,-14.20,-41.67;Buerarema,-14.96,-39.30;Buritirama,-10.72,-43.63;Caatiba,-14.97,-40.41;Cabaceiras
 do 
Paraguaçu,-12.53,-39.19;Cachoeira,-12.60,-38.96;Caculé,-14.50,-42.22;Caém,-11.07,-40.43;Caetanos,-14.33,-40.92;Caetité,-14.07,-42.49;Cafarnaum,-11.69,-41.47;Cairu,-13.49,-39.05;Caldeirão
 Grande,-11.02,-40.30;Camacan,-15.41,-39.49;Camaçari,-12.70,-38.33;Camamu,-13.94,-39.11;Campo Alegre de 
Lourdes,-9.52,-43.01;Campo 
Formoso,-10.51,-40.32;Canápolis,-13.07,-44.20;Canarana,-11.69,-41.77;Canavieiras,-15.67,-38.95;Candeal,-11.80,-39.12;Candeias,-12.67,-38.55;Candiba,-14.41,-42.87;Cândido
 Sales,-15.50,-41.24;Cansanção,-10.66,-39.49;Canudos,-9.90,-39.15;Capela do Alto Alegre,-11.67,-39.83;Capim 
Grosso,-11.38,-40.01;Caraíbas,-14.72,-41.26;Caravelas,-17.73,-39.26;Cardeal da 
Silva,-11.95,-37.95;Carinhanha,-14.30,-43.77;Casa Nova,-9.16,-40.97;Castro 
Alves,-12.76,-39.42;Catolândia,-12.31,-44.86;Catu,-12.35,-38.38;Caturama,-13.32,-42.29;Central,-11.14,-42.11;Chorrochó,-8.97,-39.10;Cícero
 Dantas,-10.59,-38.38;Cipó,-11.10,-38.52;Coaraci,-14.64,-39.56;Cocos,-14.18,-44.54;Conceição da 
Feira,-12.51,-39.00;Conceição do Almeida,-12.78,-39.17;Conceição do Coité,-11.56,-39.28;Conceição do 
Jacuípe,-12.33,-38.77;Conde,-11.82,-37.61;Condeúba,-14.90,-41.97;Contendas do Sincorá,-13.75,-41.05;Coração de 
Maria,-12.23,-38.75;Cordeiros,-15.04,-41.93;Coribe,-13.82,-44.46;Coronel João 
Sá,-10.28,-37.92;Correntina,-13.35,-44.63;Cotegipe,-12.02,-44.26;Cravolândia,-13.35,-39.80;Crisópolis,-11.51,-38.15;Cristópolis,-12.22,-44.42;Cruz
 das Almas,-12.67,-39.10;Curaçá,-8.98,-39.90;Dário Meira,-14.42,-39.90;Dias d'Ávila,-12.62,-38.29;Dom 
Basílio,-13.76,-41.77;Dom Macedo Costa,-12.90,-39.19;Elísio Medrado,-12.94,-39.52;Encruzilhada,-15.53,-40.91;Entre 
Rios,-11.94,-38.09;Érico Cardoso,-13.42,-42.14;Esplanada,-11.79,-37.94;Euclides da 
Cunha,-10.51,-39.02;Eunápolis,-16.37,-39.58;Fátima,-10.62,-38.22;Feira da Mata,-14.20,-44.27;Feira de 
Santana,-12.27,-38.97;Filadélfia,-10.74,-40.14;Firmino Alves,-14.98,-39.93;Floresta Azul,-14.86,-39.66;Formosa do Rio 
Preto,-11.03,-45.19;Gandu,-13.74,-39.47;Gavião,-11.47,-39.78;Gentio do 
Ouro,-11.43,-42.51;Glória,-9.34,-38.25;Gongogi,-14.32,-39.47;Governador 
Mangabeira,-12.60,-39.04;Guajeru,-14.55,-41.94;Guanambi,-14.22,-42.78;Guaratinga,-16.58,-39.78;Heliópolis,-10.68,-38.29;Iaçu,-12.77,-40.21;Ibiassucê,-14.27,-42.26;Ibicaraí,-14.86,-39.59;Ibicoara,-13.41,-41.28;Ibicuí,-14.85,-39.99;Ibipeba,-11.64,-42.02;Ibipitanga,-12.88,-42.49;Ibiquera,-12.64,-40.93;Ibirapitanga,-14.16,-39.38;Ibirapuã,-17.68,-40.11;Ibirataia,-14.06,-39.65;Ibitiara,-12.65,-42.22;Ibititá,-11.54,-41.97;Ibotirama,-12.18,-43.22;Ichu,-11.74,-39.19;Igaporã,-13.77,-42.72;Igrapiúna,-13.83,-39.14;Iguaí,-14.75,-40.09;Ilhéus,-14.79,-39.05;Inhambupe,-11.78,-38.35;Ipecaetá,-12.30,-39.31;Ipiaú,-14.12,-39.74;Ipirá,-12.16,-39.74;Ipupiara,-11.82,-42.62;Irajuba,-13.26,-40.08;Iramaia,-13.29,-40.96;Iraquara,-12.24,-41.62;Irará,-12.05,-38.76;Irecê,-11.30,-41.85;Itabela,-16.57,-39.56;Itaberaba,-12.52,-40.31;Itabuna,-14.79,-39.28;Itacaré,-14.28,-39.00;Itaeté,-12.98,-40.97;Itagi,-14.16,-40.01;Itagibá,-14.28,-39.84;Itagimirim,-16.08,-39.61;Itaguaçu
 da Bahia,-11.01,-42.40;Itaju do 
Colônia,-15.14,-39.73;Itajuípe,-14.68,-39.37;Itamaraju,-17.04,-39.54;Itamari,-13.78,-39.68;Itambé,-15.24,-40.63;Itanagra,-12.26,-38.04;Itanhém,-17.16,-40.33;Itaparica,-12.89,-38.68;Itapé,-14.89,-39.42;Itapebi,-15.96,-39.53;Itapetinga,-15.25,-40.25;Itapicuru,-11.31,-38.23;Itapitanga,-14.41,-39.57;Itaquara,-13.45,-39.94;Itarantim,-15.65,-40.06;Itatim,-12.71,-39.70;Itiruçu,-13.53,-40.15;Itiúba,-10.69,-39.84;Itororó,-15.11,-40.07;Ituaçu,-13.81,-41.30;Ituberá,-13.72,-39.15;Iuiú,-14.41,-43.56;Jaborandi,-13.61,-44.43;Jacaraci,-14.85,-42.43;Jacobina,-11.18,-40.51;Jaguaquara,-13.52,-39.96;Jaguarari,-10.26,-40.20;Jaguaripe,-13.11,-38.89;Jandaíra,-11.56,-37.79;Jequié,-13.85,-40.09;Jeremoabo,-10.07,-38.35;Jiquiriçá,-13.26,-39.57;Jitaúna,-14.01,-39.90;João
 
Dourado,-11.35,-41.65;Juazeiro,-9.42,-40.50;Jucuruçu,-16.85,-40.16;Jussara,-11.04,-41.97;Jussari,-15.19,-39.49;Jussiape,-13.52,-41.59;Lafaiete
 Coutinho,-13.65,-40.21;Lagoa Real,-14.03,-42.13;Laje,-13.17,-39.42;Lajedão,-17.61,-40.34;Lajedinho,-12.35,-40.90;Lajedo do 
Tabocal,-13.47,-40.22;Lamarão,-11.77,-38.89;Lapão,-11.39,-41.83;Lauro de Freitas,-12.90,-38.32;Lençóis,-12.56,-41.39;Licínio
 de Almeida,-14.68,-42.51;Livramento de Nossa Senhora,-13.64,-41.84;Luís Eduardo 
Magalhães,-12.10,-45.79;Macajuba,-12.13,-40.36;Macarani,-15.56,-40.42;Macaúbas,-13.02,-42.69;Macururé,-9.16,-39.05;Madre de 
Deus,-12.74,-38.62;Maetinga,-14.66,-41.49;Maiquinique,-15.62,-40.26;Mairi,-11.71,-40.14;Malhada,-14.34,-43.77;Malhada de 
Pedras,-14.38,-41.88;Manoel 
Vitorino,-14.15,-40.24;Mansidão,-10.72,-44.04;Maracás,-13.44,-40.43;Maragogipe,-12.78,-38.92;Maraú,-14.10,-39.01;Marcionílio
 Souza,-13.01,-40.53;Mascote,-15.55,-39.30;Mata de São João,-12.53,-38.30;Matina,-13.91,-42.84;Medeiros 
Neto,-17.37,-40.22;Miguel Calmon,-11.43,-40.60;Milagres,-12.86,-39.86;Mirangaba,-10.96,-40.57;Mirante,-14.24,-40.77;Monte 
Santo,-10.44,-39.33;Morpará,-11.56,-43.28;Morro do 
Chapéu,-11.55,-41.16;Mortugaba,-15.02,-42.37;Mucugê,-13.01,-41.37;Mucuri,-18.08,-39.56;Mulungu do Morro,-11.96,-41.64;Mundo 
Novo,-11.85,-40.47;Muniz Ferreira,-13.01,-39.11;Muquém de São 
Francisco,-12.06,-43.55;Muritiba,-12.63,-38.99;Mutuípe,-13.23,-39.50;Nazaré,-13.02,-39.01;Nilo 
Peçanha,-13.60,-39.11;Nordestina,-10.82,-39.43;Nova Canaã,-14.79,-40.15;Nova Fátima,-11.60,-39.63;Nova 
Ibiá,-13.81,-39.62;Nova Itarana,-13.02,-40.07;Nova Redenção,-12.81,-41.07;Nova Soure,-11.23,-38.49;Nova 
Viçosa,-17.89,-39.37;Novo Horizonte,-12.81,-42.17;Novo Triunfo,-10.32,-38.40;Olindina,-11.35,-38.34;Oliveira dos 
Brejinhos,-12.31,-42.90;Ouriçangas,-12.02,-38.62;Ourolândia,-10.96,-41.08;Palmas de Monte 
Alto,-14.27,-43.16;Palmeiras,-12.51,-41.58;Paramirim,-13.44,-42.24;Paratinga,-12.69,-43.18;Paripiranga,-10.69,-37.86;Pau 
Brasil,-15.46,-39.65;Paulo Afonso,-9.40,-38.22;Pé de Serra,-11.83,-39.61;Pedrão,-12.15,-38.65;Pedro 
Alexandre,-10.01,-37.89;Piatã,-13.15,-41.77;Pilão 
Arcado,-10.01,-42.49;Pindaí,-14.49,-42.69;Pindobaçu,-10.74,-40.37;Pintadas,-11.81,-39.90;Piraí do 
Norte,-13.76,-39.38;Piripá,-14.94,-41.72;Piritiba,-11.73,-40.56;Planaltino,-13.26,-40.37;Planalto,-14.67,-40.47;Poções,-14.52,-40.36;Pojuca,-12.43,-38.34;Ponto
 Novo,-10.87,-40.13;Porto Seguro,-16.44,-39.06;Potiraguá,-15.59,-39.86;Prado,-17.34,-39.22;Presidente 
Dutra,-11.29,-41.98;Presidente Jânio Quadros,-14.69,-41.68;Presidente Tancredo 
Neves,-13.45,-39.42;Queimadas,-10.97,-39.63;Quijingue,-10.75,-39.21;Quixabeira,-11.40,-40.12;Rafael 
Jambeiro,-12.41,-39.50;Remanso,-9.62,-42.08;Retirolândia,-11.48,-39.42;Riachão das Neves,-11.75,-44.91;Riachão do 
Jacuípe,-11.81,-39.38;Riacho de Santana,-13.61,-42.94;Ribeira do Amparo,-11.04,-38.42;Ribeira do 
Pombal,-10.84,-38.54;Ribeirão do Largo,-15.45,-40.74;Rio de Contas,-13.59,-41.80;Rio do Antônio,-14.41,-42.07;Rio do 
Pires,-13.12,-42.29;Rio Real,-11.48,-37.93;Rodelas,-8.85,-38.78;Ruy Barbosa,-12.28,-40.49;Salinas da 
Margarida,-12.87,-38.76;Salvador,-12.97,-38.50,c;Santa Bárbara,-11.95,-38.97;Santa Brígida,-9.73,-38.12;Santa Cruz 
Cabrália,-16.28,-39.03;Santa Cruz da Vitória,-14.96,-39.81;Santa Inês,-13.28,-39.81;Santa Luzia,-15.43,-39.33;Santa Maria da
 Vitória,-13.39,-44.20;Santa Rita de Cássia,-11.01,-44.53;Santa 
Teresinha,-12.77,-39.52;Santaluz,-11.25,-39.38;Santana,-12.98,-44.05;Santanópolis,-12.03,-38.87;Santo 
Amaro,-12.55,-38.71;Santo Antônio de Jesus,-12.96,-39.26;Santo Estêvão,-12.43,-39.25;São Desidério,-12.36,-44.98;São 
Domingos,-11.46,-39.53;São Felipe,-12.84,-39.09;São Félix,-12.61,-38.97;São Félix do Coribe,-13.40,-44.18;São Francisco do 
Conde,-12.62,-38.68;São Gabriel,-11.22,-41.88;São Gonçalo dos Campos,-12.43,-38.97;São José da Vitória,-15.08,-39.34;São 
José do Jacuípe,-11.41,-39.87;São Miguel das Matas,-13.04,-39.46;São Sebastião do 
Passé,-12.51,-38.49;Sapeaçu,-12.72,-39.18;Sátiro 
Dias,-11.59,-38.59;Saubara,-12.74,-38.76;Saúde,-10.94,-40.42;Seabra,-12.42,-41.77;Sebastião Laranjeiras,-14.57,-42.94;Senhor
 do Bonfim,-10.46,-40.19;Sento Sé,-9.74,-41.88;Serra do Ramalho,-13.57,-43.59;Serra Dourada,-12.76,-43.95;Serra 
Preta,-12.16,-39.33;Serrinha,-11.66,-39.01;Serrolândia,-11.41,-40.30;Simões Filho,-12.79,-38.40;Sítio do 
Mato,-13.08,-43.47;Sítio do Quinto,-10.35,-38.22;Sobradinho,-9.45,-40.81;Souto Soares,-12.09,-41.64;Tabocas do Brejo 
Velho,-12.70,-44.01;Tanhaçu,-14.02,-41.25;Tanque 
Novo,-13.55,-42.49;Tanquinho,-11.97,-39.10;Taperoá,-13.53,-39.10;Tapiramutá,-11.85,-40.79;Teixeira de 
Freitas,-17.54,-39.74;Teodoro Sampaio,-12.29,-38.63;Teofilândia,-11.48,-38.99;Teolândia,-13.59,-39.48;Terra 
Nova,-12.39,-38.62;Tremedal,-14.97,-41.41;Tucano,-10.96,-38.79;Uauá,-9.83,-39.48;Ubaíra,-13.27,-39.67;Ubaitaba,-14.30,-39.32;Ubatã,-14.21,-39.52;Uibaí,-11.34,-42.14;Umburanas,-10.73,-41.32;Una,-15.28,-39.08;Urandi,-14.77,-42.65;Uruçuca,-14.60,-39.29;Utinga,-12.08,-41.10;Valença,-13.37,-39.07;Valente,-11.41,-39.46;Várzea
 da Roça,-11.60,-40.13;Várzea do Poço,-11.53,-40.31;Várzea Nova,-11.26,-40.94;Varzedo,-12.97,-39.39;Vera 
Cruz,-12.96,-38.62;Vereda,-17.22,-40.10;Vitória da 
Conquista,-14.86,-40.84;Wagner,-12.28,-41.17;Wanderley,-12.11,-43.90;Wenceslau 
Guimarães,-13.69,-39.48;Xique-Xique,-10.82,-42.72""",
    "CE": """Abaiara,-7.35,-39.04;Acarape,-4.22,-38.71;Acaraú,-2.89,-40.12;Acopiara,-6.09,-39.45;Aiuaba,-6.57,-40.12;Alcântaras,-3.59,-40.55;Altaneira,-7.00,-39.74;Alto
 Santo,-5.51,-38.27;Amontada,-3.36,-39.83;Antonina do 
Norte,-6.77,-39.99;Apuiarés,-3.95,-39.44;Aquiraz,-3.90,-38.39;Aracati,-4.56,-37.77;Aracoiaba,-4.37,-38.81;Ararendá,-4.75,-40.83;Araripe,-7.21,-40.14;Aratuba,-4.41,-39.05;Arneiroz,-6.32,-40.17;Assaré,-6.87,-39.87;Aurora,-6.93,-38.97;Baixio,-6.72,-38.71;Banabuiú,-5.30,-38.91;Barbalha,-7.30,-39.30;Barreira,-4.29,-38.64;Barro,-7.17,-38.77;Barroquinha,-3.02,-41.14;Baturité,-4.33,-38.88;Beberibe,-4.18,-38.13;Bela
 Cruz,-3.05,-40.17;Boa Viagem,-5.11,-39.73;Brejo Santo,-7.48,-38.98;Camocim,-2.90,-40.85;Campos 
Sales,-7.07,-40.37;Canindé,-4.35,-39.32;Capistrano,-4.46,-38.90;Caridade,-4.23,-39.19;Cariré,-3.95,-40.48;Caririaçu,-7.03,-39.28;Cariús,-6.52,-39.49;Carnaubal,-4.16,-40.94;Cascavel,-4.13,-38.24;Catarina,-6.12,-39.87;Catunda,-4.64,-40.20;Caucaia,-3.73,-38.66;Cedro,-6.60,-39.06;Chaval,-3.04,-41.24;Choró,-4.84,-39.13;Chorozinho,-4.29,-38.50;Coreaú,-3.54,-40.66;Crateús,-5.17,-40.65;Crato,-7.22,-39.41;Croatá,-4.40,-40.90;Cruz,-2.92,-40.18;Deputado
 Irapuan Pinheiro,-5.91,-39.26;Ererê,-6.03,-38.35;Eusébio,-3.89,-38.46;Farias 
Brito,-6.92,-39.57;Forquilha,-3.80,-40.26;Fortaleza,-3.72,-38.54,c;Fortim,-4.45,-37.80;Frecheirinha,-3.76,-40.82;General 
Sampaio,-4.04,-39.45;Graça,-4.04,-40.75;Granja,-3.13,-40.84;Granjeiro,-6.88,-39.21;Groaíras,-3.92,-40.39;Guaiúba,-4.04,-38.64;Guaraciaba
 do 
Norte,-4.16,-40.75;Guaramiranga,-4.26,-38.93;Hidrolândia,-4.41,-40.41;Horizonte,-4.12,-38.47;Ibaretama,-4.80,-38.75;Ibiapina,-3.92,-40.89;Ibicuitinga,-4.97,-38.64;Icapuí,-4.71,-37.35;Icó,-6.40,-38.86;Iguatu,-6.36,-39.29;Independência,-5.39,-40.31;Ipaporanga,-4.90,-40.75;Ipaumirim,-6.78,-38.72;Ipu,-4.32,-40.71;Ipueiras,-4.54,-40.71;Iracema,-5.81,-38.29;Irauçuba,-3.75,-39.78;Itaiçaba,-4.67,-37.83;Itaitinga,-3.97,-38.53;Itapajé,-3.68,-39.59;Itapipoca,-3.50,-39.58;Itapiúna,-4.56,-38.93;Itarema,-2.92,-39.92;Itatira,-4.53,-39.62;Jaguaretama,-5.61,-38.76;Jaguaribara,-5.68,-38.54;Jaguaribe,-5.90,-38.62;Jaguaruana,-4.83,-37.78;Jardim,-7.58,-39.28;Jati,-7.68,-39.00;Jijoca
 de Jericoacoara,-2.79,-40.51;Juazeiro do Norte,-7.20,-39.31;Jucás,-6.52,-39.52;Lavras da Mangabeira,-6.74,-38.97;Limoeiro 
do 
Norte,-5.14,-38.08;Madalena,-4.85,-39.57;Maracanaú,-3.87,-38.63;Maranguape,-3.89,-38.68;Marco,-3.13,-40.16;Martinópole,-3.23,-40.69;Massapê,-3.52,-40.34;Mauriti,-7.39,-38.77;Meruoca,-3.54,-40.45;Milagres,-7.30,-38.94;Milhã,-5.67,-39.19;Miraíma,-3.57,-39.97;Missão
 Velha,-7.24,-39.14;Mombaça,-5.74,-39.63;Monsenhor Tabosa,-4.79,-40.06;Morada 
Nova,-5.10,-38.37;Moraújo,-3.46,-40.68;Morrinhos,-3.23,-40.12;Mucambo,-3.90,-40.75;Mulungu,-4.30,-39.00;Nova 
Olinda,-7.08,-39.67;Nova Russas,-4.71,-40.56;Novo 
Oriente,-5.53,-40.77;Ocara,-4.49,-38.59;Orós,-6.25,-38.91;Pacajus,-4.17,-38.47;Pacatuba,-3.98,-38.62;Pacoti,-4.22,-38.92;Pacujá,-3.98,-40.70;Palhano,-4.74,-37.97;Palmácia,-4.14,-38.84;Paracuru,-3.41,-39.03;Paraipaba,-3.44,-39.15;Parambu,-6.21,-40.69;Paramoti,-4.09,-39.24;Pedra
 Branca,-5.45,-39.71;Penaforte,-7.82,-39.07;Pentecoste,-3.79,-39.27;Pereiro,-6.04,-38.46;Pindoretama,-4.02,-38.31;Piquet 
Carneiro,-5.80,-39.42;Pires 
Ferreira,-4.24,-40.64;Poranga,-4.75,-40.92;Porteiras,-7.52,-39.11;Potengi,-7.09,-40.02;Potiretama,-5.71,-38.16;Quiterianópolis,-5.84,-40.70;Quixadá,-4.97,-39.02;Quixelô,-6.25,-39.20;Quixeramobim,-5.19,-39.29;Quixeré,-5.07,-37.98;Redenção,-4.22,-38.73;Reriutaba,-4.14,-40.58;Russas,-4.93,-37.97;Saboeiro,-6.53,-39.90;Salitre,-7.28,-40.45;Santa
 Quitéria,-4.33,-40.15;Santana do Acaraú,-3.46,-40.21;Santana do Cariri,-7.18,-39.73;São Benedito,-4.05,-40.86;São Gonçalo 
do Amarante,-3.61,-38.97;São João do Jaguaribe,-5.28,-38.27;São Luís do Curu,-3.67,-39.24;Senador 
Pompeu,-5.58,-39.37;Senador Sá,-3.35,-40.47;Sobral,-3.69,-40.35;Solonópole,-5.72,-39.01;Tabuleiro do 
Norte,-5.24,-38.13;Tamboril,-4.83,-40.32;Tarrafas,-6.68,-39.75;Tauá,-5.99,-40.30;Tejuçuoca,-3.99,-39.58;Tianguá,-3.73,-40.99;Trairi,-3.27,-39.27;Tururu,-3.58,-39.43;Ubajara,-3.85,-40.92;Umari,-6.64,-38.70;Umirim,-3.68,-39.35;Uruburetama,-3.62,-39.51;Uruoca,-3.31,-40.56;Varjota,-4.19,-40.47;Várzea
 Alegre,-6.78,-39.29;Viçosa do Ceará,-3.57,-41.09""",
    "DF": """Brasília,-15.78,-47.93,c""",
    "ES": """Afonso Cláudio,-20.08,-41.13;Água Doce do Norte,-18.55,-40.99;Águia Branca,-18.98,-40.74;Alegre,-20.76,-41.54;Alfredo 
Chaves,-20.64,-40.75;Alto Rio Novo,-19.06,-41.02;Anchieta,-20.80,-40.64;Apiacá,-21.15,-41.57;Aracruz,-19.82,-40.28;Atilio 
Vivacqua,-20.91,-41.20;Baixo Guandu,-19.52,-41.01;Barra de São Francisco,-18.75,-40.90;Boa Esperança,-18.54,-40.30;Bom Jesus
 do Norte,-21.12,-41.67;Brejetuba,-20.14,-41.30;Cachoeiro de 
Itapemirim,-20.85,-41.12;Cariacica,-20.26,-40.42;Castelo,-20.60,-41.20;Colatina,-19.55,-40.63;Conceição da 
Barra,-18.59,-39.74;Conceição do Castelo,-20.36,-41.24;Divino de São Lourenço,-20.62,-41.69;Domingos 
Martins,-20.36,-40.66;Dores do Rio Preto,-20.69,-41.84;Ecoporanga,-18.37,-40.84;Fundão,-19.94,-40.41;Governador 
Lindenberg,-19.19,-40.45;Guaçuí,-20.77,-41.67;Guarapari,-20.68,-40.51;Ibatiba,-20.23,-41.51;Ibiraçu,-19.84,-40.37;Ibitirama,-20.55,-41.67;Iconha,-20.79,-40.81;Irupi,-20.35,-41.64;Itaguaçu,-19.80,-40.86;Itapemirim,-21.01,-40.83;Itarana,-19.88,-40.88;Iúna,-20.35,-41.53;Jaguaré,-18.91,-40.08;Jerônimo
 Monteiro,-20.80,-41.39;João Neiva,-19.76,-40.39;Laranja da 
Terra,-19.90,-41.06;Linhares,-19.39,-40.06;Mantenópolis,-18.86,-41.12;Marataízes,-21.04,-40.84;Marechal 
Floriano,-20.42,-40.67;Marilândia,-19.41,-40.55;Mimoso do 
Sul,-21.06,-41.36;Montanha,-18.13,-40.37;Mucurici,-18.10,-40.52;Muniz Freire,-20.47,-41.42;Muqui,-20.95,-41.35;Nova 
Venécia,-18.71,-40.41;Pancas,-19.22,-40.85;Pedro Canário,-18.30,-39.96;Pinheiros,-18.41,-40.22;Piúma,-20.83,-40.73;Ponto 
Belo,-18.13,-40.55;Presidente Kennedy,-21.10,-41.05;Rio Bananal,-19.27,-40.34;Rio Novo do Sul,-20.86,-40.94;Santa 
Leopoldina,-20.10,-40.53;Santa Maria de Jetibá,-20.03,-40.74;Santa Teresa,-19.94,-40.60;São Domingos do 
Norte,-19.15,-40.63;São Gabriel da Palha,-19.02,-40.54;São José do Calçado,-21.03,-41.66;São Mateus,-18.72,-39.86;São Roque 
do Canaã,-19.74,-40.65;Serra,-20.12,-40.31;Sooretama,-19.19,-40.10;Vargem Alta,-20.67,-41.02;Venda Nova do 
Imigrante,-20.33,-41.14;Viana,-20.38,-40.49;Vila Pavão,-18.61,-40.61;Vila Valério,-19.00,-40.38;Vila 
Velha,-20.34,-40.29;Vitória,-20.32,-40.31,c""",
    "GO": """Abadia de Goiás,-16.76,-49.44;Abadiânia,-16.20,-48.71;Acreúna,-17.40,-50.37;Adelândia,-16.41,-50.17;Água Fria de 
Goiás,-14.98,-47.78;Água Limpa,-18.08,-48.76;Águas Lindas de 
Goiás,-15.76,-48.28;Alexânia,-16.08,-48.51;Aloândia,-17.73,-49.48;Alto Horizonte,-14.20,-49.34;Alto Paraíso de 
Goiás,-14.13,-47.51;Alvorada do Norte,-14.48,-46.49;Amaralina,-13.92,-49.30;Americano do 
Brasil,-16.25,-49.98;Amorinópolis,-16.62,-51.09;Anápolis,-16.33,-48.95;Anhanguera,-18.33,-48.22;Anicuns,-16.46,-49.96;Aparecida
 de Goiânia,-16.82,-49.25;Aparecida do Rio 
Doce,-18.29,-51.15;Aporé,-18.96,-51.92;Araçu,-16.36,-49.68;Aragarças,-15.90,-52.24;Aragoiânia,-16.91,-49.45;Araguapaz,-15.09,-50.63;Arenópolis,-16.38,-51.56;Aruanã,-14.92,-51.08;Aurilândia,-16.68,-50.46;Avelinópolis,-16.47,-49.76;Baliza,-16.20,-52.54;Barro
 Alto,-14.97,-48.91;Bela Vista de Goiás,-16.97,-48.95;Bom Jardim de Goiás,-16.21,-52.17;Bom Jesus de 
Goiás,-18.22,-49.74;Bonfinópolis,-16.62,-48.96;Bonópolis,-13.63,-49.81;Brazabrantes,-16.43,-49.39;Britânia,-15.24,-51.16;Buriti
 Alegre,-18.14,-49.04;Buriti de Goiás,-16.18,-50.43;Buritinópolis,-14.48,-46.41;Cabeceiras,-15.80,-46.93;Cachoeira 
Alta,-18.76,-50.94;Cachoeira de Goiás,-16.66,-50.65;Cachoeira 
Dourada,-18.49,-49.48;Caçu,-18.56,-51.13;Caiapônia,-16.95,-51.81;Caldas 
Novas,-17.74,-48.62;Caldazinha,-16.71,-49.00;Campestre de 
Goiás,-16.76,-49.70;Campinaçu,-13.79,-48.57;Campinorte,-14.31,-49.15;Campo Alegre de Goiás,-17.64,-47.78;Campo Limpo de 
Goiás,-16.30,-49.09;Campos Belos,-13.04,-46.77;Campos Verdes,-14.24,-49.65;Carmo do Rio 
Verde,-15.35,-49.71;Castelândia,-18.09,-50.20;Catalão,-18.17,-47.94;Caturaí,-16.44,-49.49;Cavalcante,-13.80,-47.46;Ceres,-15.31,-49.60;Cezarina,-16.97,-49.78;Chapadão
 do Céu,-18.41,-52.55;Cidade Ocidental,-16.08,-47.93;Cocalzinho de Goiás,-15.79,-48.77;Colinas do Sul,-14.15,-48.08;Córrego 
do Ouro,-16.29,-50.55;Corumbá de 
Goiás,-15.92,-48.81;Corumbaíba,-18.14,-48.56;Cristalina,-16.77,-47.61;Cristianópolis,-17.20,-48.70;Crixás,-14.54,-49.97;Cromínia,-17.29,-49.38;Cumari,-18.26,-48.15;Damianópolis,-14.56,-46.18;Damolândia,-16.25,-49.36;Davinópolis,-18.15,-47.56;Diorama,-16.23,-51.25;Divinópolis
 de Goiás,-13.29,-46.40;Doverlândia,-16.72,-52.32;Edealina,-17.42,-49.66;Edéia,-17.34,-49.93;Estrela do 
Norte,-13.87,-49.07;Faina,-15.45,-50.36;Fazenda Nova,-16.18,-50.78;Firminópolis,-16.58,-50.30;Flores de 
Goiás,-14.45,-47.04;Formosa,-15.54,-47.34;Formoso,-13.65,-48.88;Gameleira de 
Goiás,-16.49,-48.65;Goianápolis,-16.51,-49.02;Goiandira,-18.14,-48.09;Goianésia,-15.31,-49.12;Goiânia,-16.69,-49.26,c;Goianira,-16.49,-49.43;Goiás,-15.93,-50.14;Goiatuba,-18.01,-49.37;Gouvelândia,-18.62,-50.08;Guapó,-16.83,-49.53;Guaraíta,-15.61,-50.03;Guarani
 de 
Goiás,-13.94,-46.49;Guarinos,-14.73,-49.70;Heitoraí,-15.72,-49.83;Hidrolândia,-16.96,-49.23;Hidrolina,-14.73,-49.46;Iaciara,-14.10,-46.63;Inaciolândia,-18.49,-49.99;Indiara,-17.14,-49.99;Inhumas,-16.36,-49.50;Ipameri,-17.72,-48.16;Ipiranga
 de 
Goiás,-15.17,-49.67;Iporá,-16.44,-51.12;Israelândia,-16.31,-50.91;Itaberaí,-16.02,-49.81;Itaguari,-15.92,-49.61;Itaguaru,-15.76,-49.64;Itajá,-19.07,-51.55;Itapaci,-14.95,-49.55;Itapirapuã,-15.82,-50.61;Itapuranga,-15.56,-49.95;Itarumã,-18.76,-51.35;Itauçu,-16.20,-49.61;Itumbiara,-18.41,-49.22;Ivolândia,-16.60,-50.79;Jandaia,-17.05,-50.15;Jaraguá,-15.75,-49.33;Jataí,-17.88,-51.72;Jaupaci,-16.18,-50.95;Jesúpolis,-15.95,-49.37;Joviânia,-17.80,-49.62;Jussara,-15.87,-50.87;Lagoa
 Santa,-19.18,-51.40;Leopoldo de 
Bulhões,-16.62,-48.74;Luziânia,-16.25,-47.95;Mairipotaba,-17.30,-49.49;Mambaí,-14.48,-46.12;Mara 
Rosa,-14.01,-49.18;Marzagão,-17.98,-48.64;Matrinchã,-15.43,-50.75;Maurilândia,-17.97,-50.34;Mimoso de 
Goiás,-15.05,-48.16;Minaçu,-13.53,-48.22;Mineiros,-17.57,-52.55;Moiporá,-16.54,-50.74;Monte Alegre de 
Goiás,-13.26,-46.89;Montes Claros de Goiás,-16.01,-51.40;Montividiu,-17.44,-51.17;Montividiu do 
Norte,-13.35,-48.69;Morrinhos,-17.73,-49.11;Morro Agudo de 
Goiás,-15.32,-50.06;Mossâmedes,-16.12,-50.21;Mozarlândia,-14.75,-50.57;Mundo 
Novo,-13.77,-50.28;Mutunópolis,-13.73,-49.27;Nazário,-16.58,-49.88;Nerópolis,-16.40,-49.22;Niquelândia,-14.47,-48.46;Nova 
América,-15.02,-49.90;Nova Aurora,-18.06,-48.26;Nova Crixás,-14.10,-50.33;Nova Glória,-15.14,-49.57;Nova Iguaçu de 
Goiás,-14.29,-49.39;Nova Roma,-13.74,-46.87;Nova Veneza,-16.37,-49.32;Novo Brasil,-16.03,-50.71;Novo Gama,-16.06,-48.04;Novo
 Planalto,-13.24,-49.51;Orizona,-17.03,-48.30;Ouro Verde de Goiás,-16.22,-49.19;Ouvidor,-18.23,-47.84;Padre 
Bernardo,-15.16,-48.28;Palestina de Goiás,-16.74,-51.53;Palmeiras de 
Goiás,-16.80,-49.92;Palmelo,-17.33,-48.43;Palminópolis,-16.79,-50.17;Panamá,-18.18,-49.35;Paranaiguara,-18.91,-50.65;Paraúna,-16.95,-50.45;Perolândia,-17.53,-52.06;Petrolina
 de Goiás,-16.10,-49.34;Pilar de 
Goiás,-14.76,-49.58;Piracanjuba,-17.30,-49.02;Piranhas,-16.43,-51.82;Pirenópolis,-15.85,-48.96;Pires do 
Rio,-17.30,-48.28;Planaltina,-15.45,-47.61;Pontalina,-17.52,-49.45;Porangatu,-13.44,-49.15;Porteirão,-17.81,-50.17;Portelândia,-17.36,-52.68;Posse,-14.09,-46.37;Professor
 Jamil,-17.25,-49.24;Quirinópolis,-18.45,-50.45;Rialma,-15.31,-49.58;Rianápolis,-15.45,-49.51;Rio Quente,-17.77,-48.77;Rio 
Verde,-17.79,-50.92;Rubiataba,-15.16,-49.80;Sanclerlândia,-16.20,-50.31;Santa Bárbara de Goiás,-16.57,-49.70;Santa Cruz de 
Goiás,-17.32,-48.48;Santa Fé de Goiás,-15.77,-51.10;Santa Helena de Goiás,-17.81,-50.60;Santa Isabel,-15.30,-49.43;Santa 
Rita do Araguaia,-17.33,-53.20;Santa Rita do Novo Destino,-15.14,-49.12;Santa Rosa de Goiás,-16.08,-49.50;Santa Tereza de 
Goiás,-13.71,-49.01;Santa Terezinha de Goiás,-14.43,-49.71;Santo Antônio da Barra,-17.56,-50.63;Santo Antônio de 
Goiás,-16.48,-49.31;Santo Antônio do Descoberto,-15.94,-48.26;São Domingos,-13.62,-46.74;São Francisco de 
Goiás,-15.93,-49.26;São João d'Aliança,-14.70,-47.52;São João da Paraúna,-16.81,-50.41;São Luís de Montes 
Belos,-16.52,-50.37;São Luiz do Norte,-14.86,-49.33;São Miguel do Araguaia,-13.27,-50.16;São Miguel do Passa 
Quatro,-17.06,-48.66;São Patrício,-15.35,-49.82;São Simão,-19.00,-50.55;Senador 
Canedo,-16.71,-49.09;Serranópolis,-18.31,-51.96;Silvânia,-16.66,-48.61;Simolândia,-14.46,-46.48;Sítio 
d'Abadia,-14.80,-46.25;Taquaral de Goiás,-16.05,-49.60;Teresina de Goiás,-13.78,-47.27;Terezópolis de 
Goiás,-16.39,-49.08;Três 
Ranchos,-18.35,-47.78;Trindade,-16.65,-49.49;Trombas,-13.51,-48.74;Turvânia,-16.61,-50.14;Turvelândia,-17.85,-50.30;Uirapuru,-14.28,-49.92;Uruaçu,-14.52,-49.14;Uruana,-15.50,-49.69;Urutaí,-17.47,-48.20;Valparaíso
 de Goiás,-16.07,-47.98;Varjão,-17.05,-49.63;Vianópolis,-16.74,-48.52;Vicentinópolis,-17.73,-49.80;Vila 
Boa,-15.04,-47.05;Vila Propício,-15.45,-48.88""",
    "MA": """Açailândia,-4.95,-47.50;Afonso Cunha,-4.14,-43.33;Água Doce do Maranhão,-2.84,-42.12;Alcântara,-2.40,-44.41;Aldeias 
Altas,-4.63,-43.47;Altamira do Maranhão,-4.17,-45.47;Alto Alegre do Maranhão,-4.21,-44.45;Alto Alegre do 
Pindaré,-3.67,-45.84;Alto Parnaíba,-9.10,-45.93;Amapá do Maranhão,-1.68,-46.00;Amarante do 
Maranhão,-5.57,-46.75;Anajatuba,-3.26,-44.61;Anapurus,-3.68,-43.10;Apicum-Açu,-1.46,-45.09;Araguanã,-2.95,-45.66;Araioses,-2.89,-41.91;Arame,-4.88,-46.00;Arari,-3.45,-44.77;Axixá,-2.84,-44.06;Bacabal,-4.22,-44.78;Bacabeira,-2.96,-44.32;Bacuri,-1.70,-45.13;Bacurituba,-2.71,-44.73;Balsas,-7.53,-46.04;Barão
 de Grajaú,-6.74,-43.03;Barra do Corda,-5.50,-45.25;Barreirinhas,-2.76,-42.82;Bela Vista do 
Maranhão,-3.73,-45.31;Belágua,-3.15,-43.51;Benedito Leite,-7.21,-44.56;Bequimão,-2.44,-44.78;Bernardo do 
Mearim,-4.63,-44.76;Boa Vista do Gurupi,-1.78,-46.30;Bom Jardim,-3.54,-45.61;Bom Jesus das Selvas,-4.48,-46.86;Bom 
Lugar,-4.37,-45.03;Brejo,-3.68,-42.75;Brejo de Areia,-4.33,-45.58;Buriti,-3.94,-42.92;Buriti 
Bravo,-5.83,-43.84;Buriticupu,-4.32,-46.44;Buritirana,-5.60,-47.01;Cachoeira 
Grande,-2.93,-44.05;Cajapió,-2.87,-44.67;Cajari,-3.33,-45.01;Campestre do Maranhão,-6.17,-47.36;Cândido 
Mendes,-1.43,-45.72;Cantanhede,-3.64,-44.38;Capinzal do 
Norte,-4.72,-44.33;Carolina,-7.34,-47.46;Carutapera,-1.20,-46.01;Caxias,-4.87,-43.36;Cedral,-2.00,-44.53;Central do 
Maranhão,-2.20,-44.83;Centro do Guilherme,-2.45,-46.03;Centro Novo do 
Maranhão,-2.13,-46.12;Chapadinha,-3.74,-43.35;Cidelândia,-5.17,-47.78;Codó,-4.46,-43.89;Coelho 
Neto,-4.25,-43.01;Colinas,-6.03,-44.25;Conceição do 
Lago-Açu,-3.85,-44.89;Coroatá,-4.13,-44.12;Cururupu,-1.81,-44.86;Davinópolis,-5.55,-47.42;Dom Pedro,-5.04,-44.44;Duque 
Bacelar,-4.15,-42.95;Esperantinópolis,-4.88,-44.69;Estreito,-6.56,-47.44;Feira Nova do Maranhão,-6.97,-46.68;Fernando 
Falcão,-6.16,-44.90;Formosa da Serra Negra,-6.44,-46.19;Fortaleza dos Nogueiras,-6.96,-46.17;Fortuna,-5.73,-44.16;Godofredo 
Viana,-1.40,-45.78;Gonçalves Dias,-5.15,-44.30;Governador Archer,-5.02,-44.28;Governador Edison 
Lobão,-5.75,-47.36;Governador Eugênio Barros,-5.32,-44.25;Governador Luiz Rocha,-5.48,-44.08;Governador Newton 
Bello,-3.43,-45.66;Governador Nunes Freire,-2.13,-45.88;Graça 
Aranha,-5.41,-44.34;Grajaú,-5.81,-46.15;Guimarães,-2.13,-44.60;Humberto de Campos,-2.60,-43.46;Icatu,-2.77,-44.05;Igarapé do
 Meio,-3.66,-45.21;Igarapé Grande,-4.66,-44.86;Imperatriz,-5.52,-47.48;Itaipava do Grajaú,-5.14,-45.79;Itapecuru 
Mirim,-3.40,-44.35;Itinga do Maranhão,-4.45,-47.52;Jatobá,-5.82,-44.22;Jenipapo dos Vieiras,-5.36,-45.64;João 
Lisboa,-5.44,-47.41;Joselândia,-4.99,-44.70;Junco do Maranhão,-1.84,-46.09;Lago da Pedra,-4.57,-45.13;Lago do 
Junco,-4.61,-45.05;Lago dos Rodrigues,-4.61,-44.98;Lago Verde,-3.95,-44.83;Lagoa do Mato,-6.05,-43.53;Lagoa Grande do 
Maranhão,-4.99,-45.38;Lajeado Novo,-6.19,-47.03;Lima Campos,-4.52,-44.46;Loreto,-7.08,-45.15;Luís 
Domingues,-1.27,-45.87;Magalhães de Almeida,-3.39,-42.21;Maracaçumé,-2.05,-45.96;Marajá do 
Sena,-4.63,-45.45;Maranhãozinho,-2.24,-45.85;Mata Roma,-3.62,-43.11;Matinha,-3.10,-45.03;Matões,-5.51,-43.20;Matões do 
Norte,-3.62,-44.55;Milagres do Maranhão,-3.57,-42.61;Mirador,-6.37,-44.37;Miranda do 
Norte,-3.56,-44.58;Mirinzal,-2.07,-44.78;Monção,-3.48,-45.25;Montes Altos,-5.83,-47.07;Morros,-2.85,-44.04;Nina 
Rodrigues,-3.47,-43.91;Nova Colinas,-7.12,-46.26;Nova Iorque,-6.73,-44.05;Nova Olinda do Maranhão,-2.84,-45.70;Olho d'Água 
das Cunhãs,-4.13,-45.12;Olinda Nova do Maranhão,-2.99,-44.99;Paço do 
Lumiar,-2.52,-44.10;Palmeirândia,-2.64,-44.89;Paraibano,-6.43,-43.98;Parnarama,-5.67,-43.10;Passagem 
Franca,-6.18,-43.78;Pastos Bons,-6.60,-44.07;Paulino Neves,-2.72,-42.53;Paulo 
Ramos,-4.44,-45.24;Pedreiras,-4.56,-44.60;Pedro do Rosário,-2.97,-45.35;Penalva,-3.28,-45.18;Peri 
Mirim,-2.58,-44.85;Peritoró,-4.37,-44.34;Pindaré-Mirim,-3.61,-45.34;Pinheiro,-2.52,-45.08;Pio 
XII,-3.89,-45.18;Pirapemas,-3.72,-44.22;Poção de Pedras,-4.75,-44.94;Porto Franco,-6.34,-47.40;Porto Rico do 
Maranhão,-1.86,-44.58;Presidente Dutra,-5.29,-44.49;Presidente Juscelino,-2.92,-44.07;Presidente 
Médici,-2.39,-45.82;Presidente Sarney,-2.59,-45.36;Presidente Vargas,-3.41,-44.02;Primeira 
Cruz,-2.51,-43.42;Raposa,-2.43,-44.10;Riachão,-7.36,-46.62;Ribamar 
Fiquene,-5.93,-47.39;Rosário,-2.93,-44.25;Sambaíba,-7.13,-45.35;Santa Filomena do Maranhão,-5.50,-44.56;Santa 
Helena,-2.24,-45.29;Santa Inês,-3.65,-45.38;Santa Luzia,-4.07,-45.69;Santa Luzia do Paruá,-2.51,-45.78;Santa Quitéria do 
Maranhão,-3.49,-42.57;Santa Rita,-3.14,-44.32;Santana do Maranhão,-3.11,-42.41;Santo Amaro do Maranhão,-2.50,-43.24;Santo 
Antônio dos Lopes,-4.87,-44.37;São Benedito do Rio Preto,-3.34,-43.53;São Bento,-2.70,-44.83;São Bernardo,-3.37,-42.42;São 
Domingos do Azeitão,-6.81,-44.65;São Domingos do Maranhão,-5.58,-44.38;São Félix de Balsas,-7.08,-44.81;São Francisco do 
Brejão,-5.13,-47.39;São Francisco do Maranhão,-6.25,-42.87;São João Batista,-2.95,-44.80;São João do Carú,-3.55,-46.25;São 
João do Paraíso,-6.46,-47.06;São João do Soter,-5.11,-43.82;São João dos Patos,-6.49,-43.70;São José de 
Ribamar,-2.55,-44.06;São José dos Basílios,-5.05,-44.58;São Luís,-2.54,-44.28,c;São Luís Gonzaga do 
Maranhão,-4.39,-44.67;São Mateus do Maranhão,-4.04,-44.47;São Pedro da Água Branca,-5.08,-48.43;São Pedro dos 
Crentes,-6.82,-46.53;São Raimundo das Mangabeiras,-7.02,-45.48;São Raimundo do Doca Bezerra,-5.11,-45.07;São 
Roberto,-5.02,-45.00;São Vicente Ferrer,-2.89,-44.87;Satubinha,-4.05,-45.25;Senador Alexandre Costa,-5.25,-44.05;Senador La 
Rocque,-5.45,-47.30;Serrano do Maranhão,-1.85,-45.12;Sítio Novo,-5.88,-46.70;Sucupira do Norte,-6.48,-44.19;Sucupira do 
Riachão,-6.41,-43.55;Tasso Fragoso,-8.47,-45.75;Timbiras,-4.26,-43.93;Timon,-5.10,-42.83;Trizidela do 
Vale,-4.54,-44.63;Tufilândia,-3.67,-45.62;Tuntum,-5.25,-44.64;Turiaçu,-1.66,-45.38;Turilândia,-2.22,-45.30;Tutóia,-2.76,-42.28;Urbano
 Santos,-3.21,-43.39;Vargem Grande,-3.54,-43.92;Viana,-3.20,-44.99;Vila Nova dos Martírios,-5.19,-48.13;Vitória do 
Mearim,-3.45,-44.86;Vitorino Freire,-4.28,-45.25;Zé Doca,-3.27,-45.66""",
    "MG": """Abadia dos Dourados,-18.48,-47.39;Abaeté,-19.16,-45.44;Abre 
Campo,-20.30,-42.47;Acaiaca,-20.36,-43.14;Açucena,-19.07,-42.54;Água Boa,-17.99,-42.38;Água 
Comprida,-20.06,-48.11;Aguanil,-20.94,-45.39;Águas Formosas,-17.08,-40.94;Águas 
Vermelhas,-15.74,-41.46;Aimorés,-19.50,-41.07;Aiuruoca,-21.97,-44.60;Alagoa,-22.17,-44.64;Albertina,-22.20,-46.61;Além 
Paraíba,-21.88,-42.72;Alfenas,-21.43,-45.95;Alfredo 
Vasconcelos,-21.15,-43.77;Almenara,-16.18,-40.69;Alpercata,-18.97,-41.97;Alpinópolis,-20.86,-46.39;Alterosa,-21.25,-46.14;Alto
 Caparaó,-20.43,-41.87;Alto Jequitibá,-20.42,-41.97;Alto Rio 
Doce,-21.03,-43.41;Alvarenga,-19.42,-41.73;Alvinópolis,-20.11,-43.05;Alvorada de Minas,-18.73,-43.36;Amparo do 
Serra,-20.51,-42.80;Andradas,-22.07,-46.57;Andrelândia,-21.74,-44.31;Angelândia,-17.73,-42.26;Antônio 
Carlos,-21.32,-43.75;Antônio Dias,-19.65,-42.87;Antônio Prado de 
Minas,-21.02,-42.11;Araçaí,-19.20,-44.25;Aracitaba,-21.34,-43.37;Araçuaí,-16.85,-42.06;Araguari,-18.65,-48.19;Arantina,-21.91,-44.26;Araponga,-20.67,-42.52;Araporã,-18.44,-49.18;Arapuá,-19.03,-46.15;Araújos,-19.94,-45.17;Araxá,-19.59,-46.94;Arceburgo,-21.36,-46.94;Arcos,-20.29,-45.54;Areado,-21.36,-46.14;Argirita,-21.61,-42.83;Aricanduva,-17.87,-42.55;Arinos,-15.92,-46.10;Astolfo
 Dutra,-21.32,-42.86;Ataléia,-18.04,-41.11;Augusto de 
Lima,-18.10,-44.27;Baependi,-21.96,-44.89;Baldim,-19.28,-43.96;Bambuí,-20.02,-45.98;Bandeira,-15.88,-40.56;Bandeira do 
Sul,-21.73,-46.38;Barão de Cocais,-19.94,-43.48;Barão de Monte Alto,-21.24,-42.24;Barbacena,-21.22,-43.77;Barra 
Longa,-20.29,-43.04;Barroso,-21.19,-43.97;Bela Vista de Minas,-19.83,-43.09;Belmiro Braga,-21.94,-43.41;Belo 
Horizonte,-19.91,-43.93,c;Belo Oriente,-19.22,-42.48;Belo 
Vale,-20.41,-44.03;Berilo,-16.96,-42.46;Berizal,-15.61,-41.74;Bertópolis,-17.06,-40.58;Betim,-19.97,-44.20;Bias 
Fortes,-21.60,-43.76;Bicas,-21.72,-43.06;Biquinhas,-18.78,-45.50;Boa Esperança,-21.09,-45.56;Bocaina de 
Minas,-22.17,-44.40;Bocaiúva,-17.11,-43.81;Bom Despacho,-19.74,-45.26;Bom Jardim de Minas,-21.95,-44.19;Bom Jesus da 
Penha,-21.01,-46.52;Bom Jesus do Amparo,-19.71,-43.48;Bom Jesus do Galho,-19.84,-42.32;Bom Repouso,-22.47,-46.14;Bom 
Sucesso,-21.03,-44.75;Bonfim,-20.33,-44.24;Bonfinópolis de Minas,-16.57,-45.98;Bonito de Minas,-15.32,-44.75;Borda da 
Mata,-22.27,-46.17;Botelhos,-21.64,-46.39;Botumirim,-16.87,-43.01;Brás Pires,-20.84,-43.24;Brasilândia de 
Minas,-17.00,-46.01;Brasília de 
Minas,-16.21,-44.43;Braúnas,-19.06,-42.71;Brazópolis,-22.47,-45.62;Brumadinho,-20.15,-44.20;Bueno 
Brandão,-22.44,-46.35;Buenópolis,-17.87,-44.18;Bugre,-19.42,-42.26;Buritis,-15.62,-46.42;Buritizeiro,-17.37,-44.96;Cabeceira
 Grande,-16.03,-47.09;Cabo Verde,-21.47,-46.39;Cachoeira da Prata,-19.52,-44.45;Cachoeira de Minas,-22.35,-45.78;Cachoeira 
de Pajeú,-15.97,-41.49;Cachoeira 
Dourada,-18.52,-49.50;Caetanópolis,-19.30,-44.42;Caeté,-19.88,-43.67;Caiana,-20.70,-41.93;Cajuri,-20.79,-42.79;Caldas,-21.92,-46.38;Camacho,-20.63,-45.16;Camanducaia,-22.75,-46.15;Cambuí,-22.61,-46.06;Cambuquira,-21.85,-45.29;Campanário,-18.24,-41.74;Campanha,-21.84,-45.40;Campestre,-21.71,-46.24;Campina
 Verde,-19.54,-49.49;Campo Azul,-16.50,-44.81;Campo Belo,-20.89,-45.27;Campo do Meio,-21.11,-45.83;Campo 
Florido,-19.76,-48.57;Campos Altos,-19.69,-46.17;Campos Gerais,-21.24,-45.76;Cana 
Verde,-21.02,-45.18;Canaã,-20.69,-42.62;Canápolis,-18.72,-49.20;Candeias,-20.77,-45.28;Cantagalo,-18.52,-42.62;Caparaó,-20.53,-41.91;Capela
 Nova,-20.92,-43.62;Capelinha,-17.69,-42.51;Capetinga,-20.62,-47.06;Capim 
Branco,-19.55,-44.13;Capinópolis,-18.69,-49.57;Capitão Andrade,-19.07,-41.86;Capitão 
Enéas,-16.33,-43.71;Capitólio,-20.62,-46.05;Caputira,-20.17,-42.27;Caraí,-17.19,-41.70;Caranaíba,-20.87,-43.74;Carandaí,-20.96,-43.81;Carangola,-20.73,-42.03;Caratinga,-19.79,-42.13;Carbonita,-17.53,-43.01;Careaçu,-22.04,-45.70;Carlos
 Chagas,-17.70,-40.77;Carmésia,-19.09,-43.14;Carmo da Cachoeira,-21.46,-45.22;Carmo da Mata,-20.56,-44.87;Carmo de 
Minas,-22.12,-45.13;Carmo do Cajuru,-20.19,-44.77;Carmo do Paranaíba,-18.99,-46.32;Carmo do Rio 
Claro,-20.97,-46.11;Carmópolis de 
Minas,-20.54,-44.63;Carneirinho,-19.70,-50.69;Carrancas,-21.49,-44.64;Carvalhópolis,-21.77,-45.84;Carvalhos,-22.00,-44.46;Casa
 Grande,-20.79,-43.93;Cascalho Rico,-18.58,-47.87;Cássia,-20.58,-46.92;Cataguases,-21.39,-42.69;Catas 
Altas,-20.07,-43.41;Catas Altas da 
Noruega,-20.69,-43.49;Catuji,-17.30,-41.53;Catuti,-15.36,-42.96;Caxambu,-21.98,-44.93;Cedro do Abaeté,-19.15,-45.71;Central 
de Minas,-18.76,-41.31;Centralina,-18.59,-49.20;Chácara,-21.67,-43.22;Chalé,-20.05,-41.69;Chapada do 
Norte,-17.09,-42.54;Chapada Gaúcha,-15.30,-45.61;Chiador,-22.00,-43.06;Cipotânea,-20.90,-43.36;Claraval,-20.40,-47.28;Claro 
dos Poções,-17.08,-44.21;Cláudio,-20.44,-44.77;Coimbra,-20.85,-42.80;Coluna,-18.23,-42.84;Comendador 
Gomes,-19.70,-49.08;Comercinho,-16.30,-41.79;Conceição da Aparecida,-21.10,-46.20;Conceição da Barra de 
Minas,-21.13,-44.47;Conceição das Alagoas,-19.92,-48.38;Conceição das Pedras,-22.16,-45.46;Conceição de 
Ipanema,-19.93,-41.69;Conceição do Mato Dentro,-19.03,-43.42;Conceição do Pará,-19.75,-44.89;Conceição do Rio 
Verde,-21.88,-45.09;Conceição dos Ouros,-22.41,-45.80;Cônego 
Marinho,-15.29,-44.42;Confins,-19.63,-43.99;Congonhal,-22.15,-46.04;Congonhas,-20.50,-43.85;Congonhas do 
Norte,-18.80,-43.68;Conquista,-19.93,-47.55;Conselheiro Lafaiete,-20.66,-43.78;Conselheiro 
Pena,-19.18,-41.47;Consolação,-22.55,-45.93;Contagem,-19.93,-44.05;Coqueiral,-21.19,-45.44;Coração de 
Jesus,-16.68,-44.36;Cordisburgo,-19.12,-44.32;Cordislândia,-21.79,-45.70;Corinto,-18.37,-44.45;Coroaci,-18.62,-42.28;Coromandel,-18.47,-47.19;Coronel
 Fabriciano,-19.52,-42.63;Coronel Murta,-16.61,-42.18;Coronel Pacheco,-21.59,-43.26;Coronel Xavier 
Chaves,-21.03,-44.22;Córrego Danta,-19.82,-45.90;Córrego do Bom Jesus,-22.63,-46.02;Córrego Fundo,-20.45,-45.56;Córrego 
Novo,-19.84,-42.40;Couto de Magalhães de 
Minas,-18.07,-43.46;Crisólita,-17.24,-40.92;Cristais,-20.87,-45.52;Cristália,-16.72,-42.86;Cristiano 
Otoni,-20.83,-43.82;Cristina,-22.21,-45.27;Crucilândia,-20.39,-44.33;Cruzeiro da 
Fortaleza,-18.94,-46.67;Cruzília,-21.84,-44.81;Cuparaque,-18.96,-41.10;Curral de 
Dentro,-15.93,-41.86;Curvelo,-18.75,-44.43;Datas,-18.45,-43.66;Delfim 
Moreira,-22.50,-45.28;Delfinópolis,-20.35,-46.85;Delta,-19.97,-47.78;Descoberto,-21.46,-42.96;Desterro de Entre 
Rios,-20.66,-44.33;Desterro do Melo,-21.14,-43.52;Diamantina,-18.24,-43.60;Diogo de 
Vasconcelos,-20.49,-43.20;Dionísio,-19.84,-42.77;Divinésia,-20.99,-43.00;Divino,-20.61,-42.14;Divino das 
Laranjeiras,-18.78,-41.48;Divinolândia de Minas,-18.80,-42.61;Divinópolis,-20.14,-44.89;Divisa Alegre,-15.72,-41.35;Divisa 
Nova,-21.51,-46.19;Divisópolis,-15.73,-41.00;Dom Bosco,-16.65,-46.26;Dom Cavati,-19.37,-42.11;Dom Joaquim,-18.96,-43.25;Dom 
Silvério,-20.16,-42.96;Dom Viçoso,-22.25,-45.16;Dona Eusébia,-21.32,-42.81;Dores de Campos,-21.11,-44.02;Dores de 
Guanhães,-19.05,-42.93;Dores do Indaiá,-19.46,-45.59;Dores do 
Turvo,-20.98,-43.18;Doresópolis,-20.29,-45.90;Douradoquara,-18.43,-47.60;Durandé,-20.21,-41.80;Elói 
Mendes,-21.61,-45.57;Engenheiro Caldas,-19.21,-42.05;Engenheiro Navarro,-17.28,-43.95;Entre Folhas,-19.62,-42.23;Entre Rios 
de Minas,-20.67,-44.07;Ervália,-20.84,-42.65;Esmeraldas,-19.76,-44.31;Espera 
Feliz,-20.65,-41.91;Espinosa,-14.92,-42.81;Espírito Santo do Dourado,-22.05,-45.95;Estiva,-22.46,-46.02;Estrela 
Dalva,-21.74,-42.46;Estrela do Indaiá,-19.52,-45.79;Estrela do Sul,-18.74,-47.70;Eugenópolis,-21.10,-42.19;Ewbank da 
Câmara,-21.55,-43.51;Extrema,-22.85,-46.32;Fama,-21.41,-45.83;Faria Lemos,-20.81,-42.02;Felício dos 
Santos,-18.08,-43.24;Felisburgo,-16.63,-40.76;Felixlândia,-18.75,-44.90;Fernandes 
Tourinho,-19.15,-42.08;Ferros,-19.23,-43.02;Fervedouro,-20.73,-42.28;Florestal,-19.89,-44.43;Formiga,-20.46,-45.43;Formoso,-14.94,-46.24;Fortaleza
 de Minas,-20.85,-46.71;Fortuna de Minas,-19.56,-44.45;Francisco Badaró,-16.99,-42.36;Francisco 
Dumont,-17.31,-44.23;Francisco Sá,-16.48,-43.49;Franciscópolis,-17.96,-42.01;Frei Gaspar,-18.07,-41.43;Frei 
Inocêncio,-18.56,-41.91;Frei Lagonegro,-18.18,-42.76;Fronteira,-20.27,-49.20;Fronteira dos Vales,-16.89,-40.92;Fruta de 
Leite,-16.12,-42.53;Frutal,-20.03,-48.94;Funilândia,-19.37,-44.06;Galiléia,-19.00,-41.54;Gameleiras,-15.08,-43.12;Glaucilândia,-16.85,-43.69;Goiabeira,-18.98,-41.22;Goianá,-21.54,-43.20;Gonçalves,-22.65,-45.86;Gonzaga,-18.82,-42.48;Gouveia,-18.45,-43.74;Governador
 Valadares,-18.85,-41.96;Grão 
Mogol,-16.57,-42.89;Grupiara,-18.50,-47.73;Guanhães,-18.77,-42.93;Guapé,-20.76,-45.92;Guaraciaba,-20.57,-43.01;Guaraciama,-17.01,-43.67;Guaranésia,-21.30,-46.80;Guarani,-21.36,-43.03;Guarará,-21.73,-43.03;Guarda-Mor,-17.77,-47.10;Guaxupé,-21.30,-46.71;Guidoval,-21.16,-42.79;Guimarânia,-18.84,-46.79;Guiricema,-21.01,-42.72;Gurinhatã,-19.21,-49.79;Heliodora,-22.06,-45.55;Iapu,-19.44,-42.21;Ibertioga,-21.43,-43.96;Ibiá,-19.47,-46.55;Ibiaí,-16.86,-44.90;Ibiracatu,-15.66,-44.17;Ibiraci,-20.46,-47.12;Ibirité,-20.03,-44.06;Ibitiúra
 de Minas,-22.06,-46.44;Ibituruna,-21.15,-44.75;Icaraí de 
Minas,-16.21,-44.90;Igarapé,-20.07,-44.30;Igaratinga,-19.95,-44.71;Iguatama,-20.18,-45.71;Ijaci,-21.17,-44.92;Ilicínea,-20.94,-45.83;Imbé
 de 
Minas,-19.60,-41.97;Inconfidentes,-22.31,-46.33;Indaiabira,-15.49,-42.20;Indianópolis,-19.03,-47.92;Ingaí,-21.40,-44.92;Inhapim,-19.55,-42.11;Inhaúma,-19.49,-44.39;Inimutaba,-18.73,-44.36;Ipaba,-19.42,-42.41;Ipanema,-19.80,-41.72;Ipatinga,-19.47,-42.55;Ipiaçu,-18.69,-49.94;Ipuiúna,-22.10,-46.19;Iraí
 de 
Minas,-18.98,-47.46;Itabira,-19.62,-43.23;Itabirinha,-18.57,-41.23;Itabirito,-20.25,-43.80;Itacambira,-17.06,-43.31;Itacarambi,-15.09,-44.09;Itaguara,-20.39,-44.49;Itaipé,-17.40,-41.67;Itajubá,-22.42,-45.46;Itamarandiba,-17.86,-42.86;Itamarati
 de Minas,-21.42,-42.81;Itambacuri,-18.04,-41.68;Itambé do Mato 
Dentro,-19.42,-43.32;Itamogi,-21.08,-47.05;Itamonte,-22.29,-44.87;Itanhandu,-22.29,-44.94;Itanhomi,-19.17,-41.86;Itaobim,-16.56,-41.50;Itapagipe,-19.91,-49.38;Itapecerica,-20.47,-45.13;Itapeva,-22.77,-46.22;Itatiaiuçu,-20.20,-44.42;Itaú
 de 
Minas,-20.74,-46.75;Itaúna,-20.08,-44.58;Itaverava,-20.68,-43.61;Itinga,-16.61,-41.77;Itueta,-19.40,-41.17;Ituiutaba,-18.98,-49.46;Itumirim,-21.32,-44.87;Iturama,-19.73,-50.20;Itutinga,-21.30,-44.66;Jaboticatubas,-19.51,-43.74;Jacinto,-16.14,-40.30;Jacuí,-21.01,-46.74;Jacutinga,-22.29,-46.62;Jaguaraçu,-19.65,-42.75;Jaíba,-15.34,-43.67;Jampruca,-18.46,-41.81;Janaúba,-15.80,-43.31;Januária,-15.48,-44.36;Japaraíba,-20.14,-45.50;Japonvar,-15.99,-44.28;Jeceaba,-20.53,-43.99;Jenipapo
 de 
Minas,-17.08,-42.26;Jequeri,-20.45,-42.67;Jequitaí,-17.23,-44.44;Jequitibá,-19.23,-44.03;Jequitinhonha,-16.44,-41.01;Jesuânia,-21.99,-45.29;Joaíma,-16.65,-41.02;Joanésia,-19.17,-42.68;João
 Monlevade,-19.81,-43.17;João Pinheiro,-17.74,-46.17;Joaquim Felício,-17.76,-44.16;Jordânia,-15.90,-40.18;José Gonçalves de 
Minas,-16.91,-42.60;José Raydan,-18.22,-42.49;Josenópolis,-16.54,-42.52;Juatuba,-19.94,-44.35;Juiz de 
Fora,-21.76,-43.34;Juramento,-16.85,-43.59;Juruaia,-21.25,-46.57;Juvenília,-14.27,-44.16;Ladainha,-17.63,-41.75;Lagamar,-18.18,-46.81;Lagoa
 da Prata,-20.02,-45.54;Lagoa dos Patos,-16.98,-44.58;Lagoa Dourada,-20.91,-44.08;Lagoa Formosa,-18.77,-46.40;Lagoa 
Grande,-17.83,-46.52;Lagoa 
Santa,-19.64,-43.89;Lajinha,-20.15,-41.62;Lambari,-21.97,-45.35;Lamim,-20.79,-43.47;Laranjal,-21.37,-42.47;Lassance,-17.89,-44.57;Lavras,-21.25,-45.00;Leandro
 Ferreira,-19.72,-45.03;Leme do Prado,-17.08,-42.69;Leopoldina,-21.53,-42.64;Liberdade,-22.03,-44.32;Lima 
Duarte,-21.84,-43.79;Limeira do 
Oeste,-19.55,-50.58;Lontra,-15.90,-44.31;Luisburgo,-20.45,-42.10;Luislândia,-16.11,-44.59;Luminárias,-21.51,-44.90;Luz,-19.79,-45.68;Machacalis,-17.07,-40.72;Machado,-21.68,-45.92;Madre
 de Deus de 
Minas,-21.48,-44.33;Malacacheta,-17.85,-42.08;Mamonas,-15.05,-42.95;Manga,-14.75,-43.94;Manhuaçu,-20.26,-42.03;Manhumirim,-20.36,-41.96;Mantena,-18.78,-40.99;Mar
 de Espanha,-21.87,-43.01;Maravilhas,-19.51,-44.68;Maria da 
Fé,-22.30,-45.38;Mariana,-20.38,-43.41;Marilac,-18.51,-42.08;Mário Campos,-20.06,-44.19;Maripá de 
Minas,-21.70,-42.95;Marliéria,-19.71,-42.73;Marmelópolis,-22.45,-45.16;Martinho Campos,-19.33,-45.24;Martins 
Soares,-20.25,-41.88;Mata Verde,-15.69,-40.74;Materlândia,-18.47,-43.06;Mateus Leme,-19.98,-44.43;Mathias 
Lobato,-18.59,-41.92;Matias Barbosa,-21.87,-43.31;Matias Cardoso,-14.86,-43.91;Matipó,-20.29,-42.34;Mato 
Verde,-15.39,-42.86;Matozinhos,-19.55,-44.09;Matutina,-19.22,-45.97;Medeiros,-19.99,-46.22;Medina,-16.22,-41.47;Mendes 
Pimentel,-18.66,-41.41;Mercês,-21.20,-43.33;Mesquita,-19.22,-42.61;Minas 
Novas,-17.22,-42.59;Minduri,-21.68,-44.61;Mirabela,-16.26,-44.16;Miradouro,-20.89,-42.35;Miraí,-21.20,-42.61;Miravânia,-14.73,-44.41;Moeda,-20.34,-44.05;Moema,-19.84,-45.41;Monjolos,-18.32,-44.12;Monsenhor
 Paulo,-21.76,-45.54;Montalvânia,-14.42,-44.37;Monte Alegre de Minas,-18.87,-48.88;Monte Azul,-15.15,-42.87;Monte 
Belo,-21.33,-46.36;Monte Carmelo,-18.73,-47.49;Monte Formoso,-16.87,-41.25;Monte Santo de Minas,-21.19,-46.98;Monte 
Sião,-22.43,-46.57;Montes Claros,-16.73,-43.86;Montezuma,-15.17,-42.49;Morada Nova de Minas,-18.60,-45.36;Morro da 
Garça,-18.54,-44.60;Morro do 
Pilar,-19.22,-43.38;Munhoz,-22.61,-46.36;Muriaé,-21.13,-42.37;Mutum,-19.81,-41.44;Muzambinho,-21.37,-46.52;Nacip 
Raydan,-18.45,-42.25;Nanuque,-17.85,-40.35;Naque,-19.23,-42.33;Natalândia,-16.50,-46.49;Natércia,-22.12,-45.51;Nazareno,-21.22,-44.61;Nepomuceno,-21.23,-45.23;Ninheira,-15.31,-41.76;Nova
 Belém,-18.49,-41.11;Nova Era,-19.76,-43.03;Nova Lima,-19.98,-43.85;Nova Módica,-18.44,-41.50;Nova Ponte,-19.15,-47.68;Nova 
Porteirinha,-15.80,-43.29;Nova Resende,-21.13,-46.42;Nova Serrana,-19.87,-44.98;Nova União,-19.69,-43.58;Novo 
Cruzeiro,-17.47,-41.88;Novo Oriente de Minas,-17.41,-41.22;Novorizonte,-16.02,-42.40;Olaria,-21.86,-43.94;Olhos 
d'Água,-17.40,-43.57;Olímpio Noronha,-22.07,-45.27;Oliveira,-20.70,-44.83;Oliveira Fortes,-21.34,-43.45;Onça de 
Pitangui,-19.73,-44.81;Oratórios,-20.43,-42.80;Orizânia,-20.51,-42.20;Ouro Branco,-20.53,-43.70;Ouro Fino,-22.28,-46.37;Ouro
 Preto,-20.38,-43.51;Ouro Verde de Minas,-18.07,-41.27;Padre Carvalho,-16.36,-42.51;Padre Paraíso,-17.08,-41.48;Pai 
Pedro,-15.53,-43.07;Paineiras,-18.90,-45.53;Pains,-20.37,-45.66;Paiva,-21.29,-43.41;Palma,-21.37,-42.31;Palmópolis,-16.74,-40.43;Papagaios,-19.44,-44.75;Pará
 de 
Minas,-19.85,-44.61;Paracatu,-17.23,-46.87;Paraguaçu,-21.55,-45.74;Paraisópolis,-22.55,-45.78;Paraopeba,-19.27,-44.40;Passa 
Quatro,-22.39,-44.97;Passa 
Tempo,-20.65,-44.49;Passa-Vinte,-22.21,-44.23;Passabém,-19.35,-43.14;Passos,-20.72,-46.61;Patis,-16.08,-44.08;Patos de 
Minas,-18.57,-46.50;Patrocínio,-18.94,-46.99;Patrocínio do Muriaé,-21.15,-42.21;Paula 
Cândido,-20.88,-42.98;Paulistas,-18.43,-42.86;Pavão,-17.43,-41.00;Peçanha,-18.54,-42.56;Pedra Azul,-16.01,-41.29;Pedra 
Bonita,-20.52,-42.33;Pedra do Anta,-20.60,-42.71;Pedra do Indaiá,-20.26,-45.21;Pedra 
Dourada,-20.83,-42.15;Pedralva,-22.24,-45.47;Pedras de Maria da Cruz,-15.60,-44.39;Pedrinópolis,-19.22,-47.46;Pedro 
Leopoldo,-19.63,-44.04;Pedro 
Teixeira,-21.71,-43.74;Pequeri,-21.83,-43.11;Pequi,-19.63,-44.66;Perdigão,-19.94,-45.08;Perdizes,-19.34,-47.30;Perdões,-21.09,-45.09;Periquito,-19.16,-42.23;Pescador,-18.36,-41.60;Piau,-21.51,-43.31;Piedade
 de Caratinga,-19.76,-42.08;Piedade de Ponte Nova,-20.24,-42.74;Piedade do Rio Grande,-21.47,-44.19;Piedade dos 
Gerais,-20.47,-44.22;Pimenta,-20.48,-45.80;Pingo-d'Água,-19.73,-42.41;Pintópolis,-16.06,-45.14;Piracema,-20.51,-44.48;Pirajuba,-19.91,-48.70;Piranga,-20.68,-43.30;Piranguçu,-22.52,-45.49;Piranguinho,-22.39,-45.53;Pirapetinga,-21.66,-42.34;Pirapora,-17.34,-44.93;Piraúba,-21.28,-43.02;Pitangui,-19.67,-44.90;Piumhi,-20.48,-45.96;Planura,-20.14,-48.70;Poço
 Fundo,-21.78,-45.97;Poços de Caldas,-21.78,-46.57;Pocrane,-19.62,-41.63;Pompéu,-19.23,-45.01;Ponte Nova,-20.41,-42.90;Ponto
 Chique,-16.63,-45.06;Ponto dos Volantes,-16.75,-41.50;Porteirinha,-15.74,-43.03;Porto 
Firme,-20.66,-43.08;Poté,-17.81,-41.79;Pouso Alegre,-22.23,-45.94;Pouso 
Alto,-22.20,-44.97;Prados,-21.06,-44.08;Prata,-19.31,-48.93;Pratápolis,-20.74,-46.86;Pratinha,-19.74,-46.38;Presidente 
Bernardes,-20.77,-43.19;Presidente Juscelino,-18.64,-44.06;Presidente Kubitschek,-18.62,-43.56;Presidente 
Olegário,-18.41,-46.42;Prudente de Morais,-19.47,-44.16;Quartel 
Geral,-19.27,-45.56;Queluzito,-20.74,-43.89;Raposos,-19.96,-43.81;Raul 
Soares,-20.11,-42.45;Recreio,-21.53,-42.47;Reduto,-20.24,-41.98;Resende 
Costa,-20.92,-44.24;Resplendor,-19.32,-41.25;Ressaquinha,-21.06,-43.76;Riachinho,-16.23,-45.99;Riacho dos 
Machados,-16.01,-43.05;Ribeirão das Neves,-19.76,-44.08;Ribeirão Vermelho,-21.19,-45.06;Rio Acima,-20.09,-43.79;Rio 
Casca,-20.23,-42.65;Rio do Prado,-16.61,-40.57;Rio Doce,-20.24,-42.90;Rio Espera,-20.86,-43.47;Rio Manso,-20.27,-44.31;Rio 
Novo,-21.46,-43.12;Rio Paranaíba,-19.19,-46.25;Rio Pardo de Minas,-15.62,-42.54;Rio Piracicaba,-19.93,-43.18;Rio 
Pomba,-21.27,-43.17;Rio Preto,-22.09,-43.83;Rio Vermelho,-18.29,-43.00;Ritápolis,-21.03,-44.32;Rochedo de 
Minas,-21.63,-43.02;Rodeiro,-21.20,-42.86;Romaria,-18.88,-47.58;Rosário da 
Limeira,-20.98,-42.51;Rubelita,-16.41,-42.26;Rubim,-16.38,-40.54;Sabará,-19.88,-43.83;Sabinópolis,-18.67,-43.08;Sacramento,-19.86,-47.45;Salinas,-16.18,-42.30;Salto
 da Divisa,-16.01,-39.94;Santa Bárbara,-19.96,-43.41;Santa Bárbara do Leste,-19.98,-42.15;Santa Bárbara do Monte 
Verde,-21.96,-43.70;Santa Bárbara do Tugúrio,-21.24,-43.56;Santa Cruz de Minas,-21.12,-44.22;Santa Cruz de 
Salinas,-16.10,-41.74;Santa Cruz do Escalvado,-20.24,-42.82;Santa Efigênia de Minas,-18.82,-42.44;Santa Fé de 
Minas,-16.69,-45.41;Santa Helena de Minas,-16.97,-40.67;Santa Juliana,-19.31,-47.53;Santa Luzia,-19.75,-43.85;Santa 
Margarida,-20.38,-42.25;Santa Maria de Itabira,-19.44,-43.11;Santa Maria do Salto,-16.25,-40.15;Santa Maria do 
Suaçuí,-18.19,-42.41;Santa Rita de Caldas,-22.03,-46.34;Santa Rita de Ibitipoca,-21.57,-43.92;Santa Rita de 
Jacutinga,-22.15,-44.10;Santa Rita de Minas,-19.88,-42.14;Santa Rita do Itueto,-19.36,-41.38;Santa Rita do 
Sapucaí,-22.25,-45.70;Santa Rosa da Serra,-19.52,-45.96;Santa Vitória,-18.84,-50.12;Santana da Vargem,-21.24,-45.50;Santana 
de Cataguases,-21.29,-42.55;Santana de Pirapama,-19.00,-44.04;Santana do Deserto,-21.95,-43.16;Santana do 
Garambéu,-21.60,-44.10;Santana do Jacaré,-20.90,-45.13;Santana do Manhuaçu,-20.10,-41.93;Santana do 
Paraíso,-19.37,-42.54;Santana do Riacho,-19.17,-43.72;Santana dos Montes,-20.79,-43.69;Santo Antônio do 
Amparo,-20.94,-44.92;Santo Antônio do Aventureiro,-21.76,-42.81;Santo Antônio do Grama,-20.32,-42.60;Santo Antônio do 
Itambé,-18.46,-43.30;Santo Antônio do Jacinto,-16.53,-40.18;Santo Antônio do Monte,-20.09,-45.29;Santo Antônio do 
Retiro,-15.34,-42.62;Santo Antônio do Rio Abaixo,-19.24,-43.26;Santo Hipólito,-18.30,-44.22;Santos Dumont,-21.46,-43.55;São 
Bento Abade,-21.58,-45.07;São Brás do Suaçuí,-20.62,-43.95;São Domingos das Dores,-19.52,-42.01;São Domingos do 
Prata,-19.87,-42.97;São Félix de Minas,-18.60,-41.49;São Francisco,-15.95,-44.86;São Francisco de Paula,-20.70,-44.98;São 
Francisco de Sales,-19.86,-49.77;São Francisco do Glória,-20.79,-42.27;São Geraldo,-20.93,-42.84;São Geraldo da 
Piedade,-18.84,-42.29;São Geraldo do Baixio,-18.91,-41.36;São Gonçalo do Abaeté,-18.33,-45.83;São Gonçalo do 
Pará,-19.98,-44.86;São Gonçalo do Rio Abaixo,-19.82,-43.37;São Gonçalo do Rio Preto,-18.00,-43.39;São Gonçalo do 
Sapucaí,-21.89,-45.59;São Gotardo,-19.31,-46.05;São João Batista do Glória,-20.64,-46.51;São João da Lagoa,-16.85,-44.35;São
 João da Mata,-21.93,-45.93;São João da Ponte,-15.93,-44.01;São João das Missões,-14.89,-44.09;São João del 
Rei,-21.13,-44.25;São João do Manhuaçu,-20.39,-42.15;São João do Manteninha,-18.72,-41.16;São João do 
Oriente,-19.34,-42.16;São João do Pacuí,-16.54,-44.51;São João do Paraíso,-15.32,-42.02;São João 
Evangelista,-18.55,-42.77;São João Nepomuceno,-21.54,-43.01;São Joaquim de Bicas,-20.05,-44.27;São José da 
Barra,-20.72,-46.31;São José da Lapa,-19.70,-43.96;São José da Safira,-18.32,-42.14;São José da Varginha,-19.70,-44.56;São 
José do Alegre,-22.32,-45.53;São José do Divino,-18.48,-41.39;São José do Goiabal,-19.92,-42.70;São José do 
Jacuri,-18.28,-42.67;São José do Mantimento,-20.01,-41.75;São Lourenço,-22.12,-45.05;São Miguel do Anta,-20.71,-42.72;São 
Pedro da União,-21.13,-46.61;São Pedro do Suaçuí,-18.36,-42.60;São Pedro dos Ferros,-20.17,-42.53;São 
Romão,-16.36,-45.07;São Roque de Minas,-20.25,-46.36;São Sebastião da Bela Vista,-22.16,-45.75;São Sebastião da Vargem 
Alegre,-19.75,-43.37;São Sebastião do Anta,-19.51,-41.98;São Sebastião do Maranhão,-18.09,-42.57;São Sebastião do 
Oeste,-20.28,-45.01;São Sebastião do Paraíso,-20.92,-46.98;São Sebastião do Rio Preto,-19.30,-43.18;São Sebastião do Rio 
Verde,-22.22,-44.98;São Thomé das Letras,-21.72,-44.98;São Tiago,-20.91,-44.51;São Tomás de Aquino,-20.78,-47.10;São Vicente
 de 
Minas,-21.70,-44.44;Sapucaí-Mirim,-22.74,-45.74;Sardoá,-18.78,-42.36;Sarzedo,-20.04,-44.14;Sem-Peixe,-20.10,-42.85;Senador 
Amaral,-22.59,-46.18;Senador Cortes,-21.80,-42.94;Senador Firmino,-20.92,-43.09;Senador José Bento,-22.16,-46.18;Senador 
Modestino Gonçalves,-17.95,-43.22;Senhora de Oliveira,-20.80,-43.34;Senhora do Porto,-18.89,-43.08;Senhora dos 
Remédios,-21.04,-43.58;Sericita,-20.47,-42.48;Seritinga,-21.91,-44.52;Serra Azul de Minas,-18.36,-43.17;Serra da 
Saudade,-19.44,-45.80;Serra do Salitre,-19.11,-46.70;Serra dos Aimorés,-17.79,-40.25;Serrania,-21.54,-46.04;Serranópolis de 
Minas,-15.82,-42.87;Serranos,-21.89,-44.51;Serro,-18.60,-43.37;Sete 
Lagoas,-19.46,-44.24;Setubinha,-17.60,-42.16;Silveirânia,-21.16,-43.21;Silvianópolis,-22.03,-45.84;Simão 
Pereira,-21.96,-43.31;Simonésia,-20.13,-42.01;Sobrália,-19.23,-42.10;Soledade de 
Minas,-22.06,-45.05;Tabuleiro,-21.36,-43.24;Taiobeiras,-15.81,-42.23;Taparuba,-19.76,-41.61;Tapira,-19.92,-46.83;Tapiraí,-19.89,-46.02;Taquaraçu
 de Minas,-19.67,-43.69;Tarumirim,-19.28,-42.01;Teixeiras,-20.66,-42.86;Teófilo 
Otoni,-17.86,-41.51;Timóteo,-19.58,-42.65;Tiradentes,-21.11,-44.17;Tiros,-19.00,-45.96;Tocantins,-21.18,-43.01;Tocos do 
Moji,-22.37,-46.10;Toledo,-22.74,-46.37;Tombos,-20.91,-42.02;Três Corações,-21.69,-45.25;Três Marias,-18.20,-45.25;Três 
Pontas,-21.37,-45.51;Tumiritinga,-18.98,-41.65;Tupaciguara,-18.59,-48.70;Turmalina,-17.28,-42.73;Turvolândia,-21.87,-45.79;Ubá,-21.12,-42.94;Ubaí,-16.29,-44.78;Ubaporanga,-19.64,-42.11;Uberaba,-19.75,-47.94;Uberlândia,-18.91,-48.27;Umburatiba,-17.25,-40.58;Unaí,-16.36,-46.90;União
 de Minas,-19.53,-50.34;Uruana de Minas,-16.06,-46.24;Urucânia,-20.35,-42.74;Urucuia,-16.12,-45.74;Vargem 
Alegre,-19.60,-42.29;Vargem Bonita,-20.33,-46.37;Vargem Grande do Rio Pardo,-15.40,-42.31;Varginha,-21.56,-45.44;Varjão de 
Minas,-18.37,-46.03;Várzea da 
Palma,-17.59,-44.72;Varzelândia,-15.70,-44.03;Vazante,-17.98,-46.91;Verdelândia,-15.58,-43.61;Veredinha,-17.40,-42.73;Veríssimo,-19.67,-48.31;Vermelho
 Novo,-20.04,-42.27;Vespasiano,-19.69,-43.92;Viçosa,-20.76,-42.87;Vieiras,-20.87,-42.24;Virgem da 
Lapa,-16.81,-42.34;Virgínia,-22.33,-45.10;Virginópolis,-18.82,-42.70;Virgolândia,-18.47,-42.31;Visconde do Rio 
Branco,-21.01,-42.84;Volta Grande,-21.77,-42.54;Wenceslau Braz,-22.54,-45.36""",
    "MS": """Água 
Clara,-20.45,-52.88;Alcinópolis,-18.33,-53.70;Amambai,-23.11,-55.23;Anastácio,-20.48,-55.81;Anaurilândia,-22.19,-52.72;Angélica,-22.15,-53.77;Antônio
 João,-22.19,-55.95;Aparecida do Taboado,-20.09,-51.10;Aquidauana,-20.47,-55.79;Aral 
Moreira,-22.94,-55.63;Bandeirantes,-19.93,-54.36;Bataguassu,-21.72,-52.42;Batayporã,-22.29,-53.27;Bela 
Vista,-22.11,-56.53;Bodoquena,-20.54,-56.71;Bonito,-21.13,-56.48;Brasilândia,-21.25,-52.04;Caarapó,-22.64,-54.82;Camapuã,-19.53,-54.04;Campo
 Grande,-20.45,-54.63,c;Caracol,-22.01,-57.03;Cassilândia,-19.12,-51.73;Chapadão do 
Sul,-18.79,-52.63;Corguinho,-19.82,-54.83;Coronel Sapucaia,-23.27,-55.53;Corumbá,-19.01,-57.65;Costa 
Rica,-18.54,-53.13;Coxim,-18.50,-54.75;Deodápolis,-22.28,-54.17;Dois Irmãos do 
Buriti,-20.68,-55.29;Douradina,-22.04,-54.62;Dourados,-22.22,-54.81;Eldorado,-23.79,-54.28;Fátima do 
Sul,-22.38,-54.51;Figueirão,-18.68,-53.64;Glória de Dourados,-22.41,-54.23;Guia Lopes da 
Laguna,-21.46,-56.11;Iguatemi,-23.67,-54.56;Inocência,-19.73,-51.93;Itaporã,-22.08,-54.79;Itaquiraí,-23.48,-54.19;Ivinhema,-22.30,-53.82;Japorã,-23.89,-54.41;Jaraguari,-20.14,-54.40;Jardim,-21.48,-56.15;Jateí,-22.48,-54.31;Juti,-22.86,-54.61;Ladário,-19.01,-57.60;Laguna
 Carapã,-22.54,-55.15;Maracaju,-21.61,-55.17;Miranda,-20.24,-56.37;Mundo 
Novo,-23.94,-54.28;Naviraí,-23.06,-54.20;Nioaque,-21.14,-55.83;Nova Alvorada do Sul,-21.47,-54.38;Nova 
Andradina,-22.24,-53.34;Novo Horizonte do Sul,-22.67,-53.86;Paraíso das 
Águas,-19.02,-53.01;Paranaíba,-19.67,-51.19;Paranhos,-23.89,-55.43;Pedro Gomes,-18.10,-54.55;Ponta Porã,-22.53,-55.72;Porto 
Murtinho,-21.70,-57.88;Ribas do Rio Pardo,-20.44,-53.76;Rio Brilhante,-21.80,-54.54;Rio Negro,-19.45,-54.99;Rio Verde de 
Mato Grosso,-18.92,-54.84;Rochedo,-19.96,-54.88;Santa Rita do Pardo,-21.30,-52.83;São Gabriel do 
Oeste,-19.39,-54.55;Selvíria,-20.36,-51.42;Sete 
Quedas,-23.97,-55.04;Sidrolândia,-20.93,-54.97;Sonora,-17.57,-54.76;Tacuru,-23.64,-55.01;Taquarussu,-22.49,-53.35;Terenos,-20.44,-54.86;Três
 Lagoas,-20.78,-51.70;Vicentina,-22.41,-54.44""",
    "MT": """Acorizal,-15.19,-56.36;Água Boa,-14.05,-52.16;Alta Floresta,-9.87,-56.09;Alto Araguaia,-17.32,-53.22;Alto Boa 
Vista,-11.67,-51.39;Alto Garças,-16.95,-53.53;Alto Paraguai,-14.51,-56.48;Alto 
Taquari,-17.82,-53.28;Apiacás,-9.54,-57.46;Araguaiana,-15.73,-51.83;Araguainha,-16.86,-53.03;Araputanga,-15.46,-58.34;Arenápolis,-14.45,-56.84;Aripuanã,-10.17,-59.46;Barão
 de Melgaço,-16.21,-55.96;Barra do Bugres,-15.07,-57.19;Barra do Garças,-15.88,-52.26;Bom Jesus do 
Araguaia,-12.17,-51.50;Brasnorte,-12.15,-57.98;Cáceres,-16.08,-57.68;Campinápolis,-14.52,-52.89;Campo Novo do 
Parecis,-13.66,-57.89;Campo Verde,-15.54,-55.16;Campos de Júlio,-13.72,-59.29;Canabrava do 
Norte,-11.06,-51.82;Canarana,-13.55,-52.27;Carlinda,-9.95,-55.84;Castanheira,-11.13,-58.61;Chapada dos 
Guimarães,-15.46,-55.75;Cláudia,-11.51,-54.88;Cocalinho,-14.39,-51.00;Colíder,-10.81,-55.46;Colniza,-9.46,-59.23;Comodoro,-13.66,-59.78;Confresa,-10.64,-51.57;Conquista
 
D'Oeste,-14.54,-59.54;Cotriguaçu,-9.86,-58.42;Cuiabá,-15.60,-56.10,c;Curvelândia,-15.61,-57.91;Denise,-14.73,-57.06;Diamantino,-14.40,-56.44;Dom
 Aquino,-15.81,-54.92;Feliz Natal,-12.38,-54.92;Figueirópolis D'Oeste,-15.44,-58.74;Gaúcha do Norte,-13.24,-53.08;General 
Carneiro,-15.71,-52.76;Glória D'Oeste,-15.77,-58.31;Guarantã do 
Norte,-9.96,-54.91;Guiratinga,-16.35,-53.76;Indiavaí,-15.49,-58.58;Ipiranga do 
Norte,-12.24,-56.15;Itanhangá,-12.23,-56.65;Itaúba,-11.06,-55.28;Itiquira,-17.21,-54.14;Jaciara,-15.95,-54.97;Jangada,-15.23,-56.49;Jauru,-15.33,-58.87;Juara,-11.26,-57.52;Juína,-11.37,-58.75;Juruena,-10.32,-58.36;Juscimeira,-16.06,-54.89;Lambari
 D'Oeste,-15.32,-58.00;Lucas do Rio 
Verde,-13.06,-55.90;Luciara,-11.22,-50.67;Marcelândia,-11.05,-54.44;Matupá,-10.18,-54.95;Mirassol 
d'Oeste,-15.68,-58.10;Nobres,-14.72,-56.33;Nortelândia,-14.45,-56.79;Nossa Senhora do Livramento,-15.77,-56.34;Nova 
Bandeirantes,-9.85,-57.81;Nova Brasilândia,-14.96,-54.97;Nova Canaã do Norte,-10.56,-55.95;Nova Guarita,-10.31,-55.41;Nova 
Lacerda,-14.47,-59.60;Nova Marilândia,-14.36,-56.97;Nova Maringá,-13.01,-57.09;Nova Monte Verde,-10.00,-57.53;Nova 
Mutum,-13.84,-56.07;Nova Nazaré,-13.95,-51.80;Nova Olímpia,-14.79,-57.29;Nova Santa Helena,-10.87,-55.19;Nova 
Ubiratã,-12.98,-55.26;Nova Xavantina,-14.68,-52.35;Novo Horizonte do Norte,-11.41,-57.35;Novo Mundo,-9.96,-55.20;Novo Santo 
Antônio,-12.29,-50.97;Novo São Joaquim,-14.91,-53.02;Paranaíta,-9.66,-56.48;Paranatinga,-14.43,-54.05;Pedra 
Preta,-16.62,-54.47;Peixoto de Azevedo,-10.23,-54.98;Planalto da Serra,-14.65,-54.78;Poconé,-16.27,-56.63;Pontal do 
Araguaia,-15.93,-52.33;Ponte Branca,-16.76,-52.84;Pontes e Lacerda,-15.22,-59.34;Porto Alegre do Norte,-10.88,-51.64;Porto 
dos Gaúchos,-11.53,-57.41;Porto Esperidião,-15.86,-58.46;Porto Estrela,-15.32,-57.22;Poxoréu,-15.83,-54.42;Primavera do 
Leste,-15.54,-54.28;Querência,-12.61,-52.18;Reserva do Cabaçal,-15.07,-58.46;Ribeirão 
Cascalheira,-12.94,-51.82;Ribeirãozinho,-16.49,-52.69;Rio 
Branco,-15.25,-58.13;Rondolândia,-10.84,-61.47;Rondonópolis,-16.47,-54.64;Rosário Oeste,-14.83,-56.42;Salto do 
Céu,-15.13,-58.13;Santa Carmem,-11.91,-55.23;Santa Cruz do Xingu,-10.15,-52.40;Santa Rita do Trivelato,-13.81,-55.27;Santa 
Terezinha,-10.47,-50.51;Santo Afonso,-14.49,-57.01;Santo Antônio do Leste,-14.80,-53.61;Santo Antônio do 
Leverger,-15.86,-56.08;São Félix do Araguaia,-11.62,-50.67;São José do Povo,-16.45,-54.25;São José do Rio 
Claro,-13.44,-56.72;São José do Xingu,-10.80,-52.75;São José dos Quatro Marcos,-15.63,-58.18;São Pedro da 
Cipa,-16.01,-54.92;Sapezal,-12.99,-58.76;Serra Nova 
Dourada,-12.09,-51.40;Sinop,-11.86,-55.51;Sorriso,-12.54,-55.72;Tabaporã,-11.30,-56.83;Tangará da 
Serra,-14.62,-57.49;Tapurah,-12.70,-56.52;Terra Nova do 
Norte,-10.52,-55.23;Tesouro,-16.08,-53.56;Torixoréu,-16.20,-52.56;União do Sul,-11.53,-54.36;Vale de São 
Domingos,-15.29,-59.07;Várzea Grande,-15.65,-56.13;Vera,-12.30,-55.30;Vila Bela da Santíssima Trindade,-15.01,-59.95;Vila 
Rica,-10.01,-51.12;Boa Esperança do Norte,-13.51,-55.15""",
    "PA": """Abaetetuba,-1.72,-48.88;Abel Figueiredo,-4.95,-48.39;Acará,-1.95,-48.20;Afuá,-0.15,-50.39;Água Azul do 
Norte,-6.79,-50.48;Alenquer,-1.95,-54.74;Almeirim,-1.53,-52.58;Altamira,-3.20,-52.21;Anajás,-1.00,-49.94;Ananindeua,-1.36,-48.37;Anapu,-3.47,-51.20;Augusto
 Corrêa,-1.05,-46.61;Aurora do 
Pará,-2.15,-47.57;Aveiro,-3.61,-55.32;Bagre,-1.90,-50.20;Baião,-2.79,-49.67;Bannach,-7.35,-50.40;Barcarena,-1.51,-48.62;Belém,-1.46,-48.49,c;Belterra,-2.64,-54.94;Benevides,-1.36,-48.24;Bom
 Jesus do Tocantins,-5.04,-48.60;Bonito,-1.37,-47.31;Bragança,-1.06,-46.78;Brasil Novo,-3.30,-52.53;Brejo Grande do 
Araguaia,-5.70,-48.41;Breu Branco,-3.77,-49.57;Breves,-1.68,-50.48;Bujaru,-1.52,-48.04;Cachoeira do 
Arari,-1.01,-48.95;Cachoeira do Piriá,-1.76,-46.55;Cametá,-2.24,-49.50;Canaã dos 
Carajás,-6.50,-49.88;Capanema,-1.21,-47.18;Capitão 
Poço,-1.75,-47.06;Castanhal,-1.30,-47.92;Chaves,-0.16,-49.99;Colares,-0.94,-48.28;Conceição do 
Araguaia,-8.26,-49.27;Concórdia do Pará,-1.99,-47.94;Cumaru do 
Norte,-7.81,-50.77;Curionópolis,-6.10,-49.61;Curralinho,-1.81,-49.80;Curuá,-1.89,-55.12;Curuçá,-0.73,-47.85;Dom 
Eliseu,-4.20,-47.82;Eldorado do Carajás,-6.10,-49.36;Faro,-2.17,-56.74;Floresta do Araguaia,-7.55,-49.71;Garrafão do 
Norte,-1.93,-47.05;Goianésia do 
Pará,-3.84,-49.10;Gurupá,-1.41,-51.63;Igarapé-Açu,-1.13,-47.63;Igarapé-Miri,-1.98,-48.96;Inhangapi,-1.43,-47.91;Ipixuna do 
Pará,-2.56,-47.51;Irituia,-1.77,-47.45;Itaituba,-4.27,-55.99;Itupiranga,-5.13,-49.34;Jacareacanga,-6.21,-57.75;Jacundá,-4.45,-49.12;Juruti,-2.16,-56.09;Limoeiro
 do Ajuru,-1.90,-49.39;Mãe do Rio,-2.06,-47.56;Magalhães 
Barata,-0.80,-47.60;Marabá,-5.38,-49.13;Maracanã,-0.78,-47.45;Marapanim,-0.71,-47.70;Marituba,-1.36,-48.34;Medicilândia,-3.45,-52.89;Melgaço,-1.80,-50.71;Mocajuba,-2.58,-49.50;Moju,-1.89,-48.77;Mojuí
 dos Campos,-2.68,-54.64;Monte Alegre,-2.00,-54.07;Muaná,-1.54,-49.22;Nova Esperança do Piriá,-2.27,-46.97;Nova 
Ipixuna,-4.92,-49.08;Nova Timboteua,-1.21,-47.39;Novo Progresso,-7.14,-55.38;Novo 
Repartimento,-4.25,-49.95;Óbidos,-1.90,-55.52;Oeiras do 
Pará,-2.00,-49.86;Oriximiná,-1.76,-55.86;Ourém,-1.54,-47.11;Ourilândia do Norte,-6.75,-51.09;Pacajá,-3.84,-50.64;Palestina 
do Pará,-5.74,-48.32;Paragominas,-3.00,-47.35;Parauapebas,-6.07,-49.90;Pau 
d'Arco,-1.60,-46.93;Peixe-Boi,-1.19,-47.32;Piçarra,-6.44,-48.87;Placas,-3.87,-54.21;Ponta de 
Pedras,-1.40,-48.87;Portel,-1.94,-50.82;Porto de 
Moz,-1.75,-52.24;Prainha,-1.80,-53.48;Primavera,-0.95,-47.13;Quatipuru,-0.90,-47.01;Redenção,-8.03,-50.03;Rio 
Maria,-7.31,-50.04;Rondon do Pará,-4.78,-48.07;Rurópolis,-4.10,-54.91;Salinópolis,-0.63,-47.35;Salvaterra,-0.76,-48.51;Santa
 Bárbara do Pará,-1.19,-48.24;Santa Cruz do Arari,-0.66,-49.18;Santa Izabel do Pará,-1.30,-48.16;Santa Luzia do 
Pará,-1.52,-46.90;Santa Maria das Barreiras,-8.86,-49.72;Santa Maria do Pará,-1.35,-47.57;Santana do 
Araguaia,-9.33,-50.35;Santarém,-2.44,-54.70;Santarém Novo,-0.93,-47.39;Santo Antônio do Tauá,-1.15,-48.13;São Caetano de 
Odivelas,-0.75,-48.02;São Domingos do Araguaia,-5.54,-48.74;São Domingos do Capim,-1.69,-47.77;São Félix do 
Xingu,-6.64,-51.99;São Francisco do Pará,-1.17,-47.79;São Geraldo do Araguaia,-6.39,-48.56;São João da 
Ponta,-0.86,-47.92;São João de Pirabas,-0.78,-47.18;São João do Araguaia,-5.36,-48.79;São Miguel do Guamá,-1.61,-47.48;São 
Sebastião da Boa Vista,-1.72,-49.52;Sapucaia,-6.94,-49.68;Senador José 
Porfírio,-4.31,-51.58;Soure,-0.73,-48.50;Tailândia,-2.95,-48.95;Terra Alta,-1.03,-47.90;Terra 
Santa,-2.10,-56.49;Tomé-Açu,-2.41,-48.14;Tracuateua,-1.08,-46.90;Trairão,-4.57,-55.94;Tucumã,-6.75,-51.16;Tucuruí,-3.77,-49.68;Ulianópolis,-3.75,-47.49;Uruará,-3.72,-53.74;Vigia,-0.86,-48.14;Viseu,-1.19,-46.14;Vitória
 do Xingu,-2.88,-52.01;Xinguara,-7.10,-49.94""",
    "PB": """Água Branca,-7.51,-37.64;Aguiar,-7.09,-38.17;Alagoa Grande,-7.04,-35.62;Alagoa 
Nova,-7.05,-35.76;Alagoinha,-6.95,-35.53;Alcantil,-7.74,-36.05;Algodão de 
Jandaíra,-6.89,-36.01;Alhandra,-7.43,-34.91;Amparo,-7.56,-37.06;Aparecida,-6.78,-38.08;Araçagi,-6.84,-35.37;Arara,-6.83,-35.76;Araruna,-6.55,-35.75;Areia,-6.96,-35.70;Areia
 de Baraúnas,-7.12,-36.94;Areial,-7.05,-35.93;Aroeiras,-7.54,-35.71;Assunção,-7.07,-36.73;Baía da 
Traição,-6.69,-34.94;Bananeiras,-6.75,-35.62;Baraúna,-6.63,-36.26;Barra de Santa Rosa,-6.72,-36.07;Barra de 
Santana,-7.52,-35.99;Barra de São Miguel,-7.75,-36.32;Bayeux,-7.12,-34.93;Belém,-6.74,-35.52;Belém do Brejo do 
Cruz,-6.19,-37.53;Bernardino Batista,-6.45,-38.55;Boa Ventura,-7.41,-38.21;Boa Vista,-7.26,-36.24;Bom Jesus,-6.82,-38.65;Bom
 Sucesso,-6.44,-37.92;Bonito de Santa Fé,-7.31,-38.51;Boqueirão,-7.49,-36.13;Borborema,-6.80,-35.62;Brejo do 
Cruz,-6.34,-37.49;Brejo dos Santos,-6.37,-37.83;Caaporã,-7.51,-34.91;Cabaceiras,-7.49,-36.29;Cabedelo,-6.99,-34.83;Cachoeira
 dos Índios,-6.91,-38.68;Cacimba de Areia,-7.12,-37.16;Cacimba de 
Dentro,-6.64,-35.78;Cacimbas,-7.21,-37.06;Caiçara,-6.62,-35.46;Cajazeiras,-6.88,-38.56;Cajazeirinhas,-6.96,-37.80;Caldas 
Brandão,-7.10,-35.33;Camalaú,-7.89,-36.82;Campina 
Grande,-7.22,-35.87;Capim,-6.92,-35.17;Caraúbas,-7.72,-36.49;Carrapateira,-7.03,-38.34;Casserengue,-6.78,-35.82;Catingueira,-7.12,-37.61;Catolé
 do 
Rocha,-6.34,-37.75;Caturité,-7.42,-36.03;Conceição,-7.55,-38.50;Condado,-6.90,-37.61;Conde,-7.26,-34.90;Congo,-7.79,-36.66;Coremas,-7.01,-37.93;Coxixola,-7.62,-36.61;Cruz
 do Espírito Santo,-7.14,-35.09;Cubati,-6.87,-36.36;Cuité,-6.48,-36.15;Cuité de 
Mamanguape,-6.91,-35.25;Cuitegi,-6.89,-35.52;Curral de Cima,-6.72,-35.26;Curral 
Velho,-7.53,-38.20;Damião,-6.63,-35.91;Desterro,-7.29,-37.09;Diamante,-7.42,-38.26;Dona Inês,-6.62,-35.62;Duas 
Estradas,-6.68,-35.42;Emas,-7.10,-37.72;Esperança,-7.02,-35.86;Fagundes,-7.34,-35.79;Frei Martinho,-6.40,-36.45;Gado 
Bravo,-7.58,-35.79;Guarabira,-6.85,-35.48;Gurinhém,-7.12,-35.42;Gurjão,-7.25,-36.49;Ibiara,-7.48,-38.41;Igaracy,-7.17,-38.15;Imaculada,-7.39,-37.51;Ingá,-7.28,-35.60;Itabaiana,-7.33,-35.33;Itaporanga,-7.30,-38.15;Itapororoca,-6.82,-35.24;Itatuba,-7.38,-35.64;Jacaraú,-6.61,-35.29;Jericó,-6.55,-37.80;João
 Pessoa,-7.12,-34.86,c;Joca Claudino,-6.48,-38.48;Juarez Távora,-7.17,-35.57;Juazeirinho,-7.06,-36.58;Junco do 
Seridó,-6.99,-36.72;Juripiranga,-7.36,-35.23;Juru,-7.53,-37.81;Lagoa,-6.59,-37.91;Lagoa de Dentro,-6.67,-35.37;Lagoa 
Seca,-7.16,-35.85;Lastro,-6.51,-38.17;Livramento,-7.37,-36.95;Logradouro,-6.61,-35.44;Lucena,-6.90,-34.87;Mãe 
d'Água,-7.25,-37.43;Malta,-6.90,-37.52;Mamanguape,-6.83,-35.12;Manaíra,-7.70,-38.15;Marcação,-6.77,-35.01;Mari,-7.06,-35.32;Marizópolis,-6.83,-38.35;Massaranduba,-7.19,-35.78;Mataraca,-6.60,-35.05;Matinhas,-7.12,-35.77;Mato
 Grosso,-6.54,-37.73;Maturéia,-7.26,-37.35;Mogeiro,-7.29,-35.48;Montadas,-7.09,-35.96;Monte 
Horebe,-7.20,-38.58;Monteiro,-7.88,-37.12;Mulungu,-7.03,-35.46;Natuba,-7.64,-35.56;Nazarezinho,-6.91,-38.32;Nova 
Floresta,-6.45,-36.21;Nova Olinda,-7.47,-38.04;Nova Palmeira,-6.67,-36.42;Olho 
d'Água,-7.22,-37.74;Olivedos,-6.98,-36.24;Ouro 
Velho,-7.62,-37.15;Parari,-7.31,-36.65;Passagem,-7.13,-37.04;Patos,-7.02,-37.27;Paulista,-6.59,-37.62;Pedra 
Branca,-7.42,-38.07;Pedra Lavrada,-6.75,-36.48;Pedras de Fogo,-7.39,-35.11;Pedro 
Régis,-6.63,-35.30;Piancó,-7.19,-37.93;Picuí,-6.51,-36.35;Pilar,-7.26,-35.25;Pilões,-6.87,-35.61;Pilõezinhos,-6.84,-35.53;Pirpirituba,-6.78,-35.49;Pitimbu,-7.47,-34.82;Pocinhos,-7.07,-36.07;Poço
 Dantas,-6.40,-38.49;Poço de José de Moura,-6.56,-38.51;Pombal,-6.77,-37.80;Prata,-7.69,-37.08;Princesa 
Isabel,-7.73,-37.99;Puxinanã,-7.15,-35.95;Queimadas,-7.35,-35.90;Quixabá,-7.02,-37.15;Remígio,-6.95,-35.80;Riachão,-6.54,-35.66;Riachão
 do Bacamarte,-7.25,-35.67;Riachão do Poço,-7.14,-35.29;Riacho de Santo Antônio,-7.68,-36.16;Riacho dos 
Cavalos,-6.44,-37.65;Rio Tinto,-6.80,-35.08;Salgadinho,-7.10,-36.85;Salgado de São Félix,-7.35,-35.43;Santa 
Cecília,-7.74,-35.88;Santa Cruz,-6.52,-38.06;Santa Helena,-6.72,-38.64;Santa Inês,-7.62,-38.55;Santa 
Luzia,-6.86,-36.92;Santa Rita,-7.12,-34.98;Santa Teresinha,-7.08,-37.44;Santana de Mangueira,-7.55,-38.32;Santana dos 
Garrotes,-7.38,-37.98;Santo André,-7.22,-36.62;São Bentinho,-6.89,-37.72;São Bento,-6.49,-37.45;São 
Domingos,-6.80,-37.95;São Domingos do Cariri,-7.63,-36.44;São Francisco,-6.61,-38.10;São João do Cariri,-7.38,-36.53;São 
João do Rio do Peixe,-6.72,-38.45;São João do Tigre,-8.08,-36.85;São José da Lagoa Tapada,-6.94,-38.16;São José de 
Caiana,-7.25,-38.30;São José de Espinharas,-6.84,-37.32;São José de Piranhas,-7.12,-38.50;São José de 
Princesa,-7.74,-38.09;São José do Bonfim,-7.16,-37.30;São José do Brejo do Cruz,-6.21,-37.36;São José do 
Sabugi,-6.76,-36.80;São José dos Cordeiros,-7.39,-36.81;São José dos Ramos,-7.25,-35.37;São Mamede,-6.92,-37.10;São Miguel 
de Taipu,-7.25,-35.20;São Sebastião de Lagoa de Roça,-7.11,-35.87;São Sebastião do Umbuzeiro,-8.15,-37.01;São Vicente do 
Seridó,-6.85,-36.41;Sapé,-7.09,-35.23;Serra Branca,-7.48,-36.67;Serra da Raiz,-6.69,-35.44;Serra Grande,-7.21,-38.36;Serra 
Redonda,-7.19,-35.68;Serraria,-6.82,-35.63;Sertãozinho,-6.75,-35.44;Sobrado,-7.14,-35.24;Solânea,-6.75,-35.66;Soledade,-7.06,-36.37;Sossêgo,-6.77,-36.25;Sousa,-6.75,-38.23;Sumé,-7.66,-36.88;Tacima,-6.49,-35.64;Taperoá,-7.21,-36.82;Tavares,-7.63,-37.87;Teixeira,-7.22,-37.25;Tenório,-6.94,-36.63;Triunfo,-6.57,-38.60;Uiraúna,-6.52,-38.41;Umbuzeiro,-7.69,-35.66;Várzea,-6.76,-36.99;Vieirópolis,-6.51,-38.26;Vista
 Serrana,-6.73,-37.57;Zabelê,-8.08,-37.11""",
    "PE": """Abreu e Lima,-7.90,-34.90;Afogados da Ingazeira,-7.74,-37.63;Afrânio,-8.51,-41.01;Agrestina,-8.46,-35.94;Água 
Preta,-8.71,-35.53;Águas 
Belas,-9.11,-37.12;Alagoinha,-8.47,-36.78;Aliança,-7.60,-35.22;Altinho,-8.48,-36.06;Amaraji,-8.38,-35.45;Angelim,-8.88,-36.29;Araçoiaba,-7.78,-35.08;Araripina,-7.57,-40.49;Arcoverde,-8.42,-37.06;Barra
 de Guabiraba,-8.42,-35.66;Barreiros,-8.82,-35.18;Belém de Maria,-8.63,-35.83;Belém do São Francisco,-8.75,-38.96;Belo 
Jardim,-8.33,-36.43;Betânia,-8.27,-38.03;Bezerros,-8.23,-35.80;Bodocó,-7.78,-39.93;Bom Conselho,-9.17,-36.69;Bom 
Jardim,-7.80,-35.58;Bonito,-8.47,-35.73;Brejão,-9.03,-36.57;Brejinho,-7.35,-37.29;Brejo da Madre de Deus,-8.15,-36.37;Buenos
 Aires,-7.72,-35.32;Buíque,-8.62,-37.16;Cabo de Santo 
Agostinho,-8.28,-35.03;Cabrobó,-8.51,-39.31;Cachoeirinha,-8.49,-36.24;Caetés,-8.78,-36.63;Calçado,-8.73,-36.34;Calumbi,-7.94,-38.15;Camaragibe,-8.02,-34.98;Camocim
 de São 
Félix,-8.36,-35.77;Camutanga,-7.41,-35.27;Canhotinho,-8.88,-36.20;Capoeiras,-8.73,-36.63;Carnaíba,-7.79,-37.79;Carnaubeira 
da 
Penha,-8.32,-38.75;Carpina,-7.85,-35.25;Caruaru,-8.28,-35.97;Casinhas,-7.74,-35.72;Catende,-8.68,-35.70;Cedro,-7.71,-39.24;Chã
 de Alegria,-8.01,-35.20;Chã 
Grande,-8.24,-35.46;Condado,-7.59,-35.10;Correntes,-9.12,-36.32;Cortês,-8.47,-35.55;Cumaru,-8.01,-35.70;Cupira,-8.62,-35.95;Custódia,-8.09,-37.64;Dormentes,-8.44,-40.77;Escada,-8.36,-35.22;Exu,-7.50,-39.72;Feira
 Nova,-7.95,-35.38;Fernando de Noronha,-3.84,-32.41;Ferreiros,-7.45,-35.24;Flores,-7.86,-37.97;Floresta,-8.60,-38.57;Frei 
Miguelinho,-7.94,-35.91;Gameleira,-8.58,-35.38;Garanhuns,-8.88,-36.50;Glória do 
Goitá,-8.01,-35.29;Goiana,-7.56,-35.00;Granito,-7.71,-39.62;Gravatá,-8.21,-35.57;Iati,-9.05,-36.85;Ibimirim,-8.54,-37.70;Ibirajuba,-8.58,-36.18;Igarassu,-7.83,-34.90;Iguaracy,-7.83,-37.51;Ilha
 de 
Itamaracá,-7.75,-34.83;Inajá,-8.90,-37.84;Ingazeira,-7.67,-37.46;Ipojuca,-8.39,-35.06;Ipubi,-7.65,-40.15;Itacuruba,-8.82,-38.70;Itaíba,-8.95,-37.42;Itambé,-7.41,-35.10;Itapetim,-7.37,-37.19;Itapissuma,-7.77,-34.90;Itaquitinga,-7.66,-35.10;Jaboatão
 dos Guararapes,-8.11,-35.02;Jaqueira,-8.73,-35.79;Jataúba,-7.98,-36.49;Jatobá,-9.17,-38.26;João 
Alfredo,-7.87,-35.58;Joaquim Nabuco,-8.62,-35.53;Jucati,-8.70,-36.49;Jupi,-8.71,-36.41;Jurema,-8.71,-36.13;Lagoa de 
Itaenga,-7.93,-35.29;Lagoa do Carro,-7.84,-35.31;Lagoa do Ouro,-9.13,-36.46;Lagoa dos Gatos,-8.66,-35.90;Lagoa 
Grande,-8.99,-40.28;Lajedo,-8.66,-36.33;Limoeiro,-7.87,-35.44;Macaparana,-7.56,-35.44;Machados,-7.69,-35.51;Manari,-8.96,-37.63;Maraial,-8.79,-35.83;Mirandiba,-8.12,-38.74;Moreilândia,-7.62,-39.55;Moreno,-8.11,-35.08;Nazaré
 da 
Mata,-7.74,-35.22;Olinda,-8.01,-34.85;Orobó,-7.75,-35.60;Orocó,-8.61,-39.60;Ouricuri,-7.88,-40.08;Palmares,-8.68,-35.59;Palmeirina,-9.01,-36.32;Panelas,-8.66,-36.01;Paranatama,-8.92,-36.65;Parnamirim,-8.09,-39.58;Passira,-8.00,-35.58;Paudalho,-7.90,-35.17;Paulista,-7.93,-34.87;Pedra,-8.50,-36.94;Pesqueira,-8.36,-36.70;Petrolândia,-9.07,-38.30;Petrolina,-9.39,-40.50;Poção,-8.19,-36.71;Pombos,-8.14,-35.40;Primavera,-8.33,-35.35;Quipapá,-8.81,-36.01;Quixaba,-7.71,-37.84;Recife,-8.05,-34.88,c;Riacho
 das Almas,-8.14,-35.86;Ribeirão,-8.51,-35.37;Rio 
Formoso,-8.66,-35.15;Sairé,-8.33,-35.70;Salgadinho,-7.93,-35.65;Salgueiro,-8.07,-39.12;Saloá,-8.97,-36.69;Sanharó,-8.36,-36.57;Santa
 Cruz,-8.24,-40.34;Santa Cruz da Baixa Verde,-7.81,-38.15;Santa Cruz do Capibaribe,-7.95,-36.21;Santa 
Filomena,-8.17,-40.61;Santa Maria da Boa Vista,-8.80,-39.82;Santa Maria do Cambucá,-7.84,-35.89;Santa 
Terezinha,-7.38,-37.48;São Benedito do Sul,-8.82,-35.95;São Bento do Una,-8.53,-36.45;São Caetano,-8.34,-36.29;São 
João,-8.88,-36.37;São Joaquim do Monte,-8.43,-35.80;São José da Coroa Grande,-8.89,-35.15;São José do 
Belmonte,-7.86,-38.76;São José do Egito,-7.47,-37.27;São Lourenço da Mata,-8.01,-35.01;São Vicente Ferrer,-7.59,-35.48;Serra
 
Talhada,-7.98,-38.29;Serrita,-7.94,-39.30;Sertânia,-8.07,-37.27;Sirinhaém,-8.59,-35.11;Solidão,-7.59,-37.64;Surubim,-7.85,-35.75;Tabira,-7.58,-37.54;Tacaimbó,-8.31,-36.30;Tacaratu,-9.10,-38.15;Tamandaré,-8.76,-35.10;Taquaritinga
 do Norte,-7.89,-36.04;Terezinha,-9.06,-36.63;Terra 
Nova,-8.22,-39.38;Timbaúba,-7.50,-35.31;Toritama,-8.01,-36.06;Tracunhaém,-7.80,-35.23;Trindade,-7.76,-40.26;Triunfo,-7.83,-38.10;Tupanatinga,-8.75,-37.34;Tuparetama,-7.60,-37.32;Venturosa,-8.58,-36.87;Verdejante,-7.92,-38.97;Vertente
 do Lério,-7.77,-35.85;Vertentes,-7.90,-35.97;Vicência,-7.66,-35.31;Vitória de Santo Antão,-8.13,-35.30;Xexéu,-8.80,-35.62""",
    "PI": """Acauã,-8.22,-41.08;Agricolândia,-5.80,-42.67;Água Branca,-5.89,-42.64;Alagoinha do Piauí,-7.00,-40.93;Alegrete do 
Piauí,-7.24,-40.86;Alto Longá,-5.26,-42.21;Altos,-5.04,-42.46;Alvorada do 
Gurguéia,-8.42,-43.78;Amarante,-6.24,-42.84;Angical do Piauí,-6.09,-42.74;Anísio de Abreu,-9.19,-43.05;Antônio 
Almeida,-7.21,-44.19;Aroazes,-6.11,-41.78;Aroeiras do Itaim,-7.25,-41.53;Arraial,-6.65,-42.54;Assunção do 
Piauí,-5.87,-41.04;Avelino Lopes,-10.13,-43.96;Baixa Grande do Ribeiro,-7.85,-45.22;Barra 
D'Alcântara,-6.52,-42.11;Barras,-4.24,-42.29;Barreiras do Piauí,-9.93,-45.47;Barro 
Duro,-5.82,-42.51;Batalha,-4.02,-42.08;Bela Vista do Piauí,-7.99,-41.87;Belém do 
Piauí,-7.37,-40.97;Beneditinos,-5.46,-42.36;Bertolínia,-7.63,-43.95;Betânia do Piauí,-8.14,-40.80;Boa 
Hora,-4.41,-42.14;Bocaina,-6.94,-41.32;Bom Jesus,-9.07,-44.36;Bom Princípio do Piauí,-3.20,-41.64;Bonfim do 
Piauí,-9.16,-42.89;Boqueirão do Piauí,-4.48,-42.12;Brasileira,-4.13,-41.79;Brejo do Piauí,-8.20,-42.82;Buriti dos 
Lopes,-3.18,-41.87;Buriti dos Montes,-5.31,-41.09;Cabeceiras do Piauí,-4.48,-42.31;Cajazeiras do Piauí,-6.80,-42.39;Cajueiro
 da Praia,-2.93,-41.34;Caldeirão Grande do Piauí,-7.33,-40.64;Campinas do Piauí,-7.66,-41.88;Campo Alegre do 
Fidalgo,-8.38,-41.83;Campo Grande do Piauí,-7.13,-41.03;Campo Largo do Piauí,-3.80,-42.64;Campo 
Maior,-4.82,-42.16;Canavieira,-7.69,-43.72;Canto do Buriti,-8.11,-42.95;Capitão de Campos,-4.46,-41.94;Capitão Gervásio 
Oliveira,-8.50,-41.81;Caracol,-9.28,-43.33;Caraúbas do Piauí,-3.48,-41.84;Caridade do Piauí,-7.73,-40.98;Castelo do 
Piauí,-5.32,-41.55;Caxingó,-3.42,-41.90;Cocal,-3.47,-41.55;Cocal de Telha,-4.56,-41.96;Cocal dos 
Alves,-3.62,-41.44;Coivaras,-5.09,-42.21;Colônia do Gurguéia,-8.18,-43.79;Colônia do Piauí,-7.23,-42.18;Conceição do 
Canindé,-7.88,-41.59;Coronel José Dias,-8.81,-42.52;Corrente,-10.43,-45.16;Cristalândia do Piauí,-10.64,-45.19;Cristino 
Castro,-8.82,-44.22;Curimatá,-10.03,-44.30;Currais,-9.01,-44.41;Curral Novo do 
Piauí,-7.83,-40.90;Curralinhos,-5.61,-42.84;Demerval Lobão,-5.36,-42.68;Dirceu Arcoverde,-9.34,-42.43;Dom Expedito 
Lopes,-6.95,-41.64;Dom Inocêncio,-9.01,-41.97;Domingos Mourão,-4.25,-41.27;Elesbão Veloso,-6.20,-42.14;Eliseu 
Martins,-8.10,-43.67;Esperantina,-3.89,-42.23;Fartura do Piauí,-9.48,-42.79;Flores do Piauí,-7.79,-42.92;Floresta do 
Piauí,-7.47,-41.79;Floriano,-6.77,-43.02;Francinópolis,-6.39,-42.26;Francisco Ayres,-6.63,-42.69;Francisco 
Macedo,-7.33,-40.79;Francisco 
Santos,-6.99,-41.13;Fronteiras,-7.08,-40.61;Geminiano,-7.15,-41.34;Gilbués,-9.83,-45.34;Guadalupe,-6.78,-43.56;Guaribas,-9.39,-43.69;Hugo
 Napoleão,-5.99,-42.56;Ilha Grande,-2.86,-41.82;Inhuma,-6.67,-41.70;Ipiranga do Piauí,-6.82,-41.74;Isaías 
Coelho,-7.74,-41.67;Itainópolis,-7.44,-41.47;Itaueira,-7.60,-43.02;Jacobina do Piauí,-7.93,-41.21;Jaicós,-7.36,-41.14;Jardim
 do Mulato,-6.10,-42.63;Jatobá do Piauí,-4.77,-41.82;Jerumenha,-7.09,-43.50;João Costa,-8.51,-42.43;Joaquim 
Pires,-3.50,-42.19;Joca Marques,-3.48,-42.43;José de Freitas,-4.75,-42.57;Juazeiro do Piauí,-5.17,-41.70;Júlio 
Borges,-10.32,-44.24;Jurema,-9.22,-43.13;Lagoa Alegre,-4.52,-42.63;Lagoa de São Francisco,-4.39,-41.60;Lagoa do Barro do 
Piauí,-8.48,-41.53;Lagoa do Piauí,-5.42,-42.64;Lagoa do Sítio,-6.51,-41.57;Lagoinha do Piauí,-5.83,-42.62;Landri 
Sales,-7.26,-43.94;Luís Correia,-2.88,-41.66;Luzilândia,-3.47,-42.37;Madeiro,-3.49,-42.50;Manoel 
Emídio,-8.01,-43.88;Marcolândia,-7.44,-40.66;Marcos Parente,-7.12,-43.89;Massapê do Piauí,-7.47,-41.11;Matias 
Olímpio,-3.71,-42.55;Miguel Alves,-4.17,-42.90;Miguel Leão,-5.68,-42.74;Milton Brandão,-4.68,-41.42;Monsenhor 
Gil,-5.56,-42.61;Monsenhor Hipólito,-6.99,-41.03;Monte Alegre do Piauí,-9.75,-45.30;Morro Cabeça no Tempo,-9.72,-43.91;Morro
 do Chapéu do Piauí,-3.73,-42.30;Murici dos Portelas,-3.32,-42.09;Nazaré do Piauí,-6.97,-42.68;Nazária,-5.35,-42.82;Nossa 
Senhora de Nazaré,-4.63,-42.17;Nossa Senhora dos Remédios,-3.98,-42.62;Nova Santa Rita,-8.10,-42.05;Novo Oriente do 
Piauí,-6.45,-41.93;Novo Santo Antônio,-5.29,-41.93;Oeiras,-7.02,-42.13;Olho D'Água do Piauí,-5.84,-42.56;Padre 
Marcos,-7.35,-40.90;Paes Landim,-7.77,-42.25;Pajeú do Piauí,-7.86,-42.82;Palmeira do 
Piauí,-8.73,-44.25;Palmeirais,-5.97,-43.06;Paquetá,-7.10,-41.70;Parnaguá,-10.22,-44.63;Parnaíba,-2.91,-41.78;Passagem Franca
 do Piauí,-5.86,-42.44;Patos do Piauí,-7.67,-41.24;Pau D'Arco do 
Piauí,-5.26,-42.39;Paulistana,-8.13,-41.14;Pavussu,-7.96,-43.23;Pedro II,-4.43,-41.45;Pedro 
Laurentino,-8.07,-42.28;Picos,-7.08,-41.47;Pimenteiras,-6.24,-41.41;Pio 
IX,-6.83,-40.61;Piracuruca,-3.93,-41.71;Piripiri,-4.27,-41.77;Porto,-3.89,-42.70;Porto Alegre do Piauí,-6.96,-44.18;Prata do
 Piauí,-5.67,-42.20;Queimada Nova,-8.57,-41.41;Redenção do Gurguéia,-9.48,-44.58;Regeneração,-6.23,-42.68;Riacho 
Frio,-10.12,-44.95;Ribeira do Piauí,-7.69,-42.71;Ribeiro Gonçalves,-7.56,-45.24;Rio Grande do Piauí,-7.78,-43.14;Santa Cruz 
do Piauí,-7.18,-41.76;Santa Cruz dos Milagres,-5.81,-41.95;Santa Filomena,-9.11,-45.91;Santa Luz,-8.95,-44.13;Santa Rosa do 
Piauí,-6.80,-42.28;Santana do Piauí,-6.95,-41.52;Santo Antônio de Lisboa,-6.99,-41.23;Santo Antônio dos 
Milagres,-6.05,-42.71;Santo Inácio do Piauí,-7.42,-41.91;São Braz do Piauí,-9.06,-43.01;São Félix do Piauí,-5.93,-42.12;São 
Francisco de Assis do Piauí,-8.24,-41.69;São Francisco do Piauí,-7.25,-42.54;São Gonçalo do Gurguéia,-10.03,-45.31;São 
Gonçalo do Piauí,-5.99,-42.71;São João da Canabrava,-6.81,-41.34;São João da Fronteira,-3.95,-41.26;São João da 
Serra,-5.51,-41.89;São João da Varjota,-6.94,-41.89;São João do Arraial,-3.82,-42.45;São João do Piauí,-8.35,-42.26;São José
 do Divino,-3.81,-41.83;São José do Peixe,-7.49,-42.57;São José do Piauí,-6.87,-41.47;São Julião,-7.08,-40.82;São Lourenço 
do Piauí,-9.16,-42.55;São Luis do Piauí,-6.82,-41.32;São Miguel da Baixa Grande,-5.86,-42.19;São Miguel do 
Fidalgo,-7.60,-42.37;São Miguel do Tapuio,-5.50,-41.32;São Pedro do Piauí,-5.92,-42.72;São Raimundo 
Nonato,-9.01,-42.70;Sebastião Barros,-10.82,-44.83;Sebastião Leal,-7.57,-44.06;Sigefredo 
Pacheco,-4.92,-41.73;Simões,-7.59,-40.81;Simplício Mendes,-7.85,-41.91;Socorro do 
Piauí,-7.87,-42.49;Sussuapara,-7.04,-41.38;Tamboril do Piauí,-8.41,-42.92;Tanque do 
Piauí,-6.60,-42.28;Teresina,-5.09,-42.80,c;União,-4.59,-42.86;Uruçuí,-7.24,-44.56;Valença do Piauí,-6.40,-41.74;Várzea 
Branca,-9.24,-42.97;Várzea Grande,-6.55,-42.25;Vera Mendes,-7.60,-41.47;Vila Nova do Piauí,-7.13,-40.93;Wall 
Ferraz,-7.23,-41.91""",
    "PR": """Abatiá,-23.30,-50.31;Adrianópolis,-24.66,-48.99;Agudos do Sul,-25.99,-49.33;Almirante Tamandaré,-25.32,-49.30;Altamira do 
Paraná,-24.80,-52.71;Alto Paraíso,-26.11,-52.75;Alto Paraná,-23.13,-52.32;Alto 
Piquiri,-24.02,-53.44;Altônia,-23.88,-53.90;Alvorada do 
Sul,-22.78,-51.23;Amaporã,-23.09,-52.79;Ampére,-25.92,-53.47;Anahy,-24.64,-53.13;Andirá,-23.05,-50.23;Ângulo,-23.19,-51.92;Antonina,-25.44,-48.72;Antônio
 
Olinto,-25.98,-50.20;Apucarana,-23.55,-51.46;Arapongas,-23.42,-51.43;Arapoti,-24.15,-49.83;Arapuã,-24.31,-51.79;Araruna,-23.93,-52.50;Araucária,-25.59,-49.40;Ariranha
 do Ivaí,-24.39,-51.58;Assaí,-23.37,-50.85;Assis 
Chateaubriand,-24.42,-53.52;Astorga,-23.23,-51.67;Atalaia,-23.15,-52.06;Balsa 
Nova,-25.58,-49.63;Bandeirantes,-23.11,-50.37;Barbosa Ferraz,-24.03,-52.00;Barra do 
Jacaré,-23.12,-50.18;Barracão,-26.25,-53.63;Bela Vista da Caroba,-25.88,-53.67;Bela Vista do 
Paraíso,-22.99,-51.19;Bituruna,-26.16,-51.55;Boa Esperança,-24.25,-52.79;Boa Esperança do Iguaçu,-25.63,-53.21;Boa Ventura 
de São Roque,-24.87,-51.63;Boa Vista da Aparecida,-25.43,-53.41;Bocaiúva do Sul,-25.21,-49.11;Bom Jesus do 
Sul,-26.20,-53.60;Bom Sucesso,-23.71,-51.77;Bom Sucesso do 
Sul,-26.07,-52.84;Borrazópolis,-23.94,-51.59;Braganey,-24.82,-53.12;Brasilândia do 
Sul,-24.20,-53.53;Cafeara,-22.79,-51.71;Cafelândia,-24.62,-53.32;Cafezal do 
Sul,-23.90,-53.51;Califórnia,-23.66,-51.36;Cambará,-23.04,-50.08;Cambé,-23.28,-51.28;Cambira,-23.59,-51.58;Campina da 
Lagoa,-24.59,-52.80;Campina do Simão,-25.08,-51.82;Campina Grande do Sul,-25.30,-49.06;Campo Bonito,-25.03,-52.99;Campo do 
Tenente,-25.98,-49.68;Campo Largo,-25.45,-49.53;Campo Magro,-25.37,-49.45;Campo Mourão,-24.05,-52.38;Cândido de 
Abreu,-24.56,-51.34;Candói,-25.58,-52.04;Cantagalo,-25.37,-52.12;Capanema,-25.67,-53.81;Capitão Leônidas 
Marques,-25.48,-53.61;Carambeí,-24.92,-50.10;Carlópolis,-23.43,-49.72;Cascavel,-24.96,-53.46;Castro,-24.79,-50.01;Catanduvas,-25.20,-53.15;Centenário
 do Sul,-22.82,-51.60;Cerro Azul,-26.09,-52.87;Céu 
Azul,-25.15,-53.84;Chopinzinho,-25.85,-52.52;Cianorte,-23.66,-52.61;Cidade 
Gaúcha,-23.38,-52.94;Clevelândia,-26.40,-52.35;Colombo,-25.29,-49.23;Colorado,-22.84,-51.97;Congonhinhas,-23.55,-50.56;Conselheiro
 Mairinck,-23.62,-50.17;Contenda,-25.68,-49.53;Corbélia,-24.80,-53.30;Cornélio Procópio,-23.18,-50.65;Coronel Domingos 
Soares,-26.23,-52.04;Coronel Vivida,-25.98,-52.56;Corumbataí do Sul,-24.10,-52.12;Cruz Machado,-26.02,-51.34;Cruzeiro do 
Iguaçu,-25.62,-53.13;Cruzeiro do Oeste,-23.78,-53.08;Cruzeiro do 
Sul,-22.96,-52.16;Cruzmaltina,-24.01,-51.46;Curitiba,-25.42,-49.26,c;Curiúva,-24.04,-50.46;Diamante 
D'Oeste,-24.94,-54.11;Diamante do Norte,-22.66,-52.86;Diamante do Sul,-25.04,-52.68;Dois 
Vizinhos,-25.74,-53.06;Douradina,-23.38,-53.29;Doutor Camargo,-23.56,-52.22;Doutor Ulysses,-24.57,-49.42;Enéas 
Marques,-25.94,-53.17;Engenheiro Beltrão,-23.80,-52.27;Entre Rios do Oeste,-24.70,-54.24;Esperança 
Nova,-23.72,-53.81;Espigão Alto do Iguaçu,-25.42,-52.83;Farol,-24.10,-52.62;Faxinal,-24.01,-51.32;Fazenda Rio 
Grande,-25.66,-49.31;Fênix,-23.91,-51.98;Fernandes Pinheiro,-25.41,-50.55;Figueira,-23.85,-50.40;Flor da Serra do 
Sul,-26.25,-53.31;Floraí,-23.32,-52.30;Floresta,-23.60,-52.08;Florestópolis,-22.86,-51.39;Flórida,-23.08,-51.95;Formosa do 
Oeste,-24.30,-53.31;Foz do Iguaçu,-25.54,-54.58;Foz do Jordão,-25.74,-52.12;Francisco Alves,-24.07,-53.85;Francisco 
Beltrão,-26.08,-53.05;General Carneiro,-26.43,-51.32;Godoy 
Moreira,-24.17,-51.92;Goioerê,-24.18,-53.02;Goioxim,-25.19,-51.99;Grandes 
Rios,-24.15,-51.51;Guaíra,-24.09,-54.26;Guairaçá,-22.93,-52.69;Guamiranga,-25.19,-50.80;Guapirama,-23.52,-50.04;Guaporema,-23.34,-52.78;Guaraci,-22.97,-51.65;Guaraniaçu,-25.10,-52.88;Guarapuava,-25.39,-51.46;Guaraqueçaba,-25.31,-48.32;Guaratuba,-25.88,-48.58;Honório
 
Serpa,-26.14,-52.38;Ibaiti,-23.85,-50.19;Ibema,-25.12,-53.01;Ibiporã,-23.27,-51.05;Icaraíma,-23.39,-53.62;Iguaraçu,-23.19,-51.83;Iguatu,-24.72,-53.08;Imbaú,-24.45,-50.75;Imbituva,-25.23,-50.60;Inácio
 Martins,-25.57,-51.08;Inajá,-22.75,-52.20;Indianópolis,-23.48,-52.70;Ipiranga,-25.02,-50.58;Iporã,-24.01,-53.71;Iracema do 
Oeste,-24.43,-53.35;Irati,-25.47,-50.65;Iretama,-24.43,-52.10;Itaguajé,-22.62,-51.97;Itaipulândia,-25.14,-54.30;Itambaracá,-23.02,-50.41;Itambé,-23.66,-51.99;Itapejara
 d'Oeste,-25.96,-52.82;Itaperuçu,-25.22,-49.35;Itaúna do 
Sul,-22.73,-52.89;Ivaí,-25.01,-50.86;Ivaiporã,-24.25,-51.68;Ivaté,-23.41,-53.37;Ivatuba,-23.62,-52.22;Jaboti,-23.74,-50.07;Jacarezinho,-23.16,-49.97;Jaguapitã,-23.11,-51.53;Jaguariaíva,-24.24,-49.71;Jandaia
 do Sul,-23.60,-51.64;Janiópolis,-24.14,-52.78;Japira,-23.81,-50.14;Japurá,-23.47,-52.56;Jardim Alegre,-24.18,-51.69;Jardim 
Olinda,-22.55,-52.05;Jataizinho,-23.26,-50.98;Jesuítas,-24.38,-53.38;Joaquim Távora,-23.50,-49.91;Jundiaí do 
Sul,-23.44,-50.25;Juranda,-24.42,-52.84;Jussara,-23.62,-52.47;Kaloré,-23.82,-51.67;Lapa,-25.77,-49.72;Laranjal,-24.89,-52.47;Laranjeiras
 do 
Sul,-25.41,-52.41;Leópolis,-23.08,-50.75;Lidianópolis,-24.11,-51.65;Lindoeste,-25.26,-53.57;Loanda,-22.92,-53.14;Lobato,-23.01,-51.95;Londrina,-23.30,-51.17;Luiziana,-24.29,-52.27;Lunardelli,-24.08,-51.74;Lupionópolis,-22.75,-51.66;Mallet,-25.88,-50.82;Mamborê,-24.32,-52.53;Mandaguaçu,-23.35,-52.09;Mandaguari,-23.54,-51.67;Mandirituba,-25.78,-49.33;Manfrinópolis,-26.14,-53.31;Mangueirinha,-25.94,-52.17;Manoel
 Ribas,-24.51,-51.67;Marechal Cândido Rondon,-24.56,-54.06;Maria Helena,-23.62,-53.21;Marialva,-23.48,-51.79;Marilândia do 
Sul,-23.74,-51.31;Marilena,-22.73,-53.04;Mariluz,-24.01,-53.14;Maringá,-23.42,-51.93;Mariópolis,-26.36,-52.55;Maripá,-24.42,-53.83;Marmeleiro,-26.15,-53.03;Marquinho,-25.11,-52.25;Marumbi,-23.71,-51.64;Matelândia,-25.25,-53.99;Matinhos,-25.82,-48.55;Mato
 Rico,-24.70,-52.15;Mauá da 
Serra,-23.90,-51.23;Medianeira,-25.30,-54.09;Mercedes,-24.45,-54.16;Mirador,-23.25,-52.78;Miraselva,-22.97,-51.48;Missal,-25.09,-54.25;Moreira
 Sales,-24.05,-53.01;Morretes,-25.47,-48.83;Munhoz de Melo,-23.15,-51.77;Nossa Senhora das Graças,-22.91,-51.80;Nova Aliança
 do Ivaí,-23.18,-52.60;Nova América da Colina,-23.33,-50.72;Nova Aurora,-24.53,-53.26;Nova Cantu,-24.67,-52.57;Nova 
Esperança,-23.18,-52.20;Nova Esperança do Sudoeste,-25.90,-53.26;Nova Fátima,-23.43,-50.57;Nova 
Laranjeiras,-25.31,-52.54;Nova Londrina,-22.76,-52.99;Nova Olímpia,-23.47,-53.09;Nova Prata do Iguaçu,-25.63,-53.35;Nova 
Santa Bárbara,-23.59,-50.76;Nova Santa Rosa,-24.47,-53.96;Nova Tebas,-24.44,-51.95;Novo 
Itacolomi,-23.76,-51.51;Ortigueira,-24.21,-50.92;Ourizona,-23.41,-52.20;Ouro Verde do 
Oeste,-24.79,-53.90;Paiçandu,-23.46,-52.05;Palmas,-26.48,-51.99;Palmeira,-25.43,-50.01;Palmital,-24.89,-52.20;Palotina,-24.29,-53.84;Paraíso
 do 
Norte,-23.28,-52.61;Paranacity,-22.93,-52.15;Paranaguá,-25.52,-48.52;Paranapoema,-22.64,-52.09;Paranavaí,-23.08,-52.46;Pato 
Bragado,-24.63,-54.23;Pato Branco,-26.23,-52.67;Paula Freitas,-26.21,-50.93;Paulo 
Frontin,-26.05,-50.83;Peabiru,-23.91,-52.34;Perobal,-23.89,-53.41;Pérola,-23.80,-53.68;Pérola 
d'Oeste,-25.83,-53.74;Piên,-26.10,-49.43;Pinhais,-25.44,-49.19;Pinhal de São 
Bento,-26.03,-53.48;Pinhalão,-23.80,-50.05;Pinhão,-25.69,-51.65;Piraí do 
Sul,-24.53,-49.94;Piraquara,-25.44,-49.06;Pitanga,-24.76,-51.76;Pitangueiras,-23.23,-51.59;Planaltina do 
Paraná,-23.01,-52.92;Planalto,-25.72,-53.76;Ponta Grossa,-25.09,-50.17;Pontal do 
Paraná,-25.67,-48.51;Porecatu,-22.75,-51.38;Porto Amazonas,-25.54,-49.89;Porto Barreiro,-25.55,-52.41;Porto 
Rico,-22.77,-53.27;Porto Vitória,-26.17,-51.23;Prado Ferreira,-23.04,-51.44;Pranchita,-26.02,-53.74;Presidente Castelo 
Branco,-23.28,-52.15;Primeiro de Maio,-22.85,-51.03;Prudentópolis,-25.21,-50.98;Quarto 
Centenário,-24.28,-53.08;Quatiguá,-23.57,-49.92;Quatro Barras,-25.37,-49.08;Quatro Pontes,-24.58,-53.98;Quedas do 
Iguaçu,-25.45,-52.91;Querência do Norte,-23.08,-53.48;Quinta do 
Sol,-23.85,-52.13;Quitandinha,-25.87,-49.50;Ramilândia,-25.12,-54.02;Rancho Alegre,-23.07,-50.91;Rancho Alegre 
D'Oeste,-24.31,-52.96;Realeza,-25.77,-53.53;Rebouças,-25.62,-50.69;Renascença,-26.16,-52.97;Reserva,-24.65,-50.85;Reserva do
 Iguaçu,-25.83,-52.03;Ribeirão Claro,-23.19,-49.76;Ribeirão do Pinhal,-23.41,-50.36;Rio Azul,-25.73,-50.80;Rio 
Bom,-23.76,-51.41;Rio Bonito do Iguaçu,-25.49,-52.53;Rio Branco do Ivaí,-24.32,-51.32;Rio Branco do Sul,-25.19,-49.31;Rio 
Negro,-26.09,-49.80;Rolândia,-23.31,-51.37;Roncador,-24.60,-52.27;Rondon,-23.41,-52.77;Rosário do 
Ivaí,-24.27,-51.27;Sabáudia,-23.32,-51.55;Salgado Filho,-26.18,-53.36;Salto do Itararé,-23.61,-49.64;Salto do 
Lontra,-25.78,-53.31;Santa Amélia,-23.27,-50.43;Santa Cecília do Pavão,-23.52,-50.78;Santa Cruz de Monte 
Castelo,-22.96,-53.29;Santa Fé,-23.04,-51.81;Santa Helena,-24.86,-54.34;Santa Inês,-22.64,-51.90;Santa Isabel do 
Ivaí,-23.00,-53.20;Santa Izabel do Oeste,-25.82,-53.48;Santa Lúcia,-25.41,-53.56;Santa Maria do Oeste,-24.94,-51.87;Santa 
Mariana,-23.15,-50.52;Santa Mônica,-23.11,-53.11;Santa Tereza do Oeste,-25.05,-53.63;Santa Terezinha de 
Itaipu,-25.44,-54.40;Santana do Itararé,-23.76,-49.63;Santo Antônio da Platina,-23.30,-50.08;Santo Antônio do 
Caiuá,-22.74,-52.34;Santo Antônio do Paraíso,-23.50,-50.65;Santo Antônio do Sudoeste,-26.07,-53.73;Santo 
Inácio,-22.70,-51.80;São Carlos do Ivaí,-23.32,-52.48;São Jerônimo da Serra,-23.72,-50.75;São João,-25.82,-52.73;São João do
 Caiuá,-22.85,-52.34;São João do Ivaí,-23.98,-51.82;São João do Triunfo,-25.68,-50.29;São Jorge d'Oeste,-25.71,-52.92;São 
Jorge do Ivaí,-23.43,-52.29;São Jorge do Patrocínio,-23.76,-53.88;São José da Boa Vista,-23.91,-49.66;São José das 
Palmeiras,-24.84,-54.06;São José dos Pinhais,-25.53,-49.20;São Manoel do Paraná,-23.39,-52.65;São Mateus do 
Sul,-25.87,-50.38;São Miguel do Iguaçu,-25.35,-54.24;São Pedro do Iguaçu,-24.94,-53.85;São Pedro do Ivaí,-23.86,-51.86;São 
Pedro do Paraná,-22.82,-53.22;São Sebastião da Amoreira,-23.47,-50.76;São 
Tomé,-23.53,-52.59;Sapopema,-23.91,-50.58;Sarandi,-23.44,-51.88;Saudade do 
Iguaçu,-25.69,-52.62;Sengés,-24.11,-49.46;Serranópolis do 
Iguaçu,-25.38,-54.05;Sertaneja,-23.04,-50.83;Sertanópolis,-23.06,-51.04;Siqueira 
Campos,-23.69,-49.83;Sulina,-25.71,-52.73;Tamarana,-23.72,-51.10;Tamboara,-23.20,-52.47;Tapejara,-23.73,-52.87;Tapira,-23.32,-53.07;Teixeira
 Soares,-25.37,-50.46;Telêmaco Borba,-24.32,-50.62;Terra Boa,-23.77,-52.45;Terra Rica,-22.71,-52.62;Terra 
Roxa,-24.16,-54.10;Tibagi,-24.52,-50.42;Tijucas do Sul,-25.93,-49.20;Toledo,-24.72,-53.74;Tomazina,-23.78,-49.95;Três Barras
 do Paraná,-25.42,-53.18;Tunas do Paraná,-24.97,-49.09;Tuneiras do 
Oeste,-23.86,-52.88;Tupãssi,-24.59,-53.51;Turvo,-25.04,-51.53;Ubiratã,-24.54,-52.99;Umuarama,-23.77,-53.32;União da 
Vitória,-26.23,-51.09;Uniflor,-23.09,-52.16;Uraí,-23.20,-50.79;Ventania,-24.25,-50.24;Vera Cruz do 
Oeste,-25.06,-53.88;Verê,-25.88,-52.91;Virmond,-25.38,-52.20;Vitorino,-26.27,-52.78;Wenceslau 
Braz,-23.87,-49.80;Xambrê,-23.74,-53.49""",
    "RJ": """Angra dos Reis,-23.00,-44.32;Aperibé,-21.63,-42.10;Araruama,-22.87,-42.33;Areal,-22.23,-43.11;Armação dos 
Búzios,-22.75,-41.88;Arraial do Cabo,-22.98,-42.03;Barra do Piraí,-22.47,-43.83;Barra Mansa,-22.55,-44.18;Belford 
Roxo,-22.76,-43.40;Bom Jardim,-22.15,-42.43;Bom Jesus do Itabapoana,-21.14,-41.68;Cabo Frio,-22.89,-42.03;Cachoeiras de 
Macacu,-22.47,-42.65;Cambuci,-21.57,-41.92;Campos dos 
Goytacazes,-21.76,-41.32;Cantagalo,-21.98,-42.37;Carapebus,-22.18,-41.66;Cardoso 
Moreira,-21.48,-41.62;Carmo,-21.93,-42.60;Casimiro de Abreu,-22.48,-42.21;Comendador Levy Gasparian,-22.04,-43.21;Conceição 
de Macabu,-22.08,-41.87;Cordeiro,-22.03,-42.36;Duas Barras,-22.05,-42.52;Duque de Caxias,-22.79,-43.30;Engenheiro Paulo de 
Frontin,-22.55,-43.68;Guapimirim,-22.53,-42.99;Iguaba 
Grande,-22.85,-42.23;Itaboraí,-22.76,-42.86;Itaguaí,-22.86,-43.78;Italva,-21.43,-41.70;Itaocara,-21.67,-42.08;Itaperuna,-21.20,-41.88;Itatiaia,-22.49,-44.57;Japeri,-22.64,-43.66;Laje
 do 
Muriaé,-21.21,-42.13;Macaé,-22.38,-41.78;Macuco,-21.98,-42.25;Magé,-22.66,-43.03;Mangaratiba,-22.96,-44.04;Maricá,-22.94,-42.82;Mendes,-22.52,-43.73;Mesquita,-22.80,-43.46;Miguel
 Pereira,-22.46,-43.48;Miracema,-21.41,-42.19;Natividade,-21.04,-41.97;Nilópolis,-22.81,-43.42;Niterói,-22.88,-43.10;Nova 
Friburgo,-22.29,-42.54;Nova Iguaçu,-22.76,-43.46;Paracambi,-22.61,-43.71;Paraíba do 
Sul,-22.16,-43.30;Paraty,-23.22,-44.72;Paty do 
Alferes,-22.43,-43.43;Petrópolis,-22.52,-43.19;Pinheiral,-22.52,-44.00;Piraí,-22.62,-43.91;Porciúncula,-20.96,-42.05;Porto 
Real,-22.42,-44.30;Quatis,-22.40,-44.26;Queimados,-22.71,-43.55;Quissamã,-22.10,-41.47;Resende,-22.47,-44.45;Rio 
Bonito,-22.72,-42.63;Rio Claro,-22.72,-44.14;Rio das Flores,-22.17,-43.59;Rio das Ostras,-22.52,-41.95;Rio de 
Janeiro,-22.91,-43.20,c;Santa Maria Madalena,-21.95,-42.01;Santo Antônio de Pádua,-21.54,-42.18;São 
Fidélis,-21.66,-41.76;São Francisco de Itabapoana,-21.47,-41.11;São Gonçalo,-22.83,-43.06;São João da 
Barra,-21.64,-41.04;São João de Meriti,-22.81,-43.37;São José de Ubá,-21.37,-41.95;São José do Vale do Rio 
Preto,-22.15,-42.93;São Pedro da Aldeia,-22.84,-42.10;São Sebastião do 
Alto,-21.96,-42.13;Sapucaia,-21.99,-42.91;Saquarema,-22.93,-42.51;Seropédica,-22.75,-43.72;Silva 
Jardim,-22.66,-42.40;Sumidouro,-22.05,-42.68;Tanguá,-22.74,-42.72;Teresópolis,-22.42,-42.98;Trajano de 
Moraes,-22.06,-42.06;Três Rios,-22.12,-43.22;Valença,-22.24,-43.71;Varre-Sai,-20.93,-41.87;Vassouras,-22.41,-43.67;Volta 
Redonda,-22.52,-44.10""",
    "RN": """Acari,-6.43,-36.63;Açu,-5.58,-36.91;Afonso Bezerra,-5.49,-36.51;Água Nova,-6.20,-38.29;Alexandria,-6.41,-38.01;Almino 
Afonso,-6.15,-37.76;Alto do Rodrigues,-5.28,-36.75;Angicos,-5.66,-36.61;Antônio 
Martins,-6.21,-37.88;Apodi,-5.65,-37.79;Areia Branca,-4.95,-37.13;Arês,-6.19,-35.16;Augusto Severo (Campo 
Grande),-5.86,-37.31;Baía Formosa,-6.37,-35.00;Baraúna,-5.07,-37.61;Barcelona,-5.94,-35.92;Bento 
Fernandes,-5.70,-35.81;Bodó,-5.98,-36.42;Bom Jesus,-5.99,-35.58;Brejinho,-6.19,-35.36;Caiçara do Norte,-5.07,-36.07;Caiçara 
do Rio do Vento,-5.77,-35.99;Caicó,-6.45,-37.11;Campo 
Redondo,-6.24,-36.19;Canguaretama,-6.37,-35.13;Caraúbas,-5.78,-37.56;Carnaúba dos 
Dantas,-6.55,-36.59;Carnaubais,-5.34,-36.83;Ceará-Mirim,-5.64,-35.42;Cerro Corá,-6.04,-36.35;Coronel 
Ezequiel,-6.37,-36.22;Coronel João Pessoa,-6.25,-38.44;Cruzeta,-6.41,-36.78;Currais Novos,-6.25,-36.51;Doutor 
Severiano,-6.08,-38.38;Encanto,-6.11,-38.30;Equador,-6.94,-36.72;Espírito Santo,-6.34,-35.31;Extremoz,-5.70,-35.30;Felipe 
Guerra,-5.59,-37.69;Fernando Pedroza,-5.69,-36.53;Florânia,-6.12,-36.82;Francisco Dantas,-6.07,-38.12;Frutuoso 
Gomes,-6.16,-37.84;Galinhos,-5.09,-36.28;Goianinha,-6.26,-35.19;Governador Dix-Sept 
Rosado,-5.45,-37.52;Grossos,-4.98,-37.16;Guamaré,-5.11,-36.32;Ielmo 
Marinho,-5.82,-35.55;Ipanguaçu,-5.49,-36.85;Ipueira,-6.81,-37.20;Itajá,-5.64,-36.87;Itaú,-5.84,-37.99;Jaçanã,-6.42,-36.20;Jandaíra,-5.35,-36.13;Janduís,-6.01,-37.40;Januário
 Cicco (Boa Saúde),-6.17,-35.62;Japi,-6.47,-35.93;Jardim de Angicos,-5.65,-35.97;Jardim de Piranhas,-6.38,-37.35;Jardim do 
Seridó,-6.58,-36.77;João Câmara,-5.54,-35.81;João Dias,-6.27,-37.79;José da 
Penha,-6.31,-38.28;Jucurutu,-6.03,-37.01;Jundiá,-6.27,-35.35;Lagoa d'Anta,-6.39,-35.59;Lagoa de Pedras,-6.15,-35.43;Lagoa de
 Velhos,-6.01,-35.87;Lagoa Nova,-6.09,-36.47;Lagoa Salgada,-6.12,-35.47;Lajes,-5.69,-36.25;Lajes 
Pintadas,-6.15,-36.12;Lucrécia,-6.11,-37.81;Luís Gomes,-6.41,-38.39;Macaíba,-5.85,-35.36;Macau,-5.11,-36.63;Major 
Sales,-6.40,-38.32;Marcelino Vieira,-6.28,-38.16;Martins,-6.08,-37.91;Maxaranguape,-5.52,-35.26;Messias 
Targino,-6.07,-37.52;Montanhas,-6.49,-35.28;Monte Alegre,-6.07,-35.33;Monte das 
Gameleiras,-6.44,-35.78;Mossoró,-5.18,-37.35;Natal,-5.79,-35.20,c;Nísia Floresta,-6.09,-35.20;Nova 
Cruz,-6.48,-35.43;Olho-d'Água do Borges,-5.95,-37.70;Ouro 
Branco,-6.70,-36.94;Paraná,-6.48,-38.31;Paraú,-5.77,-37.10;Parazinho,-5.22,-35.84;Parelhas,-6.68,-36.66;Parnamirim,-5.91,-35.27;Passa
 e Fica,-6.43,-35.64;Passagem,-6.27,-35.37;Patu,-6.11,-37.64;Pau dos Ferros,-6.10,-38.21;Pedra Grande,-5.15,-35.88;Pedra 
Preta,-5.57,-36.11;Pedro Avelino,-5.52,-36.39;Pedro Velho,-6.44,-35.22;Pendências,-5.26,-36.71;Pilões,-6.26,-38.05;Poço 
Branco,-5.62,-35.66;Portalegre,-6.02,-37.99;Porto do Mangue,-5.05,-36.79;Pureza,-5.46,-35.56;Rafael 
Fernandes,-6.19,-38.22;Rafael Godeiro,-6.07,-37.72;Riacho da Cruz,-5.93,-37.95;Riacho de 
Santana,-6.25,-38.31;Riachuelo,-5.82,-35.82;Rio do Fogo,-5.28,-35.38;Rodolfo Fernandes,-5.78,-38.06;Ruy 
Barbosa,-5.89,-35.93;Santa Cruz,-6.22,-36.02;Santa Maria,-5.84,-35.69;Santana do Matos,-5.95,-36.66;Santana do 
Seridó,-6.77,-36.73;Santo Antônio,-6.31,-35.47;São Bento do Norte,-5.09,-35.96;São Bento do Trairí,-6.34,-36.09;São 
Fernando,-6.38,-37.19;São Francisco do Oeste,-5.97,-38.15;São Gonçalo do Amarante,-5.79,-35.33;São João do 
Sabugi,-6.71,-37.20;São José de Mipibu,-6.08,-35.24;São José do Campestre,-6.31,-35.71;São José do Seridó,-6.44,-36.87;São 
Miguel,-6.20,-38.49;São Miguel do Gostoso,-5.12,-35.64;São Paulo do Potengi,-5.90,-35.76;São Pedro,-5.91,-35.63;São 
Rafael,-5.80,-36.88;São Tomé,-5.96,-36.08;São Vicente,-6.22,-36.68;Senador Elói de Souza,-6.03,-35.70;Senador Georgino 
Avelino,-6.16,-35.13;Serra Caiada,-6.10,-35.71;Serra de São Bento,-6.42,-35.70;Serra do Mel,-5.18,-37.02;Serra Negra do 
Norte,-6.66,-37.40;Serrinha,-6.28,-35.50;Serrinha dos Pintos,-6.11,-37.95;Severiano Melo,-5.78,-37.96;Sítio 
Novo,-6.11,-35.91;Taboleiro Grande,-5.92,-38.04;Taipu,-5.63,-35.59;Tangará,-6.20,-35.80;Tenente Ananias,-6.46,-38.18;Tenente
 Laurentino Cruz,-6.14,-36.71;Tibau,-4.84,-37.26;Tibau do Sul,-6.19,-35.09;Timbaúba dos 
Batistas,-6.46,-37.27;Touros,-5.20,-35.46;Triunfo 
Potiguar,-5.85,-37.18;Umarizal,-5.98,-37.82;Upanema,-5.64,-37.26;Várzea,-6.35,-35.37;Venha-Ver,-6.32,-38.49;Vera 
Cruz,-6.04,-35.43;Viçosa,-5.98,-37.95;Vila Flor,-6.31,-35.07""",
    "RO": """Alta Floresta D'Oeste,-11.93,-62.00;Alto Alegre dos Parecis,-12.13,-61.84;Alto Paraíso,-9.71,-63.32;Alvorada 
D'Oeste,-11.35,-62.28;Ariquemes,-9.91,-63.03;Buritis,-10.19,-63.83;Cabixi,-13.49,-60.55;Cacaulândia,-10.35,-62.90;Cacoal,-11.43,-61.46;Campo
 Novo de Rondônia,-10.57,-63.63;Candeias do 
Jamari,-8.79,-63.70;Castanheiras,-11.43,-61.95;Cerejeiras,-13.19,-60.82;Chupinguaia,-12.56,-60.89;Colorado do 
Oeste,-13.12,-60.55;Corumbiara,-12.96,-60.89;Costa Marques,-12.44,-64.23;Cujubim,-9.36,-62.58;Espigão 
D'Oeste,-11.53,-61.03;Governador Jorge Teixeira,-10.61,-62.74;Guajará-Mirim,-10.79,-65.33;Itapuã do 
Oeste,-9.20,-63.18;Jaru,-10.43,-62.48;Ji-Paraná,-10.88,-61.93;Machadinho D'Oeste,-9.44,-61.98;Ministro 
Andreazza,-11.20,-61.52;Mirante da Serra,-11.03,-62.67;Monte Negro,-10.25,-63.29;Nova Brasilândia D'Oeste,-11.72,-62.31;Nova
 Mamoré,-10.41,-65.33;Nova União,-10.91,-62.56;Novo Horizonte do Oeste,-11.70,-62.00;Ouro Preto do 
Oeste,-10.72,-62.26;Parecis,-12.18,-61.60;Pimenta Bueno,-11.67,-61.20;Pimenteiras do Oeste,-13.48,-61.05;Porto 
Velho,-8.76,-63.90,c;Presidente Médici,-11.17,-61.90;Primavera de Rondônia,-11.83,-61.32;Rio Crespo,-9.70,-62.90;Rolim de 
Moura,-11.73,-61.77;Santa Luzia D'Oeste,-11.91,-61.78;São Felipe D'Oeste,-11.90,-61.50;São Francisco do 
Guaporé,-12.05,-63.57;São Miguel do 
Guaporé,-11.70,-62.72;Seringueiras,-11.81,-63.02;Teixeirópolis,-10.91,-62.24;Theobroma,-10.25,-62.35;Urupá,-11.13,-62.36;Vale
 do Anari,-9.86,-62.19;Vale do Paraíso,-10.45,-62.14;Vilhena,-12.75,-60.15""",
    "RR": """Alto Alegre,2.99,-61.31;Amajari,3.65,-61.37;Boa 
Vista,2.82,-60.68,c;Bonfim,3.36,-59.83;Cantá,2.61,-60.61;Caracaraí,1.83,-61.13;Caroebe,0.88,-59.70;Iracema,2.18,-61.04;Mucajaí,2.44,-60.91;Normandia,3.89,-59.62;Pacaraima,4.48,-61.15;Rorainópolis,0.94,-60.44;São
 João da Baliza,0.95,-59.91;São Luiz,1.01,-60.04;Uiramutã,4.60,-60.18""",
    "RS": """Aceguá,-31.87,-54.16;Água 
Santa,-28.17,-52.03;Agudo,-29.64,-53.25;Ajuricaba,-28.23,-53.78;Alecrim,-27.66,-54.76;Alegrete,-29.79,-55.79;Alegria,-27.83,-54.06;Almirante
 Tamandaré do Sul,-28.11,-52.91;Alpestre,-27.25,-53.03;Alto Alegre,-28.78,-52.99;Alto 
Feliz,-29.39,-51.31;Alvorada,-29.99,-51.08;Amaral Ferrador,-30.88,-52.25;Ametista do Sul,-27.36,-53.18;André da 
Rocha,-28.63,-51.58;Anta Gorda,-28.97,-52.01;Antônio 
Prado,-28.86,-51.29;Arambaré,-30.91,-51.50;Araricá,-29.62,-50.93;Aratiba,-27.40,-52.30;Arroio do Meio,-29.40,-51.96;Arroio 
do Padre,-31.44,-52.42;Arroio do Sal,-29.54,-49.89;Arroio do Tigre,-29.33,-53.10;Arroio dos Ratos,-30.09,-51.73;Arroio 
Grande,-32.23,-53.09;Arvorezinha,-28.87,-52.18;Augusto 
Pestana,-28.52,-53.99;Áurea,-27.69,-52.05;Bagé,-31.33,-54.10;Balneário Pinhal,-30.24,-50.23;Barão,-29.37,-51.49;Barão de 
Cotegipe,-27.62,-52.38;Barão do Triunfo,-30.39,-51.74;Barra do Guarita,-27.19,-53.71;Barra do Quaraí,-30.20,-57.55;Barra do 
Ribeiro,-30.29,-51.30;Barra do Rio Azul,-27.41,-52.41;Barra Funda,-27.92,-53.04;Barracão,-27.67,-51.46;Barros 
Cassal,-29.09,-52.58;Benjamin Constant do Sul,-27.51,-52.60;Bento Gonçalves,-29.17,-51.52;Boa Vista das 
Missões,-27.67,-53.31;Boa Vista do Buricá,-27.67,-54.11;Boa Vista do Cadeado,-28.58,-53.81;Boa Vista do 
Incra,-28.82,-53.39;Boa Vista do Sul,-29.35,-51.67;Bom Jesus,-28.67,-50.43;Bom Princípio,-29.49,-51.35;Bom 
Progresso,-27.54,-53.87;Bom Retiro do Sul,-29.61,-51.95;Boqueirão do 
Leão,-29.30,-52.43;Bossoroca,-28.73,-54.90;Bozano,-28.37,-53.77;Braga,-27.62,-53.74;Brochier,-29.55,-51.59;Butiá,-30.12,-51.96;Caçapava
 do Sul,-30.51,-53.48;Cacequi,-29.89,-54.82;Cachoeira do Sul,-30.03,-52.89;Cachoeirinha,-29.95,-51.10;Cacique 
Doble,-27.77,-51.66;Caibaté,-28.29,-54.65;Caiçara,-27.28,-53.43;Camaquã,-30.85,-51.80;Camargo,-28.59,-52.20;Cambará do 
Sul,-29.05,-50.15;Campestre da Serra,-28.79,-51.09;Campina das Missões,-27.99,-54.84;Campinas do Sul,-27.72,-52.62;Campo 
Bom,-29.67,-51.06;Campo Novo,-27.68,-53.81;Campos Borges,-28.89,-53.00;Candelária,-29.67,-52.79;Cândido 
Godói,-27.95,-54.75;Candiota,-31.55,-53.68;Canela,-29.36,-50.81;Canguçu,-31.40,-52.68;Canoas,-29.91,-51.19;Canudos do 
Vale,-29.33,-52.24;Capão Bonito do Sul,-28.13,-51.40;Capão da Canoa,-29.76,-50.03;Capão do Cipó,-28.93,-54.56;Capão do 
Leão,-31.76,-52.49;Capela de Santana,-29.70,-51.33;Capitão,-29.27,-51.99;Capivari do 
Sul,-30.14,-50.52;Caraá,-29.79,-50.43;Carazinho,-28.30,-52.79;Carlos Barbosa,-29.30,-51.50;Carlos 
Gomes,-27.72,-51.91;Casca,-28.56,-51.98;Caseiros,-28.26,-51.69;Catuípe,-28.26,-54.01;Caxias do 
Sul,-29.16,-51.18;Centenário,-27.76,-52.00;Cerrito,-31.84,-52.80;Cerro Branco,-29.66,-52.94;Cerro Grande,-27.61,-53.17;Cerro
 Grande do Sul,-30.59,-51.74;Cerro 
Largo,-28.15,-54.74;Chapada,-28.06,-53.07;Charqueadas,-29.96,-51.63;Charrua,-27.95,-52.02;Chiapetta,-27.92,-53.94;Chuí,-33.69,-53.46;Chuvisca,-30.75,-51.97;Cidreira,-30.16,-50.23;Ciríaco,-28.34,-51.87;Colinas,-29.39,-51.86;Colorado,-28.53,-52.99;Condor,-28.21,-53.49;Constantina,-27.73,-52.99;Coqueiro
 Baixo,-29.18,-52.09;Coqueiros do Sul,-28.12,-52.78;Coronel Barros,-28.39,-54.07;Coronel Bicaco,-27.72,-53.70;Coronel 
Pilar,-29.27,-51.68;Cotiporã,-28.99,-51.70;Coxilha,-28.13,-52.30;Crissiumal,-27.50,-54.10;Cristal,-31.00,-52.04;Cristal do 
Sul,-27.45,-53.24;Cruz Alta,-28.64,-53.60;Cruzaltense,-27.67,-52.65;Cruzeiro do Sul,-29.51,-51.99;David 
Canabarro,-28.38,-51.85;Derrubadas,-27.26,-53.86;Dezesseis de Novembro,-28.22,-55.06;Dilermando de Aguiar,-29.71,-54.21;Dois
 Irmãos,-29.58,-51.09;Dois Irmãos das Missões,-27.66,-53.53;Dois Lajeados,-28.98,-51.84;Dom Feliciano,-30.70,-52.10;Dom 
Pedrito,-30.98,-54.67;Dom Pedro de Alcântara,-29.36,-49.85;Dona Francisca,-29.62,-53.36;Doutor Maurício 
Cardoso,-27.51,-54.36;Doutor Ricardo,-29.08,-52.00;Eldorado do Sul,-30.08,-51.62;Encantado,-29.24,-51.87;Encruzilhada do 
Sul,-30.54,-52.52;Engenho Velho,-27.71,-52.91;Entre Rios do 
Sul,-27.53,-52.73;Entre-Ijuís,-28.37,-54.27;Erebango,-27.85,-52.30;Erechim,-27.64,-52.27;Ernestina,-28.50,-52.58;Erval 
Grande,-27.39,-52.57;Erval Seco,-27.54,-53.50;Esmeralda,-28.05,-51.19;Esperança do 
Sul,-27.36,-53.99;Espumoso,-28.73,-52.85;Estação,-27.91,-52.26;Estância 
Velha,-29.65,-51.18;Esteio,-29.85,-51.18;Estrela,-29.50,-51.95;Estrela Velha,-29.17,-53.16;Eugênio de 
Castro,-28.53,-54.15;Fagundes Varela,-28.88,-51.70;Farroupilha,-29.22,-51.34;Faxinal do 
Soturno,-29.58,-53.45;Faxinalzinho,-27.42,-52.68;Fazenda Vilanova,-29.59,-51.82;Feliz,-29.45,-51.30;Flores da 
Cunha,-29.03,-51.19;Floriano Peixoto,-27.86,-52.08;Fontoura 
Xavier,-28.98,-52.34;Formigueiro,-30.00,-53.50;Forquetinha,-29.38,-52.10;Fortaleza dos Valos,-28.80,-53.22;Frederico 
Westphalen,-27.36,-53.40;Garibaldi,-29.26,-51.54;Garruchos,-28.19,-55.64;Gaurama,-27.59,-52.09;General 
Câmara,-29.90,-51.76;Gentil,-28.43,-52.03;Getúlio 
Vargas,-27.89,-52.23;Giruá,-28.03,-54.35;Glorinha,-29.88,-50.77;Gramado,-29.37,-50.88;Gramado dos 
Loureiros,-27.44,-52.91;Gramado 
Xavier,-29.27,-52.58;Gravataí,-29.94,-50.99;Guabiju,-28.54,-51.69;Guaíba,-30.11,-51.32;Guaporé,-28.84,-51.89;Guarani das 
Missões,-28.15,-54.56;Harmonia,-29.55,-51.42;Herval,-32.02,-53.39;Herveiras,-29.46,-52.66;Horizontina,-27.63,-54.31;Hulha 
Negra,-31.41,-53.87;Humaitá,-27.57,-53.97;Ibarama,-29.42,-53.13;Ibiaçá,-28.06,-51.86;Ibiraiaras,-28.37,-51.64;Ibirapuitã,-28.62,-52.52;Ibirubá,-28.63,-53.10;Igrejinha,-29.57,-50.79;Ijuí,-28.39,-53.92;Ilópolis,-28.93,-52.13;Imbé,-29.98,-50.13;Imigrante,-29.35,-51.77;Independência,-27.84,-54.19;Inhacorá,-27.88,-54.02;Ipê,-28.82,-51.29;Ipiranga
 do 
Sul,-27.94,-52.43;Iraí,-27.20,-53.25;Itaara,-29.60,-53.77;Itacurubi,-28.79,-55.24;Itapuca,-28.78,-52.17;Itaqui,-29.13,-56.55;Itati,-29.50,-50.10;Itatiba
 do 
Sul,-27.38,-52.45;Ivorá,-29.52,-53.58;Ivoti,-29.60,-51.15;Jaboticaba,-27.63,-53.28;Jacuizinho,-29.04,-53.07;Jacutinga,-27.73,-52.54;Jaguarão,-32.56,-53.38;Jaguari,-29.49,-54.70;Jaquirana,-28.88,-50.36;Jari,-29.29,-54.22;Jóia,-28.64,-54.11;Júlio
 de Castilhos,-29.23,-53.68;Lagoa Bonita do Sul,-29.49,-53.02;Lagoa dos Três Cantos,-28.57,-52.86;Lagoa 
Vermelha,-28.21,-51.52;Lagoão,-29.23,-52.80;Lajeado,-29.46,-51.96;Lajeado do Bugre,-27.69,-53.18;Lavras do 
Sul,-30.81,-53.89;Liberato Salzano,-27.60,-53.08;Lindolfo Collor,-29.59,-51.21;Linha 
Nova,-29.47,-51.20;Maçambará,-29.14,-56.07;Machadinho,-27.57,-51.67;Mampituba,-29.21,-49.93;Manoel 
Viana,-29.59,-55.48;Maquiné,-29.68,-50.21;Maratá,-29.55,-51.56;Marau,-28.45,-52.20;Marcelino Ramos,-27.47,-51.91;Mariana 
Pimentel,-30.35,-51.58;Mariano Moro,-27.36,-52.15;Marques de Souza,-29.33,-52.10;Mata,-29.56,-54.46;Mato 
Castelhano,-28.28,-52.19;Mato Leitão,-29.53,-52.13;Mato Queimado,-28.25,-54.62;Maximiliano de Almeida,-27.63,-51.80;Minas do
 Leão,-30.13,-52.04;Miraguaí,-27.50,-53.69;Montauri,-28.65,-52.08;Monte Alegre dos Campos,-28.68,-50.78;Monte Belo do 
Sul,-29.16,-51.63;Montenegro,-29.68,-51.47;Mormaço,-28.70,-52.70;Morrinhos do Sul,-29.36,-49.93;Morro 
Redondo,-31.59,-52.63;Morro Reuter,-29.54,-51.08;Mostardas,-31.11,-50.92;Muçum,-29.16,-51.87;Muitos 
Capões,-28.31,-51.18;Muliterno,-28.33,-51.77;Não-Me-Toque,-28.45,-52.82;Nicolau 
Vergueiro,-28.53,-52.47;Nonoai,-27.37,-52.78;Nova Alvorada,-28.68,-52.16;Nova Araçá,-28.65,-51.75;Nova 
Bassano,-28.73,-51.71;Nova Boa Vista,-27.99,-52.98;Nova Bréscia,-29.22,-52.03;Nova Candelária,-27.61,-54.11;Nova Esperança 
do Sul,-29.41,-54.83;Nova Hartz,-29.58,-50.91;Nova Pádua,-29.03,-51.31;Nova Palma,-29.47,-53.47;Nova 
Petrópolis,-29.37,-51.11;Nova Prata,-28.78,-51.61;Nova Ramada,-28.07,-53.70;Nova Roma do Sul,-28.99,-51.41;Nova Santa 
Rita,-29.85,-51.28;Novo Barreiro,-27.91,-53.11;Novo Cabrais,-29.73,-52.95;Novo Hamburgo,-29.69,-51.13;Novo 
Machado,-27.58,-54.50;Novo Tiradentes,-27.56,-53.18;Novo Xingu,-27.75,-53.06;Osório,-29.89,-50.27;Paim 
Filho,-27.71,-51.76;Palmares do Sul,-30.25,-50.51;Palmeira das 
Missões,-27.90,-53.31;Palmitinho,-27.36,-53.56;Panambi,-28.28,-53.50;Pantano 
Grande,-30.19,-52.37;Paraí,-28.60,-51.79;Paraíso do Sul,-29.67,-53.14;Pareci Novo,-29.64,-51.40;Parobé,-29.62,-50.83;Passa 
Sete,-29.46,-52.96;Passo do Sobrado,-29.75,-52.27;Passo Fundo,-28.26,-52.41;Paulo 
Bento,-27.71,-52.42;Paverama,-29.55,-51.73;Pedras Altas,-31.74,-53.58;Pedro 
Osório,-31.86,-52.82;Pejuçara,-28.43,-53.66;Pelotas,-31.76,-52.34;Picada Café,-29.45,-51.14;Pinhal,-27.51,-53.21;Pinhal da 
Serra,-27.88,-51.17;Pinhal Grande,-29.34,-53.32;Pinheirinho do Vale,-27.21,-53.61;Pinheiro Machado,-31.58,-53.38;Pinto 
Bandeira,-29.10,-51.45;Pirapó,-28.04,-55.20;Piratini,-31.45,-53.10;Planalto,-27.33,-53.06;Poço das 
Antas,-29.45,-51.67;Pontão,-28.06,-52.68;Ponte Preta,-27.66,-52.48;Portão,-29.70,-51.24;Porto Alegre,-30.03,-51.21,c;Porto 
Lucena,-27.86,-55.01;Porto Mauá,-27.58,-54.67;Porto Vera Cruz,-27.74,-54.90;Porto Xavier,-27.91,-55.14;Pouso 
Novo,-29.17,-52.21;Presidente Lucena,-29.52,-51.18;Progresso,-29.24,-52.32;Protásio 
Alves,-28.76,-51.48;Putinga,-29.00,-52.16;Quaraí,-30.38,-56.45;Quatro Irmãos,-27.83,-52.44;Quevedos,-29.35,-54.08;Quinze de 
Novembro,-28.75,-53.10;Redentora,-27.66,-53.64;Relvado,-29.12,-52.08;Restinga Sêca,-29.82,-53.38;Rio dos 
Índios,-27.30,-52.84;Rio Grande,-32.03,-52.11;Rio Pardo,-29.99,-52.37;Riozinho,-29.64,-50.45;Roca Sales,-29.29,-51.87;Rodeio
 Bonito,-27.47,-53.17;Rolador,-28.26,-54.82;Rolante,-29.65,-50.58;Ronda Alta,-27.78,-52.81;Rondinha,-27.83,-52.91;Roque 
Gonzales,-28.13,-55.03;Rosário do Sul,-30.25,-54.92;Sagrada Família,-27.71,-53.14;Saldanha Marinho,-28.39,-53.10;Salto do 
Jacuí,-29.10,-53.21;Salvador das Missões,-28.12,-54.84;Salvador do Sul,-29.44,-51.51;Sananduva,-27.95,-51.81;Sant'Ana do 
Livramento,-30.88,-55.54;Santa Bárbara do Sul,-28.37,-53.25;Santa Cecília do Sul,-28.16,-51.93;Santa Clara do 
Sul,-29.47,-52.08;Santa Cruz do Sul,-29.72,-52.43;Santa Margarida do Sul,-30.34,-54.08;Santa Maria,-29.69,-53.81;Santa Maria
 do Herval,-29.49,-50.99;Santa Rosa,-27.87,-54.48;Santa Tereza,-29.17,-51.74;Santa Vitória do Palmar,-33.52,-53.37;Santana 
da Boa Vista,-30.87,-53.11;Santiago,-29.19,-54.87;Santo Ângelo,-28.30,-54.27;Santo Antônio da Patrulha,-29.83,-50.52;Santo 
Antônio das Missões,-28.51,-55.23;Santo Antônio do Palma,-28.50,-52.03;Santo Antônio do Planalto,-28.40,-52.70;Santo 
Augusto,-27.85,-53.78;Santo Cristo,-27.83,-54.66;Santo Expedito do Sul,-27.91,-51.64;São Borja,-28.66,-56.00;São Domingos do
 Sul,-28.53,-51.89;São Francisco de Assis,-29.55,-55.13;São Francisco de Paula,-29.44,-50.58;São Gabriel,-30.33,-54.32;São 
Jerônimo,-29.97,-51.73;São João da Urtiga,-27.82,-51.83;São João do Polêsine,-29.62,-53.44;São Jorge,-28.50,-51.71;São José 
das Missões,-27.78,-53.12;São José do Herval,-29.05,-52.30;São José do Hortêncio,-29.53,-51.24;São José do 
Inhacorá,-27.73,-54.13;São José do Norte,-32.02,-52.03;São José do Ouro,-27.77,-51.60;São José do Sul,-29.54,-51.48;São José
 dos Ausentes,-28.75,-50.07;São Leopoldo,-29.75,-51.15;São Lourenço do Sul,-31.36,-51.97;São Luiz Gonzaga,-28.41,-54.96;São 
Marcos,-28.97,-51.07;São Martinho,-27.71,-53.97;São Martinho da Serra,-29.54,-53.86;São Miguel das Missões,-28.56,-54.56;São
 Nicolau,-28.18,-55.27;São Paulo das Missões,-28.02,-54.94;São Pedro da Serra,-29.42,-51.51;São Pedro das 
Missões,-27.77,-53.25;São Pedro do Butiá,-28.12,-54.89;São Pedro do Sul,-29.62,-54.19;São Sebastião do Caí,-29.59,-51.37;São
 Sepé,-30.16,-53.56;São Valentim,-27.56,-52.52;São Valentim do Sul,-29.05,-51.77;São Valério do Sul,-27.79,-53.94;São 
Vendelino,-29.37,-51.37;São Vicente do Sul,-29.69,-54.68;Sapiranga,-29.63,-51.01;Sapucaia do 
Sul,-29.83,-51.15;Sarandi,-27.94,-52.92;Seberi,-27.48,-53.40;Sede 
Nova,-27.64,-53.95;Segredo,-29.35,-52.98;Selbach,-28.63,-52.95;Senador Salgado Filho,-28.02,-54.55;Sentinela do 
Sul,-30.61,-51.59;Serafina Corrêa,-28.71,-51.94;Sério,-29.39,-52.27;Sertão,-27.98,-52.26;Sertão Santana,-30.46,-51.60;Sete 
de Setembro,-28.14,-54.46;Severiano de Almeida,-27.44,-52.12;Silveira 
Martins,-29.65,-53.59;Sinimbu,-29.54,-52.53;Sobradinho,-29.42,-53.03;Soledade,-28.83,-52.51;Tabaí,-29.64,-51.68;Tapejara,-28.07,-52.01;Tapera,-28.63,-52.86;Tapes,-30.67,-51.40;Taquara,-29.65,-50.78;Taquari,-29.79,-51.87;Taquaruçu
 do Sul,-27.40,-53.47;Tavares,-31.28,-51.09;Tenente Portela,-27.37,-53.76;Terra de 
Areia,-29.58,-50.06;Teutônia,-29.45,-51.80;Tio Hugo,-28.57,-52.60;Tiradentes do 
Sul,-27.40,-54.08;Toropi,-29.48,-54.22;Torres,-29.33,-49.73;Tramandaí,-29.98,-50.13;Travesseiro,-29.30,-52.05;Três 
Arroios,-27.50,-52.14;Três Cachoeiras,-29.45,-49.93;Três Coroas,-29.51,-50.77;Três de Maio,-27.78,-54.24;Três 
Forquilhas,-29.54,-50.07;Três Palmeiras,-27.61,-52.84;Três Passos,-27.46,-53.93;Trindade do 
Sul,-27.52,-52.90;Triunfo,-29.93,-51.71;Tucunduva,-27.66,-54.44;Tunas,-29.10,-52.95;Tupanci do 
Sul,-27.92,-51.54;Tupanciretã,-29.09,-53.84;Tupandi,-29.48,-51.42;Tuparendi,-27.76,-54.48;Turuçu,-31.42,-52.17;Ubiretama,-28.04,-54.69;União
 da Serra,-28.78,-52.02;Unistalda,-29.04,-55.15;Uruguaiana,-29.76,-57.09;Vacaria,-28.51,-50.94;Vale do 
Sol,-29.60,-52.68;Vale Real,-29.39,-51.26;Vale Verde,-29.79,-52.19;Vanini,-28.48,-51.84;Venâncio Aires,-29.61,-52.19;Vera 
Cruz,-29.72,-52.52;Veranópolis,-28.93,-51.55;Vespasiano 
Corrêa,-29.07,-51.86;Viadutos,-27.57,-52.02;Viamão,-30.08,-51.02;Vicente Dutra,-27.16,-53.40;Victor 
Graeff,-28.56,-52.75;Vila Flores,-28.86,-51.55;Vila Lângaro,-28.11,-52.14;Vila Maria,-28.54,-52.15;Vila Nova do 
Sul,-30.35,-53.88;Vista Alegre,-27.37,-53.49;Vista Alegre do Prata,-28.81,-51.79;Vista Gaúcha,-27.29,-53.70;Vitória das 
Missões,-28.35,-54.50;Westfália,-29.43,-51.76;Xangri-lá,-29.81,-50.05""",
    "SC": """Abdon Batista,-27.61,-51.02;Abelardo Luz,-26.57,-52.32;Agrolândia,-27.41,-49.82;Agronômica,-27.27,-49.71;Água 
Doce,-27.00,-51.55;Águas de Chapecó,-27.08,-52.98;Águas Frias,-26.88,-52.86;Águas Mornas,-27.70,-48.82;Alfredo 
Wagner,-27.70,-49.33;Alto Bela Vista,-27.43,-51.90;Anchieta,-26.54,-53.33;Angelina,-27.57,-48.99;Anita 
Garibaldi,-27.69,-51.13;Anitápolis,-27.90,-49.13;Antônio 
Carlos,-27.52,-48.77;Apiúna,-27.04,-49.39;Arabutã,-27.16,-52.14;Araquari,-26.38,-48.72;Araranguá,-28.94,-49.49;Armazém,-28.24,-49.02;Arroio
 Trinta,-26.93,-51.34;Arvoredo,-27.07,-52.45;Ascurra,-26.95,-49.38;Atalanta,-27.42,-49.78;Aurora,-27.31,-49.63;Balneário 
Arroio do Silva,-28.98,-49.42;Balneário Barra do Sul,-26.46,-48.61;Balneário Camboriú,-26.99,-48.64;Balneário 
Gaivota,-29.15,-49.58;Balneário Piçarras,-26.76,-48.67;Balneário Rincão,-28.83,-49.24;Bandeirante,-26.77,-53.64;Barra 
Bonita,-26.65,-53.44;Barra Velha,-26.64,-48.69;Bela Vista do Toldo,-26.27,-50.47;Belmonte,-26.84,-53.58;Benedito 
Novo,-26.78,-49.36;Biguaçu,-27.50,-48.66;Blumenau,-26.92,-49.07;Bocaina do Sul,-27.75,-49.94;Bom Jardim da 
Serra,-28.34,-49.64;Bom Jesus,-26.73,-52.39;Bom Jesus do Oeste,-26.69,-53.10;Bom 
Retiro,-27.80,-49.49;Bombinhas,-27.14,-48.51;Botuverá,-27.20,-49.07;Braço do Norte,-28.27,-49.17;Braço do 
Trombudo,-27.36,-49.88;Brunópolis,-27.31,-50.87;Brusque,-27.10,-48.91;Caçador,-26.78,-51.01;Caibi,-27.07,-53.25;Calmon,-26.59,-51.09;Camboriú,-27.02,-48.65;Campo
 Alegre,-26.20,-49.27;Campo Belo do Sul,-27.90,-50.76;Campo Erê,-26.39,-53.09;Campos 
Novos,-27.40,-51.23;Canelinha,-27.26,-48.77;Canoinhas,-26.18,-50.40;Capão Alto,-27.94,-50.51;Capinzal,-27.35,-51.61;Capivari
 de Baixo,-28.45,-48.96;Catanduvas,-27.07,-51.66;Caxambu do Sul,-27.16,-52.88;Celso Ramos,-27.63,-51.34;Cerro 
Negro,-27.79,-50.87;Chapadão do Lageado,-27.59,-49.55;Chapecó,-27.10,-52.62;Cocal do 
Sul,-28.60,-49.33;Concórdia,-27.23,-52.03;Cordilheira Alta,-26.98,-52.61;Coronel Freitas,-26.91,-52.70;Coronel 
Martins,-26.51,-52.67;Correia Pinto,-27.59,-50.36;Corupá,-26.42,-49.25;Criciúma,-28.67,-49.37;Cunha 
Porã,-26.89,-53.17;Cunhataí,-26.97,-53.09;Curitibanos,-27.28,-50.58;Descanso,-26.83,-53.50;Dionísio 
Cerqueira,-26.26,-53.64;Dona Emma,-26.98,-49.73;Doutor Pedrinho,-26.72,-49.48;Entre 
Rios,-26.72,-52.56;Ermo,-28.99,-49.64;Erval Velho,-27.27,-51.44;Faxinal dos Guedes,-26.85,-52.26;Flor do 
Sertão,-26.78,-53.35;Florianópolis,-27.59,-48.55,c;Formosa do 
Sul,-26.65,-52.79;Forquilhinha,-28.75,-49.48;Fraiburgo,-27.02,-50.92;Frei 
Rogério,-27.18,-50.81;Galvão,-26.45,-52.69;Garopaba,-28.03,-48.62;Garuva,-26.03,-48.85;Gaspar,-26.93,-48.95;Governador Celso
 Ramos,-27.32,-48.56;Grão 
Pará,-28.18,-49.23;Gravatal,-28.32,-49.04;Guabiruba,-27.08,-48.98;Guaraciaba,-26.60,-53.52;Guaramirim,-26.47,-49.00;Guarujá 
do Sul,-26.39,-53.53;Guatambú,-27.13,-52.79;Herval 
d'Oeste,-27.19,-51.49;Ibiam,-27.18,-51.24;Ibicaré,-27.09,-51.37;Ibirama,-27.05,-49.52;Içara,-28.71,-49.31;Ilhota,-26.90,-48.83;Imaruí,-28.33,-48.82;Imbituba,-28.23,-48.67;Imbuia,-27.49,-49.42;Indaial,-26.90,-49.24;Iomerê,-27.00,-51.24;Ipira,-27.40,-51.78;Iporã
 do 
Oeste,-26.99,-53.54;Ipuaçu,-26.64,-52.46;Ipumirim,-27.08,-52.13;Iraceminha,-26.82,-53.28;Irani,-27.03,-51.90;Irati,-26.65,-52.90;Irineópolis,-26.24,-50.80;Itá,-27.29,-52.32;Itaiópolis,-26.34,-49.91;Itajaí,-26.91,-48.67;Itapema,-27.09,-48.62;Itapiranga,-27.17,-53.72;Itapoá,-26.12,-48.62;Ituporanga,-27.41,-49.60;Jaborá,-27.18,-51.73;Jacinto
 Machado,-29.00,-49.76;Jaguaruna,-28.61,-49.03;Jaraguá do 
Sul,-26.49,-49.07;Jardinópolis,-26.72,-52.86;Joaçaba,-27.17,-51.51;Joinville,-26.30,-48.85;José 
Boiteux,-26.96,-49.63;Jupiá,-26.39,-52.73;Lacerdópolis,-27.26,-51.56;Lages,-27.82,-50.33;Laguna,-28.48,-48.78;Lajeado 
Grande,-26.86,-52.56;Laurentino,-27.22,-49.73;Lauro Muller,-28.39,-49.40;Lebon Régis,-26.93,-50.69;Leoberto 
Leal,-27.51,-49.28;Lindóia do Sul,-27.05,-52.07;Lontras,-27.17,-49.53;Luiz 
Alves,-26.72,-48.93;Luzerna,-27.13,-51.47;Macieira,-26.86,-51.37;Mafra,-26.12,-49.81;Major Gercino,-27.42,-48.95;Major 
Vieira,-26.37,-50.33;Maracajá,-28.85,-49.46;Maravilha,-26.77,-53.17;Marema,-26.80,-52.63;Massaranduba,-26.61,-49.01;Matos 
Costa,-26.47,-51.15;Meleiro,-28.82,-49.64;Mirim Doce,-27.20,-50.08;Modelo,-26.77,-53.04;Mondaí,-27.10,-53.40;Monte 
Carlo,-27.22,-50.98;Monte Castelo,-26.46,-50.23;Morro da Fumaça,-28.65,-49.22;Morro 
Grande,-28.80,-49.72;Navegantes,-26.89,-48.65;Nova Erechim,-26.90,-52.91;Nova Itaberaba,-26.94,-52.81;Nova 
Trento,-27.28,-48.93;Nova Veneza,-28.63,-49.51;Novo Horizonte,-26.44,-52.83;Orleans,-28.35,-49.30;Otacílio 
Costa,-27.48,-50.12;Ouro,-27.34,-51.62;Ouro 
Verde,-26.69,-52.31;Paial,-27.25,-52.50;Painel,-27.92,-50.10;Palhoça,-27.65,-48.67;Palma 
Sola,-26.35,-53.28;Palmeira,-27.58,-50.16;Palmitos,-27.07,-53.16;Papanduva,-26.38,-50.14;Paraíso,-26.62,-53.67;Passo de 
Torres,-29.31,-49.72;Passos Maia,-26.78,-52.06;Paulo Lopes,-27.96,-48.69;Pedras 
Grandes,-28.43,-49.19;Penha,-26.78,-48.65;Peritiba,-27.38,-51.90;Pescaria 
Brava,-28.40,-48.89;Petrolândia,-27.53,-49.69;Pinhalzinho,-26.85,-52.99;Pinheiro 
Preto,-27.05,-51.22;Piratuba,-27.42,-51.77;Planalto Alegre,-27.07,-52.87;Pomerode,-26.74,-49.18;Ponte 
Alta,-27.48,-50.38;Ponte Alta do Norte,-27.16,-50.47;Ponte Serrada,-26.87,-52.01;Porto Belo,-27.16,-48.55;Porto 
União,-26.25,-51.08;Pouso Redondo,-27.26,-49.93;Praia Grande,-29.19,-49.95;Presidente Castello 
Branco,-27.22,-51.81;Presidente Getúlio,-27.05,-49.62;Presidente 
Nereu,-27.28,-49.39;Princesa,-26.44,-53.60;Quilombo,-26.73,-52.72;Rancho Queimado,-27.67,-49.02;Rio das 
Antas,-26.89,-51.07;Rio do Campo,-26.95,-50.14;Rio do Oeste,-27.20,-49.80;Rio do Sul,-27.22,-49.64;Rio dos 
Cedros,-26.74,-49.27;Rio Fortuna,-28.12,-49.11;Rio Negrinho,-26.26,-49.52;Rio 
Rufino,-27.86,-49.78;Riqueza,-27.07,-53.33;Rodeio,-26.92,-49.36;Romelândia,-26.68,-53.32;Salete,-26.98,-50.00;Saltinho,-26.60,-53.06;Salto
 Veloso,-26.90,-51.40;Sangão,-28.63,-49.13;Santa Cecília,-26.96,-50.43;Santa Helena,-26.94,-53.62;Santa Rosa de 
Lima,-28.03,-49.13;Santa Rosa do Sul,-29.13,-49.71;Santa Terezinha,-26.78,-50.01;Santa Terezinha do 
Progresso,-26.62,-53.20;Santiago do Sul,-26.64,-52.68;Santo Amaro da Imperatriz,-27.69,-48.78;São Bento do 
Sul,-26.25,-49.38;São Bernardino,-26.47,-52.97;São Bonifácio,-27.90,-48.93;São Carlos,-27.08,-53.00;São Cristovão do 
Sul,-27.27,-50.44;São Domingos,-26.55,-52.53;São Francisco do Sul,-26.26,-48.63;São João Batista,-27.28,-48.85;São João do 
Itaperiú,-26.62,-48.77;São João do Oeste,-27.10,-53.60;São João do Sul,-29.22,-49.81;São Joaquim,-28.29,-49.95;São 
José,-27.61,-48.64;São José do Cedro,-26.46,-53.50;São José do Cerrito,-27.66,-50.57;São Lourenço do Oeste,-26.36,-52.85;São
 Ludgero,-28.31,-49.18;São Martinho,-28.16,-48.99;São Miguel da Boa Vista,-26.69,-53.25;São Miguel do 
Oeste,-26.72,-53.52;São Pedro de 
Alcântara,-27.57,-48.80;Saudades,-26.93,-53.00;Schroeder,-26.41,-49.07;Seara,-27.16,-52.30;Serra 
Alta,-26.72,-53.04;Siderópolis,-28.60,-49.43;Sombrio,-29.11,-49.63;Sul 
Brasil,-26.74,-52.96;Taió,-27.12,-49.99;Tangará,-27.10,-51.25;Tigrinhos,-26.69,-53.15;Tijucas,-27.24,-48.63;Timbé do 
Sul,-28.83,-49.84;Timbó,-26.82,-49.27;Timbó Grande,-26.61,-50.66;Três Barras,-26.11,-50.32;Treviso,-28.51,-49.46;Treze de 
Maio,-28.55,-49.16;Treze Tílias,-27.00,-51.41;Trombudo 
Central,-27.30,-49.79;Tubarão,-28.47,-49.01;Tunápolis,-26.97,-53.64;Turvo,-28.93,-49.68;União do 
Oeste,-26.76,-52.85;Urubici,-28.02,-49.59;Urupema,-27.96,-49.87;Urussanga,-28.52,-49.32;Vargeão,-26.86,-52.15;Vargem,-27.49,-50.97;Vargem
 Bonita,-27.01,-51.74;Vidal Ramos,-27.39,-49.36;Videira,-27.01,-51.15;Vitor 
Meireles,-26.88,-49.83;Witmarsum,-26.93,-49.79;Xanxerê,-26.87,-52.40;Xavantina,-27.07,-52.34;Xaxim,-26.96,-52.54;Zortéa,-27.45,-51.55""",
    "SE": """Amparo de São Francisco,-10.13,-36.94;Aquidabã,-10.28,-37.01;Aracaju,-10.91,-37.07,c;Arauá,-11.26,-37.62;Areia 
Branca,-10.76,-37.33;Barra dos Coqueiros,-10.90,-37.03;Boquim,-11.14,-37.62;Brejo Grande,-10.43,-36.46;Campo do 
Brito,-10.74,-37.50;Canhoba,-10.14,-36.98;Canindé de São 
Francisco,-9.65,-37.79;Capela,-10.51,-37.06;Carira,-10.35,-37.70;Carmópolis,-10.64,-36.99;Cedro de São 
João,-10.25,-36.89;Cristinápolis,-11.47,-37.76;Cumbe,-10.35,-37.18;Divina Pastora,-10.68,-37.15;Estância,-11.27,-37.45;Feira
 Nova,-10.26,-37.31;Frei Paulo,-10.55,-37.53;Gararu,-9.97,-37.09;General Maynard,-10.68,-36.98;Gracho 
Cardoso,-10.23,-37.20;Ilha das 
Flores,-10.44,-36.55;Indiaroba,-11.52,-37.52;Itabaiana,-10.68,-37.43;Itabaianinha,-11.27,-37.79;Itabi,-10.12,-37.11;Itaporanga
 
d'Ajuda,-10.99,-37.31;Japaratuba,-10.58,-36.94;Japoatã,-10.35,-36.80;Lagarto,-10.91,-37.67;Laranjeiras,-10.80,-37.17;Macambira,-10.66,-37.54;Malhada
 dos Bois,-10.34,-36.93;Malhador,-10.66,-37.30;Maruim,-10.73,-37.09;Moita Bonita,-10.58,-37.35;Monte Alegre de 
Sergipe,-10.03,-37.56;Muribeca,-10.43,-36.96;Neópolis,-10.32,-36.59;Nossa Senhora Aparecida,-10.39,-37.45;Nossa Senhora da 
Glória,-10.22,-37.42;Nossa Senhora das Dores,-10.49,-37.20;Nossa Senhora de Lourdes,-10.08,-37.06;Nossa Senhora do 
Socorro,-10.85,-37.12;Pacatuba,-10.45,-36.65;Pedra 
Mole,-10.61,-37.69;Pedrinhas,-11.19,-37.68;Pinhão,-10.57,-37.72;Pirambu,-10.72,-36.85;Poço Redondo,-9.81,-37.68;Poço 
Verde,-10.72,-38.18;Porto da Folha,-9.92,-37.28;Propriá,-10.21,-36.84;Riachão do 
Dantas,-11.07,-37.73;Riachuelo,-10.73,-37.20;Ribeirópolis,-10.54,-37.44;Rosário do 
Catete,-10.69,-37.04;Salgado,-11.03,-37.48;Santa Luzia do Itanhy,-11.35,-37.46;Santa Rosa de Lima,-10.64,-37.19;Santana do 
São Francisco,-10.29,-36.61;Santo Amaro das Brotas,-10.79,-37.06;São Cristóvão,-11.01,-37.20;São Domingos,-10.79,-37.57;São 
Francisco,-10.34,-36.89;São Miguel do Aleixo,-10.38,-37.38;Simão 
Dias,-10.74,-37.81;Siriri,-10.60,-37.11;Telha,-10.21,-36.88;Tobias Barreto,-11.18,-38.00;Tomar do 
Geru,-11.37,-37.84;Umbaúba,-11.38,-37.66""",
    "SP": """Adamantina,-21.68,-51.07;Adolfo,-21.23,-49.65;Aguaí,-22.06,-46.97;Águas da Prata,-21.93,-46.72;Águas de 
Lindóia,-22.47,-46.63;Águas de Santa Bárbara,-22.88,-49.24;Águas de São 
Pedro,-22.60,-47.87;Agudos,-22.47,-48.99;Alambari,-23.55,-47.90;Alfredo 
Marcondes,-21.95,-51.41;Altair,-20.52,-49.06;Altinópolis,-21.02,-47.37;Alto 
Alegre,-21.58,-50.17;Alumínio,-23.53,-47.25;Álvares Florence,-20.32,-49.91;Álvares Machado,-22.08,-51.47;Álvaro de 
Carvalho,-22.08,-49.72;Alvinlândia,-22.44,-49.76;Americana,-22.74,-47.33;Américo Brasiliense,-21.73,-48.11;Américo de 
Campos,-20.30,-49.74;Amparo,-22.71,-46.77;Analândia,-22.13,-47.66;Andradina,-20.89,-51.38;Angatuba,-23.49,-48.41;Anhembi,-22.79,-48.13;Anhumas,-22.29,-51.39;Aparecida,-22.85,-45.23;Aparecida
 d'Oeste,-20.45,-50.88;Apiaí,-24.51,-48.84;Araçariguama,-23.44,-47.06;Araçatuba,-21.21,-50.44;Araçoiaba da 
Serra,-23.50,-47.62;Aramina,-20.09,-47.79;Arandu,-23.14,-49.05;Arapeí,-22.67,-44.44;Araraquara,-21.78,-48.18;Araras,-22.36,-47.38;Arco-Íris,-21.77,-50.47;Arealva,-22.03,-48.91;Areias,-22.58,-44.70;Areiópolis,-22.67,-48.67;Ariranha,-21.19,-48.79;Artur
 
Nogueira,-22.57,-47.17;Arujá,-23.40,-46.32;Aspásia,-20.16,-50.73;Assis,-22.66,-50.42;Atibaia,-23.12,-46.56;Auriflama,-20.68,-50.56;Avaí,-22.15,-49.34;Avanhandava,-21.46,-49.95;Avaré,-23.11,-48.93;Bady
 Bassitt,-20.92,-49.44;Balbinos,-21.90,-49.36;Bálsamo,-20.73,-49.59;Bananal,-22.68,-44.33;Barão de 
Antonina,-23.63,-49.56;Barbosa,-21.27,-49.95;Bariri,-22.07,-48.74;Barra Bonita,-22.49,-48.56;Barra do 
Chapéu,-24.47,-49.02;Barra do 
Turvo,-24.76,-48.50;Barretos,-20.55,-48.57;Barrinha,-21.19,-48.16;Barueri,-23.51,-46.88;Bastos,-21.92,-50.74;Batatais,-20.89,-47.59;Bauru,-22.32,-49.09;Bebedouro,-20.95,-48.48;Bento
 de Abreu,-21.27,-50.81;Bernardino de 
Campos,-23.02,-49.47;Bertioga,-23.85,-46.14;Bilac,-21.40,-50.47;Birigui,-21.29,-50.34;Biritiba-Mirim,-23.57,-46.04;Boa 
Esperança do Sul,-21.99,-48.39;Bocaina,-22.14,-48.52;Bofete,-23.11,-48.26;Boituva,-23.29,-47.68;Bom Jesus dos 
Perdões,-23.14,-46.47;Bom Sucesso de 
Itararé,-24.32,-49.15;Borá,-22.27,-50.54;Boracéia,-22.19,-48.78;Borborema,-21.62,-49.07;Borebi,-22.57,-48.97;Botucatu,-22.88,-48.44;Bragança
 Paulista,-22.95,-46.54;Braúna,-21.50,-50.32;Brejo 
Alegre,-21.17,-50.19;Brodowski,-20.98,-47.66;Brotas,-22.28,-48.13;Buri,-23.80,-48.60;Buritama,-21.07,-50.15;Buritizal,-20.19,-47.71;Cabrália
 Paulista,-22.46,-49.34;Cabreúva,-23.31,-47.14;Caçapava,-23.10,-45.71;Cachoeira 
Paulista,-22.67,-45.02;Caconde,-21.53,-46.64;Cafelândia,-21.80,-49.61;Caiabu,-22.01,-51.24;Caieiras,-23.36,-46.74;Caiuá,-21.83,-52.00;Cajamar,-23.36,-46.88;Cajati,-24.73,-48.12;Cajobi,-20.88,-48.81;Cajuru,-21.27,-47.30;Campina
 do Monte Alegre,-23.59,-48.48;Campinas,-22.91,-47.07;Campo Limpo Paulista,-23.21,-46.79;Campos do 
Jordão,-22.73,-45.58;Campos Novos Paulista,-22.60,-50.00;Cananéia,-25.01,-47.93;Canas,-22.70,-45.05;Cândido 
Mota,-22.75,-50.39;Cândido Rodrigues,-21.33,-48.63;Canitar,-23.00,-49.78;Capão Bonito,-24.01,-48.35;Capela do 
Alto,-23.47,-47.74;Capivari,-23.00,-47.51;Caraguatatuba,-23.61,-45.41;Carapicuíba,-23.52,-46.84;Cardoso,-20.08,-49.92;Casa 
Branca,-21.77,-47.09;Cássia dos 
Coqueiros,-21.28,-47.16;Castilho,-20.87,-51.49;Catanduva,-21.13,-48.98;Catiguá,-21.05,-49.06;Cedral,-20.90,-49.27;Cerqueira 
César,-23.04,-49.17;Cerquilho,-23.17,-47.75;Cesário 
Lange,-23.23,-47.95;Charqueada,-22.51,-47.78;Chavantes,-23.04,-49.71;Clementina,-21.56,-50.45;Colina,-20.71,-48.54;Colômbia,-20.18,-48.69;Conchal,-22.34,-47.17;Conchas,-23.02,-48.01;Cordeirópolis,-22.48,-47.45;Coroados,-21.35,-50.29;Coronel
 
Macedo,-23.63,-49.31;Corumbataí,-22.22,-47.62;Cosmópolis,-22.64,-47.19;Cosmorama,-20.48,-49.78;Cotia,-23.60,-46.92;Cravinhos,-21.34,-47.73;Cristais
 
Paulista,-20.40,-47.42;Cruzália,-22.74,-50.79;Cruzeiro,-22.57,-44.97;Cubatão,-23.89,-46.42;Cunha,-23.07,-44.96;Descalvado,-21.90,-47.62;Diadema,-23.68,-46.62;Dirce
 Reis,-20.46,-50.61;Divinolândia,-21.66,-46.74;Dobrada,-21.52,-48.39;Dois 
Córregos,-22.37,-48.38;Dolcinópolis,-20.12,-50.51;Dourado,-22.10,-48.32;Dracena,-21.48,-51.53;Duartina,-22.41,-49.41;Dumont,-21.23,-47.98;Echaporã,-22.43,-50.20;Eldorado,-24.53,-48.11;Elias
 Fausto,-23.04,-47.37;Elisiário,-21.17,-49.11;Embaúba,-20.98,-48.83;Embu das 
Artes,-23.64,-46.86;Embu-Guaçu,-23.83,-46.81;Emilianópolis,-21.83,-51.48;Engenheiro Coelho,-22.48,-47.21;Espírito Santo do 
Pinhal,-22.19,-46.75;Espírito Santo do Turvo,-22.69,-49.43;Estiva Gerbi,-22.27,-46.95;Estrela d'Oeste,-20.29,-50.40;Estrela 
do Norte,-22.49,-51.66;Euclides da Cunha Paulista,-22.55,-52.59;Fartura,-23.39,-49.51;Fernando 
Prestes,-21.27,-48.69;Fernandópolis,-20.28,-50.25;Fernão,-22.36,-49.52;Ferraz de Vasconcelos,-23.54,-46.37;Flora 
Rica,-21.67,-51.38;Floreal,-20.68,-50.15;Flórida 
Paulista,-21.61,-51.17;Florínia,-22.87,-50.68;Franca,-20.54,-47.40;Francisco Morato,-23.28,-46.74;Franco da 
Rocha,-23.32,-46.73;Gabriel Monteiro,-21.53,-50.56;Gália,-22.29,-49.55;Garça,-22.21,-49.65;Gastão 
Vidigal,-20.79,-50.19;Gavião Peixoto,-21.84,-48.50;General 
Salgado,-20.65,-50.36;Getulina,-21.80,-49.93;Glicério,-21.38,-50.21;Guaiçara,-21.62,-49.80;Guaimbê,-21.91,-49.90;Guaíra,-20.32,-48.31;Guapiaçu,-20.80,-49.22;Guapiara,-24.19,-48.53;Guará,-20.43,-47.82;Guaraçaí,-21.03,-51.21;Guaraci,-20.50,-48.94;Guarani
 
d'Oeste,-20.07,-50.34;Guarantã,-21.89,-49.59;Guararapes,-21.25,-50.65;Guararema,-23.41,-46.04;Guaratinguetá,-22.81,-45.19;Guareí,-23.37,-48.18;Guariba,-21.36,-48.23;Guarujá,-23.99,-46.26;Guarulhos,-23.45,-46.53;Guatapará,-21.49,-48.04;Guzolândia,-20.65,-50.66;Herculândia,-22.00,-50.39;Holambra,-22.64,-47.05;Hortolândia,-22.85,-47.21;Iacanga,-21.89,-49.03;Iacri,-21.86,-50.69;Iaras,-22.87,-49.16;Ibaté,-21.96,-47.99;Ibirá,-21.08,-49.24;Ibirarema,-22.82,-50.07;Ibitinga,-21.76,-48.83;Ibiúna,-23.66,-47.22;Icém,-20.34,-49.19;Iepê,-22.66,-51.08;Igaraçu
 do Tietê,-22.51,-48.56;Igarapava,-20.04,-47.75;Igaratá,-23.20,-46.16;Iguape,-24.70,-47.55;Ilha Comprida,-24.73,-47.54;Ilha 
Solteira,-20.43,-51.34;Ilhabela,-23.78,-45.36;Indaiatuba,-23.08,-47.21;Indiana,-22.17,-51.26;Indiaporã,-19.98,-50.29;Inúbia 
Paulista,-21.77,-50.96;Ipaussu,-23.06,-49.63;Iperó,-23.35,-47.69;Ipeúna,-22.44,-47.72;Ipiguá,-20.66,-49.38;Iporanga,-24.58,-48.60;Ipuã,-20.44,-48.01;Iracemápolis,-22.58,-47.52;Irapuã,-21.28,-49.42;Irapuru,-21.57,-51.35;Itaberá,-23.86,-49.14;Itaí,-23.42,-49.09;Itajobi,-21.31,-49.06;Itaju,-21.99,-48.81;Itanhaém,-24.17,-46.79;Itaóca,-24.64,-48.84;Itapecerica
 da 
Serra,-23.72,-46.86;Itapetininga,-23.59,-48.05;Itapeva,-23.98,-48.88;Itapevi,-23.55,-46.93;Itapira,-22.44,-46.82;Itapirapuã 
Paulista,-24.57,-49.17;Itápolis,-21.59,-48.81;Itaporanga,-23.70,-49.48;Itapuí,-22.23,-48.72;Itapura,-20.64,-51.51;Itaquaquecetuba,-23.48,-46.35;Itararé,-24.11,-49.34;Itariri,-24.28,-47.17;Itatiba,-23.00,-46.85;Itatinga,-23.10,-48.62;Itirapina,-22.26,-47.82;Itirapuã,-20.64,-47.22;Itobi,-21.73,-46.97;Itu,-23.25,-47.29;Itupeva,-23.15,-47.06;Ituverava,-20.34,-47.79;Jaborandi,-20.69,-48.41;Jaboticabal,-21.25,-48.33;Jacareí,-23.30,-45.97;Jaci,-20.88,-49.58;Jacupiranga,-24.70,-48.01;Jaguariúna,-22.70,-46.99;Jales,-20.27,-50.55;Jambeiro,-23.25,-45.69;Jandira,-23.53,-46.90;Jardinópolis,-21.02,-47.76;Jarinu,-23.10,-46.73;Jaú,-22.29,-48.56;Jeriquara,-20.31,-47.59;Joanópolis,-22.93,-46.27;João
 Ramalho,-22.25,-50.77;José Bonifácio,-21.06,-49.69;Júlio 
Mesquita,-22.01,-49.79;Jumirim,-23.09,-47.79;Jundiaí,-23.19,-46.90;Junqueirópolis,-21.51,-51.43;Juquiá,-24.31,-47.64;Juquitiba,-23.92,-47.07;Lagoinha,-23.08,-45.19;Laranjal
 Paulista,-23.05,-47.84;Lavínia,-21.16,-51.04;Lavrinhas,-22.57,-44.90;Leme,-22.18,-47.38;Lençóis 
Paulista,-22.60,-48.80;Limeira,-22.57,-47.40;Lindóia,-22.52,-46.65;Lins,-21.67,-49.75;Lorena,-22.73,-45.12;Lourdes,-20.97,-50.23;Louveira,-23.09,-46.95;Lucélia,-21.72,-51.02;Lucianópolis,-22.43,-49.52;Luís
 
Antônio,-21.55,-47.78;Luiziânia,-21.67,-50.33;Lupércio,-22.41,-49.82;Lutécia,-22.34,-50.39;Macatuba,-22.50,-48.71;Macaubal,-20.80,-49.97;Macedônia,-20.14,-50.20;Magda,-20.64,-50.23;Mairinque,-23.54,-47.19;Mairiporã,-23.32,-46.59;Manduri,-23.01,-49.32;Marabá
 
Paulista,-22.11,-51.96;Maracaí,-22.61,-50.67;Marapoama,-21.26,-49.13;Mariápolis,-21.80,-51.18;Marília,-22.22,-49.95;Marinópolis,-20.44,-50.83;Martinópolis,-22.15,-51.17;Matão,-21.60,-48.36;Mauá,-23.67,-46.46;Mendonça,-21.18,-49.58;Meridiano,-20.36,-50.18;Mesópolis,-19.97,-50.63;Miguelópolis,-20.18,-48.03;Mineiros
 do Tietê,-22.41,-48.45;Mira Estrela,-19.98,-50.14;Miracatu,-24.28,-47.46;Mirandópolis,-21.13,-51.10;Mirante do 
Paranapanema,-22.29,-51.91;Mirassol,-20.82,-49.52;Mirassolândia,-20.62,-49.46;Mococa,-21.46,-47.00;Mogi das 
Cruzes,-23.52,-46.19;Mogi Guaçu,-22.37,-46.94;Mogi 
Mirim,-22.43,-46.95;Mombuca,-22.93,-47.56;Monções,-20.85,-50.10;Mongaguá,-24.08,-46.63;Monte Alegre do 
Sul,-22.68,-46.68;Monte Alto,-21.27,-48.50;Monte Aprazível,-20.77,-49.72;Monte Azul Paulista,-20.91,-48.64;Monte 
Castelo,-21.30,-51.57;Monte Mor,-22.95,-47.31;Monteiro Lobato,-22.95,-45.84;Morro 
Agudo,-20.73,-48.06;Morungaba,-22.88,-46.79;Motuca,-21.51,-48.15;Murutinga do 
Sul,-20.99,-51.28;Nantes,-22.62,-51.24;Narandiba,-22.41,-51.53;Natividade da Serra,-23.37,-45.45;Nazaré 
Paulista,-23.17,-46.40;Neves Paulista,-20.84,-49.64;Nhandeara,-20.69,-50.04;Nipoã,-20.91,-49.78;Nova 
Aliança,-21.02,-49.50;Nova Campina,-24.12,-48.90;Nova Canaã Paulista,-20.38,-50.95;Nova Castilho,-20.76,-50.35;Nova 
Europa,-21.78,-48.57;Nova Granada,-20.53,-49.31;Nova Guataporanga,-21.33,-51.64;Nova Independência,-21.10,-51.49;Nova 
Luzitânia,-20.86,-50.26;Nova Odessa,-22.78,-47.29;Novais,-20.99,-48.91;Novo 
Horizonte,-21.47,-49.22;Nuporanga,-20.73,-47.74;Ocauçu,-22.44,-49.92;Óleo,-22.94,-49.34;Olímpia,-20.74,-48.91;Onda 
Verde,-20.60,-49.29;Oriente,-22.15,-50.10;Orindiúva,-20.19,-49.35;Orlândia,-20.72,-47.89;Osasco,-23.53,-46.79;Oscar 
Bressane,-22.31,-50.28;Osvaldo Cruz,-21.80,-50.88;Ourinhos,-22.98,-49.87;Ouro 
Verde,-21.49,-51.70;Ouroeste,-20.01,-50.38;Pacaembu,-21.56,-51.27;Palestina,-20.39,-49.43;Palmares 
Paulista,-21.09,-48.80;Palmeira d'Oeste,-20.41,-50.76;Palmital,-22.79,-50.22;Panorama,-21.35,-51.86;Paraguaçu 
Paulista,-22.41,-50.57;Paraibuna,-23.39,-45.66;Paraíso,-21.02,-48.78;Paranapanema,-23.39,-48.72;Paranapuã,-20.10,-50.59;Parapuã,-21.78,-50.79;Pardinho,-23.08,-48.37;Pariquera-Açu,-24.71,-47.87;Parisi,-20.30,-50.02;Patrocínio
 Paulista,-20.64,-47.28;Paulicéia,-21.32,-51.83;Paulínia,-22.75,-47.15;Paulistânia,-22.58,-49.40;Paulo de 
Faria,-20.03,-49.40;Pederneiras,-22.35,-48.78;Pedra 
Bela,-22.79,-46.45;Pedranópolis,-20.25,-50.11;Pedregulho,-20.25,-47.48;Pedreira,-22.74,-46.89;Pedrinhas 
Paulista,-22.82,-50.79;Pedro de Toledo,-24.28,-47.24;Penápolis,-21.41,-50.08;Pereira 
Barreto,-20.64,-51.11;Pereiras,-23.08,-47.97;Peruíbe,-24.31,-47.00;Piacatu,-21.59,-50.60;Piedade,-23.71,-47.43;Pilar do 
Sul,-23.81,-47.72;Pindamonhangaba,-22.92,-45.46;Pindorama,-21.19,-48.91;Pinhalzinho,-22.78,-46.59;Piquerobi,-21.87,-51.73;Piquete,-22.61,-45.19;Piracaia,-23.05,-46.36;Piracicaba,-22.73,-47.65;Piraju,-23.20,-49.38;Pirajuí,-22.00,-49.46;Pirangi,-21.09,-48.66;Pirapora
 do Bom 
Jesus,-23.40,-47.00;Pirapozinho,-22.27,-51.50;Pirassununga,-22.00,-47.43;Piratininga,-22.41,-49.13;Pitangueiras,-21.01,-48.22;Planalto,-21.03,-49.93;Platina,-22.64,-50.21;Poá,-23.53,-46.35;Poloni,-20.78,-49.83;Pompéia,-22.11,-50.18;Pongaí,-21.74,-49.36;Pontal,-21.02,-48.04;Pontalinda,-20.44,-50.53;Pontes
 Gestal,-20.17,-49.71;Populina,-19.95,-50.54;Porangaba,-23.18,-48.12;Porto Feliz,-23.21,-47.53;Porto 
Ferreira,-21.85,-47.49;Potim,-22.83,-45.26;Potirendaba,-21.04,-49.38;Pracinha,-21.85,-51.09;Pradópolis,-21.36,-48.07;Praia 
Grande,-24.01,-46.41;Pratânia,-22.81,-48.66;Presidente Alves,-22.10,-49.44;Presidente Bernardes,-22.01,-51.56;Presidente 
Epitácio,-21.77,-52.11;Presidente Prudente,-22.12,-51.39;Presidente 
Venceslau,-21.87,-51.84;Promissão,-21.54,-49.86;Quadra,-23.30,-48.05;Quatá,-22.25,-50.70;Queiroz,-21.80,-50.24;Queluz,-22.53,-44.78;Quintana,-22.07,-50.31;Rafard,-23.01,-47.53;Rancharia,-22.23,-50.89;Redenção
 da Serra,-23.26,-45.54;Regente 
Feijó,-22.22,-51.31;Reginópolis,-21.89,-49.23;Registro,-24.50,-47.84;Restinga,-20.61,-47.48;Ribeira,-24.65,-49.00;Ribeirão 
Bonito,-22.07,-48.18;Ribeirão Branco,-24.22,-48.76;Ribeirão Corrente,-20.46,-47.59;Ribeirão do Sul,-22.79,-49.93;Ribeirão 
dos Índios,-21.84,-51.61;Ribeirão Grande,-24.10,-48.37;Ribeirão Pires,-23.71,-46.41;Ribeirão 
Preto,-21.17,-47.81;Rifaina,-20.08,-47.43;Rincão,-21.59,-48.07;Rinópolis,-21.73,-50.72;Rio Claro,-22.40,-47.55;Rio das 
Pedras,-22.84,-47.60;Rio Grande da 
Serra,-23.74,-46.40;Riolândia,-19.99,-49.68;Riversul,-23.83,-49.43;Rosana,-22.58,-53.06;Roseira,-22.89,-45.31;Rubiácea,-21.30,-50.73;Rubinéia,-20.18,-51.01;Sabino,-21.46,-49.58;Sagres,-21.88,-50.96;Sales,-21.34,-49.49;Sales
 Oliveira,-20.77,-47.84;Salesópolis,-23.53,-45.85;Salmourão,-21.63,-50.86;Saltinho,-22.84,-47.68;Salto,-23.20,-47.29;Salto 
de Pirapora,-23.65,-47.57;Salto Grande,-22.89,-49.98;Sandovalina,-22.46,-51.76;Santa Adélia,-21.24,-48.81;Santa 
Albertina,-20.03,-50.73;Santa Bárbara d'Oeste,-22.76,-47.41;Santa Branca,-23.39,-45.89;Santa Clara 
d'Oeste,-20.09,-50.95;Santa Cruz da Conceição,-22.14,-47.45;Santa Cruz da Esperança,-21.30,-47.43;Santa Cruz das 
Palmeiras,-21.82,-47.25;Santa Cruz do Rio Pardo,-22.90,-49.64;Santa Ernestina,-21.46,-48.40;Santa Fé do 
Sul,-20.21,-50.93;Santa Gertrudes,-22.46,-47.53;Santa Isabel,-23.32,-46.22;Santa Lúcia,-21.68,-48.09;Santa Maria da 
Serra,-22.57,-48.16;Santa Mercedes,-21.35,-51.76;Santa Rita d'Oeste,-20.14,-50.84;Santa Rita do Passa 
Quatro,-21.71,-47.48;Santa Rosa de Viterbo,-21.48,-47.36;Santa Salete,-20.24,-50.69;Santana da Ponte 
Pensa,-20.25,-50.80;Santana de Parnaíba,-23.44,-46.92;Santo Anastácio,-21.97,-51.65;Santo André,-23.67,-46.54;Santo Antônio 
da Alegria,-21.09,-47.15;Santo Antônio de Posse,-22.60,-46.92;Santo Antônio do Aracanguá,-20.93,-50.50;Santo Antônio do 
Jardim,-22.11,-46.68;Santo Antônio do Pinhal,-22.83,-45.66;Santo Expedito,-21.85,-51.39;Santópolis do 
Aguapeí,-21.64,-50.50;Santos,-23.95,-46.34;São Bento do Sapucaí,-22.68,-45.73;São Bernardo do Campo,-23.69,-46.56;São 
Caetano do Sul,-23.62,-46.55;São Carlos,-22.02,-47.89;São Francisco,-20.36,-50.70;São João da Boa Vista,-21.97,-46.79;São 
João das Duas Pontes,-20.39,-50.38;São João de Iracema,-20.51,-50.36;São João do Pau d'Alho,-21.27,-51.67;São Joaquim da 
Barra,-20.58,-47.86;São José da Bela Vista,-20.59,-47.64;São José do Barreiro,-22.64,-44.58;São José do Rio 
Pardo,-21.60,-46.89;São José do Rio Preto,-20.81,-49.38;São José dos Campos,-23.19,-45.88;São Lourenço da 
Serra,-23.85,-46.94;São Luiz do Paraitinga,-23.22,-45.31;São Manuel,-22.73,-48.57;São Miguel Arcanjo,-23.88,-47.99;São 
Paulo,-23.53,-46.64,c;São Pedro,-22.55,-47.91;São Pedro do Turvo,-22.75,-49.74;São Roque,-23.52,-47.14;São 
Sebastião,-23.80,-45.41;São Sebastião da Grama,-21.70,-46.82;São Simão,-21.47,-47.55;São 
Vicente,-23.96,-46.39;Sarapuí,-23.64,-47.82;Sarutaiá,-23.27,-49.48;Sebastianópolis do Sul,-20.65,-49.92;Serra 
Azul,-21.31,-47.56;Serra Negra,-22.61,-46.70;Serrana,-21.20,-47.60;Sertãozinho,-21.13,-47.99;Sete 
Barras,-24.38,-47.93;Severínia,-20.81,-48.81;Silveiras,-22.66,-44.85;Socorro,-22.59,-46.53;Sorocaba,-23.50,-47.45;Sud 
Mennucci,-20.69,-50.92;Sumaré,-22.82,-47.27;Suzanápolis,-20.50,-51.03;Suzano,-23.54,-46.31;Tabapuã,-20.96,-49.03;Tabatinga,-21.72,-48.69;Taboão
 da 
Serra,-23.60,-46.75;Taciba,-22.39,-51.29;Taguaí,-23.45,-49.40;Taiaçu,-21.14,-48.51;Taiúva,-21.12,-48.45;Tambaú,-21.70,-47.27;Tanabi,-20.62,-49.66;Tapiraí,-23.96,-47.51;Tapiratiba,-21.47,-46.74;Taquaral,-21.07,-48.41;Taquaritinga,-21.40,-48.51;Taquarituba,-23.53,-49.24;Taquarivaí,-23.92,-48.69;Tarabai,-22.30,-51.56;Tarumã,-22.74,-50.58;Tatuí,-23.35,-47.85;Taubaté,-23.01,-45.56;Tejupá,-23.34,-49.37;Teodoro
 Sampaio,-22.53,-52.17;Terra Roxa,-20.79,-48.33;Tietê,-23.11,-47.72;Timburi,-23.21,-49.61;Torre de 
Pedra,-23.25,-48.20;Torrinha,-22.42,-48.17;Trabiju,-22.04,-48.33;Tremembé,-22.96,-45.55;Três 
Fronteiras,-20.23,-50.89;Tuiuti,-22.82,-46.69;Tupã,-21.93,-50.52;Tupi 
Paulista,-21.38,-51.58;Turiúba,-20.94,-50.11;Turmalina,-20.05,-50.48;Ubarana,-21.16,-49.72;Ubatuba,-23.43,-45.08;Ubirajara,-22.53,-49.66;Uchoa,-20.95,-49.17;União
 Paulista,-20.89,-49.90;Urânia,-20.25,-50.65;Uru,-21.79,-49.28;Urupês,-21.20,-49.29;Valentim 
Gentil,-20.42,-50.09;Valinhos,-22.97,-47.00;Valparaíso,-21.22,-50.87;Vargem,-22.89,-46.41;Vargem Grande do 
Sul,-21.83,-46.89;Vargem Grande Paulista,-23.60,-47.02;Várzea Paulista,-23.21,-46.82;Vera 
Cruz,-22.22,-49.82;Vinhedo,-23.03,-46.98;Viradouro,-20.87,-48.29;Vista Alegre do Alto,-21.17,-48.63;Vitória 
Brasil,-20.20,-50.49;Votorantim,-23.54,-47.44;Votuporanga,-20.42,-49.98;Zacarias,-21.05,-50.06""",
    "TO": """Abreulândia,-9.62,-49.15;Aguiarnópolis,-6.55,-47.47;Aliança do 
Tocantins,-11.31,-48.94;Almas,-11.57,-47.18;Alvorada,-12.48,-49.12;Ananás,-6.36,-48.07;Angico,-6.39,-47.86;Aparecida do Rio 
Negro,-9.94,-47.96;Aragominas,-7.16,-48.53;Araguacema,-8.81,-49.56;Araguaçu,-12.93,-49.82;Araguaína,-7.19,-48.20;Araguanã,-6.58,-48.64;Araguatins,-5.65,-48.12;Arapoema,-7.65,-49.06;Arraias,-12.93,-46.94;Augustinópolis,-5.47,-47.89;Aurora
 do Tocantins,-12.71,-46.41;Axixá do Tocantins,-5.61,-47.77;Babaçulândia,-7.21,-47.76;Bandeirantes do 
Tocantins,-7.76,-48.58;Barra do Ouro,-7.70,-47.68;Barrolândia,-9.83,-48.73;Bernardo Sayão,-7.87,-48.89;Bom Jesus do 
Tocantins,-8.96,-48.16;Brasilândia do Tocantins,-8.39,-48.48;Brejinho de Nazaré,-11.01,-48.57;Buriti do 
Tocantins,-5.31,-48.23;Cachoeirinha,-6.12,-47.92;Campos Lindos,-7.99,-46.86;Cariri do 
Tocantins,-11.89,-49.16;Carmolândia,-7.03,-48.40;Carrasco 
Bonito,-5.31,-48.03;Caseara,-9.28,-49.95;Centenário,-8.96,-47.33;Chapada da Natividade,-11.62,-47.75;Chapada de 
Areia,-10.14,-49.14;Colinas do Tocantins,-8.06,-48.48;Colméia,-8.72,-48.76;Combinado,-12.79,-46.54;Conceição do 
Tocantins,-12.22,-47.30;Couto Magalhães,-8.28,-49.25;Cristalândia,-10.60,-49.19;Crixás do 
Tocantins,-11.10,-48.92;Darcinópolis,-6.72,-47.76;Dianópolis,-11.62,-46.82;Divinópolis do Tocantins,-9.80,-49.22;Dois Irmãos
 do 
Tocantins,-9.26,-49.06;Dueré,-11.34,-49.27;Esperantina,-5.37,-48.54;Fátima,-10.76,-48.91;Figueirópolis,-12.13,-49.17;Filadélfia,-7.34,-47.50;Formoso
 do Araguaia,-11.80,-49.53;Fortaleza do 
Tabocão,-9.06,-48.52;Goianorte,-8.77,-48.93;Goiatins,-7.71,-47.33;Guaraí,-8.84,-48.51;Gurupi,-11.73,-49.07;Ipueiras,-11.23,-48.46;Itacajá,-8.39,-47.77;Itaguatins,-5.77,-47.49;Itapiratins,-8.38,-48.11;Itaporã
 do Tocantins,-8.57,-48.69;Jaú do Tocantins,-12.65,-48.59;Juarina,-8.12,-49.06;Lagoa da Confusão,-10.79,-49.62;Lagoa do 
Tocantins,-10.37,-47.54;Lajeado,-9.75,-48.36;Lavandeira,-12.78,-46.51;Lizarda,-9.59,-46.67;Luzinópolis,-6.18,-47.86;Marianópolis
 do Tocantins,-9.79,-49.66;Mateiros,-10.55,-46.42;Maurilândia do Tocantins,-5.95,-47.51;Miracema do 
Tocantins,-9.57,-48.39;Miranorte,-9.53,-48.59;Monte do Carmo,-10.76,-48.11;Monte Santo do 
Tocantins,-10.01,-48.99;Muricilândia,-7.15,-48.61;Natividade,-11.70,-47.72;Nazaré,-6.37,-47.66;Nova Olinda,-7.63,-48.43;Nova
 Rosalândia,-10.57,-48.91;Novo Acordo,-9.97,-47.68;Novo Alegre,-12.92,-46.57;Novo Jardim,-11.83,-46.63;Oliveira de 
Fátima,-10.71,-48.91;Palmas,-10.24,-48.36,c;Palmeirante,-7.85,-47.92;Palmeiras do 
Tocantins,-6.62,-47.55;Palmeirópolis,-13.04,-48.40;Paraíso do Tocantins,-10.18,-48.88;Paranã,-12.62,-47.87;Pau 
D'Arco,-7.54,-49.37;Pedro Afonso,-8.97,-48.17;Peixe,-12.03,-48.54;Pequizeiro,-8.59,-48.93;Pindorama do 
Tocantins,-11.13,-47.57;Piraquê,-6.77,-48.30;Pium,-10.44,-49.19;Ponte Alta do Bom Jesus,-12.09,-46.48;Ponte Alta do 
Tocantins,-10.75,-47.53;Porto Alegre do Tocantins,-11.62,-47.06;Porto Nacional,-10.70,-48.41;Praia 
Norte,-5.39,-47.81;Presidente 
Kennedy,-8.54,-48.51;Pugmil,-10.42,-48.90;Recursolândia,-8.72,-47.24;Riachinho,-6.44,-48.14;Rio da 
Conceição,-11.39,-46.88;Rio dos Bois,-9.34,-48.52;Rio Sono,-9.35,-47.89;Sampaio,-5.35,-47.88;Sandolândia,-12.54,-49.92;Santa
 Fé do Araguaia,-7.16,-48.72;Santa Maria do Tocantins,-8.80,-47.79;Santa Rita do Tocantins,-10.86,-48.92;Santa Rosa do 
Tocantins,-11.45,-48.12;Santa Tereza do Tocantins,-10.27,-47.80;Santa Terezinha do Tocantins,-6.44,-47.67;São Bento do 
Tocantins,-6.03,-47.90;São Félix do Tocantins,-10.16,-46.66;São Miguel do Tocantins,-5.56,-47.57;São Salvador do 
Tocantins,-12.75,-48.24;São Sebastião do Tocantins,-5.26,-48.20;São Valério,-11.97,-48.24;Silvanópolis,-11.15,-48.17;Sítio 
Novo do Tocantins,-5.60,-47.64;Sucupira,-11.99,-48.97;Taguatinga,-12.40,-46.44;Taipas do 
Tocantins,-12.19,-46.98;Talismã,-12.79,-49.09;Tocantínia,-9.56,-48.37;Tocantinópolis,-6.32,-47.42;Tupirama,-8.97,-48.19;Tupiratins,-8.39,-48.13;Wanderlândia,-6.85,-47.96;Xambioá,-6.41,-48.53""",
}

if __name__ == "__main__" and "--autoteste" in sys.argv:
    _autoteste()
