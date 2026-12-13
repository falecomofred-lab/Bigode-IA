# INSTALAR AS 5 EXTENSOES GRATUITAS NO CLAUDE CODE + ANYDOC NO BIGODE   (30/09/2026)
#
#   Rode no PowerShell, dentro da pasta Cerebro:
#       powershell -ExecutionPolicy Bypass -File .\INSTALAR_EXTENSOES_CLAUDE.ps1
#
#   Parte A (este script): o que se instala pelo terminal.
#   Parte B (no fim, impresso na tela): os comandos /plugin que voce cola
#   DENTRO do Claude Code.
#
#   Requisito: Node.js 22+ (winget install OpenJS.NodeJS.LTS) e git.

$ErrorActionPreference = "Continue"

Write-Host "`n== Conferindo Node e git ==" -ForegroundColor Cyan
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { Write-Host "Node nao encontrado. Rode: winget install OpenJS.NodeJS.LTS  (e abra outro PowerShell)" -ForegroundColor Red; exit 1 }
node -v

Write-Host "`n== Find Skills (vercel-labs/skills) -- global ==" -ForegroundColor Cyan
npx -y skills add vercel-labs/skills --skill find-skills -g -y

Write-Host "`n== AnyDoc: skill de converter documentos (firecrawl/anydoc) -- global ==" -ForegroundColor Cyan
npx -y skills add firecrawl/anydoc -g -y

Write-Host "`n== AnyDoc no Python do Bigode (leitura de PDF/Word/Excel/PPT nas Tarefas) ==" -ForegroundColor Cyan
$py = Join-Path $env:LOCALAPPDATA "Bigode\python\python.exe"
if (-not (Test-Path $py)) { $py = Join-Path $PSScriptRoot "python\python.exe" }
if (Test-Path $py) {
  & $py -m pip install --upgrade firecrawl-anydoc
  & $py -c "import anydoc; print('anydoc ok', anydoc.version() if callable(getattr(anydoc,'version',None)) else '')"
} else {
  Write-Host "Nao achei o Python do Bigode. Instale depois com: <python do Bigode> -m pip install firecrawl-anydoc" -ForegroundColor Yellow
}

Write-Host "`n== Claude Mem: manter a memoria SO no seu PC ==" -ForegroundColor Cyan
# Sem isto o claude-mem oferece o servico hospedado (cmem.ai). Com false, fica local.
[Environment]::SetEnvironmentVariable("CLAUDE_MEM_ONLINE_OPTIN", "false", "User")
Write-Host "CLAUDE_MEM_ONLINE_OPTIN=false gravado (vale para novos terminais)."

Write-Host @"

==================================================================
 PARTE B -- cole estes comandos DENTRO do Claude Code, um por vez:
==================================================================

  # 1. Claude Mem (memoria entre sessoes)
  /plugin marketplace add thedotmack/claude-mem
  /plugin install claude-mem

  # 2. Claude Code Setup (oficial Anthropic: analisa o projeto e recomenda)
  /plugin install claude-code-setup@claude-plugins-official
  #    se disser que o marketplace nao existe:
  #    /plugin marketplace add anthropics/claude-plugins-official

  # 3. Agent Skills (Addy Osmani, 25 skills de engenharia)
  /plugin marketplace add addyosmani/agent-skills
  /plugin install agent-skills@addy-agent-skills

  Depois feche e abra o Claude Code. Para testar:
    "recommend automations for this project"   (Claude Code Setup)
    "find a skill for excel reports"            (Find Skills)
    "convert contrato.pdf to markdown"          (AnyDoc)
==================================================================
"@ -ForegroundColor Green
