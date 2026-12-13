# Bigode IA — MCP local para Blender

## O que está incluído

- `mcp_server.py`: add-on Blender com JSON-RPC MCP (`initialize`, `ping`, `tools/list`, `tools/call`) e protocolo legado do cliente Blender.
- `blender_cliente.py` e `blender.py`: cliente Python usado pelo Bigode.
- Ferramentas MCP: `blender_executar_script`, `blender_criar_primitiva`, `blender_montar`, `blender_biblioteca`, `blender_inspecionar_cena`, `blender_renderizar_imagem` e `blender_avaliar_resultado`.

O servidor escuta apenas `127.0.0.1:9876`; ele não deve ser exposto à rede. Em Blender com interface, a execução de chamadas é agendada na thread principal do Blender. Em modo background, a fila é processada pelo loop do add-on.

## Instalação

1. Versão-alvo: **Blender 5.2.2 LTS**. O add-on foi exercitado em 5.2.2 Linux headless; o usuário informou Windows 5.2.2, que compartilha a API Python, mas não foi testado diretamente no Windows.
2. Em Blender: **Edit → Preferences → Add-ons → Install from Disk**, escolha `mcp_server.py` e habilite **Blender MCP Local Server**. Salve as preferências.
3. O log de registro confirma o endereço `127.0.0.1:9876`. Para iniciar o Blender em modo background, o add-on pode ser habilitado por `--python-expr "import bpy; bpy.ops.preferences.addon_enable(module='mcp_server')"` após instalar/registrar o módulo.
4. Abra o Bigode e habilite o grupo de ferramentas Blender. O Bigode se conecta ao loopback local.

A autenticação é opcional e desabilitada por padrão. Para ativá-la, escolha um token aleatório e defina `BLENDER_MCP_TOKEN` **tanto no ambiente do processo Blender quanto no ambiente do Bigode** antes de iniciar ambos. Não salve o token no repositório nem em arquivos compartilhados. O servidor rejeita qualquer conexão que não seja loopback.

## Limites e cuidado com scripts

Chamadas de criação/material/render usam valores estruturados e nomes restritos. A montagem cria uma coleção nova e não apaga objetos/coleções existentes. `blender_biblioteca` tem modo `buscar` (somente leitura) e modo `importar` (modifica a cena), que exige `asset_id` explícito; usa a API Poly Haven, assets CC0, resolução padrão 1k, limite total de 180 MB e valida tamanho/MD5. O produto exibe o crédito **Powered by Poly Haven** exigido para uso da API ao vivo. `blender_executar_script` executa Python arbitrário dentro do Blender por desenho: só habilite o grupo de ferramentas a um Bigode/modelo local confiável que você controla. Render pode consumir CPU/RAM; confira a cena e a saída antes de manter arquivos importantes.

## Verificação

Com Blender aberto e add-on habilitado, execute `python -c "import blender_cliente; print([t['name'] for t in blender_cliente.tools_list()])"`; a resposta deve listar as sete ferramentas. A suíte offline testa protocolo, validação de argumentos e segurança de loopback sem precisar instalar Blender no host.
