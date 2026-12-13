# Relatório de atividades — Bigode 2

**Data:** 2 de outubro de 2026 (continuação do trabalho iniciado na noite de 1º de outubro).  
**Projeto:** clones `Cerebro` e `Pipi IA`, reunidos em `Bigode 2`.

## Resumo executivo

Foram implementadas e verificadas as especificações do Bigode, do MCP Blender, da Pipi IA, dos modelos GGUF, da publicação Soul, da interface, dos iniciadores Windows e da extensão Chrome. Em seguida, tratei a falha relatada no clonador de sites: o fluxo agora tenta visão Moondream local por padrão, coleta uma anamnese estratégica e gera uma proposta de copy baseada no perfil selecionado, revisável antes de gerar o site. A extensão ganhou pareamento local automático com sessão existente, sem transmitir a chave-mestra. Os testes atuais passaram: **37 testes do Cerebro e 11 da Pipi IA**.

## Trabalho realizado

| Área | Implementação e resultado |
|---|---|
| **Clones e especificações** | Clonadas as pastas `Cerebro` e `Pipi IA` sob `Bigode 2`. A pasta de especificações no Drive contém o PDF original, os três TXT originais e uma cópia DOCX, conforme a verificação anterior. Os documentos recebidos posteriormente sobre extensão e clonagem também foram analisados para orientar as alterações desta continuação. |
| **MCP Blender** | Servidor MCP JSON-RPC/TCP com sete ferramentas: execução controlada de scripts, criação de primitivas, montagem paramétrica, busca/importação Poly Haven, inspeção de cena, render e avaliação visual. A busca é somente leitura; a importação exige escolha explícita do `asset_id`, preserva coleções anteriores e inclui “Powered by Poly Haven”. |
| **Segurança do MCP** | Handshake autenticado, limites de área/paths e proteção contra path traversal. Ações destrutivas ou de alto impacto exigem confirmação manual. |
| **GGUF e visão** | Catálogo dos oito arquivos GGUF com tamanhos, SHA-256, quantização, arquitetura, repositório, termos e pares multimodais. Corrigida a integração Moondream 2 (pre-tokenizer, projector, marcador multimodal e prompt compatível). Os dois arquivos Moondream necessários estão presentes localmente: modelo de ~919 MB e mmproj de ~910 MB. |
| **Correção do clonador de sites** | Quando a visão Modal não está publicada, a clonagem não depende mais dela por padrão: o Bigode tenta o Moondream GGUF em loopback, na porta 8083, sem enviar a imagem à nuvem. O VLM só aceita `localhost`/loopback e pode reutilizar ou iniciar `llama.cpp` sem interromper o motor de texto. Fallback remoto para visão é opt-in explícito. Corrigido também um conflito no parser HTML que impedia aplicar a copy. |
| **Anamnese e copy** | O formulário coleta segmento, marca, proposta de valor, público, tom de voz e CTA; a prévia é gerada pelo perfil Bigode selecionado, pode ser editada/regerada e precisa estar disponível antes do clone final. A copy aprovada é aplicada sem substituir tags, atributos, ícones ou SVG; o briefing/perfil/copy são guardados com o projeto. O fluxo link preserva a estrutura e reescreve apenas nós de texto elegíveis. |
| **Perfis Bigode** | Perfis Construtor & Código, Arquiteto & Raciocínio e Redator & Conselheiro, com temperaturas e políticas próprias. O seletor da interface contém os três perfis. |
| **Pipi IA e mídia** | Pipeline multimídia, storyboard DOCX/JSON/Markdown, Reel vertical com TTS/legendas e adaptadores image-to-video/upscale. As respostas JSON dos servidores Pipi agora incluem o campo `tecnologia` e o cabeçalho `X-Powered-By`, sem mutar o objeto recebido pelo servidor. |
| **Soul** | Módulo de publicação científica/social, validação de evidências PubMed e integração WordPress REST para rascunhos. Nenhuma publicação pública foi feita. |
| **Extensão Chrome** | Segurança Shadow DOM/HMAC já implementada. Adicionado pareamento automático somente em loopback, habilitado pelo padrão `auto_connect`; usa uma sessão já salva e recebe token HMAC de escopo limitado. A chave-mestra não é lida nem armazenada pela extensão. O preflight do menu de contexto checa a conexão sem perder o conteúdo. Versão do manifesto: **1.1.0**. |
| **Marca e interface** | Rodapés clicáveis com “Venure.com.br - Tecnologia”; metadado correspondente em respostas JSON do Bigode e da Pipi; cabeçalhos nos 111 arquivos Python, 7 JavaScript, 6 páginas HTML e 2 CSS ativos. Layout responsivo validado em 1280 px e em Side Panel de 360 px. |
| **Iniciadores Windows** | `BIGODE.bat` foi renomeado para `bigode.bat`; `Pipi IA/pipi.bat` foi preservado; `Cerebro/bigodeepipi.bat` abre os dois usando caminhos relativos e em janelas separadas. |
| **Habilidade reutilizável** | Criada com `skill-creator` a habilidade `bigode-engineering-loop`, incluindo engenharia local-first, validação, testes e autoajuste reativo, limitado e reversível. A cópia compatível `HABILIDADE.md` foi integrada ao carregador do Bigode e já havia passado a validação e os testes de descoberta/acionamento. |

## Validação

- **Cerebro:** 37/37 testes unitários passaram, incluindo copy/briefing, preservação de marcação, visão local loopback e pareamento Chrome.
- **Pipi IA:** 11/11 testes unitários passaram, incluindo o metadado institucional das respostas JSON.
- **Sintaxe:** `py_compile` passou em 111 arquivos Python; `node --check` passou nos 7 arquivos JavaScript; manifestos/configurações JSON foram parseados com sucesso.
- **Blender:** E2E anterior em Blender 5.2.2 Linux headless cobriu as sete ferramentas MCP, importação Poly Haven explícita, coleção aditiva e controles de segurança.
- **Interface:** Chromium headless verificou desktop a 1280 px e Side Panel a 360 px. No painel, a navegação lateral fica oculta, não há overflow horizontal e os três perfis seguem disponíveis. A página estática foi usada; endpoints e integrações reais não foram acionados.
- **Clone por print:** testes automatizados cobrem geração/validação da copy, estrutura HTML, loopback e montagem de comando para `llama-server`/`llamafile`. O GGUF e o mmproj existem localmente, mas não há executável llama.cpp disponível neste Sandbox; portanto não foi realizada inferência Moondream end-to-end nesta sessão.
- **Google Drive:** lote principal com **133 arquivos atualizados/criados** (2.296.618 bytes), seguido por nova sincronização dos dois relatórios finais; **zero divergências** na conferência remota de tamanho + MD5. Inclui código, testes, documentação e os três anexos posteriores; nenhum arquivo foi apagado. O PDF, os três TXT originais e o DOCX continuam presentes na pasta de especificações.

## Limitações e segurança

1. O ambiente de validação é Linux; os `.bat` e a instalação real do usuário no Blender **Windows 5.2.2 LTS** não foram executados diretamente.
2. A execução de Moondream local depende de `llama-server`/`llamafile` compatível disponível na instalação Windows. Este Sandbox contém os GGUF, mas não o binário de runtime.
3. As validações de UI não usaram uma sessão completa do backend, credenciais ou integrações reais.
4. Nenhum deployment pago do adaptador Wan/I2V foi iniciado, porque o teto de custo solicitado não foi informado. A imagem do print só pode seguir para visão remota quando o usuário optar explicitamente.
5. O hash remoto dos GGUF não foi refeito para evitar ler 27,6 GB; a checagem anterior foi por tamanhos registrados.
6. A habilidade recomenda autoajustes somente dentro do escopo autorizado e com testes; não é um agente em segundo plano e não se autoaltera. Custos, publicação, deployment externo, permissões ou ações destrutivas continuam exigindo autorização apropriada.

## Destinos no Google Drive

- [Bigode 2](https://drive.google.com/drive/folders/1llVXEeFuEQNIm2CMZOqz6W8PDP9tBSi8)
- [Cerebro](https://drive.google.com/drive/folders/1AoBPSkJ0dbNN9iwWFqCo9Cc4AcqWU8JI)
- [Pipi IA](https://drive.google.com/drive/folders/1cSUhRcopB6yXww8u5WIDIaKF-Z30hM9M)
- [Especificações recebidas](https://drive.google.com/drive/folders/1Wb1Cn_xh9yH2pH5EsGA5WaSgbxTQo9Fl)
- [Habilidade integrada](https://drive.google.com/file/d/1H6NAfztEUCgnpcBLeCCfR76A-buGVseD/view)
