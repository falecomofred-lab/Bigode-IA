# Venure.com.br - Tecnologia
# ======================================================================
#  LIGAR O REDATOR DO SOUL NA MODAL                        01/12/2026
# ======================================================================
#
#  O QUE ISTO FAZ
#      Publica na Modal o perfil `redator` (Qwen3 32B, placa L40S) e
#      grava o endereco dele no config.json, debaixo de
#      modal.perfis.redator.
#
#      A partir dai o Projeto Soul escreve com esse motor. A conversa do
#      dia a dia do Bigode NAO muda: continua no perfil `conversa`, na
#      L4 barata. Sao dois apps separados na Modal.
#
#  POR QUE UM MOTOR SO PARA O SOUL
#      O redator do Soul estava usando o perfil `conversa`, que e o
#      Qwen2.5-CODER -- um modelo de codigo escrevendo farmacologia e
#      direito em portugues. Essa e a causa de raiz do texto com "cara
#      de IA" e do redator que inventa. Nenhum ajuste de prompt alcanca
#      isso: o limite e do modelo.
#
#  O QUE CUSTA
#      L40S e cobrada por segundo LIGADA, nao por palavra escrita. O app
#      se desliga sozinho depois de 5 minutos sem pedido. Um artigo do
#      Soul deve custar entre US$ 0,15 e US$ 0,30.
#
#      O Volume guarda ~20 GB, e isso e cobrado por mes mesmo com o app
#      parado. Se voce decidir parar de usar o redator:
#          python -m modal app stop bigode-redator --yes
#          python -m modal volume delete bigode-modelos-redator
#
#  QUANTO DEMORA A PRIMEIRA VEZ
#      O download dos 19,76 GB acontece na CONSTRUCAO, com voce olhando
#      -- de proposito, para o primeiro artigo nao esperar a rede com a
#      placa ja ligada e contando. Conte de 10 a 20 minutos. Nas vezes
#      seguintes o deploy e rapido, porque o Volume ja tem o arquivo.
#
#  SE DER ERRADO
#      Nada se perde. O config.json so e alterado no fim, depois do
#      deploy dar certo. E o Soul tem queda em cascata: redator ->
#      Hugging Face -> motor local. Motor novo que nao responde nao
#      deixa voce sem artigo.
# ======================================================================

$ErrorActionPreference = "Stop"
$pasta = "C:\projetos\Bigode 2\Cerebro"
Set-Location $pasta

Write-Host ""
Write-Host "=== 1 de 3 · publicando o redator na Modal ===" -ForegroundColor Cyan
Write-Host "    Qwen3 32B · 19,76 GB · placa L40S" -ForegroundColor DarkGray
Write-Host "    A primeira vez baixa o modelo. De 10 a 20 minutos." -ForegroundColor DarkGray
Write-Host ""

# O perfil TEM de viajar como variavel de ambiente para o deploy, e o
# modal_motor.py o grava dentro da imagem. Ver o comentario de 21/09
# naquele arquivo: sem gravar na imagem, o app chamado `bigode-redator`
# baixava o Qwen de 7B -- sem erro, sem aviso, com o nome errado.
$env:BIGODE_PERFIL = "redator"
python -m modal deploy modal_motor.py

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "O deploy falhou. O config.json NAO foi alterado." -ForegroundColor Red
    Write-Host "O Soul continua funcionando como antes." -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "=== 2 de 3 · conferindo se o motor responde ===" -ForegroundColor Cyan
Write-Host "    Arranque frio de 20 GB: pode levar alguns minutos." -ForegroundColor DarkGray
Write-Host ""

# O endereco segue o padrao da Modal: <conta>--<app>-<funcao>.modal.run
# O nome da conta e lido do endereco que ja funciona, para nao depender
# de eu adivinhar o seu usuario.
# O codigo Python vai num here-string do PowerShell (@' ... '@) e e
# entregue pelo cano. PowerShell nao tem heredoc de shell: escrever
# `python - <<'FIM'` aqui daria erro de sintaxe no proprio script.
# As aspas simples do @' '@ impedem o PowerShell de expandir $variavel
# dentro do Python -- que e exatamente o que se quer.
$codigoPython = @'
import json, re, sys, time, urllib.error, urllib.request
from pathlib import Path

cfg_caminho = Path("config.json")
cfg = json.loads(cfg_caminho.read_text(encoding="utf-8"))
modal = cfg.get("modal") or {}

# A conta sai do endereco do perfil que ja esta no ar.
atual = str(modal.get("url") or "")
achado = re.match(r"https://([^-]+(?:-[^-]+)*?)--bigode-", atual)
if not achado:
    print("Nao consegui ler o nome da conta Modal do endereco atual.")
    print("Endereco lido:", atual or "(vazio)")
    sys.exit(2)
conta = achado.group(1)

base = "https://%s--bigode-redator-servidor.modal.run" % conta
token = str(modal.get("token") or "").strip()

# O segredo bigode-token e o MESMO dos outros perfis: o modal_motor.py
# pede `modal.Secret.from_name("bigode-token")` em todos eles. Por isso
# aqui ele e reaproveitado, e nao pedido de novo a voce.
if not token:
    print("O config.json nao tem o token da Modal. Rode o LIGAR_MODAL.bat primeiro.")
    sys.exit(2)

print("Endereco:", base)
pedido = urllib.request.Request(base + "/health",
                                headers={"Authorization": "Bearer " + token})

vivo, motivo = False, "sem resposta"
for tentativa in range(1, 31):          # 30 x 20 s = ate 10 minutos
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            if r.status == 200:
                vivo = True
                break
            motivo = "HTTP %s" % r.status
    except urllib.error.HTTPError as e:
        # 503 e o container ainda subindo, nao app inexistente.
        motivo = "HTTP %s" % e.code
    except Exception as e:
        motivo = str(e)[:80]
    print("   ainda subindo (%s) ... tentativa %d de 30" % (motivo, tentativa))
    time.sleep(20)

if not vivo:
    print()
    print("O motor nao respondeu em 10 minutos (%s)." % motivo)
    print("O config.json NAO foi alterado; o Soul continua como antes.")
    print("Veja o log em: https://modal.com/apps")
    sys.exit(3)

print()
print("=== 3 de 3 . gravando o endereco no config.json ===")

# Backup antes de escrever. Barato, e um config.json corrompido para o
# Bigode inteiro.
copia = cfg_caminho.with_suffix(".json.antes-do-redator")
copia.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")

perfis = dict(modal.get("perfis") or {})
perfis["redator"] = {
    "url": base + "/v1/chat/completions",
    "health_url": base + "/health",
    "token": token,
}
modal["perfis"] = perfis
cfg["modal"] = modal
cfg_caminho.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")

print("Gravado em modal.perfis.redator")
print("Backup do config anterior:", copia.name)
print()
print("O perfil ATIVO da conversa continua:", modal.get("perfil") or "(nao definido)")
print("O Soul usa o redator automaticamente; o chat nao muda.")
'@

$codigoPython | python -

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "O motor foi publicado, mas o config.json nao foi atualizado." -ForegroundColor Yellow
    Write-Host "O Soul continua escrevendo com o motor antigo." -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "=== pronto ===" -ForegroundColor Green
Write-Host "Agora reinicie o Bigode para ele reler o config:" -ForegroundColor Cyan
Write-Host '    cd "C:\projetos\Bigode 2\Cerebro"' -ForegroundColor White
Write-Host "    .\bigodeepipi.bat" -ForegroundColor White
Write-Host ""
