# Venure.com.br - Tecnologia
"""Cliente JSON-RPC/TCP para o add-on mcp_server.py do Blender."""
from __future__ import annotations

import json
import os
import socket
import threading
from pathlib import Path

_LOCK = threading.Lock()
_SEQ = 0


def _config_token():
    token = os.environ.get("BLENDER_MCP_TOKEN", "").strip()
    if token:
        return token
    cfg_path = os.environ.get("BIGODE_CONFIG", "").strip()
    candidates = [Path(cfg_path)] if cfg_path else []
    candidates.append(Path(__file__).resolve().parent / "config.json")
    for path in candidates:
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            token = str(value.get("blender_mcp_token") or "").strip()
            if token:
                return token
        except Exception:
            pass
    return ""


def _next_id():
    global _SEQ
    with _LOCK:
        _SEQ += 1
        return _SEQ


def request(method, params=None, timeout=600):
    host = os.environ.get("BLENDER_MCP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("BLENDER_MCP_PORT", "9876"))
    args = dict(params or {})
    token = _config_token()
    if token:
        args["token"] = token
    packet = {"jsonrpc": "2.0", "id": _next_id(), "method": method, "params": args}
    try:
        with socket.create_connection((host, port), timeout=min(timeout, 30)) as sock:
            sock.settimeout(timeout)
            sock.sendall((json.dumps(packet, ensure_ascii=False) + "\n").encode("utf-8"))
            chunks = bytearray()
            while not chunks.endswith(b"\n"):
                part = sock.recv(65536)
                if not part:
                    break
                chunks.extend(part)
                if len(chunks) > 2 * 1024 * 1024:
                    raise RuntimeError("resposta MCP excede 2 MiB")
        if not chunks:
            raise RuntimeError("Blender encerrou a conexão sem resposta")
        response = json.loads(chunks.decode("utf-8").splitlines()[0])
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("não consegui falar com o Blender MCP em %s:%s: %s" % (host, port, exc)) from exc
    if response.get("error"):
        raise RuntimeError(response["error"].get("message", "erro MCP"))
    return response.get("result")


def tools_list(timeout=20):
    result = request("tools/list", timeout=timeout)
    return result.get("tools", []) if isinstance(result, dict) else []


def call_tool(name, arguments=None, timeout=600):
    result = request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)
    if not isinstance(result, dict):
        return result
    structured = result.get("structuredContent")
    if structured is not None:
        return structured
    content = result.get("content") or []
    for item in content:
        if item.get("type") == "text":
            text = item.get("text", "")
            try:
                return json.loads(text)
            except Exception:
                return text
    return result


def blender_executar_script(codigo_python):
    return call_tool("blender_executar_script", {"codigo_python": codigo_python})


def blender_criar_primitiva(tipo, nome="", x=0, y=0, z=0, escala=None, material=""):
    return call_tool("blender_criar_primitiva", {"tipo": tipo, "nome": nome,
        "x": x, "y": y, "z": z, "escala": escala or [1, 1, 1], "material": material})


def blender_inspecionar_cena():
    return call_tool("blender_inspecionar_cena", {})


def blender_renderizar_imagem(caminho_saida, resolucao=None, engine="BLENDER_EEVEE_NEXT"):
    return call_tool("blender_renderizar_imagem", {"caminho_saida": caminho_saida,
        "resolucao": resolucao or [1920, 1080], "engine": engine}, timeout=900)


def blender_avaliar_resultado(pergunta=""):
    return call_tool("blender_avaliar_resultado", {"pergunta": pergunta}, timeout=300)
