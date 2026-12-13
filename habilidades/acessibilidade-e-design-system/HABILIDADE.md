---
nome: Acessibilidade (WCAG 2.2 AA) e design system do Bigode e da Pipi
quando: acessibilidade, acessivel, wcag, contraste, leitor de tela, teclado, foco, aria, alt, rotulo, label, design system, token, paleta, tipografia, espacamento, botao, componente, mexer no painel, alterar a tela, novo card, nova aba, nova secao, index.html
ativa: sim
---

Este manual vale para **toda** alteração nas telas do Bigode (`Cerebro/web/index.html`,
porta 7000), da Pipi (`Pipi IA/web/index.html`, porta 7300) e do login
(`Cerebro/web/login.html`). O `conferir-o-visual` cuida de olhar o
resultado; este cuida de *o que* precisa estar certo.

## O estado medido em 04/10/2026

Varredura real nos três arquivos, não estimativa:

| Achado | Bigode | Pipi | Login |
|---|---|---|---|
| `lang`, `viewport` | ok | ok | ok |
| Campos sem rótulo | **71 de 79** | 2 de 11 | 3 de 3 → **corrigido** |
| `div`/`span` com `onclick` | **8** | **19** | 0 |
| `<main>` | ausente | ausente | ausente |
| Skip link | ausente | ausente | ausente |
| `aria-live` para avisos | ausente | ausente | ausente |
| `<img>` sem `alt` | 2 de 10 | 0 de 7 | 0 de 1 |
| Botão sem texto | 0 | 0 | 1 → **corrigido** |
| Par cor/fundo < 4,5:1 | 0 | 0 | 0 |

**O contraste está bom nos três.** O problema é estrutural: a tela é
construída com `div` clicável, e `div` não tem teclado nem papel.

## As cinco regras, por ordem de dano

### 1. `<div onclick>` nunca
Um `div` clicável é invisível para quem usa teclado e para leitor de tela.
Use `<button type="button">`. Já são **27 ocorrências** entre os dois
painéis — não acrescente a 28ª.

```html
<!-- errado -->
<div class="card" onclick="fazer()">Gerar</div>
<!-- certo -->
<button type="button" class="card" onclick="fazer()">Gerar</button>
```

`button` centraliza texto e herda fonte do sistema. Corrija no CSS, não
voltando para `div`:

```css
button.card{width:100%;text-align:left;font-family:inherit;appearance:none;cursor:pointer}
button.card:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
```

### 2. Todo campo precisa de rótulo ligado
`<label>Senha</label>` sem `for` parece certo na tela e é mudo no leitor
de tela — ele anuncia "caixa de texto, em branco". Foi o caso do login.

```html
<label for="senha">Senha</label>
<input id="senha" type="password">
```

`placeholder` **não** é rótulo: desaparece ao digitar. Campo sem rótulo
visível (busca, por exemplo) leva `aria-label`.

### 3. `outline:none` só com substituto
O Bigode tem 6 ocorrências. Se tirar o contorno, devolva um anel visível:

```css
:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
```

### 4. Aviso que muda na tela precisa ser anunciado
Nenhum dos três painéis tem `aria-live`. Quem não vê a tela não sabe que
deu erro. A caixa de recado deve nascer com:

```html
<div id="recado" role="status" aria-live="polite"></div>
```

Use `role="alert"` só para erro que interrompe.

### 5. Toque de 24×24 px no mínimo (WCAG 2.5.8 AA)
Ícone pequeno em celular não é alvo. 44×44 é o bom.

## Lista única da casa (design tokens)

As telas já têm variáveis. **Use as que existem**, não crie paralelas:

`--txt` `--txt2` `--mudo` `--fraco` · `--sup` `--sup2` `--vidro` `--vidro2`
`--linha` `--linha2` · `--ac` `--ac2` `--neon` `--ok` `--erro`

Regras:

- Nenhum hex solto no HTML novo. Se a cor não existe, acrescente uma
  variável no `:root` e use a variável.
- Espaçamento só em múltiplos de 4 px. `padding:13px` é o cheiro mais
  forte de tela montada sem critério — e existe nos arquivos.
- Selo de origem (`soul-fonte-badge`) tem classe por fonte. Fonte nova
  **exige** classe nova: sem ela o selo sai sem cor e parece texto solto.
  Já aconteceu com OpenAlex e STJ.

## A armadilha que já custou caro aqui

**Nunca escreva a mesma lista duas vezes.** O catálogo do Soul estava em
três lugares: no `gerar_artigo_soul.py`, num array JavaScript e em cards
escritos à mão no HTML. Quando o Python foi para 8 temas, a tela continuou
mostrando 4 — e **não deu erro nenhum**, ela só mostrou menos do que
existia. Pior: `soulEscolherCatalogo` tinha `for(let i=0; i<4; i++)` fixo,
então dava para deixar dois cards acesos ao mesmo tempo.

Os cards agora são desenhados a partir do array. Sobraram duas cópias
(Python e JavaScript). Se mexer numa, mexa na outra.

Quando for montar lista na tela: desenhe a partir dos dados. Sempre.

## O que ainda está aberto

Não consertei porque exige decisão sua, não porque está certo:

- **71 campos sem rótulo no Bigode** e 19 `div` clicáveis na Pipi. São
  5.610 e 1.437 linhas; editar no escuro quebraria interface que funciona.
  Peça por aba (`Soul`, `Blender`, `Memória`) e eu conserto por partes.
- **`<main>` e skip link** nos três arquivos.
- `prefers-reduced-motion` existe no Bigode e falta na Pipi e no login.
