"""Conexao segura pelo Windows: aceita os sites certos, recusa os falsos e aceita um "antivirus" cujo certificado o Windows conhece."""
import datetime as dt
import http.server
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

ruim = 0


def marca(ok, nome, extra=""):
    global ruim
    ruim += not ok
    print("PASSOU " if ok else "FALHOU ", nome, "-", str(extra)[:170])


def abre(url):
    """'ok' se a conexao segura fechou (mesmo com 401/404), ou o erro."""
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jarvis"}), timeout=20).close()
        return "ok"
    except urllib.error.HTTPError as e:
        return "ok" if e.code else e
    except Exception as e:  # noqa: BLE001
        return e


def antivirus(pasta):
    """Certificado raiz proprio, sem os campos extras que o Python 3.13 exige (como varios antivirus), e um site local com ele."""
    agora = dt.datetime.now(dt.timezone.utc)
    ca, site = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "QA Jarvis Antivirus")])

    def base(assunto, chave):
        return (x509.CertificateBuilder().subject_name(assunto).issuer_name(nome).public_key(chave.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(agora - dt.timedelta(days=1))
                .not_valid_after(agora + dt.timedelta(days=30)))
    raiz = base(nome, ca).add_extension(x509.BasicConstraints(True, None), critical=True).sign(ca, hashes.SHA256())
    folha = (base(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]), site)
             .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
             .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
             .sign(ca, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    with open(os.path.join(pasta, "raiz.cer"), "wb") as f:
        f.write(raiz.public_bytes(pem))
    with open(os.path.join(pasta, "site.pem"), "wb") as f:
        f.write(site.private_bytes(pem, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())
                + folha.public_bytes(pem))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(os.path.join(pasta, "site.pem"))
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    s.socket = ctx.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"https://localhost:{s.server_port}/"


pasta = tempfile.mkdtemp()
os.chdir(pasta)
url = antivirus(pasta)                             # antes do jarvis_rede: o servidor usa o ssl comum
raiz = os.path.join(pasta, "raiz.cer")
sem = subprocess.run(["certutil", "-addstore", "-f", "Root", raiz], capture_output=True, text=True, errors="replace")
print("raiz de teste no Windows:", "ok" if sem.returncode == 0 else sem.stdout[-200:])
# num processo a parte: o urllib guarda a conexao da 1a vez, e o teste de baixo tem que comecar do zero, como no Jarvis
r = subprocess.run([sys.executable, "-c", "import sys,urllib.request as u\ntry: u.urlopen(sys.argv[1], timeout=20); print('aceito')\n"
                    "except Exception as e: print(e)", url], capture_output=True, text=True, errors="replace")
print("AVISO   sem o conserto, com o antivirus de teste -", (r.stdout or r.stderr).strip()[:170])
subprocess.run(["certutil", "-delstore", "Root", "QA Jarvis Antivirus"], capture_output=True)

import jarvis_rede  # noqa: E402

marca(jarvis_rede.PELO_SISTEMA, "conferencia pelo Windows ligada")
r = abre(url)
marca(r != "ok" and jarvis_rede.erro_certificado(r), "antivirus desconhecido do Windows e recusado", r)
subprocess.run(["certutil", "-addstore", "-f", "Root", raiz], capture_output=True)
r = abre(url)
marca(r == "ok", "antivirus conhecido do Windows e aceito", r)
subprocess.run(["certutil", "-delstore", "Root", "QA Jarvis Antivirus"], capture_output=True)

for u in ("https://api.groq.com/openai/v1/models", "https://tsajciqqvpuuejarkiwj.supabase.co/auth/v1/health",
          "https://generativelanguage.googleapis.com/", "https://api.github.com/", "https://huggingface.co/"):
    r = abre(u)
    marca(r == "ok", u, r)
for u in ("https://expired.badssl.com/", "https://wrong.host.badssl.com/", "https://self-signed.badssl.com/"):
    r = abre(u)
    if r != "ok" and not jarvis_rede.erro_certificado(r):
        print("AVISO  ", u, "nao deu para testar -", str(r)[:120])
    else:
        marca(r != "ok", "recusa " + u, r)
sys.exit(ruim)
