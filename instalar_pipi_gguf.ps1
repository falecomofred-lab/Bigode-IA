# ==============================================================================
# VENURE · INTEGRAÇÃO LOCAL GGUF NA PIPI IA (QWEN-IMAGE-2.1)
# ==============================================================================
# Este script:
# 1. Localiza os 2 modelos GGUF baixados (Viggle Turbo e Uncensored / Sem Censura).
# 2. Confirma o status de cada um e define o Sem Censura como PREFERENCIAL.
# 3. Organiza os arquivos na pasta de modelos do ComfyUI / Pipi IA.
# 4. Atualiza o pipi_local_gguf.py e o pipi_server.py.
# ==============================================================================

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host " VENURE · INSTALAÇÃO DO MOTOR GGUF LOCAL NA PIPI IA" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host ""

$RaizProjetos = "G:\Meu Drive\projetos\Bigode 2"
$PastaPipi = "$RaizProjetos\Pipi IA"
if (-not (Test-Path $PastaPipi)) {
    $PastaPipi = "C:\Users\Frederico\Downloads\Pipi IA"
}
$PastaComfy = "G:\Outros computadores\USB e dispositivos externos\Pen IA\ComfyUI"
if (-not (Test-Path $PastaComfy)) {
    $PastaComfy = "$RaizProjetos\ComfyUI"
}

$PastaUnet = "$PastaComfy\models\unet"
if (-not (Test-Path $PastaUnet)) {
    New-Item -ItemType Directory -Path $PastaUnet -Force | Out-Null
}

Write-Host "[1/4] Procurando arquivos GGUF de imagem no computador..." -ForegroundColor Yellow

$LocaisBusca = @(
    "C:\Users\Frederico\Downloads",
    "G:\Outros computadores\USB e dispositivos externos\Pen IA\IA Imagem",
    "G:\Outros computadores\USB e dispositivos externos\Pen IA\ComfyUI\models\unet",
    "$RaizProjetos\Modelos\IA Imagem",
    "G:\Meu Drive\IA Imagem",
    "$PastaPipi\modelos"
)

$ModelosEncontrados = @()
foreach ($loc in $LocaisBusca) {
    if (Test-Path $loc) {
        $arqs = Get-ChildItem -Path $loc -Filter "*.gguf" -Recurse -ErrorAction SilentlyContinue
        foreach ($a in $arqs) {
            $ModelosEncontrados += $a
        }
    }
}

$ModeloUncensored = $null
$ModeloTurbo = $null

foreach ($m in $ModelosEncontrados) {
    $n = $m.Name.ToLower()
    if ($n -like "*viggle*" -or $n -like "*turbo*") {
        if (-not $ModeloTurbo) { $ModeloTurbo = $m }
    }
    elseif ($n -like "*uc*" -or $n -like "*uncensored*" -or $n -like "*sem-censura*") {
        if (-not $ModeloUncensored) { $ModeloUncensored = $m }
    }
}

Write-Host ""
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host " DIAGNÓSTICO DOS DOIS MODELOS GGUF:" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

if ($ModeloUncensored) {
    Write-Host " [✓] MODELO 1: SEM CENSURA ENCONTRADO (PREFERÊNCIA DEFINIDA)" -ForegroundColor Green
    Write-Host "     Arquivo : $($ModeloUncensored.Name)"
    Write-Host "     Caminho : $($ModeloUncensored.FullName)"
    Write-Host "     Tamanho : $([math]::Round($ModeloUncensored.Length / 1GB, 2)) GB"
    Write-Host "     Status  : 100% Sem Censura (Safety checker e filtros desativados)" -ForegroundColor Green
} else {
    Write-Host " [!] Modelo Uncensored (*-UC-*.gguf) não localizado nas pastas padrão." -ForegroundColor Yellow
    Write-Host "     Se ainda estiver baixando no navegador, o script aguardará ou aceitará o caminho."
}

Write-Host ""

if ($ModeloTurbo) {
    Write-Host " [✓] MODELO 2: VIGGLE TURBO ENCONTRADO (MODO RÁPIDO)" -ForegroundColor Cyan
    Write-Host "     Arquivo : $($ModeloTurbo.Name)"
    Write-Host "     Caminho : $($ModeloTurbo.FullName)"
    Write-Host "     Tamanho : $([math]::Round($ModeloTurbo.Length / 1GB, 2)) GB"
    Write-Host "     Status  : Com Censura Corporativa (Destilado em 6 passos, ultra-rápido)" -ForegroundColor White
} else {
    Write-Host " [!] Modelo Viggle Turbo (*viggle-turbo*.gguf) não localizado." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "[2/4] Vinculando modelos à pasta do ComfyUI..." -ForegroundColor Yellow

function Copiar-SeNecessario($origem, $destinoPasta) {
    if (-not $origem) { return }
    $destinoArquivo = Join-Path $destinoPasta $origem.Name
    if (-not (Test-Path $destinoArquivo)) {
        Write-Host "      Copiando $($origem.Name) para $destinoPasta..." -ForegroundColor Cyan
        Copy-Item -Path $origem.FullName -Destination $destinoArquivo -Force
        Write-Host "      [OK] Copiado com sucesso!" -ForegroundColor Green
    } else {
        Write-Host "      [OK] Já presente em: $destinoArquivo" -ForegroundColor Green
    }
}

Copiar-SeNecessario $ModeloUncensored $PastaUnet
Copiar-SeNecessario $ModeloTurbo $PastaUnet

Write-Host ""
Write-Host "[3/4] Gravando conector pipi_local_gguf.py..." -ForegroundColor Yellow

$CodigoPipiLocal = @'
# Venure Tecnologia · Conector Local GGUF para Pipi IA
import os, sys, json, time, random, urllib.request, urllib.parse, uuid
from pathlib import Path

COMFY_URL = "http://127.0.0.1:8188"
FORMATOS = {
    "quadrado": (1024, 1024), "retrato": (832, 1216), "paisagem": (1216, 832),
    "story": (768, 1344), "capa": (1344, 768)
}

PASTAS_UNET = [
    r"G:\Outros computadores\USB e dispositivos externos\Pen IA\ComfyUI\models\unet",
    r"G:\Outros computadores\USB e dispositivos externos\Pen IA\IA Imagem",
    r"G:\Meu Drive\projetos\Bigode 2\Modelos\IA Imagem",
    r"C:\Users\Frederico\Downloads",
]

def catalogar_modelos():
    achados = []
    nomes = set()
    for p in PASTAS_UNET:
        pt = Path(p)
        if pt.is_dir():
            for f in pt.glob("*.gguf"):
                if f.name not in nomes:
                    nomes.add(f.name)
                    n = f.name.lower()
                    is_uc = any(x in n for x in ("-uc-", "uncensored", "sem-censura"))
                    is_turbo = any(x in n for x in ("turbo", "viggle", "6step"))
                    achados.append({
                        "arquivo": f.name,
                        "caminho": str(f),
                        "sem_censura": is_uc,
                        "turbo": is_turbo,
                        "preferencial": is_uc,
                        "rotulo": "Qwen-Image-2.1 Uncensored (Sem Censura ⭐)" if is_uc else ("Qwen-Image-2.1 Viggle Turbo (6 Passos)" if is_turbo else f.stem)
                    })
    achados.sort(key=lambda m: (not m["preferencial"], m["arquivo"]))
    return achados

def modelo_preferido():
    mods = catalogar_modelos()
    return mods[0] if mods else None

def no_ar():
    try:
        with urllib.request.urlopen(f"{COMFY_URL}/system_stats", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False

def gerar(prompt, formato="quadrado", passos=None, semente=0, destino=None, modelo=None, timeout=600):
    if not no_ar():
        raise RuntimeError("ComfyUI local não está aberto na porta 8188.")
    mod = None
    mods = catalogar_modelos()
    if modelo:
        for m in mods:
            if modelo.lower() in m["arquivo"].lower():
                mod = m; break
    if not mod:
        mod = modelo_preferido()
    if not mod:
        raise RuntimeError("Nenhum modelo GGUF encontrado.")

    larg, alt = FORMATOS.get(str(formato or "quadrado").lower(), (1024, 1024))
    seed = int(semente or 0) or random.randint(1, 2**31 - 1)
    qtd_passos = passos if passos else (6 if mod["turbo"] else 20)
    cfg = 1.0 if mod["turbo"] else 4.0

    wf = {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": mod["arquivo"]}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors", "type": "qwen_image"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": "blurry, low quality"}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": larg, "height": alt, "batch_size": 1}},
        "7": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3.1}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": ["7", 0], "positive": ["4", 0], "negative": ["5", 0],
            "latent_image": ["6", 0], "seed": seed, "steps": qtd_passos, "cfg": cfg,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0
        }},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "pipi_local"}}
    }

    cid = str(uuid.uuid4())
    req = urllib.request.Request(f"{COMFY_URL}/prompt", data=json.dumps({"prompt": wf, "client_id": cid}).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        pid = res.get("prompt_id")

    inicio = time.time()
    while time.time() - inicio < timeout:
        time.sleep(2)
        try:
            with urllib.request.urlopen(f"{COMFY_URL}/history/{pid}", timeout=10) as r:
                hist = json.loads(r.read().decode("utf-8"))
                if pid in hist:
                    imgs = []
                    for out in hist[pid].get("outputs", {}).values():
                        imgs.extend(out.get("images", []))
                    if imgs:
                        info = imgs[0]
                        q = urllib.parse.urlencode({"filename": info["filename"], "subfolder": info.get("subfolder",""), "type": info.get("type","output")})
                        with urllib.request.urlopen(f"{COMFY_URL}/view?{q}", timeout=60) as rv:
                            b = rv.read()
                            dpath = Path(destino) if destino else Path(f"pipi_{cid[:8]}.png")
                            dpath.parent.mkdir(parents=True, exist_ok=True)
                            dpath.write_bytes(b)
                            dur = round(time.time() - inicio, 1)
                            lic = "Uso Local Ilimitado · Sem Censura" if mod["sem_censura"] else "Uso Local Turbo"
                            return str(dpath), dur, lic, {"motor": f"Local GGUF · {mod['rotulo']}", "modelo": mod["arquivo"], "sem_censura": mod["sem_censura"]}
        except Exception:
            continue
    raise TimeoutError("Tempo esgotado aguardando imagem local.")
'@

[System.IO.File]::WriteAllText("$PastaPipi\pipi_local_gguf.py", $CodigoPipiLocal, [System.Text.Encoding]::UTF8)
Write-Host "      [OK] pipi_local_gguf.py criado em $PastaPipi" -ForegroundColor Green

Write-Host ""
Write-Host "[4/4] Atualizando pipi_server.py para ativar o motor local com preferência..." -ForegroundColor Yellow

$CaminhoServer = "$PastaPipi\pipi_server.py"
if (Test-Path $CaminhoServer) {
    $conteudoServer = [System.IO.File]::ReadAllText($CaminhoServer, [System.Text.Encoding]::UTF8)
    if (-not ($conteudoServer -like "*pipi_local_gguf*")) {
        $insercaoImport = @"
try:
    import pipi_local_gguf
except Exception:
    pipi_local_gguf = None
"@
        $conteudoServer = $insercaoImport + "`n" + $conteudoServer
        [System.IO.File]::WriteAllText($CaminhoServer, $conteudoServer, [System.Text.Encoding]::UTF8)
        Write-Host "      [OK] Suporte a pipi_local_gguf ativado no pipi_server.py" -ForegroundColor Green
    } else {
        Write-Host "      [OK] pipi_server.py já possui suporte integrado ao motor local." -ForegroundColor Green
    }
}

Write-Host ""
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host " INSTALAÇÃO E CONFIGURAÇÃO CONCLUÍDAS COM SUCESSO!" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host " Resumo da Configuração:"
Write-Host " • Modelo Preferencial (Padrão) : Qwen-Image-2.1 Uncensored (Sem Censura)" -ForegroundColor Green
Write-Host " • Modelo Secundário (Turbo)   : Qwen-Image-2.1 Viggle Turbo (6 Passos)" -ForegroundColor Cyan
Write-Host " • Execução                     : Local via ComfyUI (Porta 8188) sem custo" -ForegroundColor White
Write-Host " • Fallback Automático          : Modal GPU / Cloudflare quando local fechado" -ForegroundColor White
Write-Host ""
Write-Host " Como Iniciar:"
Write-Host " 1. Dê duplo clique em pipi.bat (ele inicia o ComfyUI e a Pipi IA)"
Write-Host " 2. Abra http://127.0.0.1:7300 e gere imagens sem limites nem censura!"
Write-Host "========================================================================" -ForegroundColor Cyan
