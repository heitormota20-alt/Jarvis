"""Certificados num Windows de verdade: antivirus que inspeciona, certificado raiz faltando e site falso."""
import http.server, os, ssl, subprocess, sys, threading
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.environ["RUNNER_TEMP"] + "\\cert"
os.makedirs(T, exist_ok=True)
OSSL = r"C:\Program Files\Git\usr\bin\openssl.exe"


def ossl(*a):
    subprocess.run([OSSL, *a], cwd=T, check=True, capture_output=True)


def pedir(url, com):
    cod = (("import jarvis_rede;" if com else "") + "import urllib.request as u,urllib.error as e\n"
           "try: print('OK', u.urlopen(u.Request(%r, headers={'User-Agent':'Jarvis-desktop/1.0'}), timeout=30).status)\n"
           "except e.HTTPError as x: print('OK', x.code)\n"
           "except Exception as x: print('FALHOU', x)" % url)
    r = subprocess.run([sys.executable, "-c", cod], cwd=RAIZ, capture_output=True, text=True)
    s = (r.stdout + r.stderr).strip()
    print(f"  {'com a 1.0.32' if com else 'antes       '} {url}: {s}", flush=True)
    return s.startswith("OK")


def servidor(nome, porta):
    open(f"{T}/ca.cnf", "w").write("[req]\ndistinguished_name=d\nx509_extensions=v\nprompt=no\n[d]\nCN=%s\n[v]\nbasicConstraints=CA:TRUE\n" % nome)
    open(f"{T}/f.ext", "w").write("subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n")
    ossl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{nome}.key", "-out", f"{nome}.crt", "-days", "30", "-config", "ca.cnf")
    ossl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{nome}s.key", "-out", f"{nome}s.csr", "-subj", "/CN=localhost", "-config", "ca.cnf")
    ossl("x509", "-req", "-in", f"{nome}s.csr", "-CA", f"{nome}.crt", "-CAkey", f"{nome}.key", "-CAcreateserial", "-out", f"{nome}s.crt", "-days", "30", "-extfile", "f.ext")
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(f"{T}/{nome}s.crt", f"{T}/{nome}s.key")
    h = http.server.ThreadingHTTPServer(("localhost", porta), http.server.SimpleHTTPRequestHandler)
    h.socket = c.wrap_socket(h.socket, server_side=True)
    threading.Thread(target=h.serve_forever, daemon=True).start()


def ps(c):
    amb = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}     # o do pwsh impede o PowerShell do Windows de achar o "Cert:"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True, env=amb)
    return (r.stdout + r.stderr).strip()


erros = []


def conferir(nome, ok):
    print(("PASSOU " if ok else "FALHOU ") + nome, flush=True)
    if not ok:
        erros.append(nome)


print("1) antivirus que inspeciona a internet (raiz instalada no Windows, no formato antigo)")
servidor("antivirus", 8443)
print(ps(f"Import-Certificate -FilePath '{T}\\antivirus.crt' -CertStoreLocation Cert:\\LocalMachine\\Root | Out-String"))
antes = pedir("https://localhost:8443/", False)
conferir("o Python sozinho recusava (problema reproduzido)", not antes)
conferir("agora aceita", pedir("https://localhost:8443/", True))
print("2) site falso (raiz que o Windows nao conhece)")
servidor("falso", 8444)
conferir("continua recusado", not pedir("https://localhost:8444/", True))
print("3) certificado raiz faltando no Windows")
URLS = ["https://api.groq.com/openai/v1/models", "https://generativelanguage.googleapis.com/", "https://api.github.com/"]
print(ps("""$c=New-Object Net.Sockets.TcpClient('api.groq.com',443);$s=New-Object Net.Security.SslStream($c.GetStream());$s.AuthenticateAsClient('api.groq.com')
$h=New-Object Security.Cryptography.X509Certificates.X509Chain;[void]$h.Build([Security.Cryptography.X509Certificates.X509Certificate2]$s.RemoteCertificate)
$h.ChainElements | % { $_.Certificate.Subject + ' <- ' + $_.Certificate.Issuer }
$n=($h.ChainElements[-1].Certificate.Issuer); $h.ChainElements | % { $k=$_.Certificate.Issuer; foreach($l in 'Root','AuthRoot'){ Get-ChildItem "Cert:\\LocalMachine\\$l" | ? { $_.Subject -eq $k } | % { 'apagando ' + $_.Subject; Remove-Item $_.PSPath -Force } } }"""))
antes = pedir(URLS[0], False)
print("  (sem a raiz, o Python sozinho", "ainda passou: caso nao reproduzido)" if antes else "recusou: caso reproduzido)")
for u in URLS:
    conferir("agora aceita " + u.split("/")[2], pedir(u, True))
r = subprocess.run([sys.executable, "-c", "import jarvis_conexoes as c; print(ascii(c.testar_cerebro('groq','gsk_'+'x'*52)[:2]))"], cwd=RAIZ, capture_output=True, text=True)
print("  chave inventada no Groq:", (r.stdout + r.stderr).strip()[-300:])
conferir("o Groq responde sobre a chave, nao sobre a internet", "recus" in r.stdout.lower() or "inv" in r.stdout.lower())
sys.exit(1 if erros else 0)
