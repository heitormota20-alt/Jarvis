import json,urllib.request as u
def g(url): return json.loads(u.urlopen(u.Request(url,headers={"User-Agent":"Mozilla/5.0 Jarvis/1.0"}),timeout=30).read())
for nome,la,lo in (("Salmourao",-21.63,-50.86),("Sao Paulo",-23.55,-46.63)):
    b=f"https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=2&latitude={la}&longitude={lo}"
    d=g(b+"&current=temperature_2m,apparent_temperature,weather_code,precipitation&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code&hourly=precipitation_probability,precipitation,temperature_2m,weather_code")
    print(nome,d["current"],d["daily"])
    for i in range(48): print(d["hourly"]["time"][i][5:],*[d["hourly"][k][i] for k in("precipitation_probability","precipitation","temperature_2m","weather_code")],sep=" ",end=" | ")
    print()
    for m in ("gfs_seamless","ecmwf_ifs025","icon_seamless","best_match","gem_seamless","meteofrance_seamless"):
        try:
            e=g(b+f"&models={m}&current=temperature_2m,apparent_temperature&daily=temperature_2m_max,temperature_2m_min&hourly=precipitation_probability&forecast_days=1")
            print("  ",m,e["current"]["temperature_2m"],e["current"]["apparent_temperature"],e["daily"]["temperature_2m_max"],e["daily"]["temperature_2m_min"],e["hourly"]["precipitation_probability"])
        except Exception as x: print("  ",m,x)
