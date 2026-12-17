"""Texto automático tipo 'ANÁLISE DE AGOSTO/26' da apresentação de
referência: resume a variação Real x Orçado de uma métrica (Receita
Bruta, Despesa Total) e nomeia as categorias que mais pesaram pra cima e
pra baixo — sem IA, só o dado já calculado em analise_categoria.py
preenchendo um molde de frase. Critério confirmado com o usuário: maior
variação em R$ (absoluta), mostrando os dois lados (ofensores e
compensadores), até 3 categorias nomeadas por frase."""

from formatting import format_brl_compacto, format_brl_md

N_OFENSORES = 3

# Artigo por indicador (item 20, 2026-11-11) — "A Lucro Bruto..." lia
# errado (Lucro Bruto é masculino). Fallback "A" preserva o texto de
# qualquer nome_metrica ainda não listado aqui (era o comportamento de
# antes, fixo em "A", pra todos).
GENERO_METRICA = {
    "Receita Bruta": "A",
    "Lucro Bruto": "O",
    "Despesa Administrativa": "A",
    "Despesa Total": "A",
}


def _juntar_itens(itens: list[str]) -> str:
    """"A, B e C" (vírgula entre todos, "e" só antes do último) — antes
    era sempre " e " entre todos, mesmo com 3+ itens ("A e B e C")."""
    if not itens:
        return ""
    if len(itens) == 1:
        return itens[0]
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def _fmt_pct_abs(valor: float) -> str:
    return f"{abs(valor) * 100:.1f}%".replace(".", ",")


def _fmt_pct_sinal(valor: float) -> str:
    return f"{valor * 100:+.1f}%".replace(".", ",")


def _fmt_brl_sinal(valor: float) -> str:
    """Compacto com sinal explícito, sem parênteses (tipo '-1,7MM' da
    apresentação de referência) — usado dentro de um parêntese que já
    contém o '%', pra não ficar com dois estilos de negativo misturados
    (sinal no %, parênteses no R$) no mesmo item."""
    sinal = "+" if valor >= 0 else "-"
    return f"{sinal}{format_brl_compacto(abs(valor))}"


def _top_variacoes(serie_real, serie_orc, n=N_OFENSORES):
    """Lista (categoria, delta, pct) ordenada por |delta| desc — só
    categorias com Orçado <> 0 disponível (sem isso não dá pra calcular
    desvio percentual)."""
    if serie_orc is None:
        return []
    categorias = set(serie_real.index) | set(serie_orc.index)
    linhas = []
    for cat in categorias:
        real = serie_real.get(cat, 0.0) or 0.0
        orc = serie_orc.get(cat, 0.0) or 0.0
        if not orc:
            continue
        delta = real - orc
        linhas.append((cat, delta, delta / abs(orc)))
    linhas.sort(key=lambda t: -abs(t[1]))
    return linhas[:n]


N_RESULTADO = 5


def top_ofensores_e_promotores(
    serie_real, serie_orc, n: int = N_RESULTADO, favoravel_se_maior: bool = True,
) -> tuple[list, list]:
    """Mesma base de _top_variacoes (delta Real-Orçado por Categoria/linha,
    só onde o Orçado é <> 0 — sem isso não dá pra calcular desvio %), mas
    separa ofensores de promotores ANTES de cortar em N cada, não depois —
    ao contrário de _top_variacoes (usado em gerar_analise), que corta nos
    N maiores |delta| gerais e só depois separa, podendo sobrar só um dos
    dois lados. Usado pela seção "Ofensores e Promotores do Resultado", que
    sempre quer até N de cada lado — pedido do usuário, 2026-12-17."""
    if serie_orc is None:
        return [], []
    categorias = set(serie_real.index) | set(serie_orc.index)
    linhas = []
    for cat in categorias:
        real = serie_real.get(cat, 0.0) or 0.0
        orc = serie_orc.get(cat, 0.0) or 0.0
        if not orc:
            continue
        delta = real - orc
        linhas.append((cat, delta, delta / abs(orc)))
    ofensores = sorted((t for t in linhas if (t[1] >= 0) != favoravel_se_maior), key=lambda t: -abs(t[1]))[:n]
    promotores = sorted((t for t in linhas if (t[1] >= 0) == favoravel_se_maior), key=lambda t: -abs(t[1]))[:n]
    return ofensores, promotores


def render_ofensores_promotores(ofensores: list, promotores: list) -> str:
    """Lista em texto (HTML simples, pra entrar numa render_caixa_narrativa)
    dos ofensores/promotores já calculados (top_ofensores_e_promotores) —
    cada item com Categoria/linha, desvio em R$ e % contra o Orçado."""

    def _linha(cat, delta, pct):
        return f"<li><b>{cat}</b>: {_fmt_brl_sinal(delta)} ({_fmt_pct_sinal(pct)})</li>"

    def _bloco(titulo, itens):
        if not itens:
            return f"<b>{titulo}:</b> nenhum."
        return f"<b>{titulo}:</b><ul style='margin:4px 0 0 0; padding-left:20px;'>" + "".join(_linha(*t) for t in itens) + "</ul>"

    return _bloco("🔻 Ofensores", ofensores) + _bloco("🔺 Promotores", promotores)


def gerar_analise(
    nome_metrica: str,
    periodo_label: str,
    real_total: float,
    orc_total: float | None,
    serie_real_cat,
    serie_orc_cat,
    favoravel_se_maior: bool = True,
) -> str:
    """favoravel_se_maior=True (Receita): real > orçado é bom.
    favoravel_se_maior=False (Despesa): real > orçado é ruim (gastou mais)."""
    artigo = GENERO_METRICA.get(nome_metrica, "A")
    if not orc_total:
        return (
            f"{artigo} <b>{nome_metrica} de {periodo_label}</b> totalizou {format_brl_md(real_total)}. "
            "Orçado não disponível pra essa Revisão/Cenário — sem como calcular o desvio."
        )

    delta_total = real_total - orc_total
    direcao = "acima" if delta_total >= 0 else "abaixo"

    top = _top_variacoes(serie_real_cat, serie_orc_cat)
    desfavoraveis = [t for t in top if (t[1] >= 0) != favoravel_se_maior]
    favoraveis = [t for t in top if (t[1] >= 0) == favoravel_se_maior]

    def _item(cat, delta, pct):
        return f"<b>{cat}</b> ({_fmt_pct_sinal(pct)}, {_fmt_brl_sinal(delta)})"

    partes = []
    if desfavoraveis:
        partes.append("Ofensores: " + _juntar_itens([_item(*t) for t in desfavoraveis]))
    if favoraveis:
        conectivo = "compensados por" if desfavoraveis else "Impulsionado por"
        partes.append(f"{conectivo} " + _juntar_itens([_item(*t) for t in favoraveis]))
    frase_extra = (" " + "; ".join(partes) + ".") if partes else ""

    # format_brl_md já envolve negativo em parênteses sozinho — não duplicar
    # (senão vira "((R$ X))" quando o desvio é desfavorável).
    delta_texto = format_brl_md(delta_total)
    delta_texto = delta_texto if delta_texto.startswith("(") else f"({delta_texto})"
    return (
        f"{artigo} <b>{nome_metrica} de {periodo_label}</b> totalizou {format_brl_md(real_total)}, "
        f"encerrando <b>{_fmt_pct_abs(delta_total / abs(orc_total))} {direcao} do orçamento</b> "
        f"{delta_texto} de {format_brl_md(orc_total)}.{frase_extra}"
    )
