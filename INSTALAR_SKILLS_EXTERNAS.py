# Venure.com.br - Tecnologia
"""TRAZ SKILLS DE REPOSITORIO PUBLICO PARA A PASTA habilidades/
Venure . venure.com.br . 02/12/2026

O QUE ISTO FAZ

    Baixa as skills de repositorios publicos no formato Agent Skills
    (uma pasta por skill, com SKILL.md dentro) e grava cada uma em
    Cerebro/habilidades/. O habilidades.py ja aceita SKILL.md desde
    29/09, entao nao precisa de adaptador nenhum: a pasta cai lá e a
    skill aparece na tela do Bigode.

    Hoje traz dois conjuntos, os dois com licenca MIT (conferida em
    02/12 no arquivo LICENSE de cada repositorio):

      greensock/gsap-skills      8 skills de animacao GSAP
      emilkowalski/skills       15 skills de design de interface e
                                 animacao, do Emil Kowalski (Vercel,
                                 Linear)

POR QUE UM SCRIPT, E NAO EU COPIANDO OS ARQUIVOS NA MAO

    Skill de terceiro muda. Com o script, atualizar e rodar de novo:
    cada pasta e reescrita a partir do repositorio. Copia feita a mao
    envelhece em silencio, e ninguem lembra de qual commit ela veio --
    por isso cada skill leva um FONTE.md dizendo de onde veio, quando,
    e sob que licenca.

O QUE ELE NAO FAZ

    Nao mexe nas suas skills proprias. Ele escreve SO nas pastas que
    estao na lista abaixo, e nenhum nome dessa lista colide com as 26
    habilidades que voce ja tem (conferido em 02/12).

    Nao usa git nem pip. Baixa pelo raw.githubusercontent.com com a
    biblioteca padrao, porque o Bigode roda no Python portatil, onde
    nem git nem requests estao garantidos.

COMO RODAR

    python INSTALAR_SKILLS_EXTERNAS.py
    python INSTALAR_SKILLS_EXTERNAS.py --conferir    (so lista, nao grava)
"""
from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
DESTINO = BASE / "habilidades"
CRU = "https://raw.githubusercontent.com/%s/%s/%s"

# Cada conjunto: (repo, ramo, licenca, pasta_das_skills, {skill: [arquivos]})
#
# A lista de arquivos e EXPLICITA de proposito. Varrer o repositorio
# exigiria a API do GitHub, que tem limite por hora sem token; e um
# token para ler repositorio publico e credencial guardada sem motivo.
# A lista foi tirada da arvore dos dois repositorios em 02/12/2026.
CONJUNTOS = [
    {
        "repo": "greensock/gsap-skills",
        "ramo": "main",
        "licenca": "MIT (c) 2026 GreenSock",
        "raiz": "skills",
        "skills": {
            "gsap-core": ["SKILL.md"],
            "gsap-frameworks": ["SKILL.md"],
            "gsap-performance": ["SKILL.md"],
            "gsap-plugins": ["SKILL.md"],
            "gsap-react": ["SKILL.md"],
            "gsap-scrolltrigger": ["SKILL.md"],
            "gsap-timeline": ["SKILL.md"],
            "gsap-utils": ["SKILL.md"],
        },
    },
    {
        "repo": "emilkowalski/skills",
        "ramo": "main",
        "licenca": "MIT (c) Emil Kowalski",
        "raiz": "skills",
        "skills": {
            "animate": ["SKILL.md", "RECIPES.md"],
            "animate-expo": ["SKILL.md", "RECIPES.md"],
            "animation-performance": ["SKILL.md"],
            "animation-vocabulary": ["SKILL.md"],
            "apple-design": ["SKILL.md"],
            "ask-sonner": ["SKILL.md", "API.md"],
            "break-ui": ["SKILL.md", "CATALOG.md"],
            "emil-design-eng": ["SKILL.md"],
            "find-animation-opportunities": ["SKILL.md"],
            "improve-animations": ["SKILL.md", "AUDIT.md", "PLAN-TEMPLATE.md"],
            "mobile-native": ["SKILL.md"],
            "pick-ui-library": ["SKILL.md"],
            "prototype": ["SKILL.md", "PICKER.md"],
            "review-animations": ["SKILL.md", "STANDARDS.md"],
            "write-swift": ["SKILL.md"],
        },
    },
]


def baixar(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(
        url, headers={"User-Agent": "BigodeIA/1.0 (venure.com.br)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def nomes_ja_usados() -> set[str]:
    if not DESTINO.exists():
        return set()
    return {p.name for p in DESTINO.iterdir() if p.is_dir()}


def instalar(conferir: bool = False) -> int:
    # Quais pastas eu vou escrever, e quais ja existem por outro motivo.
    minhas = {s for c in CONJUNTOS for s in c["skills"]}
    existentes = nomes_ja_usados()

    # TRAVA DE SEGURANCA: se um nome da lista bater com uma habilidade
    # que NAO foi instalada por este script, eu paro em vez de sobrescrever
    # trabalho seu. A marca e o FONTE.md que o script mesmo deixa.
    conflitos = []
    for nome in sorted(minhas & existentes):
        if not (DESTINO / nome / "FONTE.md").exists():
            conflitos.append(nome)
    if conflitos:
        print("PAREI. Estas pastas de habilidades ja existem e NAO foram")
        print("instaladas por este script -- nao vou sobrescrever:")
        for n in conflitos:
            print("   -", n)
        print("Renomeie a sua, ou tire o nome da lista no topo do script.")
        return 1

    print("Destino: %s" % DESTINO)
    print("Skills na lista: %d\n" % len(minhas))
    if conferir:
        for c in CONJUNTOS:
            print("%s  (%s)" % (c["repo"], c["licenca"]))
            for s, arqs in c["skills"].items():
                marca = "atualiza" if s in existentes else "nova"
                print("   %-32s %-9s %s" % (s, marca, ", ".join(arqs)))
        print("\nNada foi gravado (--conferir).")
        return 0

    DESTINO.mkdir(parents=True, exist_ok=True)
    ok = falhas = 0
    for c in CONJUNTOS:
        print("== %s ==" % c["repo"])
        for skill, arquivos in c["skills"].items():
            pasta = DESTINO / skill
            baixados: dict[str, bytes] = {}
            erro = ""
            for arq in arquivos:
                url = CRU % (c["repo"], c["ramo"], "%s/%s/%s" % (c["raiz"], skill, arq))
                try:
                    baixados[arq] = baixar(url)
                except urllib.error.HTTPError as e:
                    erro = "HTTP %s em %s" % (e.code, arq)
                    break
                except Exception as e:
                    erro = "%s em %s" % (str(e)[:50], arq)
                    break
            # GRAVA SO SE BAIXOU TUDO. Gravar pela metade deixaria uma
            # skill que cita RECIPES.md inexistente -- pior que nao ter.
            if erro or not baixados:
                print("   FALHOU  %-32s %s" % (skill, erro or "nada baixado"))
                falhas += 1
                continue
            pasta.mkdir(parents=True, exist_ok=True)
            for arq, dados in baixados.items():
                (pasta / arq).write_bytes(dados)
            (pasta / "FONTE.md").write_text(
                "# Procedencia desta habilidade\n\n"
                "- Repositorio: https://github.com/%s (ramo %s)\n"
                "- Licenca: %s\n"
                "- Trazida em: 02/12/2026 por INSTALAR_SKILLS_EXTENAS.py\n"
                "- Arquivos: %s\n\n"
                "Nao edite os .md desta pasta: rodar o instalador de novo\n"
                "sobrescreve tudo. Para mudar o comportamento, crie uma\n"
                "habilidade sua ao lado e cite esta.\n"
                % (c["repo"], c["ramo"], c["licenca"], ", ".join(sorted(baixados))),
                encoding="utf-8")
            tam = sum(len(v) for v in baixados.values())
            print("   ok      %-32s %6.1f KB  %s"
                  % (skill, tam / 1024, ", ".join(sorted(baixados))))
            ok += 1
        print()

    print("Instaladas: %d | falhas: %d" % (ok, falhas))
    if ok:
        print("\nConfira na tela do Bigode, em Habilidades. Para a Pipi IA\n"
              "nada precisa ser copiado: ela le esta mesma pasta.")
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(instalar(conferir="--conferir" in sys.argv))
