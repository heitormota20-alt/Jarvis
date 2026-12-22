"""Monday por login (OAuth 2.1 + PKCE): usuario clica Permitir, token fica no config local."""
import base64, hashlib, http.server, json, os, secrets, urllib.parse, urllib.request, webbrowser

CLIENT_ID = "cd96f4a06c250ac2776108615066e508"  # app Jarvis na monday (identifica o app)
REDIRECT = "https://heitormota20-alt.github.io/Jarvis/monday-callback.html"
ESCOPOS = "boards:read boards:write users:read"

def _cfg_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_config.json")

def _ler_cfg():
    try:
        return json.load(open(_cfg_path(), encoding="utf-8"))
    except Exception:
        return {}

def _salvar_cfg(cfg):
    json.dump(cfg, open(_cfg_path(), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

def conectado():
    return bool(_ler_cfg().get("monday_token"))

def conectar():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    estado = secrets.token_urlsafe(16)
    resultado = {}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            resultado["code"] = (q.get("code") or [""])[0]
            corpo = "<h2>Monday conectada ao Jarvis. Pode fechar esta aba.</h2>".encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo))); self.end_headers(); self.wfile.write(corpo)
        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 8765), H)
    url = "https://auth.monday.com/oauth2/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID, "redirect_uri": REDIRECT, "scope": ESCOPOS,
        "state": estado, "code_challenge": challenge, "code_challenge_method": "S256"})
    webbrowser.open(url)
    srv.timeout = 180
    while "code" not in resultado:
        srv.handle_request()
    srv.server_close()
    code = resultado.get("code", "")
    if not code:
        return False, "Nao recebi a autorizacao da Monday."
    dados = urllib.parse.urlencode({"client_id": CLIENT_ID, "code": code,
        "redirect_uri": REDIRECT, "code_verifier": verifier, "grant_type": "authorization_code"}).encode()
    req = urllib.request.Request("https://auth.monday.com/oauth_ms/oauth/token", data=dados,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=20) as r:
        tok = json.loads(r.read().decode())
    cfg = _ler_cfg()
    cfg["monday_token"] = tok.get("access_token", "")
    cfg["monday_refresh"] = tok.get("refresh_token", "")
    _salvar_cfg(cfg)
    eu = graphql("{ me { name } }")
    nome = ((eu.get("data") or {}).get("me") or {}).get("name", "")
    return True, f"Monday conectada como {nome}."

def graphql(query, variables=None):
    cfg = _ler_cfg()
    corpo = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request("https://api.monday.com/v2", data=corpo, headers={
        "Authorization": "Bearer " + cfg.get("monday_token", ""),
        "Content-Type": "application/json", "API-Version": "2026-10"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())

def criar_item(board_id, nome):
    return graphql("mutation($b: ID!, $n: String!) { create_item(board_id: $b, item_name: $n) { id } }",
                   {"b": str(board_id), "n": nome})
