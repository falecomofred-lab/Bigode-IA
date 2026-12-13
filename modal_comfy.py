"""COMFYUI NA MODAL — motor de imagem da Pipi IA
Venure · venure.com.br

POR QUE ESTE ARQUIVO EXISTE                                     (04/10/2026)

    Em 04/10 varremos C:, D: e G: procurando o ComfyUI. Resultado: ele NAO
    esta instalado nesta maquina. A unica copia e codigo-fonte dentro de
    `G:\\Outros computadores\\USB e dispositivos externos\\Pen IA\\ComfyUI`,
    um backup de pen drive espelhado no Google Drive -- sem python_embeded,
    sem venv, sem run_*.bat. A porta 8188 recusava conexao ativamente
    (WinError 10061) porque nao havia nada para escutar nela.

    E o `sd-cli.exe` morreu antes (exit 3236495362, AVX/Vulkan incompativel
    com esta CPU e a Radeon integrada). Ou seja: a Pipi ficou sem NENHUMA
    rota de imagem, com o modelo sem censura ali no disco, parado.

    Esta maquina tem Radeon integrada, sem NVIDIA. ComfyUI local seria
    DirectML/ZLUDA (fragil) ou CPU pura -- e em CPU uma imagem levaria
    varios minutos, o mesmo gargalo que ja medimos no texto (2,4 tok/s).
    Por isso o Fred escolheu a Modal, igual ao `bigode-motor` que ele ja
    sabe operar.

O QUE SOBE NA NUVEM E O QUE FICA AQUI

    As duas pecas grandes e publicas (VAE e leitor de prompt) o Modal baixa
    direto do Hugging Face na construcao da imagem -- banda da Modal, nao a
    sua. Sao as MESMAS URLs que o antigo instalar_imagem.py usava.

    O GGUF sem censura NAO vem do Hugging Face: ele e seu, esta em
    C:\\Bigode-Modelos, e sobe uma unica vez com `modal volume put`. Os
    comandos estao no fim deste arquivo.

A PORTA FICA ATRAS DE SENHA — E ISSO NAO E OPCIONAL

    O ComfyUI nao tem autenticacao nenhuma. Publicado cru num endereco
    .modal.run, qualquer pessoa na internet gera imagem na sua placa e no
    seu cartao. Por isso aqui ele NAO e exposto: ele roda preso em
    127.0.0.1 dentro do container, e na frente fica um proxy que exige
    `Authorization: Bearer <BIGODE_TOKEN>` -- o mesmo segredo do
    bigode-motor, para nao haver duas senhas para esquecer.

    O proxy FALHA FECHANDO (regra 2 do Fred): sem token, token errado, ou
    erro na propria verificacao, a resposta e 401. Nunca libera por duvida.
"""

import os
import subprocess
import time

import modal

APP = "bigode-comfy"
PORTA = 8188                 # dentro do container, preso em 127.0.0.1
MODELOS = "/modelos"         # onde o Volume e montado
COMFY = "/opt/ComfyUI"

# A PLACA
#   O Qwen-Image e um MMDiT de ~20B. Em Q4_K_M (4,4 GB) com o leitor de
#   prompt em fp8 (8,95 GB) cabe na L4 de 24 GB, apertado mas cabe. Se
#   aparecer "CUDA out of memory" no log, troque para "L40S" (48 GB) -- custa
#   2,4x mais por segundo, entao nao faca isso por precaucao, so por erro.
PLACA = os.environ.get("BIGODE_COMFY_GPU", "L4")

# As mesmas URLs do instalar_imagem.py. Repositorio oficial do ComfyUI.
HF = "https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/"
PUBLICAS = [
    ("split_files/vae/qwen_image_vae.safetensors",
     "vae/qwen_image_vae.safetensors"),
    ("split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
     "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"),
]

# O arquivo que VOCE sobe. O nome tem de bater exatamente com o que esta em
# C:\Bigode-Modelos, senao o no GGUF nao lista o modelo no menu.
GGUF_RELATIVO = "unet/qwen-image-2.1-UC-Q4_K_M.gguf"

volume = modal.Volume.from_name("bigode-comfy-modelos", create_if_missing=True)


def _baixar():
    """Roda UMA vez, na construcao. Baixa so o que falta.

    Idempotente de proposito: se o arquivo ja esta no Volume com tamanho
    plausivel, nao baixa de novo. Sem isso, cada `modal deploy` puxaria
    9 GB outra vez.
    """
    import urllib.request
    from pathlib import Path

    for remoto, local in PUBLICAS:
        destino = Path(MODELOS) / local
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.is_file() and destino.stat().st_size > 100_000_000:
            print("ja tenho: %s (%.1f GB)"
                  % (local, destino.stat().st_size / 1e9))
            continue
        url = HF + remoto
        print("baixando: %s" % local)
        # Arquivo parcial e pior que arquivo ausente: ele passa no teste de
        # existencia e falha na hora de carregar, com erro que nao diz isso.
        # Entao baixo para .parte e so renomeio no fim.
        parcial = destino.with_suffix(destino.suffix + ".parte")
        with urllib.request.urlopen(url) as r, open(parcial, "wb") as f:
            while True:
                pedaco = r.read(8 * 1024 * 1024)
                if not pedaco:
                    break
                f.write(pedaco)
        parcial.rename(destino)
        print("  pronto: %.1f GB" % (destino.stat().st_size / 1e9))

    # As pastas que o ComfyUI espera encontrar, mesmo vazias.
    for p in ("unet", "vae", "text_encoders", "loras", "output"):
        (Path(MODELOS) / p).mkdir(parents=True, exist_ok=True)


imagem = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    # TORCH SEM PINO -- E O PINO ERA O BUG                    (04/10/2026)
    #
    #   A primeira versao tinha `torch==2.5.1` com o comentario "fixo de
    #   proposito", porque versao solta de diffusers/huggingface_hub ja havia
    #   custado tres rodadas nesta sessao. Eu apliquei a licao do problema
    #   errado: pinei a dependencia que NAO estava quebrando.
    #
    #   O que aconteceu: o ComfyUI atual traz o `comfy_kitchen`, que declara
    #   operadores com `torch.library.custom_op` usando a anotacao `list[int]`.
    #   O torch 2.5.1 nao aceita essa anotacao e o import morre antes do
    #   servidor existir:
    #
    #     comfy_kitchen/backends/eager/conv3d.py, linha 37
    #     ValueError: infer_schema(func): Parameter stride has unsupported
    #     type list[int]
    #
    #   Pinar torch em projeto que acompanha o torch de perto e garantir esse
    #   erro. Agora a versao vem do indice CUDA e o requirements.txt do
    #   ComfyUI decide o resto -- upstream e testado contra o torch atual,
    #   eu nao.
    .pip_install(
        "torch",
        "torchvision",
        "torchaudio",
        extra_index_url="https://download.pytorch.org/whl/cu128",
    )
    .run_commands(
        "git clone --depth 1 https://github.com/comfyanonymous/ComfyUI %s" % COMFY,
        "pip install -r %s/requirements.txt" % COMFY,
        # O no que le GGUF. Sem ele o ComfyUI simplesmente nao enxerga o
        # arquivo .gguf -- e o sintoma e um menu vazio, nao uma mensagem.
        "git clone --depth 1 https://github.com/city96/ComfyUI-GGUF "
        "%s/custom_nodes/ComfyUI-GGUF" % COMFY,
        "pip install --upgrade gguf",
    )
    .pip_install("fastapi[standard]", "httpx")
    .run_function(_baixar, volumes={MODELOS: volume}, timeout=60 * 60)
)

app = modal.App(APP, image=imagem)


@app.cls(
    gpu=PLACA,
    volumes={MODELOS: volume},
    secrets=[modal.Secret.from_name("bigode-token")],
    timeout=60 * 60,
    # Cinco minutos ocioso, igual ao bigode-motor. Gerar imagem e rajada:
    # sem isso, cada imagem pagaria o aquecimento de novo.
    scaledown_window=300,
    max_containers=1,
)
@modal.concurrent(max_inputs=4)
class Comfy:

    @modal.enter()
    def subir(self):
        """Sobe o ComfyUI preso em 127.0.0.1 e espera ele responder.

        NAO LEVANTA EXCECAO -- E DE PROPOSITO                 (04/10/2026)

            A primeira versao levantava RuntimeError aqui, com mensagens
            boas. Mas quando o `@modal.enter()` estoura, a Modal marca o
            container como falho e o endereco passa a responder **HTTP 303**,
            um redirecionamento para uma pagina de erro da propria Modal.

            Resultado pratico: o Fred recebeu "HTTP 303 em 753 s" e minhas
            mensagens -- que diziam exatamente o que fazer -- ficaram presas
            no log do container, invisiveis. Ele teve de ir atras de
            `modal app logs` para descobrir o que eu ja sabia.

            E o mesmo defeito que me custou tres rodadas nesta sessao: um
            diagnostico que existe e nao chega em quem precisa dele. Agora o
            estado fica guardado em self.pronto/self.motivo e o proxy
            devolve 503 com o motivo escrito no corpo da resposta.
        """
        from pathlib import Path

        self.pronto = False
        self.motivo = "ainda nao tentei subir"
        self.registro = "/tmp/comfy.log"

        chave = (os.environ.get("BIGODE_TOKEN") or "").strip()
        self.chave = chave
        if not chave:
            # Sem chave nada e liberado: o proxy ja nega tudo com 401 quando
            # self.chave esta vazia. Fail-closed continua valendo.
            self.motivo = ("O segredo bigode-token nao chegou no container. "
                           "Rode: modal secret create bigode-token "
                           "BIGODE_TOKEN=<senha> --force  e depois "
                           "modal app stop bigode-comfy && modal deploy "
                           "modal_comfy.py")
            return

        gguf = Path(MODELOS) / GGUF_RELATIVO
        if not gguf.is_file():
            # O erro mais provavel de todos, e o que o Fred nunca confirmou
            # ter rodado. Entao a mensagem traz o comando pronto.
            existe = []
            try:
                raiz = Path(MODELOS)
                for p in sorted(raiz.rglob("*")):
                    if p.is_file():
                        existe.append("%s (%.1f GB)"
                                      % (p.relative_to(raiz),
                                         p.stat().st_size / 1e9))
            except Exception:
                pass
            self.motivo = (
                "O modelo sem censura NAO esta no Volume. Falta: %s\n"
                "No Volume existe hoje: %s\n"
                "Suba com:\n"
                "  python -m modal volume put bigode-comfy-modelos "
                "\"C:\\Bigode-Modelos\\qwen-image-2.1-UC-Q4_K_M.gguf\" %s"
                % (GGUF_RELATIVO,
                   ("; ".join(existe) if existe else "NADA"),
                   GGUF_RELATIVO))
            return

        # O ComfyUI procura modelo dentro da propria pasta dele. Em vez de
        # copiar 13 GB a cada subida, aponto as pastas dele para o Volume.
        for nome in ("unet", "vae", "text_encoders", "loras"):
            alvo = Path(COMFY) / "models" / nome
            if alvo.is_symlink() or alvo.exists():
                if not alvo.is_symlink():
                    import shutil
                    shutil.rmtree(alvo, ignore_errors=True)
                else:
                    alvo.unlink()
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.symlink_to(Path(MODELOS) / nome)

        # A SAIDA DO COMFYUI VAI PARA ARQUIVO, NAO PARA O VAZIO
        #   Sem isto, "ele nao respondeu" e tudo o que se sabe. Com o arquivo,
        #   o proxy devolve as ultimas linhas junto do 503 -- inclusive o
        #   "CUDA out of memory" e o "No module named gguf", que sao os dois
        #   motivos mais provaveis de nao subir.
        self.saida = open(self.registro, "wb", buffering=0)
        self.proc = subprocess.Popen(
            ["python", "main.py",
             # 127.0.0.1, nunca 0.0.0.0: quem fala com ele e o proxy aqui
             # dentro. Exposto cru, seria placa de graca para a internet.
             "--listen", "127.0.0.1",
             "--port", str(PORTA),
             "--output-directory", str(Path(MODELOS) / "output")],
            cwd=COMFY,
            stdout=self.saida,
            stderr=subprocess.STDOUT,
        )

        # Espera ele atender. O ComfyUI leva de 20 s a 2 min na primeira vez.
        import urllib.request
        limite = time.time() + 540
        while time.time() < limite:
            if self.proc.poll() is not None:
                self.motivo = ("O ComfyUI MORREU ao subir (codigo %s). "
                               "Ultimas linhas abaixo."
                               % self.proc.returncode)
                return
            try:
                urllib.request.urlopen(
                    "http://127.0.0.1:%d/system_stats" % PORTA, timeout=3)
                self.pronto = True
                self.motivo = "no ar"
                print("ComfyUI no ar na %s" % PLACA)
                return
            except Exception:
                time.sleep(2)
        self.motivo = ("O ComfyUI nao respondeu em 9 min, e tambem nao "
                       "morreu. Ultimas linhas abaixo.")

    def _cauda(self, quantas=40):
        """Ultimas linhas do log do ComfyUI. Nunca estoura."""
        try:
            with open(self.registro, "r", encoding="utf-8",
                      errors="replace") as f:
                return "".join(f.readlines()[-quantas:])
        except Exception as e:
            return "(nao consegui ler o log: %s)" % e

    @modal.asgi_app()
    def servidor(self):
        """Proxy com senha na frente do ComfyUI."""
        import httpx
        from fastapi import FastAPI, Request, Response

        api = FastAPI()
        cliente = httpx.AsyncClient(
            base_url="http://127.0.0.1:%d" % PORTA, timeout=600.0)

        def _liberado(req: Request) -> bool:
            # FAIL-CLOSED: qualquer tropeco aqui devolve False.
            try:
                # SENHA VAZIA NAO LIBERA NADA                   (04/10/2026)
                #   Sem esta linha, com o segredo ausente a chave fica "" e
                #   `compare_digest("", "")` devolve True -- bastaria mandar
                #   "Authorization: Bearer " para entrar. Era fail-OPEN
                #   exatamente no caso de configuracao quebrada, que e quando
                #   a trava mais precisa valer.
                if not self.chave:
                    return False
                cab = req.headers.get("authorization") or ""
                if not cab.lower().startswith("bearer "):
                    return False
                enviada = cab[7:].strip()
                if not enviada:
                    return False
                import hmac
                # compare_digest para nao vazar o tamanho da senha pelo
                # tempo de resposta.
                return hmac.compare_digest(enviada, self.chave)
            except Exception:
                return False

        @api.api_route("/{caminho:path}",
                       methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])
        async def tudo(caminho: str, req: Request):
            if not _liberado(req):
                return Response(
                    content='{"erro":"token invalido ou ausente"}',
                    status_code=401, media_type="application/json")

            # O 401 vem ANTES disto de proposito: o motivo da falha e o log
            # do ComfyUI nao sao coisas que se mostram a quem nao tem senha.
            if not self.pronto:
                # Pode ter subido depois do prazo. Confere uma vez antes de
                # acusar -- acusar sem reconferir ja me rendeu um diagnostico
                # falso nesta sessao.
                try:
                    import urllib.request
                    urllib.request.urlopen(
                        "http://127.0.0.1:%d/system_stats" % PORTA, timeout=5)
                    self.pronto = True
                    self.motivo = "no ar (subiu depois do prazo de espera)"
                except Exception:
                    pass
            if not self.pronto:
                texto = (
                    "O COMFYUI NAO ESTA DE PE NESTE CONTAINER\n"
                    "\n"
                    "Motivo: %s\n"
                    "\n"
                    "Placa configurada: %s\n"
                    "Se as linhas abaixo citarem memoria insuficiente na\n"
                    "placa, rode  $env:BIGODE_COMFY_GPU = \"L40S\"  e\n"
                    "publique de novo.\n"
                    "\n"
                    # ESTA LINHA E UM MARCADOR, NAO ENFEITE        (04/10)
                    #   O conferidor procura as pistas (falta de memoria,
                    #   modulo ausente) SO depois dela. Antes, ele procurava
                    #   no corpo inteiro -- e achava a frase dentro do meu
                    #   proprio texto de ajuda, acusando falta de memoria num
                    #   erro que era de versao do torch. Diagnostico que le a
                    #   si mesmo como evidencia e pior que nenhum.
                    "--- ultimas linhas do ComfyUI -------------------------\n"
                    "%s"
                ) % (self.motivo, PLACA, self._cauda())
                return Response(content=texto, status_code=503,
                                media_type="text/plain; charset=utf-8")

            corpo = await req.body()
            # Nao repasso o Authorization: o ComfyUI nao sabe o que fazer com
            # ele, e segredo nao viaja para onde nao serve.
            cabecalhos = {k: v for k, v in req.headers.items()
                          if k.lower() not in ("authorization", "host",
                                               "content-length")}
            r = await cliente.request(
                req.method, "/" + caminho, content=corpo,
                headers=cabecalhos, params=dict(req.query_params))
            return Response(
                content=r.content, status_code=r.status_code,
                media_type=r.headers.get("content-type"))

        return api


# ----------------------------------------------------------------------
# COMO LIGAR, NA ORDEM
# ----------------------------------------------------------------------
#
#   1) Subir o seu GGUF sem censura para o Volume (uma vez so, 4,4 GB):
#
#        python -m modal volume put bigode-comfy-modelos ^
#          "C:\Bigode-Modelos\qwen-image-2.1-UC-Q4_K_M.gguf" ^
#          unet/qwen-image-2.1-UC-Q4_K_M.gguf
#
#   2) Publicar. A primeira vez demora: clona o ComfyUI, instala o torch e
#      baixa 9 GB de VAE + leitor de prompt pela banda da Modal.
#
#        python -m modal deploy modal_comfy.py
#
#   3) O endereco sai no fim do deploy, terminando em .modal.run. A senha e
#      a MESMA do bigode-motor (segredo bigode-token).
#
#   4) Apontar a Pipi para ele. O pipi_local_gguf.py le COMFY_URL:
#
#        $env:COMFY_URL = "https://<o-endereco>.modal.run"
#
#      Para valer sempre, e nao so naquela janela, grave em config.json
#      em vez da variavel de ambiente.
#
# O QUE ESTE ARQUIVO NAO FAZ
#   Nao mexe no imagens.py nem no pipi_local_gguf.py. Os dois tem
#   "http://127.0.0.1:8188" como padrao e leem COMFY_URL quando existe --
#   entao apontar para a nuvem e configuracao, nao alteracao de codigo.
#   O imagens.py tem a URL FIXA em COMFY (linha 62), sem ler variavel: esse
#   arquivo precisa de um ajuste de uma linha, que eu faco quando o Fred
#   confirmar que o modal_comfy subiu.
