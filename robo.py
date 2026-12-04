"""
Robô de acesso aos portais das seguradoras.

Uso:
    python robo.py listar                      -> mostra seguradoras e tarefas
    python robo.py entrar  <seguradora>        -> abre o portal para você fazer login (sessão fica salva)
    python robo.py tarefa  <seguradora> <tarefa> -> executa uma tarefa já logado
    python robo.py gravar  <seguradora>        -> abre o gravador do Playwright para criar novas tarefas

Cada seguradora usa um perfil de navegador próprio na pasta "perfis/".
Ali ficam os cookies da sessão: depois do primeiro login (com token/SMS),
o robô reaproveita a sessão até o portal expirar.
"""

import importlib
import os
import sys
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


def carregar_config():
    with open(BASE / "seguradoras.yaml", encoding="utf-8") as f:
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
    """Confere se a sessão está ativa usando o seletor 'logado_se' do seguradoras.yaml."""
    seletor = cfg.get("logado_se")
    if not seletor:
        return None  # não configurado: não dá para saber sozinho
    try:
        page.wait_for_selector(seletor, timeout=espera_ms)
        return True
    except PWTimeout:
        return False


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

    if cfg.get("logado_se"):
        print("    Vou detectar sozinho quando entrar (espero até 5 minutos)...")
        if esta_logado(page, cfg, espera_ms=5 * 60 * 1000):
            print("  Login detectado.")
            return
        raise SystemExit("  Login não detectado a tempo. Rode de novo.")
    input("    Quando estiver dentro do portal, aperte ENTER aqui... ")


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


def main():
    config = carregar_config()
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help", "ajuda"):
        print(__doc__)
        return
    comando = a[0]
    if comando == "listar":
        return cmd_listar(config)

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
    else:
        raise SystemExit(f"Comando desconhecido: {comando}")


if __name__ == "__main__":
    sys.path.insert(0, str(BASE))
    main()
