# Venure.com.br - Tecnologia
"""O MOTOR DO BIGODE NA MODAL — llama.cpp numa placa de verdade
Venure · venure.com.br · 14/09/2026

O QUE ISTO SUBSTITUI
    O unico app do Bigode na Modal era o `modal_api_teste.py`: 32 linhas que
    devolviam {"mensagem": "Processamento simulado com sucesso"} e uma
    media_url apontando para exemplo.invalid. Reservava uma T4 e nao carregava
    modelo nenhum.

    Este aqui sobe o llama.cpp de verdade, com pesos, numa L4.

POR QUE llama.cpp E NAO vLLM
    E o MESMO motor que o Bigode ja usa no seu Windows e no Colab. Mesmo
    servidor, mesma API, mesmo jeito de falhar -- o que voce aprendeu
    depurando um vale para o outro. Trocar de motor so para a nuvem seria
    inventar um segundo conjunto de defeitos para aprender.

    E o modelo Q4_K_M tem 4,7 GB contra os ~15 GB do fp16 que o vLLM pediria.
    Container frio mais curto, e container frio e o que custa caro aqui.

POR QUE ESTE MODELO, E POR QUE ESTE REPOSITORIO
    Qwen2.5-Coder 7B Q4_K_M e o que voce ja mediu: 6,4 tok/s no seu
    processador, com as melhores notas da sua propria auditoria. Numa L4 ele
    anda muitas vezes mais rapido -- mesmas respostas, sem a espera.

    O repositorio foi escolhido a dedo: conferido em 14/09 pela API do
    Hugging Face, ele devolve "gated": false. Isso importa. O gerador da
    Pipi passou um dia inteiro em crash-loop porque o repositorio do FLUX
    exige aceite de licenca e ninguem tinha aceitado. Aqui nao ha formulario
    no caminho: o download funciona numa conta recem-criada.

A CHAVE E A MESMA IDEIA DO MODO HIBRIDO
    O endereco da Modal e publico. O llama-server tem `--api-key`, que exige
    o cabecalho `Authorization: Bearer ...` -- exatamente o que o
    modal_cliente.py do Bigode ja manda. Nao foi preciso mudar uma linha do
    cliente: o contrato ja batia.

    Sem chave, este arquivo SE RECUSA A SUBIR. Um LLM aberto na internet com
    o seu credito atras dele nao e um risco aceitavel por comodidade.

COMO PUBLICAR

    pip install modal
    python -m modal setup                    (uma vez, abre o navegador)

    python -m modal secret create bigode-token BIGODE_TOKEN=<senha-longa>
    python -m modal deploy modal_motor.py

    O `deploy` demora na primeira vez: ele baixa os 4,7 GB do modelo para o
    Volume DURANTE a construcao da imagem, nao na hora do primeiro pedido.
    E de proposito -- ver o comentario do `_baixar` abaixo.

    No fim sai um endereco terminado em `-servidor.modal.run`. Depois:

        python usar_modal_motor.py

CUSTO
    A L4 so roda enquanto ha pedido. O `scaledown_window` de 5 minutos
    mantem o container vivo depois da ultima mensagem: numa conversa, isso
    e a diferenca entre pagar o aquecimento uma vez ou a cada pergunta.

    Armazenamento do Volume continua sendo cobrado mesmo com o spend limit
    em zero -- sao 4,7 GB, pouco, mas nao zero.
"""

import os
import subprocess
from pathlib import Path

import modal

# ----------------------------------------------------------------------
# DOIS MOTORES, UM ARQUIVO                                    (17/09)
# ----------------------------------------------------------------------
# Troque PERFIL, rode `modal deploy modal_motor.py`, e nasce um app novo
# com outro nome e outro endereco. Os dois ficam de pe ao mesmo tempo, cada
# um dormindo sozinho -- voce escolhe qual usar no `usar_modal_motor.py`.
#
# Um arquivo so porque o resto e identico: mesma imagem, mesma placa, mesmo
# llama.cpp, mesmas opcoes. Duplicar o arquivo para trocar duas linhas
# significaria que todo conserto teria de ser feito duas vezes -- e um dia
# seria feito so num.
# O PERFIL VEM DO AMBIENTE, E NAO DE EDITAR ESTE ARQUIVO     (18/09)
#
#   Era uma constante: para publicar o outro motor era preciso abrir o
#   arquivo, trocar a palavra, publicar, e lembrar de voltar. Esquecer de
#   voltar significa que o proximo `modal deploy` sobe o app errado.
#
#   Agora:
#       set BIGODE_PERFIL=codigo  &&  python -m modal deploy modal_motor.py
#
#   O arquivo fica igual no disco, os dois apps convivem, e o BIGODE.bat
#   consegue escolher sozinho.
PERFIL = (os.environ.get("BIGODE_PERFIL") or "conversa").strip().lower()

# A TABELA MORA NO `perfis_modal.py`                          (18/09)
#
#   Ela estava aqui, e a tela do Bigode precisava dela -- mas importar
#   este arquivo traz junto o `import modal`, que nao existe no Python
#   portatil. O import falhava calado e os botoes da placa sumiam da tela.
#
#   Dado num arquivo sem dependencia; biblioteca fica com quem precisa.
from perfis_modal import PERFIS

if PERFIL not in PERFIS:
    raise SystemExit("PERFIL deve ser um destes: %s" % ", ".join(PERFIS))

_P = PERFIS[PERFIL]
APP = _P["app"]
REPO = _P["repo"]
ARQUIVO = _P["arquivo"]

MODELOS = "/modelos"
PORTA = 8000

# O CHAO DE 8192, OUTRA VEZ
#     O prompt de sistema do Bigode mais o esquema das 34 ferramentas dao
#     ~3.835 tokens. Com janela de 4096 a conversa comeca ja cortada. O
#     config() do cerebro.py forca 8192 por isso. Aqui vai o dobro: numa L4
#     de 24 GB com um modelo de 4,7 GB sobra memoria, e sobrar e o ponto.
JANELA = _P["janela"]

# Um Volume POR PERFIL. Compartilhar um so faria os dois modelos morarem
# juntos -- 4,7 GB + 10,4 GB = 15 GB cobrados por mes mesmo quando voce usa
# um deles. Separados, da para apagar o que nao esta em uso:
#
#     python -m modal volume delete bigode-modelos-codigo
volume = modal.Volume.from_name("bigode-modelos-%s" % PERFIL,
                                create_if_missing=True)


def _baixar():
    """Traz o modelo para o Volume na CONSTRUCAO, nao no primeiro pedido.

    Se o download acontecesse no arranque do container, o primeiro pedido
    esperaria 4,7 GB de rede com a placa ja ligada e contando -- e o
    `startup_timeout` do web_server provavelmente estouraria antes, dando
    um erro que nao explica nada.

    Aqui isso acontece uma vez, no `modal deploy`, com voce olhando.
    """
    from huggingface_hub import hf_hub_download

    hf_hub_download(repo_id=REPO, filename=ARQUIVO, local_dir=MODELOS)


imagem = (
    modal.Image.from_registry(
        "ghcr.io/ggml-org/llama.cpp:server-cuda", add_python="3.12")
    # A imagem oficial do llama.cpp tem ENTRYPOINT proprio (/app/llama-server).
    # Sem limpar, o comando do runner da Modal viraria ARGUMENTO do
    # llama-server em vez de rodar -- e o container morreria sem dizer por que.
    .entrypoint([])
    .pip_install("huggingface_hub[hf_transfer]==0.28.1")
    # hf_transfer acelera o download unico da construcao.
    # O PERFIL TEM DE VIAJAR PARA DENTRO DA IMAGEM             (21/09)
    #
    #   `$env:BIGODE_PERFIL="guru"` vale no PowerShell do Fred. Dentro do
    #   contêiner da Modal esse valor NÃO existe: a Modal reimporta este
    #   arquivo lá, `os.environ.get("BIGODE_PERFIL")` volta vazio, e a
    #   linha 94 cai no padrão "conversa".
    #
    #   O resultado foi um defeito que não parece defeito nenhum:
    #
    #     . o nome do Volume é calculado AQUI     -> bigode-modelos-guru
    #     . o modelo a baixar é escolhido LÁ      -> o Qwen 7B
    #
    #   Ou seja: o app chamado `bigode-guru` baixou e serviu o Qwen de 7B,
    #   sem erro, sem aviso, com o nome do guru. Só apareceu porque o
    #   `volume ls` mostrou o nome do arquivo -- se eu tivesse olhado só o
    #   tamanho, ou confiado no deploy verde, teria passado.
    #
    #   Gravar o perfil na imagem faz o valor escolhido no deploy ser o
    #   mesmo que o contêiner lê, no build e na hora de servir.
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "BIGODE_PERFIL": PERFIL})
    # O perfis_modal.py PRECISA ESTAR DENTRO DA IMAGEM          (20/09)
    #
    #   O `run_function` logo abaixo roda na maquina de build da Modal, e
    #   para rodar ela importa este arquivo inteiro -- inclusive a linha
    #   `from perfis_modal import PERFIS`. Sem o arquivo la dentro:
    #
    #       File "/root/modal_motor.py", line 103, in <module>
    #           from perfis_modal import PERFIS
    #       ModuleNotFoundError: No module named 'perfis_modal'
    #
    #   `copy=True` e o que importa: sem ele o arquivo so aparece quando o
    #   container ja esta rodando, e aqui a necessidade e ANTES, na hora de
    #   construir a imagem.
    #
    #   Isto nao era preciso quando a tabela morava dentro deste arquivo.
    #   Separar os dois consertou a tela do Bigode e criou esta pendencia
    #   do outro lado -- que so apareceu hoje porque so hoje um perfil novo
    #   obrigou um build novo.
    .add_local_python_source("perfis_modal", copy=True)
    .run_function(_baixar, volumes={MODELOS: volume})
)

app = modal.App(APP, image=imagem)


@app.function(
    # A PLACA VEM DO PERFIL                                    (20/09)
    #   Era "L4" fixo. Com o perfil `guru` (32B, ~20 GB de pesos) isso
    #   viraria um container que sobe, tenta carregar, estoura a memória da
    #   placa e morre -- em loop, cobrando, sem dizer que o problema era
    #   tamanho. O .get mantém L4 para quem não declarou nada.
    # PLACAS RESERVA (24/11): em 24/11 o motor ficou 9 MINUTOS na fila
    # esperando uma L4 livre. O Qwen 7B (4,7 GB) cabe em A10 e T4 tambem,
    # entao a Modal tenta L4, depois A10, depois T4, nessa ordem.
    # Perfis grandes (L40S, A100) continuam com a placa unica deles.
    gpu=(["L4", "A10", "T4"] if _P.get("placa", "L4") == "L4"
         else _P.get("placa")),
    volumes={MODELOS: volume},
    secrets=[modal.Secret.from_name("bigode-token")],
    timeout=60 * 60,
    # Cinco minutos vivo apos a ultima mensagem. Conversa e rajada de
    # perguntas curtas: sem isto, cada pergunta pagaria o aquecimento.
    scaledown_window=300,
)
# Um container, varios pedidos. O llama-server aguenta -- e sem isto a Modal
# subiria uma placa nova para cada aba aberta.
@modal.concurrent(max_inputs=8)
# O TEMPO DE ARRANQUE É POR TAMANHO DE MODELO               (20/09)
#
#   Eram 300 s fixos, calibrados no Qwen de 4,7 GB, que sobe em menos de um
#   minuto. O guru tem 20 GB: ler isso do Volume e mapear na placa não cabe
#   em 5 minutos na primeira vez.
#
#   O sintoma de estourar não é uma mensagem clara: é HTTP 503 no endereço,
#   que parece "o app não existe" e manda republicar -- consertando a coisa
#   errada. Um número calibrado num modelo e aplicado a outro é o mesmo tipo
#   de engano que o comentário sobre a ordem das pastas já custou.
@modal.web_server(PORTA, startup_timeout=900)
def servidor():
    chave = (os.environ.get("BIGODE_TOKEN") or "").strip()
    if not chave:
        # Falhar aqui e o comportamento correto. Ver o cabecalho.
        raise RuntimeError(
            "O segredo bigode-token nao chegou. Rode: "
            "modal secret create bigode-token BIGODE_TOKEN=<senha-longa>")

    modelo = Path(MODELOS) / ARQUIVO
    if not modelo.is_file():
        raise RuntimeError(
            "O modelo nao esta no Volume (%s). Rode `modal deploy "
            "modal_motor.py` de novo: o download acontece na construcao."
            % modelo)

    subprocess.Popen([
        "/app/llama-server",
        "--model", str(modelo),
        "--host", "0.0.0.0",
        "--port", str(PORTA),
        # Exige Authorization: Bearer <chave>. O modal_cliente.py do Bigode
        # ja manda esse cabecalho.
        "--api-key", chave,
        # 99 = tudo na placa. O modelo cabe inteiro na L4 com folga.
        "--n-gpu-layers", "99",
        "--ctx-size", str(JANELA),
        # Usa o chat template do proprio modelo, que no Qwen2.5-Coder ja
        # inclui <tool_call>. O Bigode ainda nao pede ferramentas por esta
        # rota, mas quando pedir o servidor ja entende.
        "--jinja",
    ])
    print("Perfil: %s  (%s)  ->  %s"
          % (PERFIL, _P.get("placa", "L4"), _P["nota"]))
