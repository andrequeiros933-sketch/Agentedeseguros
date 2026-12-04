"""
Robô de acesso aos portais das seguradoras.

Uso:
    python robo.py listar                      -> mostra seguradoras e tarefas
    python robo.py entrar  <seguradora>        -> abre o portal para você fazer login (sessão fica salva)
    python robo.py tarefa  <seguradora> <tarefa> -> executa uma tarefa já logado
    python robo.py gravar  <seguradora>        -> abre o gravador do Playwright para criar novas tarefas
    python robo.py panorama [seguradoras...]   -> visão geral: parcelas, renovações e sinistros de todas
    python robo.py mapear  <seguradora>        -> anota as tabelas/colunas da tela (para configurar o panorama)

Cada seguradora usa um perfil de navegador próprio na pasta "perfis/".
Ali ficam os cookies da sessão: depois do primeiro login (com token/SMS),
o robô reaproveita a sessão até o portal expirar.
"""

import importlib
import os
import sys
import queue
import threading
import time
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent
PERFIS = BASE / "perfis"
SAIDAS = BASE / "saidas"
TAREFAS = BASE / "tarefas"

load_dotenv(BASE / ".env")


_LINHAS = queue.Queue()
_leitor = None


def _iniciar_leitor():
    """Um único leitor do teclado para o programa todo (evita disputa entre esperas de ENTER)."""
    global _leitor
    if _leitor is None:
        def ler():
            while True:
                try:
                    _LINHAS.put(input())
                except EOFError:
                    return
        _leitor = threading.Thread(target=ler, daemon=True)
        _leitor.start()


def limpar_teclado():
    _iniciar_leitor()
    while not _LINHAS.empty():
        _LINHAS.get_nowait()


def ler_linha(timeout=None):
    """Próxima linha digitada (ou None se passar o tempo)."""
    _iniciar_leitor()
    try:
        return _LINHAS.get(timeout=timeout)
    except queue.Empty:
        return None


def carregar_config():
    arquivo = os.getenv("ROBO_CONFIG") or (BASE / "seguradoras.yaml")
    with open(arquivo, encoding="utf-8") as f:
        return yaml.safe_load(f)["seguradoras"]


def abrir_navegador(pw, chave):
    """Abre um Chrome com perfil persistente da seguradora (mantém login entre execuções)."""
    perfil = PERFIS / chave
    perfil.mkdir(parents=True, exist_ok=True)
    opcoes = dict(
        user_data_dir=str(perfil),
        headless=False,  # portais de seguradora costumam bloquear navegador invisível
        viewport=None,
        accept_downloads=True,
        locale="pt-BR",
        args=["--start-maximized"],
    )
    try:
        # Usa o Google Chrome instalado (menos bloqueios); se não houver, usa o Chromium do Playwright.
        return pw.chromium.launch_persistent_context(channel="chrome", **opcoes)
    except Exception:
        return pw.chromium.launch_persistent_context(**opcoes)


def esta_logado(page, cfg, espera_ms=5000):
    """Confere se a sessão está ativa: pelo seletor 'logado_se' e/ou pelo trecho de endereço 'logado_url'."""
    seletor, trecho = cfg.get("logado_se"), cfg.get("logado_url")
    if not (seletor or trecho):
        return None  # não configurado: não dá para saber sozinho
    fim = time.time() + espera_ms / 1000
    while True:
        url = page.url.lower()
        ok_url = (not trecho) or (trecho.lower() in url and not any(p in url for p in ("login", "/auth", "sso")))
        ok_sel = (not seletor) or page.locator(seletor).first.is_visible()
        if ok_url and ok_sel:
            return True
        if time.time() >= fim:
            return False
        page.wait_for_timeout(500)


def preencher_credenciais(page, chave, cfg):
    """Preenche usuário/senha do .env, se você tiver configurado. Opcional."""
    usuario = os.getenv(f"{chave.upper()}_USUARIO")
    senha = os.getenv(f"{chave.upper()}_SENHA")
    campos = cfg.get("campos_login") or {}
    if not (usuario and senha and campos.get("usuario") and campos.get("senha")):
        return False
    try:
        page.fill(campos["usuario"], usuario, timeout=10000)
        page.fill(campos["senha"], senha, timeout=10000)
        if campos.get("botao"):
            page.click(campos["botao"])
        print("  Usuário e senha preenchidos a partir do .env.")
        return True
    except PWTimeout:
        print("  Não encontrei os campos de login (o site pode ter mudado). Preencha manualmente.")
        return False


def garantir_login(page, chave, cfg):
    """Vai ao portal; se a sessão caiu, tenta login automático e espera você concluir (token/SMS)."""
    page.goto(cfg["url_login"], wait_until="domcontentloaded")
    situacao = esta_logado(page, cfg)
    if situacao:
        print(f"  Sessão da {cfg['nome']} ainda ativa.")
        return

    preencher_credenciais(page, chave, cfg)
    print(f"\n>>> Termine o login da {cfg['nome']} na janela do navegador (token, SMS, captcha...).")

    limpar_teclado()
    automatico = bool(cfg.get("logado_se") or cfg.get("logado_url"))
    print("    " + ("Vou detectar sozinho quando entrar, ou aperte ENTER aqui quando estiver dentro."
                    if automatico else "Quando estiver dentro do portal, aperte ENTER aqui."))
    fim = time.time() + 10 * 60
    while time.time() < fim:
        if ler_linha(timeout=0.01) is not None or (automatico and esta_logado(page, cfg, espera_ms=0)):
            print("  Login confirmado.")
            page.wait_for_timeout(2000)
            return
        page.wait_for_timeout(1000)
    raise SystemExit("  Login não concluído em 10 minutos. Rode de novo.")


def cmd_listar(config):
    print("Seguradoras configuradas:")
    for chave, cfg in config.items():
        print(f"  {chave:12} {cfg['nome']:20} {cfg['url_login']}")
    print("\nTarefas disponíveis:")
    for arq in sorted(TAREFAS.glob("*.py")):
        if arq.stem.startswith("_"):
            continue
        mod = importlib.import_module(f"tarefas.{arq.stem}")
        print(f"  {arq.stem:25} {(mod.__doc__ or '').strip().splitlines()[0] if mod.__doc__ else ''}")


def cmd_entrar(chave, cfg):
    with sync_playwright() as pw:
        nav = abrir_navegador(pw, chave)
        page = nav.pages[0] if nav.pages else nav.new_page()
        garantir_login(page, chave, cfg)
        print(f"  Sessão salva em perfis/{chave}. Pode fechar.")
        nav.close()


def cmd_tarefa(chave, cfg, nome_tarefa, extras):
    try:
        mod = importlib.import_module(f"tarefas.{nome_tarefa}")
    except ModuleNotFoundError:
        raise SystemExit(f"Tarefa '{nome_tarefa}' não existe em tarefas/. Use: python robo.py listar")

    pasta = SAIDAS / chave / f"{datetime.now():%Y-%m-%d_%H%M%S}_{nome_tarefa}"
    pasta.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        nav = abrir_navegador(pw, chave)
        page = nav.pages[0] if nav.pages else nav.new_page()
        garantir_login(page, chave, cfg)
        print(f"  Executando tarefa '{nome_tarefa}'...")
        try:
            mod.executar(page=page, cfg=cfg, pasta=pasta, args=extras)
            print(f"  Concluído. Arquivos em: {pasta}")
        except Exception as e:
            page.screenshot(path=str(pasta / "erro.png"), full_page=True)
            print(f"  ERRO: {e}\n  Print da tela salvo em {pasta / 'erro.png'}")
            raise
        finally:
            nav.close()


def cmd_gravar(chave, cfg):
    with sync_playwright() as pw:
        nav = abrir_navegador(pw, chave)
        page = nav.pages[0] if nav.pages else nav.new_page()
        garantir_login(page, chave, cfg)
        print("\n>>> Abrindo o gravador. Clique em 'Record' na janela do Playwright Inspector,")
        print("    faça o passo a passo no portal e copie o código gerado para um arquivo em tarefas/.")
        page.pause()
        nav.close()


def cmd_panorama(config, escolhidas):
    import panorama
    import relatorio

    chaves = escolhidas or [c for c, cfg in config.items() if any((cfg.get("panorama") or {}).values())]
    if not chaves:
        raise SystemExit("Nenhuma seguradora tem o panorama configurado em seguradoras.yaml.")
    for c in chaves:
        if c not in config:
            raise SystemExit(f"Seguradora desconhecida: {c}")

    pasta = SAIDAS / "panorama" / f"{datetime.now():%Y-%m-%d_%H%M}"
    pasta.mkdir(parents=True, exist_ok=True)
    resultados = {}
    with sync_playwright() as pw:
        for chave in chaves:
            cfg = config[chave]
            print(f"\n=== {cfg['nome']} ===")
            sub = pasta / chave
            sub.mkdir(exist_ok=True)
            nav = None
            try:
                nav = abrir_navegador(pw, chave)
                page = nav.pages[0] if nav.pages else nav.new_page()
                garantir_login(page, chave, cfg)
                resultados[cfg["nome"]] = panorama.coletar(page, cfg, sub)
            except (Exception, SystemExit) as e:
                print(f"  Não foi possível concluir: {e}")
                resultados[cfg["nome"]] = {"erro_geral": str(e).splitlines()[0][:300] if str(e) else "falha no acesso"}
            finally:
                if nav:
                    nav.close()

    xlsx, pagina = relatorio.gerar(resultados, pasta)
    print(f"\nPanorama pronto:\n  {xlsx}\n  {pagina}")
    if not os.getenv("ROBO_SEM_ABRIR"):
        import webbrowser
        webbrowser.open(pagina.resolve().as_uri())


def cmd_mapear(chave, cfg):
    import panorama

    pasta = SAIDAS / "mapas"
    pasta.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        nav = abrir_navegador(pw, chave)
        page = nav.pages[0] if nav.pages else nav.new_page()
        garantir_login(page, chave, cfg)
        n = 1
        while True:
            print("\n>>> Navegue até a tela com a lista (parcelas, renovações ou sinistros) e aperte ENTER.\n"
                  "    Digite S e ENTER para sair: ", end="", flush=True)
            resp = (ler_linha() or "").strip().lower()
            if resp == "s":
                break
            page = nav.pages[-1]  # usa a aba mais recente (portais costumam abrir abas novas)
            destino = pasta / f"{chave}_{datetime.now():%Y%m%d_%H%M%S}_{n}.txt"
            print(panorama.mapear_tela(page, destino))
            print(f"  Salvo em {destino} (e um print .png ao lado)")
            n += 1
        nav.close()


def main():
    config = carregar_config()
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help", "ajuda"):
        print(__doc__)
        return
    comando = a[0]
    if comando == "listar":
        return cmd_listar(config)
    if comando == "panorama":
        return cmd_panorama(config, a[1:])

    if len(a) < 2 or a[1] not in config:
        raise SystemExit(f"Informe a seguradora: {', '.join(config)}")
    chave, cfg = a[1], config[a[1]]

    if comando == "entrar":
        cmd_entrar(chave, cfg)
    elif comando == "tarefa":
        if len(a) < 3:
            raise SystemExit("Informe a tarefa. Ex.: python robo.py tarefa porto print_inicial")
        cmd_tarefa(chave, cfg, a[2], a[3:])
    elif comando == "gravar":
        cmd_gravar(chave, cfg)
    elif comando == "mapear":
        cmd_mapear(chave, cfg)
    else:
        raise SystemExit(f"Comando desconhecido: {comando}")


if __name__ == "__main__":
    sys.path.insert(0, str(BASE))
    main()
