import sys,os,json
sys.path.insert(0,sys.argv[1]);os.chdir(sys.argv[1])
import jarvis_voz as v
f=lambda pr,q: print("  ",v.chuva_que_vem(pr,q),v.acentuar(v.montar_fala_clima("Salmourão",pr,q)),flush=True)
def mk(agora,h0,h1,code=3):
    t=[f"2026-12-28T{i:02}:00" for i in range(24)]+[f"2026-12-29T{i:02}:00" for i in range(24)]
    return {"current":{"time":"2026-12-28T"+agora,"temperature_2m":33.7,"apparent_temperature":36.2,"weather_code":code},"hourly":{"time":t,"precipitation_probability":h0+h1},
     "daily":{"time":["2026-12-28","2026-12-29"],"temperature_2m_max":[34.2,38.6],"temperature_2m_min":[22,24],"weather_code":[53,51]}}
real=[86,91,91,84,64,37,16,7,4,2,1,2,2,1,0,0,1,3,4,3,1,0,1,3]; z=[0]*24
def at(i,p): x=z[:]; x[i]=p; return x
f(mk("16:45",real,at(18,16)),0); assert v.chuva_que_vem(mk("16:45",real,z),0)[0]==4
assert v.chuva_que_vem(mk("00:30",real,z),0)[:2]==(91,1); f(mk("00:30",real,z),0)
f(mk("16:45",at(17,30),z),0); f(mk("16:45",at(18,94),z),0); f(mk("16:45",z,at(1,90)),1); f(mk("16:45",z,at(15,70)),1); f(mk("23:30",real,z),0); f(mk("16:45",real,z,61),0)
x=mk("16:45",real,z); del x["hourly"]; f(x,0)
if "--real" in sys.argv:
    v._config=lambda:{}; v._ui=lambda *a,**k:print("   ilha:",a)
    for c in ("Salmourão, SP","São Paulo","Manaus","Porto Alegre","Lisboa"):
        for q in("hoje","amanha"):
            ok,t=v.obter_clima(c,q); print(ok,v.acentuar(t),flush=True); assert ok
print("PASSOU",flush=True); os._exit(0)
