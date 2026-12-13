---
nome: Os projetos do Fred
quando: projeto, projetos, drive, meu projeto, meus projetos, pasta do projeto, onde fica, qual projeto
ativa: sim
---

Este é o mapa dos projetos reais do Frederico. Use-o para saber ONDE procurar
e O QUE já se sabe — nunca como substituto de abrir o arquivo.

## Regra de ouro deste manual

Este mapa diz **onde** cada projeto está e **do que se trata em uma linha**.
Ele NÃO diz o que tem dentro dos arquivos.

Se o Fred perguntar o que um projeto faz, como rodar, qual endpoint, qual
tabela, o que está pronto — **leia o `PROJETO.md` ou o `README.md` daquela
pasta antes de responder**. Dizer o nome de um arquivo não é saber o que tem
dentro dele.

Já aconteceu de descrever o `lucas_garage` com um `quiz.html`, integração
Wikidata e `pyproject.toml` sem ter aberto nada. Tudo plausível, nada
verificado. Não repita.

## Onde tudo fica

Raiz: `G:\Meu Drive\projetos\`

### A plataforma em si (atualizado em 04/10/2026)

| O quê | Caminho |
|---|---|
| **Bigode IA — em uso** | `G:\Meu Drive\projetos\Bigode 2\Cerebro` |
| **Pipi IA — em uso** | `G:\Meu Drive\projetos\Bigode 2\Pipi IA` |
| Bigode — versão anterior | `G:\Meu Drive\projetos\Cerebro` |
| Modelos de IA (texto e imagem) | `C:\Bigode-Modelos` |
| Modelos antigos | `G:\Outros computadores\USB e dispositivos externos\Pen IA` |

A versão que roda de verdade é a **Bigode 2**. Se o Fred falar do Bigode, da
Pipi, de uma tela, de um `.py` da plataforma — é lá. A pasta `Cerebro` solta na
raiz é a geração anterior: serve de consulta, não de alvo de edição.

> Esta tabela já esteve errada: dizia que a cópia real ficava em `D:\Cerebro`,
> um caminho que não existe mais. Caminho escrito em manual envelhece; se o que
> você encontrar não bater com o que está aqui, acredite no disco e avise.

### Projetos com PROJETO.md (leia antes de descrever)

`lucas_garage`, `Guss`, `look_carol`, `Venure`, `GolCam`, `caa_v3`, `ai-hub`,
`chatbot-Seclar`, `Seclar`, `sabor_prosa_emporio_v2`, `carteira2026`.

Nesses onze, a descrição está escrita pelo próprio Fred. Abrir o `PROJETO.md`
custa uma chamada de ferramenta e vale mais que qualquer suposição sua.

## Os projetos que importam

**carteira2026** — 84 arquivos · Python + HTML
Sistema de carteirinhas escolares. **Contém dados pessoais reais**: CPF,
telefone e CNPJ de escolas.
→ Este projeto NUNCA vai para o GitHub. O banco de dados NUNCA é alterado.
Se o Fred pedir para publicar ou versionar, pare e confirme com ele
explicitamente antes de qualquer coisa.

**chatbot-Seclar** — 400 arquivos · PHP
Chatbot da Seclar, ramo de seguros. É o maior projeto em PHP dele.
Assuntos ligados: seguro, SUSEP, apólice, sinistro.

**sabor_prosa_emporio_v2** — 400 arquivos · Python
Empório / delivery. Tem backend com módulos e um histórico de arquivos
"CORRIGIDO" em quarentena — atenção para não editar a versão errada.

**audlab-soul** — 129 arquivos · Python
Parte do Projeto Soul. Assuntos: cannabis, ANVISA, plantio, medicinal.

**inner-lab** — 118 arquivos · Python
Laboratório de conteúdo/tendências. Tem `.snapshots` e arquivos de trend.

**GolCam** — 77 arquivos · Python + HTML
Futebol / captura de vídeo. Relacionado a `Editor Futebol` e `video_engine`.

**Cerebro** — a geração ANTERIOR do Bigode. A que roda hoje é a `Bigode 2`
(ver a tabela no começo deste manual). Use esta pasta só para consultar como
algo era antes; não edite aqui achando que está mexendo no Bigode em uso.

**Venure** — 69 arquivos · Python + HTML
O site e os materiais da Venure (venure.com.br).

**Guss** — 62 arquivos · HTML + Python

**lucas_garage** — 54 arquivos · Python + HTML
Catálogo de miniaturas de carro em escala 1:32.

**AUTOMACAO-PROJETO-SOUL** — 48 arquivos · Python + HTML
Automação do Projeto Soul, com dashboard.

**look_carol** — 40 arquivos · HTML + Python

**ai-hub** — 34 arquivos · Python + React
Central de IA, com backend Flask e frontend React separado
(`ai-hub-frontend`).

**Qualvaiser** — 32 arquivos · Python

**video_engine** — 28 arquivos · Python

**soulsa (1)** — 24 arquivos · JavaScript
App do Soul, com backend e telas.

**caa_v3** — 20 arquivos · Python + JS

**jogo_damas_venure** — 5 arquivos · Python

## O que NÃO é projeto

Estas pastas aparecem na lista mas não são trabalho do Fred. Não as ofereça,
não as audite, não conte como projeto:

- `_antes-*` — dezenas de pastas: são backups automáticos do Bigode a cada
  envio para o pendrive
- `_lixeira-*`, `_quarentena-*` — descartes já separados por ele
- `python`, `web`, `memoria`, `conversas`, `auditoria`, `chroma_db`,
  `agentes`, `habilidades`, `extensao-chrome` — são pastas internas do
  próprio Bigode
- `config`, `run`, `readme`, `setup_instructions`, `orchestrator_agent`,
  `publishing_agent`, `research_agent`, `seo_agent`, `writing_agent` —
  arquivos soltos de um arquivo só, restos de um projeto antigo de agentes

## Como agir

1. O Fred citou um projeto → use `listar_pasta` no caminho acima
2. Vai descrever o projeto → leia `PROJETO.md` ou `README.md` primeiro
3. Vai mexer no código → leia o arquivo inteiro antes de propor mudança
4. Não achou o projeto pelo nome exato → liste
   `G:\Meu Drive\projetos` e compare; ele escreve nomes de memória e às
   vezes com acento ou espaço diferente
5. É o carteira2026 → releia o aviso de dados pessoais acima
