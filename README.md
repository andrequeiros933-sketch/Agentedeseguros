# Robô das Seguradoras

Robô que entra nos portais das seguradoras (Porto, Bradesco, Allianz, Mapfre, Tokio Marine)
e executa tarefas repetitivas. Ele **roda no seu computador**: senhas e sessões nunca saem dele.

## Como funciona o login
1. Na primeira vez, o robô abre o Chrome no portal. Se você configurou o `.env`, ele preenche usuário e senha.
2. **Você** resolve o token, SMS ou captcha.
3. A sessão fica salva em `perfis/<seguradora>`. Nas próximas vezes o robô entra direto, até o portal expirar a sessão.

## Instalação (Windows, uma vez só)
1. Instale o Python em https://www.python.org/downloads/ e marque **"Add Python to PATH"** durante a instalação.
2. Baixe este repositório (botão verde **Code → Download ZIP** no GitHub) e descompacte.
3. Abra o **Prompt de Comando** dentro da pasta `robo-seguradoras` e rode:

```
pip install -r requirements.txt
python -m playwright install chromium
```

4. **Guarde o acesso de cada seguradora** no cofre de senhas do Windows. Assim o robô faz o login sozinho:
   ```
   python robo.py senha porto
   ```
   A senha não aparece enquanto você digita e não fica em nenhum arquivo.
   O token por SMS ou aplicativo continua sendo digitado por você na janela do Chrome.

## Panorama: visão geral de todas as seguradoras
```
python robo.py panorama
```
O robô entra em cada seguradora configurada, uma por vez, e coleta:
- **Parcelas** pendentes e vencidas, com destaque para as vencidas e as que vencem em 7 dias
- **Renovações** que vencem nos próximos 30 dias, mais as que já venceram sem renovar
- **Sinistros** em aberto

No fim ele gera `saidas/panorama/<data>/panorama.xlsx`, com uma aba de resumo e uma aba por assunto,
e `panorama.html`, uma página de resumo que abre sozinha no navegador.
Se uma seguradora falhar (login, site fora do ar ou tela mudou), o robô anota o erro e segue para a próxima.

Também dá para rodar só algumas: `python robo.py panorama porto allianz`

### Configurar o panorama de uma seguradora
1. `python robo.py mapear porto`
2. No navegador, vá até a tela de parcelas em aberto, aplique os filtros e pesquise. Depois aperte ENTER no Prompt.
   O robô anota as tabelas e as colunas que encontrou em `saidas/mapas/` e salva um print da tela.
3. Repita o passo 2 para as renovações e os sinistros. Para terminar, digite `S`.
4. Preencha o bloco `panorama:` da seguradora em `seguradoras.yaml`. O exemplo comentado no topo do arquivo mostra como.
   Se preferir, mande o arquivo `.txt` do mapa e os prints para o Claude preencher.

## Uso
```
python robo.py listar
python robo.py entrar porto
python robo.py tarefa porto print_inicial
python robo.py gravar porto
```

| Comando | O que faz |
|---|---|
| `listar` | Mostra as seguradoras e as tarefas disponíveis |
| `entrar <seg>` | Abre o portal para você logar e salva a sessão |
| `tarefa <seg> <tarefa>` | Executa uma tarefa (resultados em `saidas/`) |
| `gravar <seg>` | Abre o gravador: você clica no portal e ele gera o código da tarefa |
| `panorama [seg...]` | Visão geral de parcelas, renovações e sinistros |
| `mapear <seg>` | Anota as tabelas da tela, para configurar o panorama |

## Primeiro ajuste (5 minutos por seguradora)
1. **Confira a `url_login`** em `seguradoras.yaml`. Use o endereço que você usa para entrar no portal do corretor.
2. **Preencha `logado_se`**, de preferência. É algo que só aparece depois do login, por exemplo
   `text=Sair`. Sem isso, o robô pede para você apertar ENTER quando terminar de entrar.
3. **Preencha `campos_login`**, se quiser que o robô digite usuário e senha. Rode `python robo.py gravar porto`,
   use o botão de mira (Pick locator) do Inspector em cima do campo e copie o seletor.

## Criar uma tarefa nova
1. `python robo.py gravar porto`, depois clique em **Record** e faça o caminho no portal.
2. Copie `tarefas/_modelo.py` para, por exemplo, `tarefas/porto_comissoes.py`, e cole o código gravado dentro de `executar`.
3. `python robo.py tarefa porto porto_comissoes`

## Segurança
- `.env`, `perfis/` e `saidas/` estão no `.gitignore` e **não vão para o GitHub**.
- A pasta `perfis/` dá acesso logado aos portais. Não compartilhe essa pasta.
