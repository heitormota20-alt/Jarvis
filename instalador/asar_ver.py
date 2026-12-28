import os,re,sys
for d,_,fs in os.walk(sys.argv[1]):
    if "node_modules" in d: continue
    for f in fs:
        if not f.endswith((".js",".json",".html")): continue
        s=open(os.path.join(d,f),encoding="utf-8",errors="ignore").read()
        vistos=0
        for m in re.finditer(r"autoplay|deezer://|open-url|second-instance|setAsDefaultProtocolClient|remote-debugging|channel_play|MediaKey|globalShortcut|setAccessibilitySupport",s):
            print("@@",os.path.join(d,f),m.group(0),"::",s[max(0,m.start()-160):m.end()+260].replace("\n"," "))
            vistos+=1
            if vistos>25: break
