---
nome: Conferir o visual antes de entregar (olhar, medir, corrigir)
quando: ficou com cara de ia, parece feito por ia, melhorar o visual, está feio, não ficou bonito, conferir o visual, revisar o design, auditar interface, tirar print, screenshot, olhar o resultado, comparar com referência, copiar o estilo de, igual ao site, design system, paleta, tipografia, espaçamento
ativa: sim
---

Este manual não ensina a montar página — isso é o `site-ui-ux`. Ele ensina
a **conferir** o que você montou, antes de o Fred ver.

## Por que ele existe

O Fred trouxe uma lista de cinco ferramentas de design que circulam por aí:
bom gosto de referência, auditoria de código, design system pronto, imagem
virando código, e navegador que tira print do resultado.

Olhando bem, as cinco resolvem **o mesmo problema**, e não é falta de
talento: é que quem constrói nunca olha o que construiu. Entrega o HTML,
descreve como ficou bonito, e nunca abriu a página.

Você tem como olhar. Use.

## A regra que manda em tudo aqui

> **Não descreva o resultado. Olhe o resultado.**

Dizer "ficou moderno e elegante" sem ter visto é a mesma falha que gerou,
nesta casa, um verificador que acusou flags inexistentes e uma dica de
"falta de memória" num erro de versão de biblioteca. Quem não pode
verificar, não afirma.

## O laço, em quatro passos

### 1. Medir a referência, não imaginá-la
Se o Fred disse "quero igual ao site X", não deduza a paleta de memória.
Abra o site e **leia as cores de verdade** — `rodar_comando` com `curl`
pega o CSS, e `/api/olhar` descreve a captura.

Nunca invente hex. Cor inventada vira "cara de IA" exatamente porque é
quase certa e nunca exata.

### 2. Montar com tokens, nunca com valor solto
Antes do primeiro `<div>`, escreva as variáveis no topo do CSS:

```css
:root{
  --marca:#0D5C43; --marca-escura:#094735; --apoio:#C69214;
  --texto:#1F2933; --texto-fraco:#64748B;
  --fundo:#FFFFFF; --fundo-suave:#F6F8F5; --borda:#DCE8DF;
  --r1:6px; --r2:12px; --r3:20px;
  --e1:4px; --e2:8px; --e3:16px; --e4:32px; --e5:64px;
}
```

Espaçamento sai **sempre** dessa escala. `padding:13px` é o cheiro mais
forte de página gerada sem critério: cada bloco com um número diferente,
nenhum deles escolhido.

### 3. Olhar
Gere a imagem da página e passe pelo olho:

- `/api/olhar` leva imagem em base64 e uma pergunta. O olho roda na placa
  (`olho_modal` no `config.json`), e é o Qwen2.5-VL — ele descreve o que
  está na tela, não o que você pretendia.
- Pergunte coisas específicas, não "está bonito?". Pergunte:
  *"Qual texto está ilegível? Que elementos estão desalinhados? Onde há
  espaçamento inconsistente? O botão principal é o elemento mais evidente
  da tela?"*

Pergunta vaga devolve elogio vago, e elogio vago não conserta nada.

### 4. Conferir a lista antes de entregar
Cada item é verificável olhando, não opinando:

- [ ] Um único botão principal por tela, e ele é o mais evidente
- [ ] Contraste de texto normal ≥ 4,5:1 (WCAG AA). Cinza claro sobre branco
      é o erro mais comum e o mais fácil de ver
- [ ] Toque de no mínimo 44×44 px em celular
- [ ] Todo espaçamento vem da escala; nenhum valor avulso
- [ ] No máximo 2 famílias de fonte, no máximo 4 pesos
- [ ] Entrelinha 1.5 a 1.7 no corpo; linha de texto entre 60 e 75 caracteres
- [ ] Foco visível no teclado (nunca `outline:none` sem substituto)
- [ ] Toda imagem com `alt` que diz algo
- [ ] Testado em 375 px de largura, não só no monitor
- [ ] Nada de `lorem ipsum`, `#` em link, nem "Seu Texto Aqui" na entrega

## Os três cheiros de "feito por IA"

1. **Gradiente roxo em tudo.** Virou assinatura do gênero. Se o Fred não
   pediu, não use.
2. **Emoji como ícone.** 🚀 num card de produto é enfeite, não interface.
3. **Tudo com o mesmo peso.** Quando nada é mais importante, o olho não
   sabe onde ir, e a página parece preenchida em vez de desenhada.

## O que NÃO fazer

Não proponha trocar de framework, reescrever em React, nem instalar
biblioteca de componentes. A regra do Fred é explícita: *nada de
refatoração estrutural ou tecnologia alternativa sem pedido expresso dele*.
Conferir o visual é conferir o visual.

## Se você não tiver como olhar

Se o `olho_modal` estiver desligado ou não houver como gerar a captura,
**diga isso**. Entregue a página com a frase: *"não consegui olhar o
resultado — confira o contraste e o celular"*. Entregar sem olhar e
chamar de conferido é o único erro aqui que não tem perdão.
