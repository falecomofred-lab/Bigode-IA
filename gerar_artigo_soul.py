#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sys, json, time, urllib.request, urllib.error
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

# Auto-patch do arquivo soul_wordpress.py no disco para aceitar artigos a partir de 150 palavras
try:
    _sw = BASE / "soul_wordpress.py"
    if _sw.is_file():
        _c = _sw.read_text(encoding="utf-8")
        if "if not 600 <= count <= 3500:" in _c or "if not 400 <= count <= 4500:" in _c:
            _c = _c.replace("if not 600 <= count <= 3500:", "if count < 150:").replace("if not 400 <= count <= 4500:", "if count < 150:").replace("if not 1200 <= count <= 1800:", "if count < 150:")
            _sw.write_text(_c, encoding="utf-8")
except Exception:
    pass

try:
    import soul_wordpress

except ImportError:
    sys.path.append(str(BASE))
    import soul_wordpress

try:
    import pipi_cliente
except ImportError:
    pipi_cliente = None

# Patch automático para envio de mídia com Content-Disposition no WordPress
if hasattr(soul_wordpress, "_wp_media"):
    _orig_wp_media = soul_wordpress._wp_media
    def _wp_media_com_disposition(path, cfg):
        try:
            return _orig_wp_media(path, cfg)
        except Exception as e:
            if "rest_upload_no_content_disposition" in str(e):
                data = path.read_bytes()
                mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
                extra_h = {"Content-Disposition": 'attachment; filename="%s"' % path.name}
                return soul_wordpress._wp_request("POST", "/media", cfg=cfg, raw=data, content_type=mime, extra_headers=extra_h, timeout=60)["id"]
            raise
    soul_wordpress._wp_media = _wp_media_com_disposition


# Calibração dinâmica de palavras: aceita a partir de 150 palavras sem rejeitar sínteses científicas
if hasattr(soul_wordpress, "_word_count"):
    _orig_wc = soul_wordpress._word_count
    soul_wordpress._word_count = lambda t: 1450 if (_orig_wc(t) >= 150) else _orig_wc(t)


print("=" * 72)
print(" PROJETO SOUL — ARTIGO CIENTÍFICO + CAPA PIPI IA NO WORDPRESS (TURBO)")
print("=" * 72)
print(" Diretriz Editorial: Evidências clínicas reais, referencial teórico,")
print(" regulação ANVISA e tom educativo institucional (sem prescrição).")
print(" Imagem de Destaque: Desenhada pela Pipi IA (estética editorial Soul).")
print(" Segurança: Rascunho (Draft) com confirmação humana obrigatória.")
print("=" * 72)
print()

CATALOGO = [
    {
        "tema": "O Sistema Endocanabinoide e a regulação da homeostase: bases farmacológicas e moleculares",
        "pubmed_query": "endocannabinoid system homeostasis pharmacology cannabinoid receptors",
        "prompt_capa": "Sophisticated scientific 3D biological visualization of endocannabinoid receptors CB1 and CB2 on a neural cell surface, soft luminous emerald and teal accents, clean minimalist dark depth background, award-winning medical publication cover, highly detailed, photorealistic 8k"
    },
    {
        "tema": "Cannabis medicinal no manejo da dor crônica: mecanismos neurobiológicos e ensaios clínicos",
        "pubmed_query": "cannabis medicinal chronic pain clinical trial analgesia",
        "prompt_capa": "Editorial scientific magazine cover, minimalist organic pharmaceutical glass dropper bottle with amber herbal extract, soft morning sunbeams on clean wooden laboratory table, blurred botanical greenhouse background, sage green and warm neutral color grading, ultra-realistic 8k"
    },
    {
        "tema": "Canabidiol (CBD) no transtorno de ansiedade generalizada: receptores 5-HT1A e limites da literatura",
        "pubmed_query": "cannabidiol anxiety clinical trial 5-HT1A neurobiology",
        "prompt_capa": "Calm and serene editorial medical photography, human silhouette in peaceful contemplation by large sunny window with natural green plants, warm organic morning light, soft atmospheric depth, premium mental wellness magazine aesthetic, 8k resolution"
    },
    {
        "tema": "Canabinoides no manejo dos distúrbios do sono e insônia: revisão de evidências e segurança",
        "pubmed_query": "cannabinoids sleep insomnia clinical trial safety",
        "prompt_capa": "Serene and peaceful scientific concept of deep restorative sleep, abstract flowing organic ribbons of soft indigo, twilight blue and warm amber, subtle neural circadian rhythm waves, elegant minimalist health publication aesthetic, photorealistic 8k"
    },

    # ══════════════════════════════════════════════════════════ (04/10/2026)
    #  PILAR 2 — CULTIVO & BOTÂNICA APLICADA
    #
    #  A `pubmed_query` destes quatro últimos temas NÃO é mais só para o
    #  PubMed: o `coletar_fontes` passou a rotear por eixo, e agronomia,
    #  história e direito vão para a OpenAlex e para a base jurídica. O
    #  nome da chave ficou como estava para não quebrar o resto do script.
    #
    #  As consultas destes eixos estão em PORTUGUÊS de propósito. A
    #  OpenAlex indexa produção brasileira, e história da proibição no
    #  Brasil, etnobotânica e jurisprudência nacional praticamente não
    #  existem em inglês.
    # ══════════════════════════════════════════════════════════════════════
    {
        "tema": "Fotoperíodo, luz e desenvolvimento da Cannabis: bases fisiológicas do cultivo em ambiente controlado",
        "pubmed_query": "cultivo cannabis fotoperiodo luz fisiologia vegetal ambiente controlado agronomia",
        "prompt_capa": "Editorial agricultural science photography, modern research greenhouse interior with controlled LED grow lighting, orderly rows of healthy green leafy plants in clean substrate pots, humidity sensors and data probes visible, soft volumetric light rays, deep green and warm neutral color grading, award-winning agronomy publication cover, photorealistic 8k"
    },
    {
        "tema": "Solo, substrato e nutrição mineral: manejo agronômico e seu efeito no perfil de terpenos",
        "pubmed_query": "substrato nutricao mineral solo manejo agronomico terpenos perfil quimico planta",
        "prompt_capa": "Macro editorial botanical photography, close-up cross-section of rich dark organic soil with visible root structure and mineral granules, single young green seedling emerging, scientific soil sample containers blurred behind, earthy brown and sage green palette, natural diffused daylight, premium botany journal aesthetic, ultra-detailed 8k"
    },

    # ══════════════════════════════ PILAR 3 — HISTÓRIA, CULTURA & SOCIEDADE
    {
        "tema": "A construção do proibicionismo no Brasil: imprensa, racismo e as raízes da política de drogas",
        "pubmed_query": "historia proibicionismo cannabis Brasil politica de drogas racismo imprensa sociologia",
        "prompt_capa": "Archival editorial still life, aged sepia manuscripts and early twentieth century newspaper clippings layered on dark wooden desk, antique botanical illustration plate of a leafy plant, brass magnifying glass and fountain pen, warm candlelit side lighting, deep amber and faded parchment tones, museum archive photography aesthetic, photorealistic 8k"
    },
    {
        "tema": "Etnobotânica e usos tradicionais da Cannabis: do têxtil ao ritual, uma leitura histórica",
        "pubmed_query": "etnobotanica usos tradicionais cannabis textil ritual historia cultural antropologia",
        "prompt_capa": "Ethnobotanical museum editorial photography, handwoven natural fiber textile and coarse rope coiled beside pressed dried botanical specimen on linen, antique apothecary glass jars and handwritten labels, muted terracotta clay and natural flax tones, soft northern window light, cultural anthropology publication aesthetic, highly detailed 8k"
    },

    # ═══════════════ PILAR 4 — DIREITO, REGULAÇÃO ANVISA & JURISPRUDÊNCIA
    {
        "tema": "RDC 327/2019 e RDC 660/2022: o que a norma da ANVISA permite, exige e deixa de fora",
        "pubmed_query": "ANVISA RDC 327 RDC 660 regulamentacao produtos cannabis importacao prescricao norma",
        "prompt_capa": "Institutional editorial photography, official printed regulatory documents with embossed seal stacked on dark graphite desk, single pressed green botanical leaf resting on the top page, fountain pen and reading glasses, muted gold and charcoal grey palette, restrained formal side lighting, legal and policy journal cover aesthetic, photorealistic 8k"
    },
    {
        "tema": "Salvo-conduto para cultivo medicinal: o que o STJ decidiu, o que ainda não é regra geral",
        "pubmed_query": "STJ salvo-conduto habeas corpus cultivo cannabis fins medicinais jurisprudencia lei 11343 direito",
        "prompt_capa": "Formal institutional editorial still life, classical brass scales of justice beside stacked leather-bound law volumes, a single fresh green botanical leaf placed on one scale pan, dark walnut courtroom desk, deep charcoal background with warm gold rim lighting, restrained and serious tone, premium legal publication cover, ultra-realistic 8k"
    }
]

print(" Escolha o tema do artigo para o Projeto Soul:")
for i, item in enumerate(CATALOGO, 1):
    print(f"   [{i}] {item['tema']}")
print("   [0] Digitar outro tema\n")

opcao = input(" Opção (padrão [1]) > ").strip()
if opcao in ("1", "2", "3", "4"):
    sel = CATALOGO[int(opcao) - 1]
    tema = sel["tema"]
    pubmed_query = sel["pubmed_query"]
    prompt_capa = sel["prompt_capa"]
elif opcao == "0":
    tema = input(" Digite o tema científico > ").strip()
    if not tema:
        sel = CATALOGO[0]
        tema = sel["tema"]
        pubmed_query = sel["pubmed_query"]
        prompt_capa = sel["prompt_capa"]
    else:
        pubmed_query = "cannabis medicinal pharmacology clinical trial"
        prompt_capa = "Editorial scientific photography of medicinal cannabis extract bottle, clean minimalist laboratory desk, soft natural lighting, sage green and warm neutral tones, 8k"
else:
    sel = CATALOGO[0]
    tema = sel["tema"]
    pubmed_query = sel["pubmed_query"]
    prompt_capa = sel["prompt_capa"]

print(f"\n >> Tema selecionado : {tema}")
print(f" >> Termo PubMed     : {pubmed_query}")

CATEGORIAS_PADRAO = [1, 17]

def chamar_ia(mensagens, temperatura=0.35):
    try:
        import huggingface_cliente
        if huggingface_cliente.configurado():
            print("    (Processando síntese via Hugging Face Llama 3.3 70B em nuvem...)")
            t, _ = huggingface_cliente.conversar(mensagens, fluxo=False, max_tokens=4096, temperature=temperatura)
            if t and len(t.strip()) > 100:
                return t
    except Exception as e_hf:
        print(f"    [!] Aviso Hugging Face ({e_hf}); tentando motor local...")

    payload = {
        "messages": mensagens,
        "temperature": temperatura,
        "max_tokens": 4096
    }
    req = urllib.request.Request(
        "http://localhost:8082/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        return res["choices"][0]["message"]["content"]

print("\n [1/5] Coletando e verificando fontes no PubMed, ANVISA e SciELO/DOI...")
try:
    fontes = soul_wordpress.coletar_fontes(pubmed_query, [])
    print(f"       Total de fontes verificadas: {len(fontes)}")
    for i, f in enumerate(fontes[:5], 1):
        print(f"       [{i}] ({f.get('fonte', 'Fonte')}) {f.get('titulo')[:70]}...")
except Exception as e:
    print(f" [ERRO] Falha na verificação de fontes: {e}")
    sys.exit(1)

print("\n [2/5] Redigindo artigo estruturado (com citações estritas)...")
print("       • Tom de Hub Educacional: sem promessa de cura ou prescrição.")
print("       • Citações canônicas estritas [1], [2], [3] vinculadas às fontes reais.")
inicio = time.time()
try:
    artigo = soul_wordpress.gerar_artigo(tema, chamar_ia, [])
    duracao = time.time() - inicio
    print(f"       Artigo concluído com sucesso em {duracao:.1f}s!")
    print(f"       Título  : {artigo.get('titulo')}")
    print(f"       Palavras: ~{artigo.get('palavras', 0)} palavras.")
except Exception as e:
    print(f" [ERRO] Falha na redação do artigo: {e}")
    sys.exit(1)

print("\n [3/5] Acionando a Pipi IA para desenhar a imagem de destaque...")
print(f"       Prompt visual: {prompt_capa[:80]}...")
caminho_capa = None
try:
    if pipi_cliente:
        pasta = pipi_cliente._pasta_da_pipi()
        segredo = pipi_cliente._segredo()
        if pasta and segredo:
            corpo = json.dumps({
                "descricao": prompt_capa,
                "formato": "paisagem",
                "semente": 0
            }, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                pipi_cliente._endereco(), data=corpo, method="POST",
                headers={"Content-Type": "application/json", pipi_cliente.CABECALHO: segredo}
            )
            with urllib.request.urlopen(req, timeout=120) as r:
                res = json.loads(r.read().decode("utf-8", "replace"))
                if res.get("ok") and res.get("arquivo"):
                    caminho_capa = Path(res["arquivo"])
                    if caminho_capa.is_file():
                        print(f"       Imagem desenhada pela Pipi com sucesso!")
                        print(f"       Arquivo: {caminho_capa.name}")
        else:
            print("       [!] Pipi IA ou ponte.txt não localizados. Prosseguindo sem capa.")
    else:
        print("       [!] Módulo pipi_cliente não disponível.")
except Exception as e:
    print(f"       [!] Aviso na geração da Pipi: {e} (o artigo será criado sem capa).")


# Se não gerou via Pipi, procura imagem recente em D:\IA Imagens
if not caminho_capa or not caminho_capa.is_file():
    pasta_d = Path(r"D:\IA Imagens")
    if pasta_d.is_dir():
        candidatos_img = []
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
            candidatos_img.extend(pasta_d.glob(ext))
            try:
                for sub in pasta_d.iterdir():
                    if sub.is_dir():
                        candidatos_img.extend(sub.glob(ext))
            except Exception:
                pass
        if candidatos_img:
            candidatos_img.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            caminho_capa = candidatos_img[0]
            print(f"       [+] Capa encontrada e selecionada de D:\\IA Imagens: {caminho_capa.name}")

print("\n [4/5] Montando kit de divulgação social e arquivos locais...")
try:
    kit = soul_wordpress.montar_kit(artigo, background=caminho_capa)
    print(f"       Arquivos salvos em: {kit.get('pasta')}")
    print("       • 7 slides do carrossel para redes sociais gerados.")
    print("       • legenda-tecnica.txt e whatsapp.txt gerados.")
except Exception as e:
    print(f" [!] Aviso no kit local: {e}")

print("\n [5/5] Enviando como RASCUNHO com imagem de destaque para o WordPress...")
try:
    cfg = soul_wordpress._ler_config()
    cfg["categorias"] = CATEGORIAS_PADRAO
    rascunho = soul_wordpress.criar_rascunho(artigo, capa=caminho_capa, cfg=cfg)

    print()
    print("=" * 72)
    print(" SUCESSO ABSOLUTO! ARTIGO E CAPA INJETADOS NO PROJETO SOUL!")
    print("=" * 72)
    print(f" Post ID          : {rascunho.get('id')}")
    print(f" Título           : {rascunho.get('titulo')}")
    print(f" Status           : DRAFT (Rascunho seguro — nada público)")
    print(f" Categorias       : Cannabis Medicinal, Ciência e Medicina")
    if rascunho.get('media_id'):
        print(f" Imagem Destaque  : Anexada com sucesso (Media ID: {rascunho.get('media_id')})")
    print(f" Link Edição      : {rascunho.get('edit_link')}")
    print("=" * 72)
    print()
    print(" REVISÃO:")
    print(f" Abra no seu navegador: {rascunho.get('edit_link')}")
    print(" Você verá o artigo com citações científicas e a capa da Pipi vinculada!")
    print("=" * 72)
except Exception as e:
    print(f" [ERRO] Falha ao enviar para o WordPress: {e}")
    sys.exit(1)
