"""Tira um print da página inicial do portal (serve para testar se o login funcionou)."""


def executar(page, cfg, pasta, args):
    page.wait_for_load_state("networkidle")
    destino = pasta / "pagina_inicial.png"
    page.screenshot(path=str(destino), full_page=True)
    print(f"  Print salvo: {destino}")
