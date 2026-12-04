"""Gera o relatório consolidado do panorama: Excel (panorama.xlsx) e página de resumo (panorama.html)."""

import html
from datetime import date, datetime

from panorama import CAMPOS, CATEGORIAS, ROTULOS


def _brl(v):
    if v is None:
        return ""
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _dt(v):
    return v.strftime("%d/%m/%Y") if isinstance(v, date) else ("" if v is None else str(v))


def resumir(nome, res):
    """Números principais de uma seguradora."""
    if "erro_geral" in res:
        return {"seguradora": nome, "erro": res["erro_geral"]}
    p = res.get("parcelas", {}).get("registros", [])
    r = res.get("renovacoes", {}).get("registros", [])
    s = res.get("sinistros", {}).get("registros", [])
    venc = [x for x in p if x["status"] == "Vencida"]
    prox7 = [x for x in p if x["status"] == "A vencer" and x.get("dias") is not None and x["dias"] <= 7]
    erros = {CATEGORIAS[c]: res[c]["erro"] for c in CATEGORIAS if "erro" in res.get(c, {})}
    return {
        "seguradora": nome,
        "parc_vencidas": len(venc), "valor_vencidas": sum(x.get("valor") or 0 for x in venc),
        "parc_7dias": len(prox7), "valor_7dias": sum(x.get("valor") or 0 for x in prox7),
        "parc_total": len(p),
        "renovacoes": len(r), "renov_vencidas": sum(1 for x in r if x["status"] != "A renovar"),
        "sinistros": len(s),
        "pendencias": erros,
        "falhas": {c for c in CATEGORIAS if "erro" in res.get(c, {})},
    }


def gerar_excel(resultados, caminho):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    cab = ["Seguradora", "Parcelas vencidas", "Valor vencido", "Vencem em 7 dias", "Valor 7 dias",
           "Renovações próximas", "Renovações vencidas", "Sinistros em aberto", "Observações"]
    ws.append(cab)
    for nome, res in resultados.items():
        s = resumir(nome, res)
        if "erro" in s:
            ws.append([nome] + [None] * 7 + [f"ERRO: {s['erro']}"])
            continue
        obs = "; ".join(f"{k}: {v}" for k, v in s["pendencias"].items())
        f = s["falhas"]
        x = lambda cat, v: None if cat in f else v
        ws.append([nome, x("parcelas", s["parc_vencidas"]), x("parcelas", s["valor_vencidas"]),
                   x("parcelas", s["parc_7dias"]), x("parcelas", s["valor_7dias"]),
                   x("renovacoes", s["renovacoes"]), x("renovacoes", s["renov_vencidas"]),
                   x("sinistros", s["sinistros"]), obs])

    for cat, titulo in CATEGORIAS.items():
        aba = wb.create_sheet({"parcelas": "Parcelas", "renovacoes": "Renovações", "sinistros": "Sinistros"}[cat])
        campos = ["seguradora", "status", "dias"] + CAMPOS[cat]
        aba.append([ROTULOS[c] for c in campos])
        for nome, res in resultados.items():
            for r in res.get(cat, {}).get("registros", []):
                aba.append([nome if c == "seguradora" else r.get(c) for c in campos])
                if r.get("status") in ("Vencida", "Vencida sem renovar"):
                    for cel in aba[aba.max_row]:
                        cel.font = Font(color="B00020")

    for aba in wb.worksheets:
        for cel in aba[1]:
            cel.font = Font(bold=True, color="FFFFFF")
            cel.fill = PatternFill("solid", fgColor="1F3A5F")
        aba.freeze_panes = "A2"
        aba.auto_filter.ref = aba.dimensions
        for i, col in enumerate(aba.columns, 1):
            largura = max(len(str(c.value or "")) for c in col)
            aba.column_dimensions[get_column_letter(i)].width = min(max(largura + 2, 10), 50)
            titulo = str(col[0].value or "").lower()
            for c in col[1:]:
                if isinstance(c.value, (datetime, date)):
                    c.number_format = "DD/MM/YYYY"
                elif isinstance(c.value, float) and any(k in titulo for k in ("valor", "prêmio")):
                    c.number_format = '"R$" #,##0.00'
    wb.save(caminho)


CSS = """
body{font-family:Segoe UI,Arial,sans-serif;margin:0;background:#f4f6f9;color:#1d2433}
header{background:#1f3a5f;color:#fff;padding:18px 28px}header h1{margin:0;font-size:22px}
header p{margin:4px 0 0;opacity:.8;font-size:14px}main{padding:20px 28px}
.totais{display:flex;gap:14px;flex-wrap:wrap;margin-bottom:22px}
.tot{background:#fff;border-radius:10px;padding:14px 18px;min-width:170px;box-shadow:0 1px 3px #0001}
.tot b{display:block;font-size:26px}.tot span{font-size:13px;color:#5b6577}
.tot.alerta b{color:#b00020}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.card{background:#fff;border-radius:10px;padding:16px 18px;box-shadow:0 1px 3px #0001}
.card h2{margin:0 0 10px;font-size:18px}.linha{display:flex;justify-content:space-between;padding:5px 0;
border-bottom:1px solid #eef0f4;font-size:14px}.linha:last-child{border:0}
.verm{color:#b00020;font-weight:600}.cinza{color:#8a93a3;font-size:12px}div.cinza{margin-top:8px}
.erro{color:#b00020;font-size:13px}
details{background:#fff;border-radius:10px;margin-top:16px;padding:10px 16px;box-shadow:0 1px 3px #0001}
summary{cursor:pointer;font-weight:600;font-size:15px}
table{border-collapse:collapse;width:100%;margin-top:10px;font-size:13px}
th{background:#1f3a5f;color:#fff;text-align:left;padding:6px 8px}td{padding:5px 8px;border-bottom:1px solid #eef0f4}
tr.venc td{color:#b00020}
"""


def gerar_html(resultados, caminho):
    resumos = [resumir(n, r) for n, r in resultados.items()]
    ok = [s for s in resumos if "erro" not in s]
    e = html.escape
    tot = lambda k: sum(s[k] for s in ok)

    partes = [f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'><title>Panorama das seguradoras</title>"
              f"<style>{CSS}</style></head><body><header><h1>Panorama das seguradoras</h1>"
              f"<p>Gerado em {datetime.now():%d/%m/%Y às %H:%M}</p></header><main>"]
    partes.append("<div class='totais'>"
                  f"<div class='tot alerta'><b>{tot('parc_vencidas')}</b><span>Parcelas vencidas · {_brl(tot('valor_vencidas'))}</span></div>"
                  f"<div class='tot'><b>{tot('parc_7dias')}</b><span>Vencem em 7 dias · {_brl(tot('valor_7dias'))}</span></div>"
                  f"<div class='tot'><b>{tot('renovacoes')}</b><span>Renovações próximas</span></div>"
                  f"<div class='tot'><b>{tot('sinistros')}</b><span>Sinistros em aberto</span></div></div>")

    partes.append("<div class='cards'>")
    for s in resumos:
        partes.append(f"<div class='card'><h2>{e(s['seguradora'])}</h2>")
        if "erro" in s:
            partes.append(f"<div class='erro'>Não foi possível acessar: {e(s['erro'])}</div></div>")
            continue
        f = s["falhas"]
        cls = " class='verm'" if s["parc_vencidas"] else ""
        traco = "<span class='cinza'>—</span>"
        renov = f"{s['renovacoes']}" + (f" <span class='verm'>({s['renov_vencidas']} vencidas)</span>" if s["renov_vencidas"] else "")
        partes.append(
            f"<div class='linha'><span>Parcelas vencidas</span><span{cls}>"
            f"{traco if 'parcelas' in f else str(s['parc_vencidas']) + ' · ' + _brl(s['valor_vencidas'])}</span></div>"
            f"<div class='linha'><span>Vencem em 7 dias</span><span>"
            f"{traco if 'parcelas' in f else str(s['parc_7dias']) + ' · ' + _brl(s['valor_7dias'])}</span></div>"
            f"<div class='linha'><span>Renovações próximas</span><span>{traco if 'renovacoes' in f else renov}</span></div>"
            f"<div class='linha'><span>Sinistros em aberto</span><span>{traco if 'sinistros' in f else s['sinistros']}</span></div>")
        for cat, msg in s["pendencias"].items():
            partes.append(f"<div class='cinza'>{e(cat)}: {e(msg)}</div>")
        partes.append("</div>")
    partes.append("</div>")

    for cat, titulo in CATEGORIAS.items():
        campos = ["seguradora", "status", "dias"] + CAMPOS[cat]
        linhas = [(n, r) for n, res in resultados.items() for r in res.get(cat, {}).get("registros", [])]
        partes.append(f"<details{' open' if cat == 'parcelas' else ''}><summary>{titulo} ({len(linhas)})</summary>")
        if linhas:
            partes.append("<table><tr>" + "".join(f"<th>{ROTULOS[c]}</th>" for c in campos) + "</tr>")
            for n, r in linhas:
                venc = " class='venc'" if r.get("status") in ("Vencida", "Vencida sem renovar") else ""
                celulas = []
                for c in campos:
                    v = n if c == "seguradora" else r.get(c)
                    v = _brl(v) if c in ("valor", "premio") else _dt(v)
                    celulas.append(f"<td>{e(v)}</td>")
                partes.append(f"<tr{venc}>{''.join(celulas)}</tr>")
            partes.append("</table>")
        partes.append("</details>")

    partes.append("</main></body></html>")
    caminho.write_text("".join(partes), encoding="utf-8")


def gerar_resumo(resultados, caminho):
    """Resumo em texto (Markdown), para o Claude ler e responder na conversa."""
    L = [f"# Panorama das seguradoras ({datetime.now():%d/%m/%Y %H:%M})", ""]
    for nome, res in resultados.items():
        s = resumir(nome, res)
        L.append(f"## {nome}")
        if "erro" in s:
            L += [f"- NÃO ACESSADA: {s['erro']}", ""]
            continue
        f = s["falhas"]
        L.append("- Parcelas vencidas: " + ("não verificado" if "parcelas" in f else f"{s['parc_vencidas']} ({_brl(s['valor_vencidas'])})"))
        L.append("- Vencem em 7 dias: " + ("não verificado" if "parcelas" in f else f"{s['parc_7dias']} ({_brl(s['valor_7dias'])})"))
        L.append("- Renovações próximas: " + ("não verificado" if "renovacoes" in f else f"{s['renovacoes']} ({s['renov_vencidas']} vencidas sem renovar)"))
        L.append("- Sinistros em aberto: " + ("não verificado" if "sinistros" in f else str(s["sinistros"])))
        for cat, msg in s["pendencias"].items():
            L.append(f"- Problema em {cat}: {msg}")
        for cat, titulo in CATEGORIAS.items():
            regs = res.get(cat, {}).get("registros", [])
            if not regs:
                continue
            campos = ["status", "dias"] + CAMPOS[cat]
            L += ["", f"### {titulo}", "| " + " | ".join(ROTULOS[c] for c in campos) + " |",
                  "|" + "---|" * len(campos)]
            for r in regs:
                L.append("| " + " | ".join((_brl(r.get(c)) if c in ("valor", "premio") else _dt(r.get(c))) for c in campos) + " |")
        L.append("")
    caminho.write_text("\n".join(L), encoding="utf-8")


def gerar(resultados, pasta):
    xlsx, pagina, resumo = pasta / "panorama.xlsx", pasta / "panorama.html", pasta / "resumo.md"
    gerar_excel(resultados, xlsx)
    gerar_html(resultados, pagina)
    gerar_resumo(resultados, resumo)
    return xlsx, pagina, resumo
