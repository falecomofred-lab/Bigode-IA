# Verificação técnica — Bigode IA, MCP Blender, Pipi IA e GGUF

Fontes públicas consultadas em 1 out. 2026. Tamanhos GGUF abaixo são bytes efetivamente presentes no workspace local; não confundir acesso público ao GGUF com a licença do modelo-base.

## Catálogo GGUF instalado no workspace

| Perfil/modelo | Arquivo(s) local(is) | Quantização e tamanho | Fonte/licença — resumo |
|---|---|---:|---|
| Meta Llama 3.1 8B Instruct | `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf` | Q4_K_M · 4.920.739.232 B | [bartowski](https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF). Pesos sujeitos à licença comunitária e política de uso da Meta. |
| Qwen2.5 Coder 7B Instruct | `qwen2.5-coder-7b-instruct-q4_k_m.gguf` | Q4_K_M · 4.683.073.536 B | [Repositório Qwen](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF). Apache-2.0. |
| DeepSeek-R1-Distill-Qwen 7B | `DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf` | Q4_K_M · 4.683.073.504 B | [bartowski](https://huggingface.co/bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF). MIT declarada; deriva de Qwen 2.5. |
| Gemma 2 9B Instruct | `gemma-2-9b-it-Q4_K_M.gguf` | Q4_K_M · 5.761.057.728 B | [bartowski](https://huggingface.co/bartowski/gemma-2-9b-it-GGUF). Aplicam-se os [Gemma Terms of Use](https://ai.google.dev/gemma/terms), não uma licença permissiva padrão. |
| Moondream 2 — visão | `moondream2-text-model-Q4_K_M.gguf` + `moondream2-mmproj-f16-20250414.gguf` | Q4_K_M + mmproj F16 · 919.494.144 + 909.777.984 B = 1.829.272.128 B | [GGUF upstream](https://huggingface.co/ggml-org/moondream2-20250414-GGUF). O repositório upstream oferecia texto F16; o texto foi quantizado localmente com llama.cpp e pareado com o mmproj da mesma revisão. A estimativa ~1,2 GB do documento não inclui o mmproj F16 necessário. |
| MiniCPM-V 2.6 — visão/OCR | `MiniCPM-V-2_6-Q4_K_M.gguf` + `MiniCPM-V-2_6-mmproj-f16.gguf` | Q4_K_M + mmproj F16 · 4.681.089.344 + 1.044.425.152 B = 5.725.514.496 B | [OpenBMB](https://huggingface.co/openbmb/MiniCPM-V-2_6-gguf). Os pesos têm termos próprios MiniCPM; conferir os [termos do modelo](https://huggingface.co/openbmb/MiniCPM-V-2_6) antes de uso comercial. |

**Total do catálogo:** 27.602.730.624 bytes (27,60 GB decimal; aproximadamente 25,71 GiB), em oito arquivos GGUF. `Cerebro/modelos/modelos_catalogo.json` registra tamanhos, SHA-256, quantização, arquitetura, repositório, termos observados e pares mmproj. O downloader valida o SHA-256 após obter os arquivos. Os oito GGUF foram encontrados no clone do Drive com os tamanhos registrados; o catálogo e o código atualizado também foram sincronizados. Para evitar reler 27,6 GB, a verificação dos arquivos GGUF remotos nesta etapa foi por tamanho, não por um novo hash remoto.

### Moondream: correções validadas

A configuração de [tokenizer do modelo original](https://huggingface.co/vikhyatk/moondream2/blob/main/tokenizer_config.json) declara `CodeGenTokenizer` e contexto máximo 2.048; o GGUF omite `tokenizer.ggml.pre`. O inicializador e o gerenciador aplicam `--override-kv tokenizer.ggml.pre=str:gpt-2`, contexto conservador e o `mmproj` correspondente. Para o llama.cpp, a [API multimodal upstream](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md) usa o marcador de mídia retornado por `/props` e a rota `/completions`. O teste real reconheceu “a gray cube and a blue sphere” numa imagem renderizada; o caminho final da Pipi foi testado end-to-end. O prompt visual permanece em inglês porque as instruções em português repetiram a saída no teste; a descrição é entregue ao Bigode, que pode redigir em português.

## Vídeo, storyboard e upscale

- A documentação [Diffusers Wan](https://huggingface.co/docs/diffusers/en/api/pipelines/wan) e os repositórios [Wan I2V 480P](https://huggingface.co/Wan-AI/Wan2.1-I2V-14B-480P-Diffusers) e [720P](https://huggingface.co/Wan-AI/Wan2.1-I2V-14B-720P-Diffusers) sustentam o caminho image-to-video. A amostra padrão de 81 frames a 16 fps dura ~5,06 s; por isso o adaptador reencoda explicitamente para 24 fps. O PDF cita uma variante 1,3B I2V, mas os repositórios Diffusers confirmados são Wan 2.1 I2V 14B. O código Modal está preparado, sem deployment: o usuário pediu para combinar o deployment após informar um teto de custo, que ainda não foi fornecido. **Nenhum endpoint foi implantado nem custo externo iniciado.**
- O storyboard exporta DOCX, JSON e Markdown para Google Vids. O DOCX abriu com `python-docx`; o fallback cria cinco cenas e preserva título, roteiro, CTA e aviso educativo.
- O Reel local foi gerado e inspecionado por `ffprobe`: 1080×1920, 24 fps, duração exata 5 s, áudio TTS, legenda SRT e legenda queimada. Neste sandbox a locução foi pelo `espeak-ng`; Piper neural pt-BR é opcional e requer voz/licença que o usuário configure localmente. O upstream Piper está arquivado e o cartão [Cadu medium](https://huggingface.co/rhasspy/piper-voices/blob/main/pt/pt_BR/cadu/medium/MODEL_CARD) descreve CC0 do dataset, não deixa explícita a licença dos pesos ONNX; por isso o clone não redistribui a voz.
- A ferramenta opcional `baixar_pesos_realesrgan.py` usa o peso oficial `RealESRGAN_x4plus.pth` (~67 MB) no espelho [AMD](https://huggingface.co/amd/realesrgan-x4plus); o fluxo NCNN portátil e a licença BSD-3-Clause constam no [upstream Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN). O arquivo foi baixado; a inferência 4× ainda depende de instalar o backend opcional local.

## Blender — versão do usuário

O usuário informou Blender 5.2.2 LTS. A [página oficial](https://www.blender.org/releases/5-2/) lista essa versão; o [índice de downloads](https://download.blender.org/release/Blender5.2/) lista o arquivo Linux x64 de 383.295.504 bytes e o Windows x64 de 404.453.484 bytes. O pacote Linux usado para teste foi conferido pelo [SHA-256 oficial](https://download.blender.org/release/Blender5.2/blender-5.2.2.sha256): `84098912789dc450e95697c4184fb8a90acbe5111c2ba4aede3fecb57806a168`. **Teste Blender 5.2.2 Linux headless passou**: autenticação TCP/MCP, sete ferramentas anunciadas, criação/inspeção/renderização/avaliação com Moondream, montagem paramétrica de quatro tipos de peça, busca real Poly Haven, importação do modelo CC0 `dirty_football` em 1k, preservação da cena preexistente, rejeição de token errado e bloqueio de caminho externo. O Windows 5.2.2 do usuário não foi executado diretamente; o teste Linux valida a versão/API, não a instalação Windows.

## TTS e limites operacionais

A [lista upstream de vozes Piper](https://github.com/rhasspy/piper/blob/master/VOICES.md) marca pt-BR e informa que o projeto foi arquivado em 2025. Piper neural é priorizado quando o usuário instala `piper` e fornece `PIPER_MODEL`/`PIPER_CONFIG`; sem isso o fluxo usa `espeak-ng`, `espeak` ou `pyttsx3` e comunica o fallback.

O endpoint Wan requer credenciais e uso de GPU fora deste ambiente. A execução atual não implantou serviço pago. A chamada remota só fica ativa quando o usuário configura explicitamente `PIPI_I2V_URL` (HTTPS) e, se exigido, `PIPI_I2V_TOKEN`; imagens enviadas a esse serviço deixam o ambiente local.

## API Poly Haven (MCP Blender)

- API e formatos oficiais: https://polyhaven.com/our-api — `GET /assets?t=models` lista os ativos; `GET /files/{id}` fornece arquivos, dependências, tamanho e MD5; é exigido User-Agent identificável. O uso da API ao vivo pede que o produto deixe claro “Powered by Poly Haven”.
- Código upstream: https://github.com/Poly-Haven/Public-API — API pública mantida pelo Poly Haven.
- Licença de assets: https://polyhaven.com/license — modelos, HDRIs e texturas são CC0; o crédito é requisito do serviço da API, não da licença dos arquivos.
- Teste E2E usou metadados do ativo `dirty_football`, arquivo `blend/1k/blend` com dependências de textura, tamanho e MD5; o modelo foi baixado/importado apenas em processo Blender descartável no Sandbox. Nenhum arquivo foi adicionado à cena do Blender do usuário.
