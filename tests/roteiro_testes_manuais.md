# Roteiro de testes manuais — Incremento 1

Complementa os testes automáticos (`pytest -v tests`). Executar com a API e o
front rodando (ver README) e o banco populado por `python backend/seed.py`.

Testador: ____________  Data: ___/___/2026  Navegador: ____________

## 1. Busca nos 8 campos (H01)

| # | Campo | Digitar | Esperado | OK? | Tempo |
| --- | --- | --- | --- | --- | --- |
| 1 | OP | `op202604` | Itens KDX-3300 e KDX-3301 | | |
| 2 | Estação | `retifica 01` | Itens KDX-5120 e KDX-5121 | | |
| 3 | Locação | `a1g03p05` | Item KDX-1020 (A1–G03–P05) | | |
| 4 | Kardex | `kdx1020` | Item KDX-1020 | | |
| 5 | Número | `4010` | Item KDX-4010 | | |
| 6 | VE | `ve330` | Item KDX-5120 | | |
| 7 | O-ring | `355x265` | Item KDX-3301 | | |
| 8 | Descrição | `fresa de topo` | Item KDX-2040 | | |
| 9 | Sem resultado | `zzz999` | Mensagem avisando que nada foi encontrado | | |
| 10 | Vazio | *(campo vazio)* | Lista todos os itens ou orientação ao usuário | | |

Critério RNF01: cada busca deve responder em **até 5 s** (anotar o tempo pela
aba *Network* do DevTools).

## 2. Ficha técnica (H02)

| # | Ação | Esperado | OK? |
| --- | --- | --- | --- |
| 1 | Abrir ficha do KDX-1020 | Armário A1, Gaveta G03, Posição P05; quantidade 10; descrição; imagem | |
| 2 | Abrir ficha do KDX-1106 | Status **Indisponível** destacado | |
| 3 | Abrir ficha do KDX-6002 | Funciona mesmo sem OP vinculada | |
| 4 | Fechar a ficha (botão × e tecla Esc) | Volta para a lista de resultados | |

## 3. Responsividade (RNF02)

Abrir o DevTools (F12) → *Toggle device toolbar* (Ctrl+Shift+M) e testar:

| Largura | Dispositivo | Sem rolagem horizontal | Busca utilizável | Ficha legível | OK? |
| --- | --- | --- | --- | --- | --- |
| 360 px | Galaxy S8 / largura personalizada | | | | |
| 390 px | iPhone 12/13/14 | | | | |
| 768 px | iPad Mini | | | | |
| 1366 px | Desktop | | | | |

Verificação rápida de rolagem horizontal — colar no Console do DevTools:

```js
document.documentElement.scrollWidth <= window.innerWidth
  ? "OK: sem rolagem horizontal"
  : `FALHA: conteúdo com ${document.documentElement.scrollWidth}px > ${window.innerWidth}px`
```

## 4. Dados fictícios (RNF03)

- [ ] A base tem entre 15 e 20 itens (`/itens`).
- [ ] Nenhum código Kardex, OP, estação, imagem ou layout real da empresa.
- [ ] Toda locação tem Armário, Gaveta e Posição (RNF07).

## Registro de problemas encontrados

| # | Descrição | Responsável | Situação |
| --- | --- | --- | --- |
| | | | |
