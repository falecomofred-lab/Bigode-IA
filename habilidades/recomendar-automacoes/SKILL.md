---
name: recomendar-automacoes
description: Analisa uma pasta de projeto e recomenda o que automatizar no Bigode — tarefas, agentes com gatilho, skills para instalar e conexoes. So le; nao altera nada.
allowed-tools: listar_pasta, ler_arquivo, raio_x, buscar, listar_documentos, ler_documento
quando: automatizar, automacao, recomende, configurar o bigode, o que posso automatizar, analise o projeto
---

# Recomendar automacoes

Inspirado no plugin oficial `claude-code-setup` da Anthropic, adaptado ao
Bigode. Voce SO LE: nao cria, nao move e nao apaga nada.

## 1. Entenda o projeto
- Liste a pasta indicada no objetivo (listar_pasta) e rode raio_x nela.
- Leia README, package.json / requirements.txt / composer.json, e os
  arquivos que mostram o que o projeto faz.
- Descubra: linguagem, o que roda sozinho hoje (scripts, .bat, cron),
  onde chegam arquivos novos, que paginas ou APIs de fora ele depende.

## 2. Recomende, em cinco grupos (no maximo 2 itens por grupo)
1. **Tarefas** ("faca isto"): trabalhos de varias etapas que hoje sao
   manuais. Escreva o objetivo pronto para colar no painel Tarefas.
2. **Agentes** ("cuide disto"): o que deveria disparar sozinho. Diga o
   gatilho exato: horario (HH:MM, dias), intervalo (horas), pasta (caminho
   e extensoes) ou pagina (endereco).
3. **Skills**: quais instalar pela Loja de skills do painel Manuais
   (ex.: addyosmani/agent-skills para revisao de codigo e testes) ou qual
   skill nova escrever, com nome e o que ela deve ensinar.
4. **Conexoes**: GitHub, Google Drive, Navegador, Terminal, Blender — o
   que ligar e por que. Terminal so se for indispensavel (acao vermelha).
5. **Riscos**: senhas em arquivo, dados de cliente, algo que NAO deve ser
   automatizado sem voce olhar.

## Regras
- Cada recomendacao cita o arquivo ou a pasta que a justifica.
- Nada generico ("melhore a organizacao"). Se nao achou evidencia, nao recomende.
- Termine com as 3 acoes de maior retorno, em ordem.
