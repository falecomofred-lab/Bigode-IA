# Estado do projeto Bigode 2 — briefing para o Spark (Google Gemini)

**Data:** 04/10/2026
**Autor deste documento:** Claude (Anthropic), trabalhando na máquina do Frederico
**Destinatário:** Spark / Google Gemini
**Objetivo:** alinhar os dois assistentes no mesmo estado de projeto, para que a análise do Spark parta de fatos verificados e não de suposição.

> **Spark:** o que está aqui foi lido em disco ou medido nesta máquina, não inferido. Onde eu não tive certeza, está escrito "não verificado". Se você discordar de algo, por favor aponte o arquivo e a linha — o Frederico não é programador profissional e opinião sem endereço só gera retrabalho para ele.

---

## 1. Quem é o dono e como ele quer ser atendido

Frederico Ferreira — Venure (venure.com.br). Iniciante em programação, com projetos próprios em Python, PHP e sites. **É visual**: prefere imagem e diagrama a texto longo.

Regras de interação que ele estabeleceu e que valem para você também:

- Entregar **solução pronta e funcional**, não explicação de conceito.
- Dizer **exatamente em qual arquivo** o código entra.
- Arquivo alterado volta **completo**, não em trecho.
- Sempre terminar com **os comandos de PowerShell prontos para colar**.
- Nada de propor refatoração estrutural, reescrita de ecossistema ou tecnologia alternativa **sem pedido expresso dele**.
- Nada de rodadas de teste e medição que ele não pediu. Frase dele: *"você fica querendo fazer teste de tudo. E eu só quero que implemente."*

---

## 2. Arquitetura

### Pastas

| Caminho | Papel |
|---|---|
| `G:\Meu Drive\projetos\Bigode 2\Cerebro` | **Orquestrador, geração ativa.** É aqui que se trabalha. |
| `G:\Meu Drive\projetos\Bigode 2\Pipi IA` | **Estúdio de imagem, geração ativa.** |
| `G:\Meu Drive\projetos\Cerebro` | Geração anterior. Não mexer. |
| `C:\Bigode-Modelos` | Modelos GGUF locais. Primeiro na ordem de busca. |
| `D:\IA Imagens` | **VAZIA de modelos** (verificado 04/10: 4 itens, nenhum `.gguf`/`.safetensors`). Ainda citada em `pastas_escaneamento` e em `PASTAS_BUSCA` — entradas mortas. |
| `_backups_antigos\` | Arquivos mortos, movidos e não apagados. |

### Portas — IMUTÁVEIS

| Serviço | Porta |
|---|---|
| Cerebro (orquestrador) | **7000** |
| ComfyUI | **8188** |
| Pipi IA | **7300** |
| Blender MCP | **9876** |
| llama-server local | 8082 |

Qualquer proposta que mude uma dessas portas deve ser recusada.

### Peças principais

```
cerebro.py          servidor HTTP, rotas /api/*, autorização, CORS
ferramentas.py      registro de ferramentas que o LLM pode chamar
modelos.py          sobe/desce o llama-server local
blender.py          socket para o add-on MCP do Blender (porta 9876)
blender_impressao.py  pipeline 2D -> 3D para impressão (NOVO)
modal_motor.py      llama-server em GPU na Modal
modal_cliente.py    cliente HTTP do motor da Modal
usar_modal_motor.py  configurador interativo do motor da Modal
pipi_server.py      servidor da Pipi IA (login, geração de imagem)
pipi_local_gguf.py   descoberta de modelos GGUF de imagem
habilidades/        22 manuais em Markdown que o Bigode lê como skills
config.json         toda a configuração; única fonte de credenciais
```

---

## 3. Regras de segurança não negociáveis

Estabelecidas pelo Frederico depois de duas auditorias OWASP (8 achados cada), já implementadas:

1. **Zero hardcoded de token ou senha.** Credencial só de `config.json` ou variável de ambiente.
2. **Fail-closed.** Toda autenticação falha **bloqueando**. Se a própria verificação estourar, nega.
3. **Confinamento de caminho.** Todo acesso a disco valida `Path(alvo).resolve()` contra `pastas_liberadas` com `relative_to()`.
4. **`shell=True` proibido** em scripts internos e serviços de fundo. Exceção única e aprovada: a ferramenta `rodar_comando` (terminal interativo do usuário), protegida por lista de 14 padrões negados (`format`, `del /s`, `diskpart`, `vssadmin`, `bcdedit`, `reg delete`, fork bomb, `curl|sh`, `iwr|iex` etc.).
5. **`carteira2026`** contém CPF, telefone e CNPJ reais. Nunca vai para o GitHub e nunca entra em prompt de nuvem.
6. Repositórios no GitHub são **privados** (457 arquivos Bigode-IA, 100 Pipi-IA).

---

## 4. O que foi implementado nesta sessão

### 4.1 Janela de contexto — causa raiz das "respostas rasas"

A janela era 12.288 tokens. Descontando reserva de resposta, ~3.835 tokens de schema de ferramentas e margem, sobravam ~7.000 para identidade + temperamento + 23 manuais + mapa de projetos + memória semântica. **Não cabia, e o sistema descartava silenciosamente os blocos `OS PROJETOS DO FRED` e `HABILIDADES DISPONIVEIS` em toda pergunta.**

O log confirmava: `n_ctx_seq (12288) < n_ctx_train (131072)` e `projected to use 5863 MiB of host memory vs. 32158 MiB` disponíveis.

- `config.json`: `contexto` 12288 → **32768**
- `config.json`: `max_tokens` 1200 → **2000**
- Só vale após reiniciar o motor (`BIGODE.bat`).

### 4.2 Roteamento semântico estava morto

Os três domínios (`cannabis`, `seguros`, `codigo`) tinham `"palavras": []`. O roteador nunca disparava. Preenchidos. A chave `c_digo` (artefato de acentuação) foi renomeada para `codigo`.

### 4.3 Memória na GPU

8.191 blocos reindexados com **BGE-M3** (MIT) em coleções com sufixo `__placa`, convivendo com as antigas — nada foi destruído, porque embeddings de modelos diferentes são incompatíveis. **bge-reranker-v2-m3** (Apache 2.0) traz 20 candidatos e corta nos 5 melhores por logit ≥ 0.

### 4.4 Pipeline 2D → 3D para impressão (NOVO)

Arquivo `blender_impressao.py`, ferramenta registrada como `blender_preparar_impressao`, ligada ao `blender.executar_codigo()` no socket 9876.

Constantes: `VOXEL_PADRAO = 0.02`, `VOXEL_MINIMO = 0.004`, `PAREDE_MINIMA_MM = 1.2`.

Ordem:
1. `mesh.separate(type="LOOSE")`
2. Detecção de parte fina: menor dimensão do bbox `< VOXEL * 2.5` → renomeada `FINO_*` e **excluída** do remesh
3. Modificador `REMESH` em modo `VOXEL`
4. `BOOLEAN` com `operation="UNION"`, `solver="EXACT"`
5. Checagem de manifold com `bmesh`, contando arestas `not e.is_manifold`
6. Export: `transform_apply(rotation=True, scale=True)` → `bmesh.ops.holes_fill` → recheca manifold → `wm.stl_export` com fallback `AttributeError` para `export_mesh.stl` (legado)

Saída: `~\Documents\Bigode3D\<nome>.stl`

**Duas decisões que são desvio deliberado do pedido original — Spark, por favor critique:**
- **Remesh ANTES do boolean**, não depois. Boolean em malha com buraco produz face degenerada.
- A ferramenta **se recusa a exportar** malha não-manifold. Um STL com buraco é aceito pelo fatiador e imprime com parede faltando — você só descobre horas depois.

### 4.5 Conversor de tipo no Blender

Erro real em log (`2026-10-02T12:22:41`, 149,8 s perdidos): `must be real number, not str`. Causa: valor JSON chegando como `"0.1"` (string) direto no `bpy`. Criados `_num()` e `_vet()`, aplicados em `raio`, `pos`, `de`, `ate`, `tamanho`, `rot`.

### 4.6 Vazamento de token em linha de comando

`desenhista.py` montava `curl` com `shell=True` **interpolando o `HF_TOKEN` na linha de comando** — visível em `tasklist /v` durante todo o download. Trocado por `urllib.request`.

### 4.7 Endurecimento de `cerebro.py`

- `_cors()`: `Access-Control-Allow-Origin: *` → allowlist (`chrome-extension://[a-p]{32}`, localhost, Host coincidente). Adicionados `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`, `Vary: Origin`.
- `_autorizado()`: bypass local só para rota **não mutante**. Criado o frozenset `_API_SO_LEITURA`.
- `_falhou()`: mensagem genérica + tipo da exceção + rota. Erro completo só em `erros.log`.
- Cookie: `HttpOnly; SameSite=Strict`.

### 4.8 Rate limiting no login da Pipi

`_FALHAS_LOGIN`, `_TRAVA_LOGIN`, janela de 900 s. Três tentativas livres, depois espera `2 ** (n - 3)` segundos, teto de 300 s, mais `time.sleep(1)` em cada falha. Válvula de escape: `PIPI_SEM_LOGIN`.

### 4.9 Skills

- `habilidades/desenvolver-projeto-novo/HABILIDADE.md` (nova): manual mestre com tabela mapeando os 22 manuais e ordem de trabalho — checar se o projeto existe → manual do assunto → `padrao-venure` (sempre) → manual da forma → escrever → `revisar-antes-publicar`.
- `habilidades/projetos-do-fred/HABILIDADE.md`: continha o caminho falso `D:\Cerebro`. Corrigido para a tabela real, com os 11 projetos que têm `PROJETO.md`.

### 4.10 Limpeza

53 itens / 17,96 GB movidos para quarentena. `imagem_local.py`, `conferir_imagem.py`, `instalar_imagem.py` e dois `.bat` arquivados em `_backups_antigos\`. Varredura confirma **zero** referências vivas.

---

## 5. Decisões de motor de imagem

| Motor | Situação |
|---|---|
| **ComfyUI** (8188) | **Eleito único motor local — mas NAO ESTA INSTALADO.** Verificado em 04/10 varrendo C:, D: e G:: a única cópia é código-fonte em `G:\Outros computadores\USB e dispositivos externos\Pen IA\ComfyUI` (backup de pen drive no Drive), sem `python_embeded`, sem venv, sem `run_*.bat`. A porta 8188 recusa conexão ativamente (WinError 10061). **Consequência: a Pipi IA não tem nenhuma rota local de imagem viva.** |
| `stable-diffusion.cpp` (`sd-cli.exe`) | **Morto.** Exit code 3236495362 — incompatibilidade AVX/Vulkan com esta CPU e a Radeon integrada. Desativado e arquivado. |
| `qwen-image-2.1-UC` | GGUF **só de difusão**, provado por leitura do header: `general.architecture = qwen_image21`, 297 tensores, 3 metadados. Não é modelo de texto. |

Licenças escolhidas por serem comercialmente livres: Piper TTS (MIT) em vez de Coqui XTTS (CPML proíbe uso comercial); Qwen2.5-VL-7B (Apache 2.0).

---

## 6. Medições reais desta máquina

Não extrapolar — são números medidos, não estimados.

| Medida | Valor |
|---|---|
| Leitura em CPU | 25,8 tok/s |
| Leitura na Radeon (Vulkan) | 38,5 tok/s (**1,49×**) |
| Geração | ~2,4 a 3 tok/s |
| Prompt de 6.775 tokens | 322 s |
| RAM livre | ~26 GB |

**Consequência prática:** um artigo de 1.400 palavras levaria 21+ minutos localmente, acima do timeout do socket. É por isso que a Modal existe neste projeto.

Custo de GPU na Modal ($/s): T4 0,000164 · L4 0,000222 · L40S 0,000542.

---

## 7. Problema aberto — Modal HTTP 401

**Estado:** ainda não resolvido. Três rodadas gastas, duas delas consertando a coisa errada. Spark, este é o item onde um segundo par de olhos vale mais.

### O que o sistema faz

`modal_motor.py` sobe o `llama-server` com `--api-key <valor de os.environ["BIGODE_TOKEN"]>`. O segredo é `modal.Secret.from_name("bigode-token")`, chave interna `BIGODE_TOKEN`. O cliente manda `Authorization: Bearer <token>`.

O erro `{"error":{"message":"Invalid API Key","type":"authentication_error","code":401}}` nesse formato vem **do próprio llama-server**, não da Modal. Ou seja: o container subiu, a rede funciona, só a chave divergiu.

### Os três erros, em ordem

1. **Placeholder colado literalmente.** Eu entreguei um bloco com `BIGODE_TOKEN=SUA-SENHA-LONGA-AQUI` pedindo que ele substituísse. Ele colou como estava. O segredo virou a palavra `SUA-SENHA-LONGA-AQUI`. *Erro meu: deixei campo em branco no meio de um bloco de colar.*
2. **Ctrl+V no `getpass`.** No Windows o `getpass` lê caractere por caractere via `msvcrt.getwch()` — **Ctrl+V não cola ali**, chega como o caractere de controle `\x16`. O token viajou com caractere invisível dentro. *Erro meu: mandei ele colar num campo que não aceita colar.*
3. **Container velho sobreviveu.** O `modal app stop` pergunta `[y/N]`, o `y` não foi digitado, saiu `Aborted!`. A Modal injeta o segredo quando o container **nasce**, e `modal deploy` publica versão nova **sem matar** o que está rodando. O container de pé continuou com o segredo anterior.

### Correções já feitas no código

`usar_modal_motor.py` agora:
- lê o token de `BIGODE_TOKEN` no ambiente quando existir (ninguém digita, ninguém cola);
- **rejeita token com caractere de controle na hora**, com mensagem explicando a causa, em vez de gastar dois minutos de placa para devolver 401;
- a mensagem de "pronto" distingue `pronto (conteiner novo)` de `pronto NA HORA (conteiner que ja estava de pe)` — essa distinção é o diagnóstico.

### A sequência que deve funcionar

```powershell
cd "G:\Meu Drive\projetos\Bigode 2\Cerebro"
$T = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 32 | ForEach-Object {[char]$_})
python -m modal secret create bigode-token BIGODE_TOKEN=$T --force
"y" | python -m modal app stop bigode-motor     # o "y" por dentro, sem prompt para errar
python -m modal deploy modal_motor.py
$env:BIGODE_TOKEN = $T
python usar_modal_motor.py
```

**Spark, as perguntas concretas:**
1. Há forma documentada de fazer o container da Modal reler o segredo **sem** `app stop`?
2. `modal app stop` aceita flag de confirmação automática (`--yes`/`-y`)? Eu usei pipe de `"y"` por não ter certeza do nome da flag.
3. O `scaledown_window=300` combinado com `modal deploy` que não derruba container é a causa estrutural desse tropeço. Existe padrão melhor para rotação de segredo nesse cenário?

---

## 8. Pendências

| # | Item | Gravidade |
|---|---|---|
| 1 | **Token do Hugging Face em texto puro no `config.json`** e é o mesmo que passou por repositório público. Precisa ser revogado em huggingface.co/settings/tokens e substituído. | **Alta — quem clonou aquele repo tem acesso à conta** |
| 2 | Modal HTTP 401 (seção 7) | Média |
| 3 | Reiniciar `BIGODE.bat` para a janela de 32.768 valer | Baixa, mas bloqueia a melhoria já paga |
| 4 | Testar `blender_preparar_impressao` com o Blender aberto no socket 9876 | Baixa |
| 5 | `-ngl 0` em `modelos.py` desliga a GPU. Ganho medido de 1,49× nunca foi ligado — **decisão pendente do Frederico, não minha** | Baixa |
| 6 | Modelo de imagem sem censura como padrão (depende do ComfyUI, já que o `sd-cli` morreu) | Média |

---

## 9. Lições técnicas que valem registro

Coisas que custaram tempo e que você, Spark, não precisa repetir:

1. **Variável de ambiente do shell do usuário não entra no container da Modal.** Tem de ir em `.env({"BIGODE_PERFIL": PERFIL})` na imagem. O bug pior de todos: o nome do volume era calculado localmente (`guru`) e o modelo escolhido remotamente (`conversa` → Qwen 7B). Deploy verde, nome de app certo, **modelo errado servido**.
2. **`.add_local_python_source("perfis_modal", copy=True)`** é obrigatório — a máquina de build da Modal importa o arquivo inteiro.
3. **`$ErrorActionPreference='Stop'` no PowerShell trata stderr de programa nativo como fatal.** `gh auth status` e `git push` escrevem progresso em stderr. Mudado para `'Continue'`.
4. **`.ps1` sem assinatura é bloqueado** por padrão no Windows. Script de limpeza foi reescrito como `.bat`.
5. **Python portátil não põe o cwd no `sys.path`.** `python -c "import modulo"` falha. Virou arquivo `.py` real com `sys.path.insert(0, str(BASE))`.
6. **Um verificador que não consegue verificar não deve acusar.** Eu escrevi uma sonda `--help` que, ao receber saída vazia, concluiu que a build não conhecia `--vae` e `--steps` — flags que existem em toda build de sd.cpp. Diagnóstico falso, feito com confiança.
7. **Não apagar a evidência antes de confirmar o sucesso.** Apaguei um zip antes de verificar que o executável tinha saído dele, e destruí a prova. Hoje o zip só sai depois da confirmação, e o conteúdo é listado na falha.
8. **Nome escrito à mão nunca bate com nome de arquivo real.** `qwen2.5-vl` vs `qwen_2.5_vl_7b_fp8_scaled`. Resolvido com `_simples()`, que tira tudo que não é alfanumérico antes de comparar.
9. **`except Exception: return None` transforma "quebrou" em "não existe"** e manda consertar a coisa errada. Trocado por listar cada local tentado e o erro de import real.
10. **Copiar uma solução sem conferir se o problema é o mesmo** gerou três rodadas de conflito de dependência (`huggingface_hub==0.28.1` vs `diffusers 0.35.1`, depois versões fixadas e nunca testadas, depois `torchvision` faltando).

---

## 10. O que eu peço ao Spark

1. **Revise as duas decisões da seção 4.4** (remesh antes do boolean; recusar exportar não-manifold). Se discordar, diga o que quebra.
2. **Ataque a seção 7.** As três perguntas sobre rotação de segredo na Modal.
3. **Audite as regras da seção 3** contra o código, se tiver acesso aos arquivos. Especialmente o confinamento de caminho e o fail-closed — são os dois onde um furo não aparece em teste funcional.
4. **Não proponha troca de tecnologia nem refatoração estrutural.** Essa é regra do dono, não minha preferência.
5. Se encontrar erro meu, aponte **arquivo e linha**. Ele vai aplicar, não vai depurar.

---

*Nenhum token, senha ou dado pessoal foi incluído neste documento, por instrução expressa do Frederico.*
