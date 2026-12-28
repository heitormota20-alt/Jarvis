import os,re,sys
s=open(os.path.join(sys.argv[1],"build","main.js"),encoding="utf-8",errors="ignore").read()
for k in ("getPathFromArgv","handlePath","getSchemes","getPathFromUrl"):
    for m in list(re.finditer(k+r"\([^)]*\)\{",s))[:2]: print("@@ main",k,"::",s[m.start():m.end()+500])
c=os.path.join(sys.argv[1],"build","assets","cache","js")
tot=0
for f in sorted(os.listdir(c)):
    t=open(os.path.join(c,f),encoding="utf-8",errors="ignore").read()
    for rot,rx in (("param",r"(?:query|params|search|Params|get\(|has\()[^;,{}]{0,30}[\"'.]autoplay|autoplay=true|[\"']autoplay[\"']\s*(?:in|\))"),
                   ("rota",r"path:\"[^\"]*(?:search|loved|flow|smarttrack|playlist)[^\"]*\""),("deep",r"channel-(?:deep|app-deep|open)[\w-]*")):
        for m in list(re.finditer(rx,t))[:8]:
            print("@@",f,rot,"::",t[max(0,m.start()-(250 if rot!="rota" else 0)):m.end()+(300 if rot!="rota" else 20)].replace("\n"," ")); tot+=1
print("TOTAL",tot)
