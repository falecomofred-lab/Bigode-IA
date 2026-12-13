"""CONFERIR O COMFYUI DA MODAL
Venure · venure.com.br

POR QUE ISTO E UM ARQUIVO, E NAO UM BLOCO PARA COLAR     (04/10/2026)

    Quatro vezes nesta sessao o Fred colou a saida do terminal de volta no
    terminal. Nao e distracao dele: um bloco de 10 linhas no console do
    PowerShell, com `try`/`catch` e `if`/`else`, cola errado por natureza --
    cada linha vira comando independente, o `else` perde o `if`, e o console
    cospe 40 erros falsos que escondem o resultado verdadeiro.

    Arquivo resolve: dois cliques, nada para colar, e a saida tambem vai
    para `ultima_saida.txt` -- porque pedir para ele "copiar o que apareceu"
    e pedir para ele colar de novo no lugar errado.

O QUE ESTE SCRIPT CONFERE

    1. Se o ComfyUI na Modal responde COM a senha.       (tem de dar 200)
    2. Se ele RECUSA sem a senha.                        (tem de dar 401)

    O item 2 e o que importa mais. O ComfyUI nao tem autenticacao nenhuma:
    publicado cru num endereco .modal.run, qualquer pessoa gera imagem na
    placa e no cartao do Fred. Se este teste der 200, o proxy esta aberto e
    o endereco tem de sair do ar na hora.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
RELATORIO = BASE / "ultima_saida.txt"

_linhas = []


def diz(texto=""):
    print(texto)
    _linhas.append(texto)


def _pedir(url, token=None, limite=300):
    """Devolve (codigo_http, corpo, segundos). Nunca estoura.

    LE O CORPO INTEIRO, NAO 400 BYTES                        (04/10/2026)
        A versao anterior cortava em 400 bytes. Quando o modal_comfy passou
        a devolver 503 com o motivo da falha E as ultimas linhas do log do
        ComfyUI, o corte jogava fora exatamente a parte util. Diagnostico
        truncado nao e diagnostico.
    """
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=limite) as r:
            return (r.status, r.read(20000).decode("utf-8", "replace"),
                    time.time() - t0)
    except urllib.error.HTTPError as e:
        # 401 e 503 chegam aqui. Sao resultados validos, nao falha do teste.
        corpo = ""
        try:
            corpo = e.read(20000).decode("utf-8", "replace")
        except Exception:
            pass
        return e.code, corpo, time.time() - t0
    except Exception as e:
        return None, "%s: %s" % (type(e).__name__, str(e)[:300]), time.time() - t0


def main():
    diz()
    diz("=" * 68)
    diz("  CONFERIR O COMFYUI DA MODAL")
    diz("=" * 68)
    diz()

    # ── de onde vem o endereco e a senha ──────────────────────────────
    cfg = BASE / "config.json"
    if not cfg.is_file():
        diz("  NAO ACHEI o config.json em:")
        diz("    %s" % cfg)
        return 1
    try:
        with open(cfg, "r", encoding="utf-8") as f:
            dados = json.load(f)
    except Exception as e:
        diz("  O config.json nao abriu: %s" % e)
        return 1

    bloco = dados.get("comfy") or {}
    url = str(bloco.get("url") or "").strip().rstrip("/")
    token = str(bloco.get("token") or "").strip()

    if not url:
        diz("  O config.json nao tem comfy.url.")
        diz("  Rode `python -m modal deploy modal_comfy.py` e me mande o")
        diz("  endereco que ele imprimir.")
        return 1
    diz("  endereco : %s" % url)
    # Nunca imprimo a senha. So digo se ela existe e o tamanho.
    diz("  senha    : %s" % ("%d caracteres" % len(token) if token
                             else "AUSENTE em config.json -> comfy.token"))
    if not token:
        diz()
        diz("  Sem senha nao da para testar o caminho autorizado.")
        return 1

    alvo = url + "/system_stats"

    # ── TESTE 1: com senha ────────────────────────────────────────────
    diz()
    diz("  TESTE 1  com senha")
    diz("  " + "-" * 64)
    diz("  A primeira chamada acorda a L4 e carrega 13 GB de modelo.")
    diz("  Isso leva de 2 a 4 minutos. Nao feche a janela.")
    diz()
    cod, corpo, seg = _pedir(alvo, token=token, limite=420)
    if cod == 200:
        diz("  [ok] HTTP 200 em %.0f s -- ComfyUI no ar" % seg)
    elif cod is None:
        diz("  [x] nao respondeu em %.0f s" % seg)
        diz("      %s" % corpo)
    elif cod == 503:
        # 503 e o canal de diagnostico do modal_comfy: o corpo diz o motivo
        # e traz as ultimas linhas do ComfyUI. Mostro INTEIRO.
        diz("  [x] HTTP 503 em %.0f s -- o container esta de pe, mas o"
            % seg)
        diz("      ComfyUI dentro dele nao subiu. O motivo vem abaixo,")
        diz("      direto do container:")
        diz()
        for linha in corpo.rstrip().splitlines():
            diz("      " + linha)
    elif cod == 303:
        diz("  [x] HTTP 303 em %.0f s" % seg)
        diz()
        diz("      303 e o redirecionamento que a Modal devolve quando o")
        diz("      container FALHOU AO SUBIR -- ela manda para uma pagina de")
        diz("      erro dela. Isso acontecia porque o modal_comfy.py antigo")
        diz("      levantava excecao no @modal.enter(), e minhas mensagens")
        diz("      ficavam presas no log do container.")
        diz()
        diz("      Se voce ainda ve 303, o modal_comfy.py corrigido nao foi")
        diz("      publicado. Rode, nesta ordem:")
        diz("        python -m modal app stop bigode-comfy")
        diz("        python -m modal deploy modal_comfy.py")
        diz("      e rode este conferidor de novo. Agora a falha vem como")
        diz("      503 com o motivo escrito, em vez de 303 mudo.")
    else:
        diz("  [x] HTTP %s em %.0f s" % (cod, seg))
        for linha in corpo.strip().splitlines()[:40]:
            diz("      " + linha)

    # SO O LOG DO COMFYUI CONTA COMO EVIDENCIA                 (04/10/2026)
    #   A versao anterior procurava as pistas no corpo inteiro da resposta.
    #   O corpo do 503 inclui o MEU texto de ajuda, que mencionava
    #   "out of memory" -- entao o conferidor leu a propria dica como
    #   evidencia e acusou falta de memoria num erro que era de versao do
    #   torch. Agora so olho o que vem depois do marcador.
    MARCADOR = "--- ultimas linhas do ComfyUI"
    bruto = corpo or ""
    if MARCADOR in bruto:
        bruto = bruto.split(MARCADOR, 1)[1]
    baixo = bruto.lower()

    if "unsupported type" in baixo or "infer_schema" in baixo:
        diz()
        diz("      >> O torch do container e velho demais para o ComfyUI")
        diz("         atual (o comfy_kitchen usa anotacao que ele nao")
        diz("         entende). Isso era um pino meu no modal_comfy.py, ja")
        diz("         removido. Publique de novo:")
        diz("           python -m modal app stop bigode-comfy --yes")
        diz("           python -m modal deploy modal_comfy.py")
    if "volume" in baixo and "gguf" in baixo:
        diz()
        diz("      >> O modelo sem censura nao chegou no Volume. Rode:")
        diz("         python -m modal volume put bigode-comfy-modelos \\")
        diz("           \"C:\\Bigode-Modelos\\qwen-image-2.1-UC-Q4_K_M.gguf\" \\")
        diz("           unet/qwen-image-2.1-UC-Q4_K_M.gguf")
    if "out of memory" in baixo:
        diz()
        diz("      >> A L4 de 24 GB nao deu conta. Antes do deploy, rode:")
        diz("         $env:BIGODE_COMFY_GPU = \"L40S\"")
    if "no module named" in baixo and "gguf" in baixo:
        diz()
        diz("      >> O no ComfyUI-GGUF nao achou o pacote `gguf`. Isso e")
        diz("         erro meu na construcao da imagem -- me avise.")

    # ── TESTE 2: sem senha. ESTE e o que importa ──────────────────────
    diz()
    diz("  TESTE 2  SEM senha  (a trava)")
    diz("  " + "-" * 64)
    cod2, corpo2, seg2 = _pedir(alvo, token=None, limite=90)
    if cod2 == 401:
        diz("  [ok] HTTP 401 -- recusou, como devia")
    elif cod2 == 200:
        diz("  [PERIGO] HTTP 200 SEM SENHA.")
        diz("           O endereco esta aberto na internet. Qualquer pessoa")
        diz("           que o descobrir gera imagem na sua placa e no seu")
        diz("           cartao. Derrube agora:")
        diz("             python -m modal app stop bigode-comfy")
        diz("           e me avise: e bug meu no proxy.")
    elif cod2 is None:
        diz("  [?] nao respondeu: %s" % corpo2)
    else:
        diz("  [?] HTTP %s -- esperava 401. Corpo: %s"
            % (cod2, corpo2.strip()[:200]))

    # ── veredito ──────────────────────────────────────────────────────
    diz()
    diz("=" * 68)
    if cod == 200 and cod2 == 401:
        diz("  TUDO CERTO. ComfyUI no ar e trancado.")
        diz("  Proximo passo: Blender aberto e, no chat do Bigode,")
        diz("  \"Prepara a peca para impressao 3D\".")
    elif cod2 == 200:
        diz("  PARE. O endereco esta sem senha.")
    else:
        diz("  AINDA NAO. Veja o TESTE 1 acima.")
    diz("=" * 68)
    diz()
    return 0


if __name__ == "__main__":
    codigo = 1
    try:
        codigo = main()
    except Exception as e:
        diz()
        diz("  O proprio conferidor quebrou: %s: %s" % (type(e).__name__, e))
        diz("  Isso e erro meu, nao configuracao sua.")
    finally:
        # Gravar SEMPRE, inclusive quando quebra -- um conferidor que
        # quebra calado e pior que nenhum.
        try:
            RELATORIO.write_text("\n".join(_linhas), encoding="utf-8")
            print("  (tambem gravado em %s)" % RELATORIO.name)
        except Exception:
            pass
    sys.exit(codigo)
