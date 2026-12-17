# -*- coding: utf-8 -*-
"""Chamado pelo Claude Code (hooks). Repassa o evento ao Jarvis; nunca atrapalha o Claude Code se o Jarvis estiver fechado."""
import json
import os
import sys
import urllib.request

PASTA = os.path.dirname(os.path.abspath(__file__))
PORTA = 47832


def _post(rota: str, corpo: dict, espera: float):
    try:
        with open(os.path.join(PASTA, "jarvis_config.json"), encoding="utf-8-sig") as f:
            tok = json.load(f).get("claude_hook_token", "")
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORTA}{rota}", data=json.dumps(corpo).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Jarvis-Token": tok})
        with urllib.request.urlopen(req, timeout=espera) as r:
            return json.load(r)
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    try:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except Exception:  # noqa: BLE001
        return
    ev = d.get("hook_event_name", "")
    corpo = {"evento": ev, "session_id": d.get("session_id"), "cwd": d.get("cwd"),
             "tool_name": d.get("tool_name"), "tool_input": d.get("tool_input")}
    if ev == "PermissionRequest":
        corpo["espera"] = 25
        r = _post("/permissao", corpo, 30)
        dec = (r or {}).get("decisao")
        if dec == "allow":
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                                     "decision": {"behavior": "allow"}}}))
        elif dec == "deny":
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
                "behavior": "deny", "message": "Voce negou pela ilha do Jarvis."}}}))
        return
    _post("/evento", corpo, 2)


if __name__ == "__main__":
    main()
