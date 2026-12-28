import sys,os,json
sys.path.insert(0,sys.argv[1]);os.chdir(sys.argv[1])
import jarvis_voz as v
real="--real" in sys.argv
cfg={}
v._config=lambda:dict(cfg); v._salvar_config=lambda c:(cfg.clear(),cfg.update(c)); v._ui=lambda *a,**k:None
if not real:
    def b(url,timeout=10):
        if "geocoding" in url:
            n=v.urllib.parse.unquote_plus(url.split("name=")[1]); print("   busca:",n)
            r=[{"name":n,"admin1":"Minas Gerais","latitude":1,"longitude":2},{"name":n,"admin1":"São Paulo","latitude":3,"longitude":4}] if n.lower() in("salmourão","campinas") else []
            return json.dumps({"results":r}).encode()
        return json.dumps({"current":{"temperature_2m":30,"apparent_temperature":31,"weather_code":0},"daily":{"temperature_2m_max":[33,33],"temperature_2m_min":[20,20],"precipitation_probability_max":[10,10],"weather_code":[0,0]}}).encode()
    v._baixar=b
def p(f):
    d=v.atalho_direto(f); print(">",f,"|",d and d[1]); 
    if d:
        ok,t=v.executar_acao(d[1]); print("  ",ok,v.acentuar(v.aplicar_resultado(d[1],ok,t,d[0])))
for f in ["minha cidade é Salmourão","minha cidade é Salmourão, SP","minha cidade é São Paulo","minha cidade é Santo André SP","minha cidade é Osvaldo Cruz","como está o tempo hoje?","Salmourão","como está o tempo hoje?","clima em Campinas","minha cidade é Xyzabc","Salmourão, SP","moro em Campinas SP","muda minha cidade para Salmourão - São Paulo","vai chover amanhã?","minha cidade é São Bernardo do Campo","vou fazer uma reunião"]: p(f)
print(cfg)
