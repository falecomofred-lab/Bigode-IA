[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "`n=== VENURE · ATUALIZAÇÃO DA INTERFACE DO BIGODE IA ===" -ForegroundColor Green

$candidatos = @(
    (Join-Path $PSScriptRoot "web\index.html"),
    (Join-Path $PSScriptRoot "index.html"),
    ".\web\index.html",
    ".\index.html",
    "G:\Meu Drive\projetos\Bigode 2\Cerebro\web\index.html"
)

$alvo = $null
foreach ($c in $candidatos) {
    if (Test-Path $c) {
        $alvo = (Resolve-Path $c).Path
        break
    }
}

if (-not $alvo) {
    Write-Host "[ERRO] index.html não encontrado na pasta atual." -ForegroundColor Red
    exit 1
}

Write-Host "[1/4] Alvo identificado: $alvo" -ForegroundColor Cyan
$bkp = "$alvo.bak_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
Copy-Item $alvo $bkp -Force
Write-Host "[2/4] Backup criado: $bkp" -ForegroundColor DarkGray

$conteudo = [System.IO.File]::ReadAllText($alvo, [System.Text.Encoding]::UTF8)

# 1. CSS Liquid Glass
$novoCSS = @"
/* ═══════════════════════════════════════════════════════════════════
   VENURE LIQUID GLASS — STATUS BAR, CHIPS E SELETOR DE IAS
   ═══════════════════════════════════════════════════════════════════ */
.ajuda-rapida {
  display: flex !important;
  align-items: center !important;
  gap: 10px !important;
  max-width: 760px !important;
  margin: 0 auto 10px !important;
  padding: 6px 16px !important;
  background: var(--vidro) !important;
  backdrop-filter: var(--desfoque) !important;
  -webkit-backdrop-filter: var(--desfoque) !important;
  border: 1px solid var(--vidro-borda) !important;
  border-radius: 20px !important;
  box-shadow: inset 0 1px 0 var(--vidro-luz), 0 4px 16px rgba(0,0,0,0.35) !important;
  font-size: 13px !important;
}

.ajuda-rapida .status-led {
  width: 8px !important;
  height: 8px !important;
  border-radius: 50% !important;
  background: var(--ok) !important;
  box-shadow: 0 0 10px var(--ok), 0 0 2px #fff !important;
  flex-shrink: 0 !important;
  transition: all 0.3s ease !important;
}

.ajuda-rapida.carregando .status-led {
  background: var(--alerta) !important;
  box-shadow: 0 0 10px var(--alerta) !important;
  animation: venure-respira 1.8s infinite ease-in-out !important;
}

.ajuda-rapida.desligado .status-led {
  background: var(--mudo) !important;
  box-shadow: none !important;
}

.ajuda-rapida strong {
  color: var(--txt) !important;
  font-weight: 500 !important;
  letter-spacing: -0.01em !important;
}

.ajuda-rapida .estado-rapido {
  margin-left: auto !important;
  padding: 2px 10px !important;
  border-radius: 12px !important;
  background: rgba(157, 192, 139, 0.12) !important;
  border: 1px solid rgba(157, 192, 139, 0.25) !important;
  color: var(--neon) !important;
  font-size: 11px !important;
  font-weight: 600 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
}

.ctx {
  max-width: 760px !important;
  margin: 0 auto 12px !important;
  display: flex !important;
  gap: 8px !important;
  flex-wrap: wrap !important;
  align-items: center !important;
}

.tag.interruptor {
  display: inline-flex !important;
  align-items: center !important;
  gap: 7px !important;
  height: 28px !important;
  padding: 0 12px !important;
  background: rgba(22, 26, 35, 0.65) !important;
  backdrop-filter: blur(12px) !important;
  -webkit-backdrop-filter: blur(12px) !important;
  border: 1px solid rgba(255, 255, 255, 0.08) !important;
  border-radius: 14px !important;
  font-family: inherit !important;
  font-size: 12px !important;
  font-weight: 500 !important;
  color: var(--txt) !important;
  cursor: pointer !important;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 2px 6px rgba(0,0,0,0.25) !important;
}

.tag.interruptor:hover {
  background: rgba(29, 34, 44, 0.85) !important;
  border-color: rgba(157, 192, 139, 0.35) !important;
  transform: translateY(-1px) !important;
  box-shadow: 0 4px 12px rgba(0,0,0,0.4) !important;
}

.tag.interruptor .luz {
  width: 6px !important;
  height: 6px !important;
  border-radius: 50% !important;
  background: var(--neon) !important;
  box-shadow: 0 0 6px var(--neon) !important;
  flex-shrink: 0 !important;
  transition: all 0.2s ease !important;
}

.tag.interruptor.off {
  color: var(--mudo) !important;
  background: rgba(17, 20, 27, 0.4) !important;
  border-color: rgba(255, 255, 255, 0.04) !important;
  box-shadow: none !important;
}

.tag.interruptor.off .luz {
  background: var(--fraco) !important;
  box-shadow: none !important;
}

.tag.interruptor svg {
  width: 14px !important;
  height: 14px !important;
  opacity: 0.85 !important;
  display: block !important;
}

.seletor-ambiente-ia {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
}

.bt-aba-ia {
  flex: 1;
  padding: 10px 14px;
  background: var(--sup);
  border: 1px solid var(--linha);
  border-radius: 12px;
  color: var(--txt2);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.bt-aba-ia:hover {
  background: var(--sup2);
  color: var(--txt);
  border-color: var(--linha2);
}

.bt-aba-ia.ativo {
  background: rgba(157, 192, 139, 0.16) !important;
  border-color: var(--ac) !important;
  color: var(--txt) !important;
  box-shadow: 0 0 14px rgba(157, 192, 139, 0.18) !important;
}

.card-ia-moderno {
  background: var(--vidro);
  backdrop-filter: var(--desfoque);
  -webkit-backdrop-filter: var(--desfoque);
  border: 1px solid var(--vidro-borda);
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 12px;
  transition: all 0.2s ease;
  position: relative;
  box-shadow: inset 0 1px 0 var(--vidro-luz), 0 4px 14px rgba(0,0,0,0.25);
}

.card-ia-moderno:hover {
  border-color: rgba(157, 192, 139, 0.35);
  box-shadow: 0 6px 20px rgba(0,0,0,0.35);
  transform: translateY(-1px);
}

.card-ia-moderno.em-uso {
  border-color: var(--neon);
  box-shadow: 0 0 18px rgba(94, 234, 212, 0.18);
}

.card-ia-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.card-ia-badge {
  font-size: 11px;
  font-weight: 700;
  padding: 3px 8px;
  border-radius: 8px;
  background: rgba(94, 234, 212, 0.12);
  color: var(--neon);
  letter-spacing: 0.04em;
}

.card-ia-badge.local {
  background: rgba(157, 192, 139, 0.14);
  color: var(--ac);
}

.card-ia-titulo {
  font-size: 15px;
  font-weight: 600;
  color: var(--txt);
  margin-bottom: 5px;
}

.card-ia-desc {
  font-size: 13px;
  color: var(--txt2);
  line-height: 1.5;
  margin-bottom: 10px;
}

.card-ia-quando {
  font-size: 12px;
  color: var(--mudo);
  background: rgba(0,0,0,0.28);
  border: 1px solid rgba(255,255,255,0.04);
  padding: 7px 12px;
  border-radius: 10px;
  margin-bottom: 12px;
}

.card-ia-rodape {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px solid rgba(255,255,255,0.05);
}

.card-ia-subinfo {
  font-size: 11px;
  color: var(--fraco);
}
"@

if ($conteudo -notmatch "VENURE LIQUID GLASS — STATUS BAR") {
    $conteudo = $conteudo.Replace("</style>", "$novoCSS`n</style>")
}

# 2. HTML: ajuda-rapida
$antigaAjuda = '<div class="ajuda-rapida" id="ajudaRapida"><span>●</span><strong id="ajudaEstado">Preparando o Bigode…</strong><span class="estado-rapido" id="estadoRapido">verificando</span></div>'
$novaAjuda = '<div class="ajuda-rapida pronto" id="ajudaRapida"><span class="status-led"></span><strong id="ajudaEstado">Preparando o Bigode…</strong><span class="estado-rapido" id="estadoRapido">verificando</span></div>'
if ($conteudo.Contains($antigaAjuda)) {
    $conteudo =$conteudo.Replace($antigaAjuda,$novaAjuda)
}

# 3. HTML: painel pn-ajustes
$antigoPainel = '<div class="et">QUAL IA ESTÁ PENSANDO</div>'
$novoPainel = @"
<div class="et">ESCOLHA DA INTELIGÊNCIA ARTIFICIAL</div>
      <div class="expl" style="margin-bottom:12px">
        Selecione a IA ideal para a sua necessidade. Modelos na nuvem respondem instantaneamente sem consumir memória; modelos no notebook funcionam 100% offline.
      </div>
      <div class="seletor-ambiente-ia">
        <button class="bt-aba-ia ativo" id="abaNuvem" type="button" onclick="alternarAbaIA('nuvem')">☁️ Nuvem (Hugging Face / Modal)</button>
        <button class="bt-aba-ia" id="abaLocal" type="button" onclick="alternarAbaIA('local')">💻 Local (Offline no Notebook)</button>
      </div>
"@

if ($conteudo.Contains($antigoPainel) -and -not$conteudo.Contains("seletor-ambiente-ia")) {
    $conteudo =$conteudo.Replace($antigoPainel,$novoPainel)
}

# 4. JS: pintarCtx()
$posPC =$conteudo.IndexOf("function pintarCtx()")
$posVC =$conteudo.IndexOf("async function virarConexao", $posPC)

$novoPintarCtx = @"
function pintarCtx(){
  try{
    CX=await(await fetch('/api/conexoes')).json();
    try{pintarBlender();}catch(e){}
    let h='';
    if(espAtivo)h+='<span class="tag proj" style="border-color:#4B4A7A;color:var(--ac2)">'+
      S(IC.pessoa,12)+esc(espAtivo.nome)+' · '+esc(espAtivo.rigor_rotulo)+
      '<button class="fechar" onclick="usarEsp(null)">'+S(IC.x,11)+'</button></span>';
    if(projetoAtivo)h+='<span class="tag proj">'+S(IC.pasta,12)+esc(projetoAtivo.nome)+
      '<button class="fechar" onclick="soltarProjeto()">'+S(IC.x,11)+'</button></span>';

    const CUSTO={arquivos:1448,navegador:714,github:637,utilidades:554,web:179,terminal:119,blender:320};
    const ICONS={
      arquivos: LOGO.drive,
      github: LOGO.github,
      web: LOGO.web,
      navegador: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#5EEAD4" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>',
      terminal: LOGO.terminal,
      blender: LOGO.blender,
      dados_brasil: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#FBBF24" stroke-width="2"><path d="M12 2L2 12l10 10 10-10L12 2z"/></svg>'
    };
    const todas=Object.entries(CX).filter(([k,v])=>typeof v==='object'&&k!=='claude');
    const PRECISA_TOKEN = {github:1};
    h+=todas.map(([chave,v])=>{
      const ehNav = /navegador|chrome/i.test(v.nome||'');
      const lig   = !!v.ativa;
      const semCred = lig && PRECISA_TOKEN[chave] && !v.tem_token;
      const vivo  = lig && (ehNav ? CHROME_LIGADO : true) && !semCred;
      const custo = CUSTO[chave]||0;
      const icone = ICONS[chave] || LOGO.plug;
      const dica  = semCred
        ? 'Ligada, mas sem credencial — configure o token nas configurações'
        : ehNav && lig && !CHROME_LIGADO
        ? 'Extensão Chrome aguardando aba ativa'
        : (lig ? 'Ligada' : 'Desligada') +
          (custo?' · '+custo+' tokens (~'+Math.round(custo/68)+'s) por mensagem':'') +
          ' · clique para '+(lig?'desligar':'ligar');
      return '<button class="tag interruptor'+(lig?'':' off')+(vivo?'':' apagada')+
        '" title="'+esc(dica)+'" onclick="virarConexao(\''+chave+'\')">'+
        '<span class="luz"></span>'+icone+'<span>'+esc(v.nome)+'</span></button>';
    }).join('');
    $('ctx').innerHTML=h;
  }catch(e){}
}

"@

if ($posPC -ge 0 -and $posVC -gt$posPC) {
    $conteudo =$conteudo.Substring(0, $posPC) +$novoPintarCtx + $conteudo.Substring($posVC)
}

# 5. JS: pintarModelos()
$posPM =$conteudo.IndexOf("async function pintarModelos()")
$posLP =$conteudo.IndexOf("async function ligarNaPlaca", $posPM)

$novoPintarModelos = @"
let MODO_IA_VISIVEL = 'nuvem';

function alternarAbaIA(modo) {
  MODO_IA_VISIVEL = modo;
  if($('abaNuvem'))$('abaNuvem').classList.toggle('ativo', modo === 'nuvem');
  if($('abaLocal'))$('abaLocal').classList.toggle('ativo', modo === 'local');
  pintarModelos();
}

const CATALOGO_DIDATICO = {
  nuvem: [
    {
      id: "hf:meta-llama/Llama-3.3-70B-Instruct",
      nome: "Llama 3.3 (70B) — Redator & Conselheiro",
      badge: "ESTRATÉGIA & REDAÇÃO",
      descricao: "A inteligência mais versátil e completa na nuvem. Excelente em textos longos, artigos científicos, raciocínio aprofundado e uso autônomo de ferramentas.",
      quando: "💡 Ideal para: redação de alta qualidade, tomada de decisão e tarefas gerais do dia a dia.",
      provedor: "huggingface",
      subinfo: "Hugging Face · 70B parâmetros · Ferramentas Nativas"
    },
    {
      id: "hf:Qwen/Qwen2.5-72B-Instruct",
      nome: "Qwen 2.5 (72B) — Automação & Raciocínio Pesado",
      badge: "LÓGICA & CÓDIGO COMPLEXO",
      descricao: "Poder computacional bruto. Especialista em resolver problemas lógicos densos, automação estruturada de dados e código avançado.",
      quando: "💡 Ideal para: scripts difíceis, lógica complexa e manipulação avançada de dados.",
      provedor: "huggingface",
      subinfo: "Hugging Face · 72B parâmetros · Alto Desempenho Lógico"
    },
    {
      id: "modal:olho",
      nome: "Qwen 2.5 VL (7B) — Bigode Olho",
      badge: "VISÃO & AUDITORIA",
      descricao: "O modelo com visão multimodal na Modal. Lê e interpreta prints de tela, imagens do Blender, tabelas escaneadas e fotos de documentos.",
      quando: "💡 Ideal para: colar prints de erros, conferir renderizações 3D ou ler contratos em imagem.",
      provedor: "modal",
      subinfo: "Modal GPU · Multimodal · Reconhecimento Visual e OCR"
    }
  ],
  local: [
    {
      id: "local:qwen2.5-coder-7b-instruct-q4_k_m.gguf",
      nome: "Qwen 2.5 Coder (7B) — Construtor Local",
      badge: "CÓDIGO OFFLINE RÁPIDO",
      descricao: "O modelo mais ágil e confiável para rodar no processador do notebook. Executa comandos de terminal e organiza projetos locais sem precisar de internet.",
      quando: "💡 Ideal para: programar, organizar pastas e trabalhar sem internet.",
      provedor: "local",
      subinfo: "Local GGUF · 4,7 GB · 100% Offline"
    },
    {
      id: "local:DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
      nome: "DeepSeek R1 Distill (7B) — Raciocínio Passo a Passo",
      badge: "RACIOCÍNIO ANALÍTICO",
      descricao: "IA focada em reflexão metódica. Desenvolve o raciocínio etapa por etapa antes de entregar a resposta final.",
      quando: "💡 Ideal para: problemas analíticos, conferência de regras e auditoria detalhada offline.",
      provedor: "local",
      subinfo: "Local GGUF · 4,7 GB · Cadeia de Pensamento"
    },
    {
      id: "local:Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf",
      nome: "Llama 3.1 (8B) — Conversa & Texto Humano",
      badge: "TEXTO OFFLINE",
      descricao: "Modelo balanceado da Meta. Produz respostas amigáveis, empáticas e naturais em português diretamente na sua máquina.",
      quando: "💡 Ideal para: rascunhos de e-mails, brainstorming e conversação rápida sem rede.",
      provedor: "local",
      subinfo: "Local GGUF · 4,9 GB · Conversação Fluida"
    }
  ]
};

async function pintarModelos(){
  let m = {modelos:[]};
  try {
    m = await(await fetch('/api/modelos')).json();
  } catch(e){}
  
  const listaLocalBackend = m.modelos || [];
  RAM_LIVRE = (typeof m.ram_livre_gb === 'number') ? m.ram_livre_gb : null;
  BLOQUEIO_WIN = m.bloqueio_windows || null;
  try { pintarAvisoMotor(m); } catch(e){}

  const lista = CATALOGO_DIDATICO[MODO_IA_VISIVEL] || [];

  if(!lista.length){
    $('listaModelos').innerHTML = '<div class="vazio2">Nenhum modelo configurado nesta categoria.</div>';
    return;
  }

  $('listaModelos').innerHTML = lista.map(item => {
    let emUso = false;
    if (MODO_IA_VISIVEL === 'nuvem') {
      emUso = (PROVEDOR_ATUAL === item.provedor);
    } else {
      const arqAlvo = item.id.replace('local:', '').toLowerCase();
      emUso = (PROVEDOR_ATUAL === 'local') && (
        (MODELO_ATUAL && MODELO_ATUAL.toLowerCase().includes(arqAlvo)) ||
        listaLocalBackend.some(x => x.atual && (x.id || '').toLowerCase().includes(arqAlvo))
      );
    }

    return `
      <div class="card-ia-moderno ${emUso ? 'em-uso' : ''}">
        <div class="card-ia-header">
          <span class="card-ia-badge ${MODO_IA_VISIVEL === 'local' ? 'local' : ''}">${item.badge}</span>
          ${emUso ? '<span class="modtag uso">EM USO</span>' : ''}
        </div>
        <div class="card-ia-titulo">${item.nome}</div>
        <div class="card-ia-desc">${item.descricao}</div>
        <div class="card-ia-quando">${item.quando}</div>
        <div class="card-ia-rodape">
          <span class="card-ia-subinfo">${item.subinfo}</span>
          <div>
            ${emUso 
              ? '<span class="modtag uso" style="font-size:12px;padding:4px 10px;">● Ativo agora</span>' 
              : `<button class="bt forte" type="button" style="padding:5px 14px;font-size:12px;" onclick="ativarIA('${item.id}', '${item.provedor}')">
                  Ativar
                </button>`
            }
          </div>
        </div>
      </div>
    `;
  }).join('');
}

async function ativarIA(id, provedor) {
  toast('Configurando IA selecionada…');
  try {
    if (provedor === 'huggingface') {
      const modeloNome = id.replace('hf:', '');
      await fetch('/api/config', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          modelo_provedor: 'huggingface',
          huggingface: { ativo: true, texto_modelo: modeloNome }
        })
      });
      PROVEDOR_ATUAL = 'huggingface';
      MODELO_ATUAL = modeloNome;
    } else if (provedor === 'modal') {
      await fetch('/api/modelo/placa', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ perfil: 'conversa' })
      });
      PROVEDOR_ATUAL = 'modal';
      MODELO_ATUAL = 'Modal (Placa)';
    } else {
      const arquivo = id.replace('local:', '');
      await fetch('/api/trocar_modelo', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ caminho: arquivo, voltar_para_local: true })
      });
      PROVEDOR_ATUAL = 'local';
      MODELO_ATUAL = arquivo;
    }
    toast('IA ativada com sucesso!');
    setTimeout(() => { status(); pintarModelos(); }, 1200);
  } catch(e) {
    toast('Falha ao alternar IA.', 'erro');
  }
}

"@

if ($posPM -ge 0 -and $posLP -gt$posPM) {
    $conteudo =$conteudo.Substring(0, $posPM) +$novoPintarModelos + $conteudo.Substring($posLP)
}

# 6. Sincronização do status da ajuda rápida
$gatilhoStatus = "if($('ajudaEstado')){$('ajudaEstado').textContent=d.pronto?'Pronto para conversar':(d.estado==='parado'?'Escolha um motor para começar':'O motor está ligando…');$('estadoRapido').textContent=d.pronto?'pronto':(d.estado==='parado'?'desligado':'carregando');}"
$novoGatilhoStatus = "if($('ajudaEstado')){$('ajudaEstado').textContent=d.pronto?'Pronto para conversar':(d.estado==='parado'?'Escolha um motor para começar':'O motor está ligando…');$('estadoRapido').textContent=d.pronto?'on-line':(d.estado==='parado'?'desligado':'carregando');if($('ajudaRapida'))$('ajudaRapida').className='ajuda-rapida '+(d.pronto?'pronto':(d.estado==='parado'?'desligado':'carregando'));}"
if ($conteudo.Contains($gatilhoStatus)) {
    $conteudo =$conteudo.Replace($gatilhoStatus,$novoGatilhoStatus)
}

[System.IO.File]::WriteAllText($alvo,$conteudo, [System.Text.Encoding]::UTF8)

Write-Host "[3/4] Modificações injetadas com sucesso!" -ForegroundColor Green
Write-Host "[4/4] Concluído! Pressione Ctrl + F5 no navegador para atualizar." -ForegroundColor Yellow
