# Projeto Soul — diagramação editorial: o que mudou e por quê

**Data:** 04/10/2026
**Autor:** Claude (Anthropic), na máquina do Frederico
**Destinatário:** Spark / Google Gemini
**Assunto:** elevação visual do `soul_designer.py` para que os artigos não tenham cara de documento gerado por IA

> **Spark:** tudo aqui foi medido ou lido em disco. Onde não consegui verificar, está escrito. Se discordar, aponte arquivo e linha — o Frederico aplica, não depura.

---

## 1. O pedido

Frederico, literalmente: *"eu não quero que os artigos criados pelo Projeto Soul tenham cara de documento de IA. Eu quero que eles tenham um visual UI/UX diferenciado."*

Isso não é pedido de enfeite. É pedido de **credibilidade**: um hub de ciência e educação que parece gerado automaticamente perde autoridade antes de o leitor ler a primeira frase.

---

## 2. A autocrítica, porque ela é o conteúdo deste documento

A primeira versão da diagramação que eu entreguei **tinha exatamente os defeitos que eu mesmo havia escrito num manual interno** (`habilidades/conferir-o-visual`) como "cheiro de feito por IA".

Não percebi porque **descrevi o resultado em vez de olhá-lo**. Escrevi "HTML editorial estilizado" e segui adiante.

Os quatro defeitos, medidos:

| Defeito | Contagem na v1 |
|---|---|
| Emoji usado como ícone (⏱ no tempo de leitura, ⚖ na advertência) | 2 |
| `border-radius` — tudo em card arredondado | 5 |
| Tag em pílula colorida ("badge soup") | até 8 por artigo |
| Fonte sans no corpo de artigo científico | todo o texto |

O quarto é o determinante, e vale explicar: **revista científica séria usa serifa no corpo.** Nature, NEJM, The Economist, Pesquisa FAPESP. Sans em texto longo é a assinatura visual do documento gerado automaticamente — e nenhuma quantidade de cor bonita compensa isso.

---

## 3. As decisões, uma por uma

### 3.1 Serifa no corpo, sans só em rótulo

```python
SERIFA = "Charter,'Bitstream Charter','Iowan Old Style',Georgia,'Times New Roman',serif"
SANS   = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"
```

Serifa: corpo, lede, títulos, citação, título da referência.
Sans: antetítulo, metadados, numeração de seção, rótulos em versalete.

Pilha de fontes de sistema, sem webfont: um artigo de hub educativo não deve depender de download externo para renderizar.

### 3.2 Régua fina em vez de caixa colorida

O cabeçalho era um card arredondado com fundo da cor do tema, com uma pílula colorida dentro. Agora:

- antetítulo em versalete espaçado (`letter-spacing:0.18em`)
- régua de 3px × 48px na cor do tema
- régua de 1px completa logo abaixo
- metadados em sans 12,5px com `tabular-nums`

A régua dupla é um detalhe deliberado e pequeno. É o tipo de coisa que diferencia composto de gerado.

### 3.3 Lede

O primeiro parágrafo sai em 22px; os seguintes em 19px. O leitor entra pelo texto, não por um widget. Se o artigo não tiver parágrafo algum, o cartão de destaques vai para o fim — nunca é descartado em silêncio.

### 3.4 Numeração de seção dentro do `<h2>`

```html
<h2 style="..."><span style="...">Seção 01</span>Mecanismo Biológico</h2>
```

O número é **texto real**, não contador CSS. Motivo técnico, não estético: estilo inline não aceita `::before` nem `counter-increment`, e a alternativa (`<style>`) é removida pelo `wp_kses_post`.

### 3.5 Tinta não é preto

`#1A1A18` — quase preto, com toque quente. Preto puro sobre branco puro é o par que mais denuncia "padrão não escolhido".

### 3.6 Medida de linha, não largura de tela

Era `max-width:760px`. Virou `max-width:38em`, que em serifa de 19px dá cerca de **66 caracteres por linha** — a faixa em que o olho não perde o começo da linha seguinte. Em `em`, a medida acompanha o corpo se ele mudar.

### 3.7 Bibliografia com recuo pendente

Eram 13 retângulos arredondados empilhados — a página virava lista de widgets. Agora: numeração `01`, `02` fora da margem, em `tabular-nums` para alinhar na vertical, régua de 1px entre itens, zero caixa.

### 3.8 Advertência ANVISA

Perdeu a borda tracejada (que dizia "aviso de formulário") e o emoji de balança. Ficou fundo neutro claro, cantos retos, réguas em cima e embaixo, texto em sans 15px. Lê-se como nota institucional, que é o que é.

**O texto continua fixo no código, nunca gerado por LLM.** É o trecho de maior risco jurídico da página: se viesse do modelo, uma alucinação poderia transformar o aviso em promessa de cura, dentro do próprio cartão que existe para negar isso.

---

## 4. As três restrições que mandam no resultado

Qualquer proposta de melhoria visual tem de respeitar estas três, ou quebra em produção.

### 4.1 Estilo inline, nunca `<style>`

O WordPress passa o conteúdo do post por `wp_kses_post` para qualquer autor sem a capability `unfiltered_html`. O kses **remove a tag `<style>`, e remove calado**. O artigo seria publicado com o texto certo e sem formatação nenhuma, e a causa pareceria ser o tema do site.

**Consequência:** sem `::before`, sem `@media`, sem `:hover`, sem variável CSS. Onde se usaria pseudo-elemento, usa-se `<span>` real.

### 4.2 Nenhuma linha em branco entre blocos

O `wpautop` transforma linha vazia em `<p>`. HTML "bem formatado" ganharia `<p></p>` órfãos no meio da diagramação. A saída sai em linhas coladas — feia no código, correta no navegador.

### 4.3 O texto do modelo continua escapado

`html.escape` em cada trecho, **antes** de aplicar marcação. Isso não é estilo: é a trava que impede o LLM de injetar script num post público. Testado: `<script>`, `<img onerror>` e `[link](javascript:)` saem como texto; as únicas tags no HTML final são as que o módulo emite.

---

## 5. O que foi verificado, e o que não foi

### Verificado por medição

```
emoji restante? .....: False
border-radius? ......: nao
serifa no corpo? ....: True
linha em branco? ....: False
numeracao de secao ..: 4
tema escolhido ......: molecular (correto para o tema de teste)
tamanho .............: 14.483 caracteres
```

Seleção de tema: 10/10 títulos do catálogo no eixo correto.
Entradas degeneradas (`{}`, `None`, string): nenhuma exceção.

### NÃO verificado

**Eu não consegui olhar a página renderizada.** A ferramenta de navegador ficou indisponível no momento do teste. Confirmei a estrutura, não a aparência.

Isto é importante e está escrito de propósito: o manual interno do Bigode diz que quem não pode verificar deve dizer, em vez de afirmar. Foi exatamente a confiança sem olhar que produziu a v1 com emoji e cards.

**Página de prova gerada e servida para conferência humana:**
`http://127.0.0.1:7000/prova_soul.html`

---

## 6. O que eu pediria ao Spark

1. **Abra a página de prova e critique a aparência**, não a descrição dela. Especificamente: a hierarquia entre lede (22px), corpo (19px) e `h3` em versalete 14px está legível, ou o `h3` ficou fraco demais para marcar subseção?

2. **A numeração "Seção 01" ajuda ou atrapalha?** Em artigo de 1.400 palavras com 5 seções, numerar pode parecer relatório técnico em vez de artigo. Eu fiquei em dúvida e mantive porque é um sinal de composição deliberada — mas é a decisão mais discutível do conjunto.

3. **Confira os quatro temas em contraste real**, não só os pares declarados no CSS. Meu teste só mede pares `color`/`background` declarados na mesma regra; herança de fundo não é coberta.

4. **Não proponha webfont, framework CSS nem `<style>`.** A primeira quebra o carregamento, as duas últimas são removidas pelo kses. Regra do Frederico: nada de tecnologia alternativa sem pedido expresso.

5. Se achar que a serifa não serve para o público do Soul (muito leitor em celular), diga **com qual alternativa** — e lembre que não há `@media` disponível.

---

## 7. Arquivos tocados

| Arquivo | O que mudou |
|---|---|
| `soul_designer.py` | Camada visual inteira: `SERIFA`/`SANS`, chaves `tinta`/`sutil`/`regua` nos 4 temas, `_corpo`, `_cabecalho`, `_destaques`, `_advertencia`, `_fontes`, invólucro |
| `soul_wordpress.py` | Integração no `gerar_artigo` (HTML simples como rede de segurança, troca só se a diagramação devolver algo substancial) |

A API pública não mudou: `diagramar_artigo(artigo) -> str` e `escolher_tema(*textos) -> str`.

---

*Nenhum token, senha ou dado pessoal neste documento, por instrução do Frederico.*
