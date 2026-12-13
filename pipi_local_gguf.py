#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PIPI IA — CONECTOR LOCAL GGUF (Qwen-Image-2.1 Uncensored & Viggle Turbo)
Venure Tecnologia · venure.com.br · Outubro 2026

Permite que a Pipi IA gere imagens localmente via ComfyUI (porta 8188)
utilizando os modelos GGUF do Qwen-Image-2.1:
  1. Qwen-Image-2.1 Uncensored (Sem Censura - Preferência Oficial)
  2. Qwen-Image-2.1 Viggle Turbo (Modo Turbo 6 passos)
"""
from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
COMFY_URL = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")

PASTAS_BUSCA = [
    # Mesma correcao aplicada na copia da Pipi IA         (04/10/2026)
    #   `D:\IA Imagens` e o caminho oficial da diretriz; `C:\Bigode-Modelos`
    #   e onde o arquivo esta de fato hoje. Os dois faltavam nas duas copias
    #   deste arquivo -- e duas copias que divergem e defeito esperando data.
    r"C:\Bigode-Modelos",
    r"D:\IA Imagens",
    r"D:\IA Imagens\qwen-image-2.1-UC-Q4_K_M",
    r"G:\Outros computadores\USB e dispositivos externos\Pen IA\ComfyUI\models\unet",
    r"G:\Outros computadores\USB e dispositivos externos\Pen IA\IA Imagem",
    r"G:\Meu Drive\projetos\Bigode 2\Modelos\IA Imagem",
    r"G:\Meu Drive\IA Imagem",
    str(Path.home() / "Downloads"),
    r"C:\Users\Frederico\Downloads",
    r"D:\ComfyUI\models\unet",
    r"C:\ComfyUI\models\unet",
    str(RAIZ / "modelos" / "unet"),
    str(RAIZ / "modelos"),
    str(RAIZ / "IA Imagem"),
]

FORMATOS = {
    "quadrado": (1024, 1024),
    "retrato": (832, 1216),
    "paisagem": (1216, 832),
    "story": (768, 1344),
    "capa": (1344, 768),
}

def pastas_existentes() -> list[Path]:
    pastas = []
    for p in PASTAS_BUSCA:
        c = Path(p).expanduser().resolve()
        if c.is_dir() and c not in pastas:
            pastas.append(c)
    return pastas

def catalogar_modelos() -> list[dict]:
    """Lista todos os modelos GGUF locais encontrados e classifica se é sem censura ou turbo."""
    achados = []
    nomes_vistos = set()
    for pasta in pastas_existentes():
        for arq in sorted(pasta.glob("*.gguf")):
            if arq.name in nomes_vistos:
                continue
            nomes_vistos.add(arq.name)
            n_low = arq.name.lower()
            
            # Identificação de categoria
            is_uncensored = any(k in n_low for k in ("-uc-", "uncensored", "sem-censura", "unfiltered"))
            is_turbo = any(k in n_low for k in ("viggle-turbo", "turbo", "6step", "4step", "lightning"))
            is_qwen = "qwen" in n_low
            is_flux = "flux" in n_low
            
            tipo = "outro"
            rotulo = arq.stem
            passos_padrao = 20
            cfg_padrao = 4.0
            
            if is_qwen and is_uncensored:
                tipo = "qwen_uncensored"
                rotulo = "Qwen-Image-2.1 Uncensored (Sem Censura ⭐ Preferência)"
                passos_padrao = 20
                cfg_padrao = 4.0
            elif is_qwen and is_turbo:
                tipo = "qwen_turbo"
                rotulo = "Qwen-Image-2.1 Viggle Turbo (Modo Rápido 6 passos)"
                passos_padrao = 6
                cfg_padrao = 1.0
            elif is_flux:
                tipo = "flux"
                rotulo = "FLUX.1 GGUF"
                passos_padrao = 4
                cfg_padrao = 1.0

            achados.append({
                "arquivo": arq.name,
                "caminho": str(arq),
                "pasta": str(pasta),
                "tamanho_gb": round(arq.stat().st_size / (1024**3), 2),
                "tipo": tipo,
                "rotulo": rotulo,
                "sem_censura": is_uncensored,
                "turbo": is_turbo,
                "passos_padrao": passos_padrao,
                "cfg_padrao": cfg_padrao,
                "preferencial": is_uncensored
            })
            
    # Ordena colocando o SEM CENSURA no topo absoluto!
    achados.sort(key=lambda m: (not m["preferencial"], m["arquivo"]))
    return achados

def modelo_preferido() -> dict | None:
    """Retorna o modelo preferencial (Sem Censura) ou o primeiro GGUF encontrado."""
    modelos = catalogar_modelos()
    if not modelos:
        return None
    # 1. Busca primeiro se há modelo sem censura
    for m in modelos:
        if m["sem_censura"]:
            return m
    # 2. Busca turbo
    for m in modelos:
        if m["turbo"]:
            return m
    return modelos[0]

def no_ar() -> bool:
    """Verifica se o ComfyUI local está rodando na porta 8188."""
    try:
        req = urllib.request.Request(f"{COMFY_URL}/system_stats")
        with urllib.request.urlopen(req, timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False

def _montar_workflow_qwen(prompt: str, largura: int, altura: int, semente: int,
                          modelo_info: dict, passos: int | None = None,
                          cfg: float | None = None, negativo: str = "") -> dict:
    """Gera o grafo JSON executável no ComfyUI para Qwen-Image-2.1 GGUF."""
    nome_unet = modelo_info["arquivo"]
    is_turbo = modelo_info.get("turbo", False)
    
    qtd_passos = passos if passos is not None else modelo_info["passos_padrao"]
    valor_cfg = cfg if cfg is not None else modelo_info["cfg_padrao"]
    if is_turbo:
        valor_cfg = 1.0  # Modelo destilado turbo opera obrigatoriamente com CFG 1.0

    return {
        # 1. Carregador GGUF UNet
        "1": {
            "class_type": "UnetLoaderGGUF",
            "inputs": {
                "unet_name": nome_unet
            }
        },
        # 2. Dual CLIP / Text Encoder do Qwen
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors",
                "type": "qwen_image"
            }
        },
        # 3. VAE Loader
        "3": {
            "class_type": "VAELoader",
            "inputs": {
                "vae_name": "qwen_image_vae.safetensors"
            }
        },
        # 4. Prompt Positivo (Sem restrições ou filtros)
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "clip": ["2", 0],
                "text": prompt
            }
        },
        # 5. Prompt Negativo
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "clip": ["2", 0],
                "text": negativo or "blurry, low quality, distorted, deformed"
            }
        },
        # 6. Latent Image
        "6": {
            "class_type": "EmptySD3LatentImage",
            "inputs": {
                "width": largura,
                "height": altura,
                "batch_size": 1
            }
        },
        # 7. Model Sampling
        "7": {
            "class_type": "ModelSamplingAuraFlow",
            "inputs": {
                "model": ["1", 0],
                "shift": 3.1
            }
        },
        # 8. KSampler
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["7", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": semente,
                "steps": qtd_passos,
                "cfg": valor_cfg,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0
            }
        },
        # 9. VAE Decode
        "9": {
            "class_type": "VAEDecode",
            "inputs": {
                "samples": ["8", 0],
                "vae": ["3", 0]
            }
        },
        # 10. Save Image
        "10": {
            "class_type": "SaveImage",
            "inputs": {
                "images": ["9", 0],
                "filename_prefix": "pipi_local"
            }
        }
    }

def gerar(prompt: str, formato: str = "quadrado", passos: int | None = None,
          semente: int = 0, destino: Path | str | None = None,
          modelo: str | None = None, negativo: str = "", timeout: int = 600) -> tuple:
    """Executa a geração no ComfyUI local usando o modelo GGUF escolhido ou preferencial."""
    if not no_ar():
        raise RuntimeError(
            "O ComfyUI local não está rodando na porta 8188.\n"
            "Inicie o ComfyUI (ou use pipi.bat) para desenhar localmente via GGUF."
        )

    modelos = catalogar_modelos()
    if not modelos:
        raise RuntimeError("Nenhum arquivo GGUF foi encontrado nas pastas do projeto ou Pen IA.")

    # Seleciona o modelo solicitado ou o preferencial (Sem Censura)
    mod_escolhido = None
    if modelo:
        for m in modelos:
            if modelo.lower() in m["arquivo"].lower() or modelo.lower() in m["rotulo"].lower():
                mod_escolhido = m
                break
    if not mod_escolhido:
        mod_escolhido = modelo_preferido()

    largura, altura = FORMATOS.get(str(formato or "quadrado").lower(), (1024, 1024))
    seed = int(semente or 0) or random.randint(1, 2**31 - 1)
    
    workflow = _montar_workflow_qwen(
        prompt=prompt,
        largura=largura,
        altura=altura,
        semente=seed,
        modelo_info=mod_escolhido,
        passos=passos,
        negativo=negativo
    )

    client_id = str(uuid.uuid4())
    payload = json.dumps({"prompt": workflow, "client_id": client_id}).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"}
    )

    inicio = time.time()
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        prompt_id = res.get("prompt_id")

    if not prompt_id:
        raise RuntimeError(f"ComfyUI recusou o job: {res}")

    # Aguarda a conclusão
    while time.time() - inicio < timeout:
        time.sleep(2)
        try:
            with urllib.request.urlopen(f"{COMFY_URL}/history/{prompt_id}", timeout=10) as r:
                hist = json.loads(r.read().decode("utf-8"))
                if prompt_id in hist:
                    dados_job = hist[prompt_id]
                    outputs = dados_job.get("outputs", {})
                    # Localiza imagens de saída
                    for node_id, node_out in outputs.items():
                        imgs = node_out.get("images", [])
                        if imgs:
                            img_info = imgs[0]
                            q = urllib.parse.urlencode({
                                "filename": img_info.get("filename", ""),
                                "subfolder": img_info.get("subfolder", ""),
                                "type": img_info.get("type", "output")
                            })
                            with urllib.request.urlopen(f"{COMFY_URL}/view?{q}", timeout=60) as r_view:
                                img_bytes = r_view.read()
                                if destino:
                                    dest_path = Path(destino)
                                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                                    dest_path.write_bytes(img_bytes)
                                    final_path = str(dest_path)
                                else:
                                    final_path = f"pipi_local_{client_id[:8]}.png"
                                    Path(final_path).write_bytes(img_bytes)
                                
                                duracao = time.time() - inicio
                                licenca = "Uso Local Ilimitado · Sem Censura" if mod_escolhido["sem_censura"] else "Uso Local Turbo"
                                extra = {
                                    "motor": f"Local GGUF · {mod_escolhido['rotulo']}",
                                    "modelo_arquivo": mod_escolhido["arquivo"],
                                    "sem_censura": mod_escolhido["sem_censura"],
                                    "passos": passos or mod_escolhido["passos_padrao"],
                                    "semente": seed,
                                    "duracao_s": round(duracao, 1)
                                }
                                return final_path, duracao, licenca, extra
        except Exception:
            continue

    raise TimeoutError(f"Tempo limite excedido ({timeout}s) esperando o ComfyUI processar a imagem.")
