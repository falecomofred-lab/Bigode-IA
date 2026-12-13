"""CONFERIR AS URLS DA BASE JURÍDICA DO PROJETO SOUL
Venure · venure.com.br

Ver o cabeçalho do CONFERIR_FONTES_JURIDICAS.bat.

UMA DISTINÇÃO QUE IMPORTA

    404 prova que o endereço não existe. 401, 403, 503 e timeout NÃO
    provam nada: sites de governo bloqueiam cliente que não é navegador e
    caem sob carga. Este script separa as duas coisas, em vez de pintar
    tudo de vermelho.

    Foi essa distinção que evitou um erro meu: as URLs da ANVISA que eu
    havia escrito davam 404 de verdade (e foram trocadas), enquanto a
    notícia de 2026 responde 401 a este script e abre normalmente no
    navegador. Tratar as duas igual teria me feito remover uma fonte boa.
"""

import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
RELATORIO = BASE / "ultima_saida_fontes.txt"
sys.path.insert(0, str(BASE))

NAVEGADOR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/pdf,*/*",
}

_linhas = []


def diz(t=""):
    print(t)
    _linhas.append(t)


def main():
    diz()
    diz("=" * 70)
    diz("  BASE JURIDICA DO PROJETO SOUL — CONFERENCIA DE LINKS")
    diz("=" * 70)

    try:
        import soul_wordpress
    except Exception as e:
        diz()
        diz("  Nao consegui importar o soul_wordpress: %s" % e)
        return 1

    fontes = getattr(soul_wordpress, "FONTES_JURIDICAS", None)
    if not fontes:
        diz()
        diz("  O soul_wordpress.py nao tem FONTES_JURIDICAS.")
        diz("  A expansao dos 4 pilares nao foi aplicada neste arquivo.")
        return 1

    diz()
    diz("  %d fontes na base." % len(fontes))
    diz()

    mortas, duvidosas, vivas = [], [], []

    for f in fontes:
        url = str(f.get("url") or "")
        rotulo = str(f.get("titulo") or "")[:58]
        try:
            req = urllib.request.Request(url, headers=NAVEGADOR)
            with urllib.request.urlopen(req, timeout=25) as r:
                diz("  [ok ] %s" % rotulo)
                diz("        HTTP %s  %s" % (r.status, url[:84]))
                vivas.append(url)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                diz("  [X  ] %s" % rotulo)
                diz("        HTTP 404 — ENDERECO NAO EXISTE: %s" % url[:84])
                mortas.append((rotulo, url))
            else:
                diz("  [ ?  ] %s" % rotulo)
                diz("        HTTP %s — pode ser bloqueio de robo. ABRA NO "
                    "NAVEGADOR: %s" % (e.code, url[:70]))
                duvidosas.append((rotulo, url))
        except Exception as e:
            diz("  [ ?  ] %s" % rotulo)
            diz("        %s — servidor lento ou fora do ar, nao conclusivo"
                % type(e).__name__)
            duvidosas.append((rotulo, url))
        diz()

    diz("=" * 70)
    diz("  vivas: %d    duvidosas: %d    MORTAS: %d"
        % (len(vivas), len(duvidosas), len(mortas)))
    if mortas:
        diz()
        diz("  CORRIJA ANTES DE PUBLICAR. Citacao com link morto faz o")
        diz("  leitor duvidar do artigo inteiro:")
        for rotulo, url in mortas:
            diz("    - %s" % rotulo)
            diz("      %s" % url)
    elif duvidosas:
        diz()
        diz("  Nenhum link morto. As duvidosas provavelmente so recusam")
        diz("  cliente que nao e navegador — confira clicando, por garantia.")
    else:
        diz()
        diz("  Todos os links responderam. Base juridica saudavel.")
    diz("=" * 70)
    diz()
    return 2 if mortas else 0


if __name__ == "__main__":
    codigo = 1
    try:
        codigo = main()
    except Exception as e:
        diz()
        diz("  O conferidor quebrou: %s: %s" % (type(e).__name__, e))
        diz("  Isso e erro meu, nao problema da sua base.")
    finally:
        try:
            RELATORIO.write_text("\n".join(_linhas), encoding="utf-8")
            print("  (tambem gravado em %s)" % RELATORIO.name)
        except Exception:
            pass
    sys.exit(codigo)
