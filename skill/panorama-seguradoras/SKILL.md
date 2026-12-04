---
name: panorama-seguradoras
description: Use quando Andre pedir o panorama, a visão geral ou a verificação das seguradoras da R.C.Q. Corretora (parcelas pendentes/vencidas, renovações próximas, sinistros em aberto), ex.: "roda o panorama da Porto", "como estão as parcelas vencidas?", "tem sinistro aberto?". No app do Claude no computador, executa o robô (robo.py), que faz o login sozinho; sem o robô, usa o Claude no Chrome com o Andre logado.
---

# Panorama das seguradoras (R.C.Q. Corretora)

Objetivo: entrar no portal do corretor de cada seguradora pedida e montar uma visão geral de:
1. **Parcelas** pendentes e vencidas
2. **Renovações** que vencem nos próximos 30 dias
3. **Sinistros** em aberto

## Modo 1 (preferencial): robô no computador do Andre
Use este modo quando você puder rodar comandos no computador do Andre (app do Claude no desktop).
O robô digita usuário e senha a partir do cofre de senhas do sistema. **Você nunca vê a senha.**

1. **Ache a pasta do robô.** É a que contém `robo.py` e `seguradoras.yaml`, por exemplo `Downloads/agentedeseguros-main`. Se não achar, pergunte ao Andre onde ela está.
2. **Rode, dentro dessa pasta** (no Mac, use `python3`):
   `python robo.py panorama porto --nao-abrir`
   - Para várias seguradoras: `python robo.py panorama porto allianz --nao-abrir`.
   - Sem nomes, ele roda todas as configuradas.
   - Pode levar até 15 minutos. Acompanhe a saída e não interrompa.
3. **Se a saída mostrar `AGUARDANDO LOGIN`,** avise o Andre na hora: *"O robô abriu a Porto no Chrome e está esperando o token/código. Digite na janela do Chrome."* Não tente digitar nada e continue acompanhando. O robô segue sozinho quando o login termina.
4. **Ao terminar,** a saída mostra `Panorama pronto:` e o caminho do `resumo.md`. Leia esse arquivo e responda no formato do fim desta skill. Informe também o caminho do `panorama.xlsx`.
5. **Se der erro:** mostre a mensagem. Se existir, abra o print `erro_*.png` na pasta do panorama e descreva o que aparece na tela.

Primeira vez ou erros de instalação:
- Sem Python, oriente a instalação em python.org, marcando "Add Python to PATH".
- Na pasta do robô, rode `pip install -r requirements.txt` e depois `python -m playwright install chromium`.
- Se a saída disser "Sem senha guardada", peça ao Andre para rodar **ele mesmo**, num Prompt de Comando, `python robo.py senha porto`. Esse comando pede a senha de forma oculta. **Não rode esse comando por ele e nunca peça a senha na conversa.**
- Não abra nem mostre o arquivo `.env` nem o cofre de senhas.

## Modo 2: Claude no Chrome (quando o robô não estiver disponível)
Use as ferramentas do Chrome, com o Andre já logado no portal, e siga os caminhos descritos abaixo.

## Regras
- No modo 2, use o **Claude no Chrome** (ferramentas `mcp__claude-in-chrome__*`). Antes, leia a skill do Chrome.
- **Nunca digite usuário, senha ou token.** Se o portal pedir login, pare e peça ao Andre para entrar. Continue quando ele avisar.
- **Só consulte.** Não salve filtros e não clique em nada que crie, altere, envie ou solicite algo. Exemplos: "Avisar sinistro", "Serviços e Assistências Auto", "Solicitar relatório", botões de pagamento ou cancelamento.
- **Não registre CPF/CNPJ.** Basta o nome do cliente, a apólice, as datas, os valores e o status.
- Leia **todas as páginas** de cada lista.
- Se uma tela estiver diferente do descrito aqui, diga o que mudou e siga com o que der. Não invente números.

## Porto Seguro (portal novo do corretor, mapeado em 04/12/2026)
Endereço base: `https://corretor.portoseguro.com.br/novocol/`.
As tabelas são blocos `div`, não `<table>`. Ache os elementos pelo texto, pelo `aria-label` ou pelo `data-testid`. Não use os nomes de classe, que mudam.
Os filtros não mudam o endereço da página: é preciso clicar neles.

### 1) Parcelas
- Caminho: menu **Cobrança → aba Gestão de parcelas** (`/novocol/financialmanagement`).
- O Status "Em aberto" já vem marcado e inclui Vencidas, A vencer e Processando. A tabela carrega sozinha.
- Colunas: Nome | Produto | Tipo doc. | Susep | Vencimento | Pagamento | Status | Ações.
  - Na 2ª linha da célula: Produto traz o **nº da apólice**, Vencimento traz "Parcela X de Y" e Pagamento traz o meio de pagamento.
- São 10 linhas por página. Para avançar, use a seta `data-testid="arrow-next"` até ela ficar desativada.
- Os cartões no topo dão um conferido rápido: Total Vencidas, Vencidas Há Mais de 5 dias, Vencidas Há Mais de 30 dias, Vencimento Hoje.

### 2) Renovações (próximos 30 dias)
- Caminho: menu **Meus Clientes → aba Apólices e contratos → Buscar por Período → Status "A Vencer" → botão "30 dias"** (`/novocol/clientmanager`).
- Colunas: Cliente | Nº da Apólice / Contrato | Dt. Emissão | Fim de vigência | Status | Ações.
- Se aparecer "Nenhuma apólice/contrato encontrada", o resultado é 0.

### 3) Sinistros em aberto
- Caminho: menu **Sinistro → cartão "Automóvel, Ramos Elementares e Vida Individual" → "Ver sinistros"**. Clique pelo menu. Não use o link direto, que leva parâmetros da sessão que mudam a cada login.
- Por padrão, a pesquisa mostra os últimos 30 dias. Cada consulta aceita no máximo 30 dias. Para cobrir os **últimos 90 dias**, pesquise em 3 blocos de 30 dias.
- Colunas: Cliente | Sinistro | Produto | Envolvido(s) | Aviso | Etapa | Status | Ações. Status e Ações ficam escondidas à direita: role a tabela para o lado.
- Não existe filtro "em aberto". Considere aberto todo sinistro cujo Status/Etapa **não** indique encerramento (encerrado, finalizado, cancelado, negado, recusado, indenizado, arquivado). Liste os status que encontrar, para o Andre confirmar.
- Se aparecer "Não localizamos sinistros com o(s) filtro(s) utilizado(s)", o resultado é 0.

## Outras seguradoras (Bradesco, Allianz, Mapfre, Tokio Marine)
Ainda não foram mapeadas. Se o Andre pedir uma delas:
1. Peça para ele fazer login no portal.
2. Procure as telas equivalentes pelos menus (Financeiro/Cobrança/Parcelas, Renovações/Apólices a vencer, Sinistros). Só consulte.
3. No fim, mostre o caminho que encontrou, para ele registrar nesta skill.

## Formato da resposta
Comece por uma tabela-resumo com uma linha por seguradora:

| Seguradora | Parcelas vencidas (qtd · R$) | Vencem em 7 dias (qtd · R$) | Renovações 30 dias | Sinistros em aberto |
|---|---|---|---|---|

Em seguida, uma seção por seguradora:
- **Parcelas vencidas**, da mais antiga para a mais nova: cliente, apólice, parcela, vencimento, dias de atraso, valor.
- **Vencem nos próximos 7 dias:** mesmos campos.
- **Renovações:** cliente, apólice, fim de vigência, dias restantes.
- **Sinistros em aberto:** cliente, nº do sinistro, produto, data do aviso, etapa, status.

Destaque o que pede ação: atraso acima de 30 dias, renovação em menos de 7 dias e sinistro parado na mesma etapa.
Termine dizendo o que não foi possível verificar, e por quê.
Se o Andre pedir uma planilha, gere um Excel com uma aba por assunto.
