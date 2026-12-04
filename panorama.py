"""
Coleta do panorama: parcelas pendentes/vencidas, renovações próximas e sinistros em aberto.

Cada seguradora descreve no seguradoras.yaml, para cada categoria:
  passos   -> o caminho até a tela (ir, clicar, preencher, selecionar, esperar, baixar)
  tabela   -> seletor da tabela na tela   (OU use o passo 'baixar' para ler um Excel/CSV exportado)
  colunas  -> qual coluna do portal corresponde a cada campo padrão
"""

import csv
import re
import unicodedata
from datetime import date, datetime, timedelta

CATEGORIAS = {
    "parcelas": "Parcelas pendentes / vencidas",
    "renovacoes": "Renovações próximas",
    "sinistros": "Sinistros em aberto",
}

CAMPOS = {
    "parcelas": ["cliente", "apolice", "ramo", "parcela", "vencimento", "valor", "situacao"],
    "renovacoes": ["cliente", "apolice", "ramo", "fim_vigencia", "premio", "situacao"],
    "sinistros": ["cliente", "apolice", "sinistro", "ramo", "data_aviso", "etapa", "valor", "situacao"],
}

ROTULOS = {
    "cliente": "Cliente", "apolice": "Apólice", "parcela": "Parcela", "vencimento": "Vencimento",
    "valor": "Valor", "situacao": "Situação", "ramo": "Ramo", "fim_vigencia": "Fim vigência",
    "premio": "Prêmio", "sinistro": "Sinistro", "data_aviso": "Data aviso",
    "etapa": "Etapa", "seguradora": "Seguradora", "status": "Status", "dias": "Dias",
}


# ---------------------------------------------------------------- utilidades

def _norm(txt):
    txt = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", txt).strip().lower()


def para_data(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[: len(datetime.now().strftime(fmt))], fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    return None


def para_valor(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if "," in s:  # formato brasileiro 1.234,56
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def expandir_datas(texto):
    """Troca {hoje}, {hoje+30}, {hoje-90} por datas dd/mm/aaaa (útil em filtros de período)."""
    def troca(m):
        dias = int(m[1] or 0)
        return (date.today() + timedelta(days=dias)).strftime("%d/%m/%Y")
    return re.sub(r"\{hoje([+-]\d+)?\}", troca, str(texto))


# ---------------------------------------------------------------- navegação

def _alvo(page, cfg_cat):
    """Página ou quadro (iframe) onde está a tabela."""
    quadro = cfg_cat.get("quadro")
    if not quadro:
        return page
    for f in page.frames:
        if quadro in f.url or quadro == f.name:
            return f
    raise RuntimeError(f"Quadro (iframe) '{quadro}' não encontrado na tela.")


def executar_passos(page, passos, pasta, nome):
    arquivo = None
    for passo in passos or []:
        (acao, valor), = passo.items()
        if acao == "ir":
            page.goto(valor, wait_until="domcontentloaded")
        elif acao == "clicar":
            page.locator(valor).first.click()
        elif acao == "preencher":
            page.locator(valor["campo"]).first.fill(expandir_datas(valor["valor"]))
        elif acao == "selecionar":
            page.locator(valor["campo"]).first.select_option(label=str(valor["opcao"]))
        elif acao == "esperar":
            if isinstance(valor, (int, float)):
                page.wait_for_timeout(int(valor * 1000))
            else:
                page.locator(valor).first.wait_for(timeout=60000)
        elif acao == "baixar":
            with page.expect_download(timeout=120000) as d:
                page.locator(valor).first.click()
            dl = d.value
            arquivo = pasta / f"{nome}_{dl.suggested_filename}"
            dl.save_as(arquivo)
        else:
            raise RuntimeError(f"Passo desconhecido: {acao}")
        page.wait_for_load_state("domcontentloaded")
    return arquivo


JS_TABELA = """(t) => {
  const linhas = [...t.querySelectorAll('tr')].map(tr =>
    [...tr.querySelectorAll('th,td')].map(c => c.innerText.trim()));
  return linhas.filter(l => l.some(c => c !== ''));
}"""


def ler_tabela_tela(page, cfg_cat):
    alvo = _alvo(page, cfg_cat)
    seletor = cfg_cat["tabela"]
    alvo.locator(seletor).first.wait_for(timeout=60000)
    todas = []
    cabecalho = None
    for _ in range(int(cfg_cat.get("max_paginas", 30))):
        linhas = alvo.locator(seletor).first.evaluate(JS_TABELA)
        if linhas:
            if cabecalho is None:
                cabecalho = linhas[0]
            todas += [l for l in linhas[1:] if l != cabecalho]
        prox = cfg_cat.get("proxima_pagina")
        if not prox:
            break
        botao = alvo.locator(prox).first
        if botao.count() == 0 or not botao.is_enabled() or not botao.is_visible():
            break
        botao.click()
        page.wait_for_timeout(1500)
    return cabecalho or [], todas


# ---- tabelas feitas de blocos <div> (sem <table>), achadas pelos nomes das colunas

JS_TABELA_DIV = """(rotulos) => {
  const norm = s => (s || '').normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '')
                    .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const quer = rotulos.map(norm);
  const visivel = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  let cab = null;
  for (const e of document.querySelectorAll('body *')) {
    if (e.childElementCount < quer.length) continue;
    const textos = [...e.children].map(c => norm(c.innerText));
    if (quer.every(q => textos.includes(q)) && visivel(e)) { cab = e; break; }
  }
  if (!cab) return null;
  const cels = [...cab.children];
  const n = cels.length;
  const esq = cels.map(c => c.getBoundingClientRect().left);
  const topoCab = cab.getBoundingClientRect().top;
  let linhas = [];
  for (const e of document.querySelectorAll('body *')) {
    if (e === cab || e.childElementCount !== n || cab.contains(e) || e.contains(cab) || !visivel(e)) continue;
    if (e.getBoundingClientRect().top <= topoCab) continue;
    let alinhadas = 0;
    [...e.children].forEach((c, i) => { if (Math.abs(c.getBoundingClientRect().left - esq[i]) < 6) alinhadas++; });
    if (alinhadas >= n - 1) linhas.push(e);
  }
  linhas = linhas.filter(l => !linhas.some(o => o !== l && o.contains(l)));
  linhas.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
  return {cab: cels.map(c => c.innerText.trim()),
          linhas: linhas.map(l => [...l.children].map(c => c.innerText.trim()))};
}"""


def _rotulos_cabecalho(cfg_cat):
    if cfg_cat.get("cabecalho"):
        return cfg_cat["cabecalho"]
    return [v["coluna"] if isinstance(v, dict) else v for v in (cfg_cat.get("colunas") or {}).values()]


def aguardar_resultado(page, cfg_cat, espera_s=60):
    """Espera aparecer a tabela ou a mensagem de 'nenhum resultado'. Devolve 'ok' ou 'vazio'."""
    rotulos = _rotulos_cabecalho(cfg_cat)
    for _ in range(espera_s):
        if cfg_cat.get("cabecalho"):
            r = page.evaluate(JS_TABELA_DIV, rotulos)
            if r and r["linhas"]:
                return "ok"
        elif cfg_cat.get("tabela"):
            if page.locator(cfg_cat["tabela"]).first.is_visible():
                return "ok"
        else:
            return "ok"
        vazio = cfg_cat.get("vazio_se")
        if vazio and page.locator(vazio).first.is_visible():
            return "vazio"
        page.wait_for_timeout(1000)
    raise RuntimeError("Nem a tabela nem a mensagem de 'nenhum resultado' apareceram em 60s.")


def _botao_desativado(loc):
    return loc.evaluate("""el => { const b = el.closest('button,[role=button],a') || el;
        return !!(b.disabled || b.getAttribute('aria-disabled') === 'true' || /disabled/i.test(b.className)); }""")


def ler_tabela_div(page, cfg_cat):
    rotulos = _rotulos_cabecalho(cfg_cat)
    r = page.evaluate(JS_TABELA_DIV, rotulos)
    if not r:
        raise RuntimeError(f"Não achei a tabela com as colunas {rotulos}.")
    cabecalho, todas, pagina = r["cab"], list(r["linhas"]), r["linhas"]
    prox = cfg_cat.get("proxima_pagina")
    for _ in range(int(cfg_cat.get("max_paginas", 50)) - 1):
        if not prox:
            break
        botao = page.locator(prox).first
        if botao.count() == 0 or not botao.is_visible() or _botao_desativado(botao):
            break
        try:
            botao.click(timeout=5000)
        except Exception:
            break
        nova = None
        for _ in range(15):  # espera a página mudar
            page.wait_for_timeout(1000)
            r = page.evaluate(JS_TABELA_DIV, rotulos)
            if r and r["linhas"] and r["linhas"] != pagina:
                nova = r["linhas"]
                break
        if not nova:
            break  # não mudou: era a última página
        todas += nova
        pagina = nova
    return cabecalho, todas


def ler_arquivo(caminho, cfg_cat):
    ext = caminho.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        ws = load_workbook(caminho, read_only=True, data_only=True).active
        linhas = [list(r) for r in ws.iter_rows(values_only=True)]
    elif ext in (".csv", ".txt"):
        bruto = caminho.read_bytes()
        try:
            texto = bruto.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = bruto.decode("latin-1")
        sep = ";" if texto.count(";") > texto.count(",") else ","
        linhas = list(csv.reader(texto.splitlines(), delimiter=sep))
    else:
        raise RuntimeError(f"Formato de arquivo não suportado: {ext} (use Excel .xlsx ou CSV)")

    # o cabeçalho é a primeira linha que contém as colunas configuradas
    esperadas = [_norm(c) for c in _rotulos_cabecalho({"colunas": cfg_cat.get("colunas")})]
    for i, l in enumerate(linhas):
        celulas = [_norm(c) for c in l]
        if esperadas and sum(any(e and e in c for c in celulas) for e in esperadas) >= min(2, len(esperadas)):
            return [str(c or "") for c in l], linhas[i + 1:]
    return [str(c or "") for c in linhas[0]], linhas[1:]


# ---------------------------------------------------------------- normalização

def _celula(linha, i, n_linha):
    """Valor da célula; em células de várias linhas (ex.: 'Produto' + nº da apólice), pega a linha pedida."""
    v = linha[i] if i < len(linha) else None
    if isinstance(v, str):
        partes = [x.strip() for x in v.splitlines() if x.strip()]
        return partes[n_linha - 1] if len(partes) >= n_linha else None
    return v if n_linha == 1 else None


def normalizar(cat, cabecalho, linhas, cfg_cat):
    mapa = cfg_cat.get("colunas") or {}
    cab = [_norm(c) for c in cabecalho]
    idx, linha_de = {}, {}
    for campo, spec in mapa.items():
        nome_portal = spec["coluna"] if isinstance(spec, dict) else spec
        linha_de[campo] = int(spec.get("linha", 1)) if isinstance(spec, dict) else 1
        alvo = _norm(nome_portal)
        pos = next((i for i, c in enumerate(cab) if c == alvo), None)
        if pos is None:
            pos = next((i for i, c in enumerate(cab) if alvo and alvo in c), None)
        if pos is None:
            raise RuntimeError(f"Coluna '{nome_portal}' ({campo}) não encontrada. Colunas na tela: {cabecalho}")
        idx[campo] = pos

    registros = []
    for l in linhas:
        if not any(str(c or "").strip() for c in l):
            continue
        r = {campo: _celula(l, i, linha_de[campo]) for campo, i in idx.items()}
        for campo in ("vencimento", "fim_vigencia", "data_aviso"):
            if campo in r:
                r[campo] = para_data(r[campo])
        for campo in ("valor", "premio"):
            if campo in r:
                r[campo] = para_valor(r[campo])
        for campo in ("cliente", "apolice", "parcela", "ramo", "sinistro", "etapa", "situacao"):
            if campo in r and r[campo] is not None:
                r[campo] = str(r[campo]).strip()
        registros.append(r)
    return aplicar_regras(cat, registros, cfg_cat)


def aplicar_regras(cat, registros, cfg_cat):
    hoje = date.today()
    excluir = [_norm(s) for s in cfg_cat.get("excluir_situacao") or []]
    saida = []
    for r in registros:
        if excluir and any(e in _norm(r.get("situacao")) for e in excluir):
            continue
        if cat == "parcelas":
            v = r.get("vencimento")
            r["dias"] = (v - hoje).days if v else None
            r["status"] = "Vencida" if v and v < hoje else "A vencer"
        elif cat == "renovacoes":
            fim = r.get("fim_vigencia")
            janela = int(cfg_cat.get("dias", 30))
            if fim and not (hoje - timedelta(days=15) <= fim <= hoje + timedelta(days=janela)):
                continue
            r["dias"] = (fim - hoje).days if fim else None
            r["status"] = "Vencida sem renovar" if fim and fim < hoje else "A renovar"
        elif cat == "sinistros":
            av = r.get("data_aviso")
            r["dias"] = (hoje - av).days if av else None
            r["status"] = "Em aberto"
        saida.append(r)
    chave = {"parcelas": "vencimento", "renovacoes": "fim_vigencia", "sinistros": "data_aviso"}[cat]
    saida.sort(key=lambda r: r.get(chave) or date.max)
    return saida


# ---------------------------------------------------------------- coleta

def coletar(page, cfg, pasta):
    """Coleta as três categorias de uma seguradora. Retorna {cat: {'registros': [...]} ou {'erro': ...}}."""
    resultado = {}
    painel = cfg.get("panorama") or {}
    for cat in CATEGORIAS:
        cfg_cat = painel.get(cat)
        if not cfg_cat:
            resultado[cat] = {"erro": "não configurado"}
            continue
        print(f"    - {CATEGORIAS[cat]}...", end=" ", flush=True)
        try:
            arquivo = executar_passos(page, cfg_cat.get("passos"), pasta, cat)
            if not arquivo and aguardar_resultado(page, cfg_cat) == "vazio":
                resultado[cat] = {"registros": []}
                print("nenhum (a tela informou que não há resultados)")
                continue
            if not arquivo and cfg_cat.get("baixar"):
                arquivo = executar_passos(page, [{"baixar": cfg_cat["baixar"]}], pasta, cat)
            if arquivo:
                cab, linhas = ler_arquivo(arquivo, cfg_cat)
            elif cfg_cat.get("cabecalho"):
                cab, linhas = ler_tabela_div(page, cfg_cat)
            elif cfg_cat.get("tabela"):
                cab, linhas = ler_tabela_tela(page, cfg_cat)
            else:
                raise RuntimeError("configure 'cabecalho', 'tabela' ou 'baixar'")
            regs = normalizar(cat, cab, linhas, cfg_cat)
            resultado[cat] = {"registros": regs}
            print(f"{len(regs)} encontrados")
        except Exception as e:
            page.screenshot(path=str(pasta / f"erro_{cat}.png"), full_page=True)
            resultado[cat] = {"erro": str(e).splitlines()[0][:300]}
            print(f"ERRO: {resultado[cat]['erro']}")
    return resultado


# ---------------------------------------------------------------- mapear tela

JS_MAPA = """() => [...document.querySelectorAll('table')].map((t, i) => {
  const linhas = [...t.querySelectorAll('tr')];
  const cab = linhas.length ? [...linhas[0].querySelectorAll('th,td')].map(c => c.innerText.trim()) : [];
  return {i, id: t.id, classe: t.className, linhas: linhas.length, cab, visivel: t.offsetParent !== null};
})"""


def mapear_tela(page, destino):
    """Lista as tabelas da tela atual (inclusive dentro de iframes) com seus cabeçalhos."""
    out = [f"URL: {page.url}", f"Título: {page.title()}", ""]
    for f in page.frames:
        try:
            tabelas = f.evaluate(JS_MAPA)
        except Exception:
            continue
        tabelas = [t for t in tabelas if t["visivel"] and t["linhas"] > 1 and len(t["cab"]) > 1]
        if not tabelas:
            continue
        if f != page.main_frame:
            out.append(f"--- Dentro do quadro (iframe): use  quadro: \"{f.name or f.url}\"")
        for t in tabelas:
            seletor = f"#{t['id']}" if t["id"] else f"table >> nth={t['i']}"
            out.append(f"Tabela  tabela: \"{seletor}\"   ({t['linhas'] - 1} linhas)")
            out.append("   Colunas: " + " | ".join(c for c in t["cab"] if c))
        out.append("")
    if len(out) == 3:
        out.append("Nenhuma tabela encontrada nesta tela. Se o portal tiver botão de exportar Excel, use o passo 'baixar'.")
    destino.write_text("\n".join(out), encoding="utf-8")
    page.screenshot(path=str(destino.with_suffix(".png")), full_page=True)
    return "\n".join(out)
