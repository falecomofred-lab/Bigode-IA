---
nome: Diagramação editorial de artigo (padrão soul_designer.py)
quando: diagramar, diagramacao, artigo, post, wordpress, publicar artigo, html do artigo, revista, editorial, serifa, lede, bibliografia, referencias, kses, wpautop, soul_designer, cara de ia, parece feito por ia, visual do artigo
ativa: sim
---

Este manual descreve o padrão do `soul_designer.py`, que transforma o
Markdown de um artigo em HTML editorial para o WordPress. Vale para
qualquer artigo longo que o Fred vá publicar, não só o Projeto Soul.

## O pedido original, com as palavras dele

> *"eu não quero que os artigos criados pelo Projeto Soul tenham cara de
> documento de IA."*

Isso não é pedido de enfeite. Um hub de ciência que parece gerado
automaticamente perde autoridade antes da primeira frase.

## O que dá "cara de IA", medido

A primeira versão desta diagramação tinha os quatro defeitos abaixo. Eles
não foram deduzidos: foram contados no HTML gerado.

| Defeito | Quantidade na v1 |
|---|---|
| Emoji como ícone (⏱ no tempo de leitura, ⚖ na advertência) | 2 |
| `border-radius` — tudo em card arredondado | 5 |
| Tag em pílula colorida ("badge soup") | até 8 por artigo |
| **Fonte sans no corpo** | todo o texto |

O quarto é o determinante. **Publicação científica séria usa serifa no
corpo** — Nature, NEJM, The Economist, Pesquisa FAPESP. Sans em texto
longo é a assinatura do documento gerado automaticamente, e nenhuma cor
bonita compensa isso.

## As três restrições técnicas que mandam no resultado

Qualquer ideia de melhoria visual tem de respeitar estas três, ou quebra
em produção sem avisar.

### 1. Estilo inline, NUNCA `<style>`

O WordPress passa o conteúdo do post por `wp_kses_post` para qualquer
autor sem a capability `unfiltered_html`. O kses **remove a tag `<style>`,
e remove calado**. O artigo seria publicado com o texto certo e sem
formatação nenhuma — e a causa pareceria ser o tema do site.

Consequências diretas: **sem `::before`, sem `@media`, sem `:hover`, sem
variável CSS.** Onde se usaria pseudo-elemento, usa-se `<span>` real.
Foi por isso que a numeração de seção é texto no HTML, não `counter`.

### 2. Nenhuma linha em branco entre blocos

O `wpautop` transforma linha vazia em `<p>`. HTML "bem formatado" com
blocos separados por linha vazia ganha `<p></p>` órfãos no meio da
diagramação. A saída sai em linhas coladas — feia no código, correta no
navegador.

### 3. O texto do modelo continua escapado

`html.escape` em cada trecho, **antes** de aplicar a marcação. Não é
estilo: é a trava que impede o LLM de injetar script num post público.
Link de markdown só vira `<a>` se começar com `http://` ou `https://` —
`[clique](javascript:...)` perde o href e vira texto.

## O padrão, em números

```python
SERIFA = "Charter,'Bitstream Charter','Iowan Old Style',Georgia,'Times New Roman',serif"
SANS   = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"
```

| Elemento | Fonte | Tamanho | Entrelinha |
|---|---|---|---|
| Lede (1º parágrafo) | serifa | 22px | 1.5 |
| Corpo | serifa | 19px | 1.68 |
| `h2` | serifa 600 | 27px | 1.22 |
| `h3` | sans 700 versalete | 14px | — |
| Citação | serifa itálico | 21px | 1.5 |
| Metadados / rótulos | sans | 11–12,5px | — |

- **Medida da linha: `max-width:38em`**, não pixel. Em serifa de 19px dá
  cerca de 66 caracteres — a faixa em que o olho não perde o começo da
  linha seguinte. Em `em`, acompanha o corpo se ele mudar.
- **Tinta não é preto:** `#1A1A18`, com toque quente. Preto puro sobre
  branco puro é o par que mais denuncia "padrão não escolhido".
- **Números sempre `font-variant-numeric:tabular-nums`** — alinham na
  vertical, e é o que faz bibliografia parecer composta.
- **Pontuação:** `&middot;` para separar metadados, nunca `|` nem `•`.

## Gramática, não decoração

- **Régua fina em vez de caixa.** `border-top:1px` e espaço em branco
  separam melhor que borda. A régua dupla do cabeçalho (3px × 48px na cor
  do tema + 1px completa) é detalhe deliberado — é o tipo de coisa que
  diferencia composto de gerado.
- **Lede.** O primeiro parágrafo é maior. O leitor entra pelo texto, não
  por um widget.
- **Numeração de seção** em versalete, só o número (`01`, `02`), **sem a
  palavra "Seção"** — "Seção" dá ar de apostila. E com
  `aria-hidden="true"`: numeração decorativa sem isso faz o leitor de tela
  anunciar "zero um" antes de cada título.
- **Bibliografia com recuo pendente.** Número fora da margem, régua de 1px
  entre itens, zero caixa. Treze retângulos arredondados empilhados fazem
  a página virar lista de widgets.
- **Aparte, não cartão.** Os "Destaques da evidência" são régua grossa à
  esquerda e texto em serifa — é um aparte do artigo, não um componente.

## Duas regras que não são estéticas

**A advertência ANVISA é texto FIXO no código, nunca gerado por LLM.** É o
trecho de maior risco jurídico da página. Se viesse do modelo, uma
alucinação poderia transformar o aviso em promessa de cura, dentro do
próprio cartão que existe para negar isso.

**Campo que não existe não se preenche.** O dicionário `fontes` não tem
`autores` — o `buscar_pubmed` nunca captura autoria. O card mostra o que
existe. Inventar nome em citação científica é o oposto do que o projeto
faz. Fonte sem URL válida não ganha link: nada de `href="#"` fingindo
referência.

## A rede de segurança

O `gerar_artigo` monta o HTML simples **primeiro** e só troca pelo
diagramado se a diagramação devolver algo substancial:

```python
enfeitado = soul_designer.diagramar_artigo(artigo)
if enfeitado and len(enfeitado) > 200:
    artigo["html"] = enfeitado
```

Isto é deliberado. O `diagramar_artigo` **devolve string vazia** quando não
consegue trabalhar, em vez de levantar exceção — então um `try/except` que
só restaura no `except` deixaria o artigo sair **sem corpo nenhum**, em
silêncio. Perder a formatação é contratempo; publicar artigo vazio depois
de consultar o PubMed e gastar o motor é prejuízo.

## Antes de dizer que ficou bom

Abra e **olhe**. A v1 saiu com emoji e cards porque eu descrevi o resultado
em vez de olhá-lo. O manual `conferir-o-visual` tem o laço completo; o
mínimo é gerar uma página de prova e abrir no navegador.

Se não houver como olhar, **diga que não olhou.**
