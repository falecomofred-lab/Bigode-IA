#!/usr/bin/env python3
# Venure.com.br - Tecnologia
"""Servidor MCP JSON-RPC/TCP para Blender, porta 9876.

Execute dentro do Blender:
  blender -b -P mcp_server.py

No modo GUI, use Blender > Scripting > Run Script ou instale como add-on.
O socket escuta apenas em loopback por padrão. Código Python recebido pode
alterar a cena e o processo: mantenha a porta local e use o token opcional.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import math
import os
import queue
import re
import socketserver
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit
import uuid
from pathlib import Path

bl_info = {
    "name": "Bigode IA — MCP Blender",
    "author": "Bigode IA",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "Edit > Preferences > Add-ons",
    "description": "MCP JSON-RPC local com compatibilidade para o cliente Blender do Bigode",
    "category": "System",
}

try:
    import bpy  # disponível somente dentro do Blender
except Exception:
    bpy = None

HOST = os.environ.get("BLENDER_MCP_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("BLENDER_MCP_PORT", "9876"))
TOKEN = os.environ.get("BLENDER_MCP_TOKEN", "").strip()
MAX_LINE = 1024 * 1024
MAX_SCRIPT = 64 * 1024
MAX_PIXELS = 8192
MAX_RENDER_PIXELS = 40_000_000
MAX_POLY_FILE_BYTES = 100 * 1024 * 1024
MAX_POLY_ASSET_BYTES = 180 * 1024 * 1024
_POLY_CACHE = {"at": 0.0, "models": {}}
_PENDING: queue.Queue = queue.Queue()
_SERVER = None
_SERVER_THREAD = None
_TIMER_REGISTERED = False

_VEC3_SCHEMA = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
_MONTAR_SCHEMA = {"type": "object", "properties": {
    "projeto": {"type": "string", "maxLength": 80},
    "pecas": {"type": "array", "minItems": 1, "maxItems": 200,
              "items": {"type": "object", "properties": {
                  "tipo": {"type": "string", "enum": ["cubo", "esfera", "cilindro", "cone", "plano", "rosca", "macaco", "texto", "membro"]},
                  "nome": {"type": "string", "maxLength": 80}, "pos": _VEC3_SCHEMA,
                  "escala": _VEC3_SCHEMA, "rot": _VEC3_SCHEMA,
                  "cor": {"type": "string"}, "de": _VEC3_SCHEMA, "ate": _VEC3_SCHEMA,
                  "raio": {"type": "number"}, "texto": {"type": "string", "maxLength": 160},
                  "tamanho": {"type": "number"}}}}}, "required": ["pecas"]}
_BIBLIOTECA_SCHEMA = {"type": "object", "properties": {
    "acao": {"type": "string", "enum": ["buscar", "importar"]},
    "busca": {"type": "string", "maxLength": 100},
    "asset_id": {"type": "string", "maxLength": 80},
    "resolucao": {"type": "string", "enum": ["1k", "2k", "4k", "8k"]}}, "required": ["acao"]}

_TOOLS = [
    {"name": "blender_executar_script", "description": "Executa Python autorizado no contexto bpy. Código pode modificar o arquivo e o processo.", "inputSchema": {"type": "object", "properties": {"codigo_python": {"type": "string"}}, "required": ["codigo_python"]}},
    {"name": "blender_criar_primitiva", "description": "Cria cubo, esfera, cilindro, plano ou torus; define posição, escala e material.", "inputSchema": {"type": "object", "properties": {"tipo": {"type": "string", "enum": ["CUBE", "SPHERE", "CYLINDER", "PLANE", "TORUS"]}, "nome": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}, "escala": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}, "material": {"type": "string"}}, "required": ["tipo"]}},
    {"name": "blender_montar", "description": "Monta cena paramétrica sem apagar coleções existentes. Tipos: cubo, esfera, cilindro, cone, plano, torus, macaco, texto e membro; posição/rotação/escala por peça.", "inputSchema": _MONTAR_SCHEMA},
    {"name": "blender_biblioteca", "description": "Busca ou importa modelos 3D CC0 da Poly Haven. Powered by Poly Haven. Busca somente leitura; importar exige asset_id explícito. Limite de tamanho e validação MD5.", "inputSchema": _BIBLIOTECA_SCHEMA},
    {"name": "blender_inspecionar_cena", "description": "Retorna objetos, transforms globais, luzes e materiais da cena atual.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "blender_renderizar_imagem", "description": "Renderiza PNG da cena. O destino deve ficar dentro de BLENDER_MCP_OUTPUT_DIR (ou producao_blender ao lado do .blend).", "inputSchema": {"type": "object", "properties": {"caminho_saida": {"type": "string"}, "resolucao": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2}, "engine": {"type": "string", "enum": ["CYCLES", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"]}}, "required": ["caminho_saida"]}},
    {"name": "blender_avaliar_resultado", "description": "Renderiza uma prévia e analisa-a no VLM local llama.cpp indicado por BLENDER_VLM_URL. Para Moondream2, formule pergunta em inglês.", "inputSchema": {"type": "object", "properties": {"pergunta": {"type": "string", "description": "Pergunta de avaliação; para Moondream2, usar inglês."}}}},
]


def _require_blender():
    if bpy is None:
        raise RuntimeError("Este servidor precisa ser executado dentro do Blender (bpy indisponível).")


def _float(value, label):
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ValueError("%s deve ser numérico" % label)
    if not math.isfinite(n):
        raise ValueError("%s deve ser finito" % label)
    return n


def _material_color(name):
    palette = {"red": (0.8, 0.03, 0.03, 1), "vermelho": (0.8, 0.03, 0.03, 1),
               "blue": (0.03, 0.12, 0.8, 1), "azul": (0.03, 0.12, 0.8, 1),
               "green": (0.03, 0.55, 0.15, 1), "verde": (0.03, 0.55, 0.15, 1),
               "black": (0.03, 0.03, 0.03, 1), "preto": (0.03, 0.03, 0.03, 1),
               "white": (0.9, 0.9, 0.9, 1), "branco": (0.9, 0.9, 0.9, 1),
               "yellow": (0.9, 0.65, 0.03, 1), "amarelo": (0.9, 0.65, 0.03, 1)}
    value = (name or "").strip()
    if not value:
        return value, None
    color = palette.get(value.lower())
    if color is None and value.startswith("#") and len(value) in (7, 9):
        raw = value[1:]
        parts = [int(raw[i:i + 2], 16) / 255.0 for i in range(0, len(raw), 2)]
        color = tuple(parts) if len(parts) == 4 else tuple(parts) + (1.0,)
    return value, color


def _create_primitive(args):
    _require_blender()
    primitive = str(args.get("tipo", "")).upper()
    operators = {
        "CUBE": bpy.ops.mesh.primitive_cube_add,
        "SPHERE": bpy.ops.mesh.primitive_uv_sphere_add,
        "CYLINDER": bpy.ops.mesh.primitive_cylinder_add,
        "PLANE": bpy.ops.mesh.primitive_plane_add,
        "TORUS": bpy.ops.mesh.primitive_torus_add,
    }
    if primitive not in operators:
        raise ValueError("tipo deve ser CUBE, SPHERE, CYLINDER, PLANE ou TORUS")
    location = [_float(args.get(k, 0), k) for k in ("x", "y", "z")]
    existing = {obj.as_pointer() for obj in bpy.data.objects}
    operators[primitive](location=location)
    added = [obj for obj in bpy.data.objects if obj.as_pointer() not in existing]
    view_layer = getattr(bpy.context, "view_layer", None)
    obj = (added[-1] if added else
           getattr(getattr(view_layer, "objects", None), "active", None) or
           getattr(bpy.context, "active_object", None))
    if obj is None:
        raise RuntimeError("Blender não retornou o objeto criado")
    if view_layer is not None and hasattr(view_layer.objects, "active"):
        view_layer.objects.active = obj
    if args.get("nome"):
        obj.name = str(args["nome"])[:120]
    scale = args.get("escala", [1, 1, 1])
    if not isinstance(scale, (list, tuple)) or len(scale) != 3:
        raise ValueError("escala deve conter três números")
    values = [_float(v, "escala") for v in scale]
    if any(v <= 0 or v > 1000 for v in values):
        raise ValueError("cada escala deve estar entre 0 e 1000")
    obj.scale = values
    obj["mcp_id"] = uuid.uuid4().hex
    mat_name, rgba = _material_color(str(args.get("material", "")))
    if mat_name:
        mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
        if rgba:
            mat.diffuse_color = rgba
        if obj.data and hasattr(obj.data, "materials"):
            if len(obj.data.materials):
                obj.data.materials[0] = mat
            else:
                obj.data.materials.append(mat)
    return {"sucesso": True, "nome": obj.name, "tipo": obj.type,
            "posicao": list(obj.location), "escala": list(obj.scale),
            "material": mat_name or None, "hash": obj["mcp_id"]}


def _montar_scene(args):
    _require_blender()
    from mathutils import Vector
    raw = args.get("pecas")
    if isinstance(raw, str):
        raw = json.loads(raw)
    if isinstance(raw, dict):
        raw = raw.get("pecas")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 200:
        raise ValueError("pecas deve ser uma lista com 1 a 200 itens")
    mapping = {"cubo": "CUBE", "esfera": "SPHERE", "cilindro": "CYLINDER",
               "cone": "CONE", "plano": "PLANE", "rosca": "TORUS",
               "macaco": "MONKEY", "texto": "TEXT", "membro": "MEMBER"}
    normalized = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError("peça %d precisa ser um objeto JSON" % (i + 1))
        kind = mapping.get(str(item.get("tipo", "")).strip().lower())
        if not kind:
            raise ValueError("tipo inválido na peça %d" % (i + 1))
        def vector(key, default, limit=10000):
            value = item.get(key, default)
            if not isinstance(value, (list, tuple)) or len(value) != 3:
                raise ValueError("%s da peça %d deve ter 3 números" % (key, i + 1))
            result = [_float(v, key) for v in value]
            if any(abs(v) > limit for v in result):
                raise ValueError("%s da peça %d excede o limite" % (key, i + 1))
            return result
        piece = {"tipo": kind, "nome": str(item.get("nome") or "%s_%03d" % (kind.lower(), i + 1))[:80],
                 "cor": str(item.get("cor") or "").strip(),
                 "pos": vector("pos", [0, 0, 0]),
                 "escala": vector("escala", [1, 1, 1], 1000),
                 "rot": vector("rot", [0, 0, 0], 360000)}
        if any(v <= 0 for v in piece["escala"]):
            raise ValueError("escala precisa ser maior que zero")
        if kind == "MEMBER":
            piece["de"] = vector("de", [0, 0, 0])
            piece["ate"] = vector("ate", [0, 0, 1])
            piece["raio"] = _float(item.get("raio", 0.1), "raio")
            if piece["raio"] <= 0 or piece["raio"] > 100:
                raise ValueError("raio do membro deve ficar entre 0 e 100")
            if (Vector(piece["ate"]) - Vector(piece["de"])).length < 1e-6:
                raise ValueError("os extremos do membro não podem ser iguais")
        if kind == "TEXT":
            piece["texto"] = str(item.get("texto") or piece["nome"])[:160]
            piece["tamanho"] = _float(item.get("tamanho", 0.3), "tamanho")
            if not 0.01 <= piece["tamanho"] <= 100:
                raise ValueError("tamanho do texto deve ficar entre 0,01 e 100")
        if piece["cor"]:
            _material_color(piece["cor"])
        normalized.append(piece)
    label = "".join(c for c in str(args.get("projeto") or "Projeto Bigode")
                    if c.isalnum() or c in " -_")[:60].strip() or "Projeto Bigode"
    actual = label
    n = 2
    while bpy.data.collections.get(actual):
        actual = "%s (%d)" % (label, n); n += 1
    collection = bpy.data.collections.new(actual)
    bpy.context.scene.collection.children.link(collection)
    created = []
    try:
        ops = {"CUBE": bpy.ops.mesh.primitive_cube_add,
               "SPHERE": bpy.ops.mesh.primitive_uv_sphere_add,
               "CYLINDER": bpy.ops.mesh.primitive_cylinder_add,
               "CONE": bpy.ops.mesh.primitive_cone_add,
               "PLANE": bpy.ops.mesh.primitive_plane_add,
               "TORUS": bpy.ops.mesh.primitive_torus_add,
               "MONKEY": bpy.ops.mesh.primitive_monkey_add}
        for piece in normalized:
            before = {o.as_pointer() for o in bpy.data.objects}
            if piece["tipo"] == "TEXT":
                curve = bpy.data.curves.new(piece["nome"], "FONT")
                curve.body = piece["texto"]
                curve.size = piece["tamanho"]
                obj = bpy.data.objects.new(piece["nome"], curve)
                collection.objects.link(obj)
                obj.location = piece["pos"]
            elif piece["tipo"] == "MEMBER":
                start, end = Vector(piece["de"]), Vector(piece["ate"])
                delta = end - start
                bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=piece["raio"],
                                                    depth=delta.length, location=(start + end) / 2)
                obj = next((o for o in bpy.data.objects if o.as_pointer() not in before), None)
                if obj is None: raise RuntimeError("Blender não criou a peça membro")
                obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
            else:
                ops[piece["tipo"]](location=piece["pos"])
                obj = next((o for o in bpy.data.objects if o.as_pointer() not in before), None)
                if obj is None: raise RuntimeError("Blender não criou a peça %s" % piece["nome"])
            created.append(obj)
            if obj.name not in collection.objects:
                for old_collection in list(obj.users_collection):
                    old_collection.objects.unlink(obj)
                collection.objects.link(obj)
            obj.name = piece["nome"]
            obj.scale = piece["escala"]
            if piece["tipo"] != "MEMBER":
                obj.rotation_euler = [math.radians(v) for v in piece["rot"]]
            obj["mcp_id"] = uuid.uuid4().hex
            if piece["cor"] and getattr(obj, "data", None) and hasattr(obj.data, "materials"):
                mat_name, rgba = _material_color(piece["cor"])
                if rgba is None:
                    raise ValueError("cor inválida: %s" % piece["cor"])
                mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
                mat.diffuse_color = rgba
                mat.use_nodes = True
                shader = next((node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
                if shader:
                    shader.inputs["Base Color"].default_value = rgba
                if len(obj.data.materials): obj.data.materials[0] = mat
                else: obj.data.materials.append(mat)
    except Exception:
        for obj in created:
            if obj.name in bpy.data.objects:
                bpy.data.objects.remove(obj, do_unlink=True)
        if collection.name in bpy.data.collections:
            bpy.data.collections.remove(collection)
        raise
    return {"sucesso": True, "projeto": actual, "total": len(created),
            "objetos": [o.name for o in created],
            "nota": "A coleção foi acrescentada sem apagar objetos ou coleções preexistentes."}


def _poly_json(url, max_bytes=20 * 1024 * 1024):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "api.polyhaven.com" or parsed.username or parsed.password:
        raise ValueError("URL de API Poly Haven não permitida")
    req = urllib.request.Request(url, headers={"User-Agent": "BigodeIA-MCP-Blender/1.0 (Poly Haven Asset Browser)"})
    with urllib.request.urlopen(req, timeout=25) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.hostname != "api.polyhaven.com":
            raise ValueError("redirecionamento fora do domínio oficial da API")
        raw = response.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("resposta da API excedeu o limite")
    return json.loads(raw.decode("utf-8"))


def _poly_models():
    if time.time() - _POLY_CACHE["at"] > 3600 or not _POLY_CACHE["models"]:
        values = _poly_json("https://api.polyhaven.com/assets?t=models", max_bytes=30 * 1024 * 1024)
        if not isinstance(values, dict): raise ValueError("resposta inválida da API de modelos")
        _POLY_CACHE.update(at=time.time(), models=values)
    return _POLY_CACHE["models"]


def _poly_biblioteca(args):
    acao = str(args.get("acao") or "buscar").strip().lower()
    if acao not in ("buscar", "importar"):
        raise ValueError("acao deve ser buscar ou importar")
    models = _poly_models()
    if acao == "buscar":
        query = str(args.get("busca") or "").strip()
        if not query or len(query) > 100:
            raise ValueError("informe o nome ou tipo do modelo para buscar (até 100 caracteres)")
        words = [w.casefold() for w in query.split() if len(w) > 1]
        hits = []
        for ident, item in models.items():
            hay = " ".join([ident, str(item.get("name", "")), str(item.get("category", ""))]
                           + [str(t) for t in item.get("tags", [])]).casefold()
            score = sum((3 if w in ident.casefold() else 2 if w in hay.split() else 1 if w in hay else 0)
                        for w in words)
            if score: hits.append((score, int(item.get("download_count") or 0), ident, item))
        hits.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return {"sucesso": True, "acao": "buscar", "fonte": "Poly Haven · CC0",
                "Powered by": "Poly Haven", "resultados": [
                    {"asset_id": ident, "nome": str(item.get("name") or ident),
                     "categoria": str(item.get("category") or ""), "downloads": int(item.get("download_count") or 0)}
                    for _, _, ident, item in hits[:10]]}
    _require_blender()
    ident = str(args.get("asset_id") or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{1,80}", ident) or ident not in models:
        raise ValueError("asset_id precisa corresponder a um modelo listado pela API oficial")
    requested_res = str(args.get("resolucao") or "1k").lower()
    if requested_res not in ("1k", "2k", "4k", "8k"):
        raise ValueError("resolucao deve ser 1k, 2k, 4k ou 8k")
    meta = models[ident]
    files = _poly_json("https://api.polyhaven.com/files/" + ident)
    blends = files.get("blend") if isinstance(files, dict) else None
    if not isinstance(blends, dict) or not blends:
        raise ValueError("este ativo não disponibiliza arquivo .blend")
    res = requested_res if requested_res in blends else next((r for r in ("1k", "2k", "4k", "8k") if r in blends), None)
    entry = (blends.get(res) or {}).get("blend") if res else None
    if not isinstance(entry, dict) or not entry.get("url"):
        raise ValueError("arquivo .blend não disponível nessa resolução")
    includes = entry.get("include") or {}
    items = [("main.blend", entry)]
    for relative, spec in includes.items():
        rel = Path(str(relative))
        if rel.is_absolute() or ".." in rel.parts or not isinstance(spec, dict):
            raise ValueError("dependência de asset com caminho inválido")
        items.append((str(rel), spec))
    total = sum(int(spec.get("size") or 0) for _, spec in items)
    if not 0 < total <= MAX_POLY_ASSET_BYTES or any(int(spec.get("size") or 0) > MAX_POLY_FILE_BYTES for _, spec in items):
        raise ValueError("asset Poly Haven excede o limite de download permitido")
    folder = (_output_root() / "polyhaven" / ident / res).resolve()
    root = (_output_root() / "polyhaven").resolve()
    if root not in folder.parents: raise ValueError("diretório de asset inválido")
    folder.mkdir(parents=True, exist_ok=True)
    main_path = folder / "main.blend"
    for relative, spec in items:
        target = (folder / relative).resolve()
        if folder not in target.parents: raise ValueError("dependência escapou da pasta do asset")
        url = str(spec.get("url") or "")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname != "dl.polyhaven.org" or parsed.username or parsed.password:
            raise ValueError("URL de download fora do domínio oficial Poly Haven")
        target.parent.mkdir(parents=True, exist_ok=True)
        expected_size, expected_md5 = int(spec.get("size") or 0), str(spec.get("md5") or "").lower()
        if target.is_file() and target.stat().st_size == expected_size:
            digestor = hashlib.md5()
            with target.open("rb") as cached:
                for chunk in iter(lambda: cached.read(1024 * 1024), b""):
                    digestor.update(chunk)
            digest = digestor.hexdigest()
            if digest == expected_md5: continue
        req = urllib.request.Request(url, headers={"User-Agent": "BigodeIA-MCP-Blender/1.0 (Poly Haven Asset Browser)"})
        tmp = target.with_name(target.name + ".part")
        h = hashlib.md5(); written = 0
        try:
            with urllib.request.urlopen(req, timeout=45) as response, tmp.open("wb") as out:
                final = urlsplit(response.geturl())
                if final.scheme != "https" or final.hostname != "dl.polyhaven.org":
                    raise ValueError("redirecionamento de download fora do domínio oficial")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk: break
                    written += len(chunk)
                    if written > expected_size or written > MAX_POLY_FILE_BYTES:
                        raise ValueError("download ultrapassou o tamanho declarado")
                    out.write(chunk); h.update(chunk)
            if written != expected_size or (expected_md5 and h.hexdigest() != expected_md5):
                raise ValueError("tamanho ou MD5 do asset não confere com os metadados oficiais")
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)
    before = {obj.as_pointer() for obj in bpy.data.objects}
    with bpy.data.libraries.load(str(main_path), link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)
    imported = [obj for obj in data_to.objects if obj is not None]
    if not imported:
        raise RuntimeError("arquivo Poly Haven não contém objetos Blender importáveis")
    collection = bpy.data.collections.new("PolyHaven_%s_%s" % (ident, uuid.uuid4().hex[:6]))
    bpy.context.scene.collection.children.link(collection)
    for obj in imported:
        if obj.name not in collection.objects: collection.objects.link(obj)
    return {"sucesso": True, "acao": "importar", "asset_id": ident,
            "nome": str(meta.get("name") or ident), "resolucao": res,
            "colecao": collection.name, "objetos": [o.name for o in imported],
            "arquivo": str(main_path), "licenca": "CC0",
            "credito": "Powered by Poly Haven", "objetos_anteriores_preservados": True}


def _inspect_scene(_args):
    _require_blender()
    scene = bpy.context.scene
    objects = []
    for obj in scene.objects:
        try:
            position = list(obj.matrix_world.translation)
        except Exception:
            position = list(obj.location)
        item = {"nome": obj.name, "tipo": obj.type, "posicao_global": position,
                "rotacao": list(obj.rotation_euler), "escala": list(obj.scale),
                "materiais": [m.name for m in getattr(obj.data, "materials", []) if m] if getattr(obj, "data", None) else [],
                "mcp_id": obj.get("mcp_id", "")}
        if obj.type == "LIGHT" and obj.data:
            item["luz"] = {"tipo": obj.data.type, "potencia": float(obj.data.energy)}
        objects.append(item)
    active = bpy.context.view_layer.objects.active
    return {"sucesso": True, "arquivo": bpy.data.filepath or "(não salvo)",
            "cena": scene.name, "objeto_ativo": active.name if active else None,
            "total_objetos": len(objects), "objetos": objects}


def _output_root():
    _require_blender()
    configured = os.environ.get("BLENDER_MCP_OUTPUT_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    base = Path(bpy.path.abspath("//") or os.getcwd()).resolve()
    return (base / "producao_blender").resolve()


def _render_scene(args):
    _require_blender()
    dest_text = str(args.get("caminho_saida") or "").strip()
    if not dest_text:
        dest_text = str(_output_root() / ("render_" + time.strftime("%Y%m%d_%H%M%S") + ".png"))
    dest = Path(dest_text).expanduser().resolve()
    root = _output_root()
    if not dest.is_relative_to(root):
        raise ValueError("destino fora da pasta de render autorizada: %s" % root)
    if dest.suffix.lower() != ".png":
        raise ValueError("o destino precisa terminar em .png")
    resolution = args.get("resolucao", [1920, 1080])
    if not isinstance(resolution, (list, tuple)) or len(resolution) != 2:
        raise ValueError("resolucao deve ser [largura, altura]")
    width, height = (int(resolution[0]), int(resolution[1]))
    if min(width, height) < 16 or max(width, height) > MAX_PIXELS:
        raise ValueError("resolução deve ficar entre 16 e %d pixels por lado" % MAX_PIXELS)
    if width * height > MAX_RENDER_PIXELS:
        raise ValueError("área de render excede o limite de %d megapixels" % (MAX_RENDER_PIXELS // 1_000_000))
    engine = str(args.get("engine", "BLENDER_EEVEE_NEXT"))
    valid_engines = {"CYCLES", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"}
    if engine not in valid_engines:
        raise ValueError("engine inválida")
    dest.parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    available_engines = {item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items}
    if engine == "CYCLES":
        cycles_built = bool(getattr(bpy.app.build_options, "cycles", False))
        if not cycles_built:
            raise ValueError("este Blender foi compilado sem suporte ao engine Cycles")
        try:
            bpy.ops.preferences.addon_enable(module="cycles")
        except Exception:
            # Algumas distribuições registram Cycles como engine embutido e
            # não expõem o módulo como addon; build_options é a fonte final.
            pass
        available_engines.add("CYCLES")
    if engine not in available_engines and engine == "BLENDER_EEVEE_NEXT" and "BLENDER_EEVEE" in available_engines:
        engine = "BLENDER_EEVEE"
    if engine not in available_engines:
        raise ValueError("engine %s não está disponível nesta versão do Blender" % engine)
    old = (scene.render.filepath, scene.render.resolution_x,
           scene.render.resolution_y, scene.render.resolution_percentage,
           scene.render.engine,
           scene.render.image_settings.file_format)
    start = time.time()
    aviso = ""
    try:
        scene.render.filepath = str(dest)
        scene.render.resolution_x, scene.render.resolution_y = width, height
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.engine = engine
        try:
            bpy.ops.render.render(write_still=True)
        except RuntimeError as exc:
            if engine != "CYCLES" or "OpenImageDenoiser" not in str(exc):
                raise
            # Algumas builds comunitárias têm Cycles, mas foram compiladas
            # sem OIDN. Só nesse erro repetimos sem denoise e restauramos as
            # preferências de cada view layer imediatamente depois.
            denoise = []
            for layer in scene.view_layers:
                cycles_settings = getattr(layer, "cycles", None)
                if cycles_settings is not None and hasattr(cycles_settings, "use_denoising"):
                    denoise.append((cycles_settings, cycles_settings.use_denoising))
                    cycles_settings.use_denoising = False
            if not denoise:
                raise
            try:
                bpy.ops.render.render(write_still=True)
                aviso = "Denoise desativado apenas neste render: esta build não inclui OpenImageDenoiser."
            finally:
                for cycles_settings, previous in denoise:
                    cycles_settings.use_denoising = previous
    finally:
        (scene.render.filepath, scene.render.resolution_x, scene.render.resolution_y,
         scene.render.resolution_percentage, scene.render.engine,
         scene.render.image_settings.file_format) = old
    if not dest.is_file():
        raise RuntimeError("Blender terminou sem criar o PNG")
    return {"sucesso": True, "caminho": str(dest), "segundos": round(time.time() - start, 2),
            "bytes": dest.stat().st_size, "resolucao": [width, height], "engine": engine,
            "aviso": aviso}


def _llama_vlm_routes(endpoint):
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise RuntimeError("BLENDER_VLM_URL precisa apontar para loopback local")
    path = parsed.path.rstrip("/")
    suffix = next((item for item in ("/v1/chat/completions", "/chat/completions", "/completions")
                   if path.endswith(item)), None)
    if not suffix:
        raise RuntimeError("BLENDER_VLM_URL deve apontar para uma rota llama-server de completions")
    base_path = path[:-len(suffix)]
    origin = urlunsplit((parsed.scheme, parsed.netloc, base_path, "", ""))
    return origin + "/completions", origin + "/chat/completions", origin + "/props"


def _evaluate(args):
    _require_blender()
    endpoint = os.environ.get("BLENDER_VLM_URL", "http://127.0.0.1:8083/completions").strip()
    import base64
    temp = Path(tempfile.gettempdir()) / ("blender_mcp_" + uuid.uuid4().hex + ".png")
    try:
        completion_url, chat_url, props_url = _llama_vlm_routes(endpoint)
        _render_scene({"caminho_saida": str(_output_root() / temp.name),
                       "resolucao": [1024, 1024], "engine": "BLENDER_EEVEE_NEXT"})
        render_path = _output_root() / temp.name
        data = base64.b64encode(render_path.read_bytes()).decode("ascii")
        question = str(args.get("pergunta") or "Check the rendered scene for visible geometry, object colors, lighting problems, floating objects or collisions.")[:4000]
        model = os.environ.get("BLENDER_VLM_MODEL", "moondream2").strip()
        headers = {"Content-Type": "application/json"}
        token = os.environ.get("BLENDER_VLM_TOKEN", "").strip()
        if token:
            headers["Authorization"] = "Bearer " + token

        if "moondream" in model.lower():
            with urllib.request.urlopen(props_url, timeout=5) as response:
                marker = json.loads(response.read().decode("utf-8", "replace")).get("media_marker")
            if not isinstance(marker, str) or not marker.startswith("<") or len(marker) > 128:
                raise RuntimeError("llama-server /props não forneceu media_marker válido")
            prompt = "USER: %s\n%s\nASSISTANT:" % (marker, question)
            body = {"prompt": {"prompt_string": prompt, "multimodal_data": [data]},
                    "temperature": 0.1, "top_k": 1, "n_predict": 600,
                    "stop": ["</s>"], "stream": False}
            post_url = completion_url
        else:
            body = {"model": model, "messages": [{"role": "user", "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + data}}
            ]}], "temperature": 0.2, "max_tokens": 600}
            post_url = chat_url
        request = urllib.request.Request(post_url, data=json.dumps(body).encode("utf-8"),
                                         headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8", "replace"))
        if "moondream" in model.lower():
            text = result.get("content", "")
        else:
            text = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        if isinstance(text, list):
            text = " ".join(str(x.get("text", "")) for x in text if isinstance(x, dict))
        text = str(text).strip()
        if not text:
            raise RuntimeError("VLM local não devolveu diagnóstico")
        return {"sucesso": True, "diagnostico": text[:1800], "modelo": model,
                "renderizado": True}
    except urllib.error.HTTPError as exc:
        return {"sucesso": False, "erro": "VLM respondeu HTTP %s: %s" % (exc.code, exc.read().decode("utf-8", "replace")[:300])}
    except Exception as exc:
        return {"sucesso": False, "erro": str(exc)[:500]}
    finally:
        try:
            ( _output_root() / temp.name).unlink(missing_ok=True)
        except Exception:
            pass


def execute_tool(name, args):
    """Executa uma ferramenta; útil também para testes fora do Blender."""
    args = args or {}
    if name == "blender_executar_script":
        _require_blender()
        code = str(args.get("codigo_python") or "")
        if not code.strip():
            raise ValueError("codigo_python não pode ser vazio")
        if len(code.encode("utf-8")) > MAX_SCRIPT:
            raise ValueError("script excede o limite de %d bytes" % MAX_SCRIPT)
        stdout, stderr = io.StringIO(), io.StringIO()
        scope = {"bpy": bpy, "result": None}
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exec(compile(code, "<blender_mcp>", "exec"), scope, scope)
            value = scope.get("result")
            return {"sucesso": True, "stdout": stdout.getvalue()[-12000:],
                    "stderr": stderr.getvalue()[-12000:], "result": value}
        except Exception:
            stderr.write(traceback.format_exc())
            return {"sucesso": False, "stdout": stdout.getvalue()[-12000:],
                    "stderr": stderr.getvalue()[-12000:]}
    if name == "blender_criar_primitiva":
        return _create_primitive(args)
    if name == "blender_montar":
        return _montar_scene(args)
    if name == "blender_biblioteca":
        return _poly_biblioteca(args)
    if name == "blender_inspecionar_cena":
        return _inspect_scene(args)
    if name == "blender_renderizar_imagem":
        return _render_scene(args)
    if name == "blender_avaliar_resultado":
        return _evaluate(args)
    raise ValueError("ferramenta desconhecida: %s" % name)


class _Result:
    def __init__(self):
        self.event = threading.Event()
        self.value = None


def _run_pending():
    while True:
        try:
            name, args, result = _PENDING.get_nowait()
        except queue.Empty:
            break
        try:
            result.value = execute_tool(name, args)
        except Exception as exc:
            result.value = {"sucesso": False, "erro": str(exc)[:1000]}
        finally:
            result.event.set()
            _PENDING.task_done()


def _timer_tick():
    _run_pending()
    return 0.05 if _SERVER is not None else None


def _call_on_blender_thread(name, args, timeout=600):
    _require_blender()
    result = _Result()
    _PENDING.put((name, args, result))
    if getattr(bpy.app, "background", False):
        # O loop principal de __main__ drena _PENDING em headless. A thread TCP
        # aguarda; nunca deve executar bpy nem disputar o trabalho com a main.
        result.event.wait(timeout)
    else:
        global _TIMER_REGISTERED
        if not _TIMER_REGISTERED:
            bpy.app.timers.register(_timer_tick, first_interval=0.05, persistent=True)
            _TIMER_REGISTERED = True
        result.event.wait(timeout)
    if not result.event.is_set():
        return {"sucesso": False, "erro": "tempo limite aguardando Blender"}
    return result.value


def _rpc_response(request_id, result=None, error=None):
    obj = {"jsonrpc": "2.0", "id": request_id}
    if error is not None:
        obj["error"] = {"code": -32603, "message": str(error)[:1000]}
    else:
        obj["result"] = result
    return obj


def _dispatch(message):
    request_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return _rpc_response(request_id, {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                                          "serverInfo": {"name": "blender-mcp-local", "version": "1.0.0"}})
    if method == "ping":
        return _rpc_response(request_id, {})
    if method == "tools/list":
        return _rpc_response(request_id, {"tools": _TOOLS})
    if method != "tools/call":
        return _rpc_response(request_id, error="método não suportado: %s" % method)
    name = str(params.get("name") or "")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return _rpc_response(request_id, error="arguments precisa ser objeto JSON")
    if name not in {x["name"] for x in _TOOLS}:
        return _rpc_response(request_id, error="ferramenta desconhecida: %s" % name)
    value = _call_on_blender_thread(name, arguments, timeout=600)
    is_error = not bool((value or {}).get("sucesso", True))
    return _rpc_response(request_id, {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, default=str)}],
                                     "structuredContent": value, "isError": is_error})


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        peer = self.client_address[0]
        if peer not in ("127.0.0.1", "::1"):
            self.wfile.write((json.dumps(_rpc_response(None, error="conexão fora de loopback")) + "\n").encode())
            return
        while True:
            raw = bytearray()
            delimiter = None
            while len(raw) <= MAX_LINE:
                char = self.rfile.read(1)
                if not char:
                    break
                if char in (b"\n", b"\0"):
                    delimiter = char
                    break
                raw.extend(char)
            if not raw and delimiter is None:
                return
            if len(raw) > MAX_LINE:
                response = _rpc_response(None, error="requisição excede 1 MiB")
                self.wfile.write((json.dumps(response, ensure_ascii=False) + ("\0" if delimiter == b"\0" else "\n")).encode("utf-8"))
                self.wfile.flush()
                return
            try:
                msg = json.loads(bytes(raw).decode("utf-8"))
                legacy = msg.get("type") == "execute"
                supplied_token = (msg.get("token", "") if legacy else
                                  (msg.get("params") or {}).get("token", ""))
                if TOKEN and str(supplied_token) != TOKEN:
                    if legacy:
                        response = {"status": "error", "message": "token MCP inválido", "stdout": "", "stderr": ""}
                    else:
                        response = _rpc_response(msg.get("id"), error="token MCP inválido")
                elif legacy:
                    if len(str(msg.get("code", "")).encode("utf-8")) > MAX_SCRIPT:
                        response = {"status": "error", "message": "script excede o limite", "stdout": "", "stderr": ""}
                    else:
                        value = _call_on_blender_thread("blender_executar_script",
                            {"codigo_python": str(msg.get("code") or "")}, timeout=600)
                        response = {"status": "ok" if value.get("sucesso") else "error",
                                    "result": value.get("result") or {},
                                    "message": "" if value.get("sucesso") else value.get("stderr") or value.get("erro", "erro no script"),
                                    "stdout": value.get("stdout", ""), "stderr": value.get("stderr", "")}
                else:
                    response = _dispatch(msg)
                if response is not None:
                    ending = "\0" if delimiter == b"\0" else "\n"
                    self.wfile.write((json.dumps(response, ensure_ascii=False, default=str) + ending).encode("utf-8"))
                    self.wfile.flush()
            except Exception as exc:
                if delimiter == b"\0":
                    response = {"status": "error", "message": str(exc)[:1000], "stdout": "", "stderr": ""}
                else:
                    response = _rpc_response(None, error=exc)
                ending = "\0" if delimiter == b"\0" else "\n"
                self.wfile.write((json.dumps(response, ensure_ascii=False) + ending).encode("utf-8"))
                self.wfile.flush()


class _TCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server():
    global _SERVER, _SERVER_THREAD
    _require_blender()
    if HOST not in ("127.0.0.1", "localhost", "::1"):
        raise RuntimeError("o servidor MCP do Blender deve escutar somente em loopback")
    if _SERVER:
        return _SERVER.server_address
    _SERVER = _TCPServer((HOST, PORT), _Handler)
    _SERVER_THREAD = threading.Thread(target=_SERVER.serve_forever, name="blender-mcp", daemon=True)
    _SERVER_THREAD.start()
    if not getattr(bpy.app, "background", False):
        global _TIMER_REGISTERED
        if not _TIMER_REGISTERED:
            bpy.app.timers.register(_timer_tick, first_interval=0.05, persistent=True)
            _TIMER_REGISTERED = True
    return _SERVER.server_address


def stop_server():
    global _SERVER, _SERVER_THREAD, _TIMER_REGISTERED
    if _SERVER:
        _SERVER.shutdown()
        _SERVER.server_close()
        _SERVER = None
    if _SERVER_THREAD:
        _SERVER_THREAD.join(timeout=2)
        _SERVER_THREAD = None
    _TIMER_REGISTERED = False


def register():
    start_server()


def unregister():
    stop_server()


if __name__ == "__main__":
    address = start_server()
    print("Blender MCP escutando em %s:%s" % address, flush=True)
    if getattr(bpy.app, "background", False):
        try:
            while _SERVER is not None:
                _run_pending()
                time.sleep(0.02)
        except KeyboardInterrupt:
            pass
        finally:
            stop_server()
