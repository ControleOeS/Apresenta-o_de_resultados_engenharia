"""Headcount (quadro de pessoal) — base de folha pessoa a pessoa, usada pelo
indicador "EBITDA / Headcount" em cada aba de Resultado (Superus/ASAP/O&S/
Grupo). Pedido do usuário, 2026-11-30.

Fonte: pasta local "...\\RESULTADO 2026\\HEADCOUNT", um arquivo por
exportação (nome "0023_SALARIO_BASE_AAAA-MM-DD.xlsx" — a data no nome É a
data do relatório). sync_headcount.py do DASH_DIRETORIA sobe cada arquivo
pro Dropbox em "/Headcount/<mesmo nome>", sem sobrescrever os anteriores
(nome muda a cada exportação) — a pasta acumula um snapshot por rodada.

Regra de "qual snapshot vale pra um mês" (confirmada pelo usuário,
2026-11-30): o ÚLTIMO snapshot com data de exportação <= o último dia
daquele mês. Ex.: se outubro termina numa quarta e os relatórios só saem às
segundas, o snapshot de outubro é o da última segunda-feira ainda dentro de
outubro — nunca "arredonda pra frente" pro mês seguinte. Sem nenhum
snapshot <= fim do mês, o indicador fica indisponível pra esse mês (não
inventa/estende um snapshot futuro ou de outro mês).

Quem conta como headcount (confirmado pelo usuário, 2026-11-30): situação
ATIVO + FÉRIAS + ADMISSAO PROX MES. Linhas com SITUACAO em branco na fonte
ficam de fora (não viram ATIVO)."""

import re
from datetime import date
from io import BytesIO

import pandas as pd
import streamlit as st

from config import DROPBOX_PASTA_HEADCOUNT
from dropbox_auth import get_access_token
from dropbox_io import download, list_folder

_RE_DATA_ARQUIVO = re.compile(r"(\d{4}-\d{2}-\d{2})")

SITUACOES_HEADCOUNT = ["ATIVO", "FÉRIAS", "ADMISSAO PROX MES"]


def listar_snapshots() -> list[dict]:
    """[{"path", "data" (date), "rev"}, ...] ordenado por data crescente."""
    token = get_access_token()
    entradas = list_folder(token, DROPBOX_PASTA_HEADCOUNT)
    snapshots = []
    for e in entradas:
        m = _RE_DATA_ARQUIVO.search(e["name"])
        if not m:
            continue
        snapshots.append(
            {"path": f"{DROPBOX_PASTA_HEADCOUNT}/{e['name']}", "data": date.fromisoformat(m.group(1)), "rev": e["rev"]}
        )
    snapshots.sort(key=lambda s: s["data"])
    return snapshots


@st.cache_data(show_spinner=False, max_entries=3)
def _baixar_snapshot(_token: str, rev: str, path: str) -> pd.DataFrame:
    content = download(_token, path)
    df = pd.read_excel(BytesIO(content), sheet_name="Sheet", engine="calamine")
    return df


def snapshot_do_mes(snapshots: list[dict], ano: int, mes: int) -> tuple[pd.DataFrame, date] | tuple[None, None]:
    """Último snapshot com data <= fim do mês (ano, mes). (None, None) se não
    existir nenhum ainda (mês anterior ao início da coleta de Headcount)."""
    fim_mes = (pd.Timestamp(year=ano, month=mes, day=1) + pd.offsets.MonthEnd(0)).date()
    candidatos = [s for s in snapshots if s["data"] <= fim_mes]
    if not candidatos:
        return None, None
    escolhido = candidatos[-1]  # já ordenado por data crescente
    token = get_access_token()
    return _baixar_snapshot(token, escolhido["rev"], escolhido["path"]), escolhido["data"]


def contar_headcount(df_snapshot: pd.DataFrame, coligadas: list[int]) -> int:
    filtrado = df_snapshot[
        df_snapshot["CODCOLIGADA"].isin(coligadas) & df_snapshot["SITUACAO"].isin(SITUACOES_HEADCOUNT)
    ]
    return len(filtrado)


def headcount_do_mes(ano: int, mes: int, coligadas: list[int]) -> tuple[int | None, date | None]:
    """(headcount, data_do_snapshot) do mês — (None, None) se ainda não
    existir snapshot de Headcount cobrindo esse mês."""
    snapshots = listar_snapshots()
    df_mes, data_snapshot = snapshot_do_mes(snapshots, ano, mes)
    if df_mes is None:
        return None, None
    return contar_headcount(df_mes, coligadas), data_snapshot


def ebitda_por_headcount(
    ebitda_mes: float | None, ano: int, mes: int, coligadas: list[int]
) -> tuple[float | None, int | None, date | None]:
    """(ebitda_por_pessoa, headcount, data_do_snapshot) do mês — (None, None,
    None) se ainda não existir snapshot de Headcount cobrindo esse mês, ou
    se o EBITDA do mês for None/zero pessoas (nunca divide por zero)."""
    if ebitda_mes is None:
        return None, None, None
    headcount, data_snapshot = headcount_do_mes(ano, mes, coligadas)
    if headcount is None:
        return None, None, None
    if headcount == 0:
        return None, headcount, data_snapshot
    return ebitda_mes / headcount, headcount, data_snapshot
