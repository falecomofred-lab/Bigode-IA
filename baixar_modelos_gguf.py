#!/usr/bin/env python3
# Venure.com.br - Tecnologia
"""Baixa e valida os modelos GGUF recomendados na especificação.

Uso:
  python baixar_modelos_gguf.py --lista
  python baixar_modelos_gguf.py --modelos llama31 qwen25coder --yes
  python baixar_modelos_gguf.py --modelos todos --yes
  python baixar_modelos_gguf.py --modelos moondream2 --quantizer C:\\llama.cpp\\llama-quantize.exe

Requer huggingface_hub. Antes de baixar Moondream 2, disponibilize o
executável oficial llama-quantize. Os GGUF F16 oficiais de Moondream são
compatíveis com llama.cpp; este script quantiza o arquivo de texto para
Q4_K_M e mantém o mmproj F16 correspondente da mesma revisão. O MiniCPM-V
precisa também de seu mmproj F16. Nenhum arquivo existente é sobrescrito.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DESTINO = ROOT / "modelos"
MANIFESTO = "modelos_catalogo.json"

MODELOS = {
    "llama31": {
        "repo": "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF",
        "filename": "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf",
        "quant": "Q4_K_M", "kind": "text", "estimate": 4_920_739_232,
        "license": "Llama 3.1 Community License; confira os termos e a política de uso da Meta.",
    },
    "qwen25coder": {
        "repo": "Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
        "filename": "qwen2.5-coder-7b-instruct-q4_k_m.gguf",
        "quant": "Q4_K_M", "kind": "text", "estimate": 4_680_000_000,
        "license": "Apache-2.0.",
    },
    "deepseekr1": {
        "repo": "bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF",
        "filename": "DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
        "quant": "Q4_K_M", "kind": "text", "estimate": 4_680_000_000,
        "license": "MIT; o modelo destilado deriva de Qwen 2.5.",
    },
    "gemma29b": {
        "repo": "bartowski/gemma-2-9b-it-GGUF",
        "filename": "gemma-2-9b-it-Q4_K_M.gguf",
        "quant": "Q4_K_M", "kind": "text", "estimate": 5_761_057_728,
        "license": "Gemma Terms of Use do Google; não é uma licença permissiva padrão.",
    },
    "moondream2": {
        "repo": "ggml-org/moondream2-20250414-GGUF",
        "source_filename": "moondream2-text-model-f16_ct-vicuna.gguf",
        "filename": "moondream2-text-model-Q4_K_M.gguf",
        "quant": "Q4_K_M", "source_quant": "F16", "kind": "vision_quantize",
        "mmproj_source": "moondream2-mmproj-f16-20250414.gguf",
        "mmproj_filename": "moondream2-mmproj-f16-20250414.gguf",
        "mmproj_quant": "F16", "estimate": 5_300_000_000,
        "license": "Apache-2.0 declarada no repositório GGUF; confira os termos do modelo base.",
    },
    "minicpmv26": {
        "repo": "openbmb/MiniCPM-V-2_6-gguf",
        "source_filename": "ggml-model-Q4_K_M.gguf",
        "filename": "MiniCPM-V-2_6-Q4_K_M.gguf",
        "quant": "Q4_K_M", "kind": "vision",
        "mmproj_source": "mmproj-model-f16.gguf",
        "mmproj_filename": "MiniCPM-V-2_6-mmproj-f16.gguf",
        "mmproj_quant": "F16", "estimate": 5_720_000_000,
        "license": "Pesos sob MiniCPM Model License; o código é Apache-2.0. Confira as condições para uso comercial.",
    },
}


def _validator():
    spec = importlib.util.spec_from_file_location("verificar_gguf", ROOT / "verificar_gguf.py")
    if not spec or not spec.loader:
        raise RuntimeError("verificar_gguf.py não foi encontrado")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _quantizer(override=None):
    candidates = [override, os.environ.get("LLAMA_QUANTIZE"),
                  shutil.which("llama-quantize"), str(ROOT / "llama-quantize.exe"),
                  str(ROOT / "llama-quantize")]
    for candidate in candidates:
        if candidate:
            path = Path(candidate).expanduser()
            if path.is_file():
                return str(path.resolve())
            resolved = shutil.which(candidate)
            if resolved:
                return resolved
    return None


def _download(hf_hub_download, repo, filename, token=None, local_dir=None):
    dest_dir = Path(local_dir or DESTINO)
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Hugging Face Hub retoma arquivos parciais por padrão; local_dir mantém
    # cada projeto autocontido sem copiar os blobs para outro cache.
    return Path(hf_hub_download(repo_id=repo, filename=filename,
                                local_dir=str(dest_dir), token=token))


def _safe_manifest():
    path = DESTINO / MANIFESTO
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {"modelos": {}}
    except Exception:
        return {"schema": 1, "modelos": {}}


def _save_manifest(manifest):
    path = DESTINO / MANIFESTO
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _check_file(path, validator, expected_quant=None):
    if not path.is_file():
        raise RuntimeError("arquivo não encontrado após download: %s" % path)
    result = validator.inspect(path)
    if result.get("status") != "OK_ESTRUTURA":
        raise RuntimeError("GGUF inválido: %s (%s)" % (path.name, result.get("erro")))
    quant = result.get("quantizacao", "")
    if expected_quant and quant.upper() != expected_quant.upper():
        raise RuntimeError("quantização inesperada em %s: esperada %s, lida %s" % (path.name, expected_quant, quant or "desconhecida"))
    return result


def _target_existing(path, validator, expected_quant):
    if not path.exists():
        return None
    return _check_file(path, validator, expected_quant)


def _get_token():
    try:
        from huggingface_hub import get_token
        return get_token()
    except Exception:
        return None


def _record_manifest(manifest, key, item, path, check, mmproj_path=None, mmproj_check=None):
    entry = {"id": key, "repo": item["repo"], "filename": path.name,
             "quantizacao": check.get("quantizacao"), "tamanho_bytes": path.stat().st_size,
             "sha256": check.get("sha256", ""), "arquitetura": check.get("arquitetura", ""),
             "licenca_observacao": item["license"], "mmproj_filename": None}
    if mmproj_path:
        entry.update(mmproj_filename=mmproj_path.name,
                     mmproj_quantizacao=mmproj_check.get("quantizacao"),
                     mmproj_tamanho_bytes=mmproj_path.stat().st_size,
                     mmproj_sha256=mmproj_check.get("sha256", ""))
    manifest.setdefault("schema", 1)
    manifest.setdefault("modelos", {})[key] = entry
    _save_manifest(manifest)
    return entry


def _process_one(key, item, hf_hub_download, validator, token, quantizer):
    final_path = DESTINO / item["filename"]
    current = _target_existing(final_path, validator, item["quant"])
    if current:
        print("Já existe e passou na validação: %s" % final_path.name, flush=True)
        main_path, main_check = final_path, current
    elif item["kind"] == "vision_quantize":
        source_quantizer = item.get("source_quant")
        if not quantizer:
            raise RuntimeError("llama-quantize não foi encontrado. Defina --quantizer ou LLAMA_QUANTIZE antes de baixar Moondream.")
        with tempfile.TemporaryDirectory(prefix=".moondream-source-", dir=str(DESTINO)) as temp:
            src = _download(hf_hub_download, item["repo"], item["source_filename"], token, temp)
            src_check = _check_file(src, validator, source_quantizer)
            print("Quantizando Moondream com llama-quantize Q4_K_M…", flush=True)
            if final_path.exists():
                raise RuntimeError("destino existe, mas não passou na validação; não será sobrescrito: %s" % final_path)
            cmd = [quantizer, str(src), str(final_path), "Q4_K_M"]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            except subprocess.TimeoutExpired as exc:
                final_path.unlink(missing_ok=True)
                raise RuntimeError("llama-quantize excedeu 60 minutos") from exc
            if proc.returncode:
                final_path.unlink(missing_ok=True)
                raise RuntimeError("llama-quantize falhou: " + (proc.stderr or proc.stdout)[-900:])
            main_check = _check_file(final_path, validator, item["quant"])
            print("Fonte Moondream validada: %s · %s" % (src.name, src_check.get("quantizacao")), flush=True)
        main_path = final_path
    else:
        source = item.get("source_filename", item["filename"])
        downloaded = _download(hf_hub_download, item["repo"], source, token)
        source_check = _check_file(downloaded, validator, item["quant"])
        if downloaded.name != item["filename"]:
            if final_path.exists():
                raise RuntimeError("destino existe e não será sobrescrito: %s" % final_path)
            downloaded.rename(final_path)
        main_path = final_path
        main_check = source_check
        main_check["arquivo"] = str(main_path)
        main_check["nome"] = main_path.name

    mmproj_path = None
    mmproj_check = None
    if item.get("mmproj_source"):
        mmproj_path = DESTINO / item["mmproj_filename"]
        mmproj_check = _target_existing(mmproj_path, validator, item["mmproj_quant"])
        if not mmproj_check:
            source = _download(hf_hub_download, item["repo"], item["mmproj_source"], token)
            mmproj_check = _check_file(source, validator, item["mmproj_quant"])
            if source.name != mmproj_path.name:
                if mmproj_path.exists():
                    raise RuntimeError("destino mmproj existe e não será sobrescrito: %s" % mmproj_path)
                source.rename(mmproj_path)
        mmproj_check["arquivo"] = str(mmproj_path)
        mmproj_check["nome"] = mmproj_path.name
    entry = _record_manifest(manifest=_MANIFEST, key=key, item=item, path=main_path,
                             check=main_check, mmproj_path=mmproj_path, mmproj_check=mmproj_check)
    print("VALIDADO · %s · %s · %.2f GB" % (main_path.name, main_check.get("quantizacao"), main_path.stat().st_size / 1e9), flush=True)
    if mmproj_path:
        print("PAREADO · %s · %s · %.2f GB" % (mmproj_path.name, mmproj_check.get("quantizacao"), mmproj_path.stat().st_size / 1e9), flush=True)
    return entry


_MANIFEST = {"schema": 1, "modelos": {}}


def baixar(chaves, aceitar=False, quantizer=None):
    global _MANIFEST
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise RuntimeError("Instale huggingface_hub: pip install -r requirements-modelos.txt") from exc
    validator = _validator()
    selected = list(MODELOS) if "todos" in chaves else list(dict.fromkeys(chaves))
    unknown = [key for key in selected if key not in MODELOS]
    if unknown:
        raise ValueError("modelo(s) desconhecido(s): " + ", ".join(unknown))
    DESTINO.mkdir(parents=True, exist_ok=True)
    quantizer = quantizer or _quantizer()
    if "moondream2" in selected and not quantizer:
        raise RuntimeError("O grupo Moondream requer llama-quantize oficial para criar Q4_K_M a partir do GGUF F16. Forneça --quantizer; os outros cinco itens podem ser baixados separadamente.")
    expected = sum(MODELOS[key]["estimate"] for key in selected)
    free = shutil.disk_usage(DESTINO).free
    if free < expected + 1_500_000_000:
        raise RuntimeError("espaço livre insuficiente: %.1f GB livres; estimativa com margem: %.1f GB" % (free / 1e9, (expected + 1_500_000_000) / 1e9))
    print("Modelos selecionados:")
    for key in selected:
        item = MODELOS[key]
        print("  %-12s %-48s %s" % (key, item["filename"], item["repo"]))
        print("               Licença/termos: " + item["license"])
        if item.get("mmproj_filename"):
            print("               mmproj: " + item["mmproj_filename"])
    if not aceitar:
        answer = input("Baixar estes arquivos públicos, sujeito às licenças acima? [s/N] ").strip().lower()
        if answer not in ("s", "sim", "y", "yes"):
            print("Cancelado.")
            return []
    token = _get_token()
    _MANIFEST = _safe_manifest()
    results = []
    for key in selected:
        item = MODELOS[key]
        print("\nProcessando %s" % key, flush=True)
        results.append(_process_one(key, item, hf_hub_download, validator, token, quantizer))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lista", action="store_true", help="mostrar catálogo definido")
    parser.add_argument("--modelos", nargs="+", default=["todos"], help="IDs do catálogo ou todos")
    parser.add_argument("--yes", action="store_true", help="não pedir confirmação interativa")
    parser.add_argument("--destino", help="alterar diretório de saída")
    parser.add_argument("--quantizer", help="caminho para llama-quantize (necessário para Moondream Q4_K_M)")
    args = parser.parse_args()
    global DESTINO
    if args.destino:
        DESTINO = Path(args.destino).expanduser().resolve()
    if args.lista:
        for key, item in MODELOS.items():
            print("%s\t%s\t%s\t%s" % (key, item["repo"], item.get("source_filename", item["filename"]), item.get("mmproj_source", "")))
        return 0
    try:
        result = baixar(args.modelos, aceitar=args.yes, quantizer=args.quantizer)
    except Exception as exc:
        print("ERRO: %s" % exc, file=sys.stderr)
        return 2
    print("\nModelos validados: %d" % len(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
