"""Classificação manual de Centro de Custo -> categoria, persistida no
Dropbox (mesma conta do DASH_DIRETORIA) — passou a ser assim em 2026-10-21
pra sobreviver a reinício/redeploy na nuvem (Streamlit Community Cloud não
tem disco persistente) e ficar igual pra qualquer um que abrir o link, em
vez de "por computador". Chave sempre o código do Centro de Custo (estável
entre Realizado e Previsto) — o nome descritivo só é guardado junto para
exibição/busca."""

import re

import streamlit as st

from config import DROPBOX_CATEGORIAS, DROPBOX_CLASSIFICACOES
from dados import normalizar_codigo_cc
from dropbox_io import baixar_json, salvar_json

# TTL curto (não permanente) — comprovado por profiling (2026-11-11, item
# 32): carregar_classificacoes() é chamada dezenas de vezes numa única
# troca de filtro (uma vez por categoria calculada), e cada chamada sem
# cache fazia uma ida de verdade ao Dropbox (~1,4s cada, ~42s só nisso
# numa troca de filtro pra um mês novo) — baixar_json() já cacheia o
# CONTEÚDO por rev, mas ainda assim checa a rev (1 chamada de rede) a cada
# invocação. TTL (não cache permanente) continua refletindo uma
# classificação recém-editada em até 60s, sem recriar o problema que a
# migração pro Dropbox (2026-10-21) resolveu.
_TTL_CLASSIFICACOES = 60


@st.cache_data(show_spinner=False, ttl=_TTL_CLASSIFICACOES)
def carregar_categorias() -> list[str]:
    return baixar_json(DROPBOX_CATEGORIAS, [])


def salvar_categorias(categorias: list[str]) -> None:
    salvar_json(DROPBOX_CATEGORIAS, sorted(set(categorias)))
    carregar_categorias.clear()  # senão a própria página ficava até 60s sem ver o que acabou de salvar


def adicionar_categoria(nova: str) -> list[str]:
    categorias = carregar_categorias()
    nova = nova.strip()
    if nova and nova not in categorias:
        categorias.append(nova)
        salvar_categorias(categorias)
    return categorias


def remover_categoria(categoria: str) -> list[str]:
    categorias = [c for c in carregar_categorias() if c != categoria]
    salvar_categorias(categorias)
    return categorias


# Classificações fixas — sempre prevalecem sobre o que estiver salvo no
# arquivo e não podem ser alteradas pela página "Classificar Centros de
# Custo" (nem aparecem lá como editáveis). "AJUSTE" fixado em Backlog Ativo
# a pedido do usuário (2026-10-21): vinha caindo em "Outros" e não deve ser
# reclassificado nunca, por mais que alguém tente editar.
#
# Os demais (2026-10-23) são "códigos-bucket" da aba "Tabelas dimensão" do
# Refinado Engenharias — texto no lugar de um código numérico de verdade
# (JURIDICO, PLR, SEM RATEIO, CATERING ASAP, DIRETORIA COMERCIAL,
# GERENTES REGIONAIS, ESTOQUE - BALDIM, DESMOBILIZADO), só usados no
# Orçado/Previsto. Nunca aparecem na página "Classificar Centros de Custo"
# pra edição (ela só lista códigos de Realizado/Previsto "antigo", não os
# do Refinado) — ficam fixos aqui, por instrução direta do usuário.
# "01962.S01GO" é um código numérico de verdade que aponta pro mesmo nome
# "GERENTES REGIONAIS" na tabela dimensão — mesma categoria, por
# consistência. "PLR" fica na categoria "PLR" de propósito (não uma das
# categorias de Despesa normais) — mesma categoria que o Realizado já usa
# pros Centro de Custo com "PLR " no nome (ver _marcar_plr_pelo_nome em
# analise_categoria.py), pra ficar igual entre Previsto e Realizado.
CLASSIFICACOES_FIXAS: dict[str, dict[str, str]] = {
    "AJUSTE": {"nome": "AJUSTE", "categoria": "Backlog Ativo"},
    # Mapeamento automático confirmado pelo usuário (2026-11-11, item 5): é
    # um código-bucket do Funil de Vendas (não tem nome de projeto real —
    # ver comentário de _ler_tabela_dimensao em dados.py), aparecia como
    # "Não classificado" nos gráficos da página principal mesmo nunca indo
    # aparecer na página "Classificar Centros de Custo" (ela só lista
    # códigos de Realizado/Previsto "antigo", não os do Refinado).
    "FUNIL DE VENDAS": {"nome": "FUNIL DE VENDAS", "categoria": "Funil de Vendas"},
    "JURIDICO": {"nome": "JURIDICO", "categoria": "Não operacional"},
    "PLR": {"nome": "PLR GESTORES", "categoria": "PLR"},
    "SEM RATEIO": {"nome": "SEM RATEIO", "categoria": "Outros"},
    "CATERING ASAP": {"nome": "CATERING ASAP", "categoria": "Backlog Inativo"},
    "DIRETORIA COMERCIAL": {"nome": "COMISSÃO - COMERCIAL", "categoria": "Despesa - Comercial"},
    "GERENTES REGIONAIS": {"nome": "GERENTES REGIONAIS", "categoria": "Não operacional"},
    "01962.S01GO": {"nome": "GERENTES REGIONAIS", "categoria": "Não operacional"},
    "ESTOQUE - BALDIM": {"nome": "ESTOQUE - BALDIM", "categoria": "Estoque"},
    "DESMOBILIZADO": {"nome": "CMOC", "categoria": "Backlog Inativo"},
}

# Centro de Custo "novo" da Superus: código SIN/REG (já normalizado, prefixo
# numérico sempre 01 — ver normalizar_codigo_cc acima) cujo sufixo do
# projeto começa em "26" (ano de abertura) é sempre "Backlog Novo",
# independente do que estiver salvo manualmente — pedido do usuário,
# 2026-12-17: redefine de uma vez a classificação desses itens (estavam
# espalhados entre Backlog Ativo/Inativo/Funil de Vendas/Capex) e cobre
# sozinho qualquer código novo (SIN/REGxx.26xxx) que ainda for aparecer, sem
# precisar reclassificar manualmente a cada projeto novo do ano. Por isso
# não aparece como editável na página "Classificar Centros de Custo" (ver
# uso de eh_cc_novo_superus lá) nem pode ser sobrescrito pela classificação
# manual salva.
_RE_CC_NOVO_SUPERUS = re.compile(r"^(SIN|REG)\d{2}\.26")
CATEGORIA_CC_NOVO_SUPERUS = "Backlog Novo"


def eh_cc_novo_superus(codigo) -> bool:
    return isinstance(codigo, str) and bool(_RE_CC_NOVO_SUPERUS.match(normalizar_codigo_cc(codigo)))


@st.cache_data(show_spinner=False, ttl=_TTL_CLASSIFICACOES)
def carregar_classificacoes() -> dict[str, dict[str, str]]:
    """Retorna {codigo_cc: {"nome": ..., "categoria": ...}}.

    Normaliza a chave (SIN0N/REG0N -> SIN01/REG01, ver normalizar_codigo_cc
    em dados.py) ao carregar — migra sozinho qualquer classificação salva
    antes dessa normalização existir, sob o código antigo não-canônico."""
    bruto = baixar_json(DROPBOX_CLASSIFICACOES, {})
    mapa = {normalizar_codigo_cc(codigo): info for codigo, info in bruto.items()}
    mapa.update(CLASSIFICACOES_FIXAS)
    mapa = {
        codigo: {**info, "categoria": CATEGORIA_CC_NOVO_SUPERUS} if eh_cc_novo_superus(codigo) else info
        for codigo, info in mapa.items()
    }
    return mapa


def salvar_classificacoes(mapa: dict[str, dict[str, str]]) -> None:
    mapa = dict(mapa)
    mapa.update(CLASSIFICACOES_FIXAS)
    salvar_json(DROPBOX_CLASSIFICACOES, mapa)
    carregar_classificacoes.clear()  # senão a própria página ficava até 60s sem ver o que acabou de salvar


def categoria_por_codigo_cc(mapa: dict[str, dict[str, str]]) -> dict[str, str]:
    """Achata para {codigo_cc: categoria} — formato direto pra usar em merge/map."""
    return {codigo: info["categoria"] for codigo, info in mapa.items() if info.get("categoria")}
