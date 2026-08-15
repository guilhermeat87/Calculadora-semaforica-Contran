# -*- coding: utf-8 -*-
"""
Created on Sun Oct 26 14:13:24 2025

@author: gteix
"""

import io
import math
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st

# ============================================================
# CONFIGURAÇÃO GERAL DA PÁGINA
# ============================================================

st.set_page_config(page_title="Ferramentas de Sinalização Semafórica", page_icon="🚦", layout="wide")

st.markdown(
    """
    <style>
        .main { background-color: #f8fafc; padding: 2rem; border-radius: 10px; }
        h1 { text-align: center; color: #1565c0; font-size: 2.2rem !important; margin-bottom: 0.3em; }
        h2, h3 { color: #0d47a1; margin-top: 1.2em; }
        .stButton>button {
            background-color: #1565c0; color: white; border: none; border-radius: 8px;
            font-weight: 500; padding: 0.6em 1.2em; box-shadow: 0 2px 5px rgba(21,101,192,0.3);
        }
        .stButton>button:hover { background-color: #0d47a1; }
        th { background-color: #e3f2fd !important; color: #0d47a1 !important; text-align: center !important; }
        td { text-align: center !important; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# FERRAMENTA 1 — AVALIAÇÃO DE SEMÁFORO PARA PEDESTRES
# ============================================================

CRITICO_PVER = 4750.0

T_TABELA = {
    0.05: {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
           8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145,
           15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080,
           22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048,
           29: 2.045, 30: 2.042, "inf": 1.960},
    0.10: {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895,
           8: 1.860, 9: 1.833, 10: 1.812, 11: 1.796, 12: 1.782, 13: 1.771, 14: 1.761,
           15: 1.753, 16: 1.746, 17: 1.740, 18: 1.734, 19: 1.729, 20: 1.725, 21: 1.721,
           22: 1.717, 23: 1.714, 24: 1.711, 25: 1.708, 26: 1.706, 27: 1.703, 28: 1.701,
           29: 1.699, 30: 1.697, "inf": 1.645},
}


@dataclass
class ResultadoSemaforoPedestres:
    tipo_travessia: str
    periodo_critico: str
    demanda_horaria: int
    n_amostra: int
    tme: float
    desvio_padrao: float
    erro_e0: float
    tme_ic: Tuple[float, float]
    pver: float
    pver_ic: Tuple[float, float]
    status: str
    decisao: str


def t_critico(graus_liberdade: int, alpha: float = 0.05) -> float:
    """Retorna o valor crítico bilateral da distribuição t de Student."""
    if graus_liberdade <= 0:
        raise ValueError("Os graus de liberdade devem ser maiores que zero.")
    tabela = T_TABELA.get(alpha, T_TABELA[0.05])
    return tabela["inf"] if graus_liberdade > 30 else tabela[graus_liberdade]


def calcular_estatisticas_amostra(
    tempos_espera: List[float], alpha: float = 0.05
) -> Tuple[float, float, float, Tuple[float, float]]:
    """Calcula TME, desvio-padrão, margem de erro e IC a partir da amostra de tempos."""
    n = len(tempos_espera)
    if n < 2:
        raise ValueError("São necessárias pelo menos duas observações de tempo.")
    if any(pd.isna(t) for t in tempos_espera):
        raise ValueError("A amostra contém valores vazios.")
    if any(t < 0 for t in tempos_espera):
        raise ValueError("Os tempos de espera não podem ser negativos.")

    tme = sum(tempos_espera) / n
    desvio_padrao = math.sqrt(sum((t - tme) ** 2 for t in tempos_espera) / (n - 1))
    erro_e0 = t_critico(n - 1, alpha) * desvio_padrao / math.sqrt(n)

    return tme, desvio_padrao, erro_e0, (max(0.0, tme - erro_e0), tme + erro_e0)


def avaliar_grupo(
    tipo_travessia: str, periodo: str, demanda_horaria: int,
    tempos_amostra: List[float], alpha: float,
) -> ResultadoSemaforoPedestres:
    """Avalia um grupo de tempos usando a única demanda horária informada."""
    if demanda_horaria <= 0:
        raise ValueError("A demanda horária deve ser maior que zero.")

    tme, desvio_padrao, erro_e0, tme_ic = calcular_estatisticas_amostra(tempos_amostra, alpha)
    pver = demanda_horaria * tme
    pver_inf = demanda_horaria * tme_ic[0]
    pver_sup = demanda_horaria * tme_ic[1]

    if pver_inf > CRITICO_PVER:
        status = "justifica"
        decisao = (
            "JUSTIFICA implantar semáforo para pedestres, pois o produto entre a "
            f"demanda horária e o limite inferior do IC do TME é {pver_inf:.0f}, "
            f"superior ao valor crítico de {CRITICO_PVER:.0f}."
        )
    elif pver_sup < CRITICO_PVER:
        status = "nao_justifica"
        decisao = (
            "NÃO justifica implantar semáforo para pedestres, pois o produto entre a "
            f"demanda horária e o limite superior do IC do TME é {pver_sup:.0f}, "
            f"inferior ao valor crítico de {CRITICO_PVER:.0f}."
        )
    else:
        status = "inconclusivo"
        decisao = (
            f"INCONCLUSIVO, pois o valor crítico de {CRITICO_PVER:.0f} está dentro "
            "do intervalo de confiança do PVer."
        )

    return ResultadoSemaforoPedestres(
        tipo_travessia, periodo, demanda_horaria, len(tempos_amostra),
        tme, desvio_padrao, erro_e0, tme_ic, pver, (pver_inf, pver_sup), status, decisao,
    )


def processar_excel_travessias(
    df: pd.DataFrame, coluna_id: str, coluna_crescente: str, coluna_decrescente: str,
) -> Tuple[pd.DataFrame, List[float], List[float], List[float]]:
    """Classifica os pedestres conforme os tempos preenchidos e soma travessias completas."""
    cols = [coluna_id, coluna_crescente, coluna_decrescente]
    if len(set(cols)) < 3:
        raise ValueError(
            "Selecione três colunas diferentes: identificação, sentido crescente e "
            "sentido decrescente."
        )

    dados = df[cols].copy()
    dados.columns = ["pedestre", "tempo_crescente", "tempo_decrescente"]

    orig_c, orig_d = dados["tempo_crescente"].copy(), dados["tempo_decrescente"].copy()
    dados["tempo_crescente"] = pd.to_numeric(dados["tempo_crescente"], errors="coerce")
    dados["tempo_decrescente"] = pd.to_numeric(dados["tempo_decrescente"], errors="coerce")

    invalidos = (orig_c.notna() & dados["tempo_crescente"].isna()) | (
        orig_d.notna() & dados["tempo_decrescente"].isna()
    )
    if invalidos.any():
        linhas = [str(i + 2) for i in dados.index[invalidos]]
        raise ValueError("Foram encontrados valores não numéricos nas linhas " + ", ".join(linhas) + ".")

    negativos = (dados["tempo_crescente"] < 0).fillna(False) | (dados["tempo_decrescente"] < 0).fillna(False)
    if negativos.any():
        linhas = [str(i + 2) for i in dados.index[negativos]]
        raise ValueError("Foram encontrados tempos negativos nas linhas " + ", ".join(linhas) + ".")

    c_ok = dados["tempo_crescente"].notna()
    d_ok = dados["tempo_decrescente"].notna()
    completa, meia_c, meia_d = c_ok & d_ok, c_ok & ~d_ok, ~c_ok & d_ok

    dados["tipo_travessia"] = "Sem tempo medido"
    dados.loc[completa, "tipo_travessia"] = "Travessia completa"
    dados.loc[meia_c, "tipo_travessia"] = "Meia travessia — crescente"
    dados.loc[meia_d, "tipo_travessia"] = "Meia travessia — decrescente"

    dados["tempo_total_analise"] = float("nan")
    dados.loc[completa, "tempo_total_analise"] = (
        dados.loc[completa, "tempo_crescente"] + dados.loc[completa, "tempo_decrescente"]
    )
    dados.loc[meia_c, "tempo_total_analise"] = dados.loc[meia_c, "tempo_crescente"]
    dados.loc[meia_d, "tempo_total_analise"] = dados.loc[meia_d, "tempo_decrescente"]

    extrair = lambda cond: dados.loc[cond, "tempo_total_analise"].astype(float).tolist()
    return dados, extrair(completa), extrair(meia_c), extrair(meia_d)


def processar_excel_travessia_unica(
    df: pd.DataFrame, coluna_id: str, coluna_tempo: str,
) -> Tuple[pd.DataFrame, List[float]]:
    """Classifica os pedestres para vias sem canteiro (um único tempo por travessia)."""
    cols = [coluna_id, coluna_tempo]
    if len(set(cols)) < 2:
        raise ValueError("Selecione duas colunas diferentes: identificação e tempo de travessia.")

    dados = df[cols].copy()
    dados.columns = ["pedestre", "tempo_travessia"]

    original = dados["tempo_travessia"].copy()
    dados["tempo_travessia"] = pd.to_numeric(dados["tempo_travessia"], errors="coerce")

    invalidos = original.notna() & dados["tempo_travessia"].isna()
    if invalidos.any():
        linhas = [str(i + 2) for i in dados.index[invalidos]]
        raise ValueError("Foram encontrados valores não numéricos nas linhas " + ", ".join(linhas) + ".")

    negativos = (dados["tempo_travessia"] < 0).fillna(False)
    if negativos.any():
        linhas = [str(i + 2) for i in dados.index[negativos]]
        raise ValueError("Foram encontrados tempos negativos nas linhas " + ", ".join(linhas) + ".")

    preenchido = dados["tempo_travessia"].notna()
    dados["tipo_travessia"] = "Sem tempo medido"
    dados.loc[preenchido, "tipo_travessia"] = "Travessia"
    dados["tempo_total_analise"] = dados["tempo_travessia"]

    tempos = dados.loc[preenchido, "tempo_total_analise"].astype(float).tolist()
    return dados, tempos


def selecionar_resultado_principal(
    resultados: List[ResultadoSemaforoPedestres], criterio: str
) -> Optional[ResultadoSemaforoPedestres]:
    """Seleciona o resultado que será destacado."""
    if not resultados:
        return None
    chave = {
        "Maior tempo médio de espera": lambda r: r.tme,
        "Maior PVer médio": lambda r: r.pver,
    }.get(criterio, lambda r: r.pver_ic[0])
    return max(resultados, key=chave)


def exibir_resultado(resultado: ResultadoSemaforoPedestres, principal: bool = False) -> None:
    """Exibe os resultados estatísticos de um grupo."""
    titulo = resultado.tipo_travessia + (" — grupo crítico" if principal else "")

    with st.container(border=True):
        st.subheader(titulo)

        linhas_metricas = [
            [("Demanda horária utilizada", f"{resultado.demanda_horaria} ped/h",
              "Único valor de demanda informado pelo usuário."),
             ("Amostra do grupo", f"{resultado.n_amostra} observações", None),
             ("Tempo médio de espera", f"{resultado.tme:.2f} s", None)],
            [("Desvio-padrão", f"{resultado.desvio_padrao:.2f} s", None),
             ("Margem de erro", f"{resultado.erro_e0:.2f} s", None),
             ("IC do tempo médio", f"[{resultado.tme_ic[0]:.2f}; {resultado.tme_ic[1]:.2f}] s", None)],
            [("PVer médio", f"{resultado.pver:.0f}", "Demanda horária × tempo médio do grupo."),
             ("PVer pelo limite inferior", f"{resultado.pver_ic[0]:.0f}",
              "Demanda horária × limite inferior do IC do TME."),
             ("PVer pelo limite superior", f"{resultado.pver_ic[1]:.0f}", None)],
        ]
        for linha in linhas_metricas:
            for col, (label, valor, ajuda) in zip(st.columns(3), linha):
                col.metric(label, valor, help=ajuda)

        st.caption(f"Intervalo do PVer: [{resultado.pver_ic[0]:.0f}; {resultado.pver_ic[1]:.0f}]")
        {"justifica": st.success, "nao_justifica": st.error}.get(resultado.status, st.warning)(resultado.decisao)


def gerar_excel_resultados(
    dados_classificados: pd.DataFrame, resultados: List[ResultadoSemaforoPedestres]
) -> bytes:
    """Gera um Excel com os dados classificados e os resultados."""
    resumo = pd.DataFrame([{
        "tipo_travessia": r.tipo_travessia, "periodo_critico": r.periodo_critico,
        "demanda_horaria_utilizada_ped_h": r.demanda_horaria, "tamanho_amostra_n": r.n_amostra,
        "tempo_medio_espera_s": r.tme, "desvio_padrao_s": r.desvio_padrao, "margem_erro_s": r.erro_e0,
        "tme_limite_inferior_s": r.tme_ic[0], "tme_limite_superior_s": r.tme_ic[1],
        "pver_medio": r.pver, "pver_limite_inferior": r.pver_ic[0], "pver_limite_superior": r.pver_ic[1],
        "status": r.status, "decisao": r.decisao,
    } for r in resultados])

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        dados_classificados.to_excel(writer, sheet_name="Amostra de tempos", index=False)
        resumo.to_excel(writer, sheet_name="Resultados", index=False)
    buffer.seek(0)
    return buffer.getvalue()


def pagina_pedestres() -> None:
    """Renderiza a ferramenta de avaliação de semáforo para pedestres."""
    st.title("🚦 Avaliação de Implantação de Travessia Semaforizada")
    st.markdown(
        """
        O aplicativo utiliza:

        - **Demanda horária de pedestres**;
        - **uma amostra de tempos de espera para travessia**, importada do Excel.

        A demanda horária informada será utilizada para calcular o PVer
        de cada tipo de travessia identificado na amostra.

        Ferramenta baseada no **Manual Brasileiro de Sinalização de Trânsito (Volume V) de 2022**.
        Você pode baixar o documento completo clicando no link abaixo:
        [Baixar Manual em PDF](https://www.gov.br/transportes/pt-br/assuntos/transito/arquivos-senatran/docs/copy_of___05___MBST_Vol._V___Sinalizacao_Semaforica.pdf)
        """
    )

    st.sidebar.header("Configurações estatísticas")
    opcoes_alpha = {0.05: "5% — intervalo de confiança de 95%", 0.10: "10% — intervalo de confiança de 90%"}
    alpha_selecionado = st.sidebar.selectbox(
        "Nível de significância:", options=list(opcoes_alpha), format_func=lambda v: opcoes_alpha[v]
    )
    st.sidebar.markdown(f"**PVer crítico:** {CRITICO_PVER:.0f}")
    st.sidebar.divider()
    st.sidebar.markdown(
        "**Critério positivo**\n\nDemanda horária informada × limite inferior do intervalo "
        "de confiança do TME deve ser superior a 4.750."
    )

    st.header("1. Identificação e demanda horária")

    coluna_periodo, coluna_demanda = st.columns(2)
    with coluna_periodo:
        periodo_input = st.text_input("Hora crítica:", value="00:00–00:00")
    with coluna_demanda:
        demanda_horaria = st.number_input(
            "Demanda horária de pedestres:", min_value=1, value=1, step=1,
            help="Total de pedestres observados no período crítico. Este único valor será utilizado no cálculo do PVer.",
        )

    st.info(
        f"A demanda utilizada nos cálculos será de **{demanda_horaria} pedestres por hora**.\n\n"
        "A quantidade de tempos registrados no Excel será utilizada somente como tamanho da amostra."
    )

    st.header("2. Amostra dos tempos de espera")

    tipo_via = st.radio(
        "A via possui canteiro central (travessia feita em duas etapas)?",
        ["Sim — 2 sentidos (crescente/decrescente)", "Não — 1 sentido único"],
        horizontal=True,
    )
    duas_etapas = tipo_via.startswith("Sim")

    if duas_etapas:
        st.markdown(
            """
            Estrutura sugerida do arquivo:

            | pedestre | sentido_crescente | sentido_decrescente |
            |---|---:|---:|
            | 1 | 20 | 30 |
            | 2 | 18 | |
            | 3 | | 25 |
            | 4 | 22 | 28 |

            Classificação:

            - dois sentidos preenchidos: travessia completa;
            - somente crescente: meia travessia crescente;
            - somente decrescente: meia travessia decrescente;
            - dois sentidos vazios: registro sem tempo medido.
            """
        )
    else:
        st.markdown(
            """
            Estrutura sugerida do arquivo:

            | pedestre | tempo_travessia |
            |---|---:|
            | 1 | 25 |
            | 2 | 30 |
            | 3 | |

            Como a via não tem canteiro, cada pedestre atravessa em uma única etapa —
            não há soma de dois sentidos.
            """
        )

    arquivo_excel = st.file_uploader("Selecione o arquivo Excel com os tempos:", type=["xlsx", "xls"])

    dados_classificados = None
    tempos_completos: List[float] = []
    tempos_meia_crescente: List[float] = []
    tempos_meia_decrescente: List[float] = []

    minimo_colunas = 3 if duas_etapas else 2

    if arquivo_excel is not None:
        try:
            df_excel = pd.read_excel(arquivo_excel)

            if df_excel.empty:
                st.warning("O arquivo importado não possui registros.")
            elif len(df_excel.columns) < minimo_colunas:
                st.error(f"O arquivo deve possuir pelo menos {minimo_colunas} colunas.")
            else:
                st.subheader("Prévia do arquivo importado")
                st.dataframe(df_excel.head(30), use_container_width=True, hide_index=True)

                cols_disp = df_excel.columns.tolist()

                if duas_etapas:
                    c1, c2, c3 = st.columns(3)
                    with c1:
                        coluna_id = st.selectbox("Coluna de identificação do pedestre:", cols_disp, index=0)
                    with c2:
                        coluna_crescente = st.selectbox(
                            "Coluna do sentido crescente:", cols_disp, index=1 if len(cols_disp) > 1 else 0
                        )
                    with c3:
                        coluna_decrescente = st.selectbox(
                            "Coluna do sentido decrescente:", cols_disp, index=2 if len(cols_disp) > 2 else 0
                        )

                    dados_classificados, tempos_completos, tempos_meia_crescente, tempos_meia_decrescente = (
                        processar_excel_travessias(df_excel, coluna_id, coluna_crescente, coluna_decrescente)
                    )
                else:
                    c1, c2 = st.columns(2)
                    with c1:
                        coluna_id = st.selectbox("Coluna de identificação do pedestre:", cols_disp, index=0)
                    with c2:
                        coluna_tempo = st.selectbox(
                            "Coluna do tempo de travessia:", cols_disp, index=1 if len(cols_disp) > 1 else 0
                        )

                    dados_classificados, tempos_completos = processar_excel_travessia_unica(
                        df_excel, coluna_id, coluna_tempo
                    )

                st.subheader("Classificação da amostra")
                st.dataframe(dados_classificados, use_container_width=True, hide_index=True)

                qtd_completas = len(tempos_completos)
                qtd_mc = len(tempos_meia_crescente)
                qtd_md = len(tempos_meia_decrescente)
                qtd_sem_tempo = int(dados_classificados["tipo_travessia"].eq("Sem tempo medido").sum())

                if duas_etapas:
                    metricas = [
                        ("Travessias completas", qtd_completas), ("Meias — crescente", qtd_mc),
                        ("Meias — decrescente", qtd_md), ("Registros sem tempo", qtd_sem_tempo),
                    ]
                else:
                    metricas = [("Travessias medidas", qtd_completas), ("Registros sem tempo", qtd_sem_tempo)]

                for col, (label, valor) in zip(st.columns(len(metricas)), metricas):
                    col.metric(label, valor)

                st.subheader("Demanda e amostras utilizadas")
                if duas_etapas:
                    resumo_grupos = pd.DataFrame({
                        "Grupo": ["Travessia completa", "Meia travessia — crescente", "Meia travessia — decrescente"],
                        "Demanda horária utilizada": [demanda_horaria] * 3,
                        "Tempos medidos na amostra": [qtd_completas, qtd_mc, qtd_md],
                    })
                else:
                    resumo_grupos = pd.DataFrame({
                        "Grupo": ["Travessia"],
                        "Demanda horária utilizada": [demanda_horaria],
                        "Tempos medidos na amostra": [qtd_completas],
                    })
                st.dataframe(resumo_grupos, use_container_width=True, hide_index=True)

        except Exception as erro:
            st.error(f"Erro ao processar o arquivo Excel: {erro}")

    # Grupo crítico destacado pelo maior limite inferior do PVer
    # (critério mais conservador, coerente com a decisão positiva).
    criterio_final = "Maior limite inferior do PVer"

    if dados_classificados is not None:
        st.header("3. Cálculo dos resultados")

        if st.button("Calcular resultados", type="primary", use_container_width=True):
            resultados: List[ResultadoSemaforoPedestres] = []
            avisos: List[str] = []

            if duas_etapas:
                grupos = [
                    ("Travessia completa", tempos_completos),
                    ("Meia travessia — crescente", tempos_meia_crescente),
                    ("Meia travessia — decrescente", tempos_meia_decrescente),
                ]
            else:
                grupos = [("Travessia", tempos_completos)]

            for nome, tempos in grupos:
                if len(tempos) < 2:
                    avisos.append(f"{nome}: existem {len(tempos)} tempos medidos. São necessárias pelo menos duas observações.")
                    continue
                try:
                    resultados.append(avaliar_grupo(nome, periodo_input, demanda_horaria, tempos, alpha_selecionado))
                except ValueError as erro:
                    avisos.append(f"{nome}: {erro}")

            if avisos:
                with st.expander("Avisos sobre grupos não calculados", expanded=True):
                    for aviso in avisos:
                        st.warning(aviso)

            if not resultados:
                st.error("Nenhum grupo possui pelo menos duas observações válidas de tempo.")
            else:
                resultado_principal = selecionar_resultado_principal(resultados, criterio_final)

                st.divider()
                st.header("📊 Resultados da análise")
                for resultado in resultados:
                    exibir_resultado(resultado, principal=(resultado is resultado_principal))

                st.divider()
                st.header("Conclusão principal")
                st.write(
                    "O grupo crítico foi selecionado pelo maior produto entre a demanda "
                    "horária e o limite inferior do IC do tempo médio."
                )

                if resultado_principal is not None:
                    st.markdown(f"**Grupo crítico:** {resultado_principal.tipo_travessia}")
                    st.markdown(f"**Demanda horária utilizada:** {demanda_horaria} ped/h")
                    {"justifica": st.success, "nao_justifica": st.error}.get(
                        resultado_principal.status, st.warning
                    )(resultado_principal.decisao)

                arquivo_resultado = gerar_excel_resultados(dados_classificados, resultados)
                st.download_button(
                    label="Baixar resultados em Excel", data=arquivo_resultado,
                    file_name="resultado_travessias_pedestres.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )


# ============================================================
# FERRAMENTA 2 — CALCULADORA SEMAFÓRICA VEICULAR (ENTREVERDES E CICLO)
# ============================================================

def calcular_entreverdes(d2, v, aad, tr, i, c, travessia=False):
    g = 9.8
    ty = tr + (v / 3.6) / (2 * (aad + i * g))
    trc = (d2 + c) / (v / 3.6)

    if v <= 40 and ty < 3:
        ty = 3
    elif v in (50, 60) and ty < 4:
        ty = 4
    elif v == 70 and ty < 5:
        ty = 5
    if ty > 5:
        trc += (ty - 5)
        ty = 5
    if travessia:
        trc += 1

    total = math.ceil(ty + trc)
    return {"amarelo": round(ty, 2), "vermelho": round(trc, 2), "total": total}


def webster(tp, fluxos, saturacoes):
    yi = [v / s for v, s in zip(fluxos, saturacoes)]
    soma_yi = sum(yi)
    if soma_yi >= 1:
        raise ValueError("Σyi deve ser menor que 1 para o método de Webster.")
    ciclo_otimo = ((1.5 * tp) + 5) / (1 - soma_yi)
    return round(ciclo_otimo, 0), yi, soma_yi


def tempo_verde(tc, tp, fluxos, saturacoes):
    yi = [v / s for v, s in zip(fluxos, saturacoes)]
    soma_yi = sum(yi)
    if soma_yi == 0:
        raise ValueError("Σyi não pode ser zero.")
    teg = tc - tp
    tempos = [round(teg * (y / soma_yi), 0) for y in yi]
    return tempos, yi, soma_yi


def pagina_semaforo() -> None:
    """Renderiza a calculadora de entreverdes, ciclo e tempos verdes."""
    st.title("🚦 Calculadora Semafórica Veicular")
    st.markdown("Ferramenta baseada no **Manual Brasileiro de Sinalização de Trânsito (Volume V) de 2022**")
    st.markdown(
        """
        Você pode baixar o documento completo clicando no link abaixo:
        [Baixar Manual em PDF](https://www.gov.br/transportes/pt-br/assuntos/transito/arquivos-senatran/docs/copy_of___05___MBST_Vol._V___Sinalizacao_Semaforica.pdf)
        """
    )

    st.divider()
    st.header("Tempo de Entreverdes por Fase")

    num_fases = st.number_input("Número de Fases", min_value=2, max_value=6, value=3, step=1)
    fases = []

    for i in range(num_fases):
        with st.expander(f"⚙️ Parâmetros da Fase {i+1}", expanded=(i == 0)):
            d2 = st.number_input(f"Extensão da trajetória (m) - Fase {i+1}", value=24, min_value=1, step=1, key=f"d2_{i}")
            v = st.number_input(f"Velocidade (km/h) - Fase {i+1}", value=40, min_value=1, step=1, key=f"v_{i}")
            aad = st.number_input(f"Máx. Taxa de Frenagem (m/s²) - Fase {i+1}", value=3, min_value=1, step=1, key=f"aad_{i}")
            tr = st.number_input(f"Tempo de Reação (s) - Fase {i+1}", value=1, min_value=1, step=1, key=f"tr_{i}")
            i_slope = st.number_input(f"Inclinação (%) - Fase {i+1}", value=0, min_value=-30, max_value=30, step=1, key=f"i_{i}") / 100
            c = st.number_input(f"Comprimento do Veículo (m) - Fase {i+1}", value=12, min_value=1, step=1, key=f"c_{i}")
            travessia = st.checkbox("Travessia de Pedestres no estágio subsequente?", key=f"ped_{i}")

            if st.button(f"Calcular Fase {i+1}", key=f"calc_{i}"):
                res = calcular_entreverdes(d2, v, aad, tr, i_slope, c, travessia)
                st.success(
                    f"Fase {i+1}: Amarelo = {res['amarelo']}s | Vermelho = {res['vermelho']}s | Total = {res['total']}s")
                fases.append(res)

    if st.button("Calcular Todas as Fases", key="btn_fases"):
        fases = []
        tp_total = 0

        for i in range(num_fases):
            res = calcular_entreverdes(
                st.session_state[f"d2_{i}"],
                st.session_state[f"v_{i}"],
                st.session_state[f"aad_{i}"],
                st.session_state[f"tr_{i}"],
                st.session_state[f"i_{i}"],
                st.session_state[f"c_{i}"],
                st.session_state[f"ped_{i}"],
            )
            fases.append({
                "Fase": f"Fase {i+1}",
                "Tempo de Amarelo (s)": res["amarelo"],
                "Tempo de Vermelho (s)": res["vermelho"],
                "Entreverdes Total (s)": res["total"]
            })
            tp_total += res["total"]

        st.session_state["tp_total"] = tp_total
        st.session_state["df_fases"] = pd.DataFrame(fases)
        st.dataframe(st.session_state["df_fases"])
        st.info(f"**Tempo Perdido Total (Tp): {tp_total:.0f} s**")

    st.divider()
    st.header("Cálculo do Ciclo Semafórico")

    tp = st.number_input("Tempo Perdido Total (Tp) [s]", value=int(st.session_state.get("tp_total", 9)), min_value=0, step=1)

    fluxos = []
    saturacoes = []

    cols = st.columns(2)
    for i in range(num_fases):
        with cols[0]:
            fluxo = st.number_input(f"Fluxo de Veículos - Fase {i+1} (ucp/h)", min_value=0, value=100, step=1, key=f"fluxo_{i}")
            fluxos.append(fluxo)
        with cols[1]:
            sat = st.number_input(f"Fluxo de Saturação - Fase {i+1} (ucp/h)", min_value=1, value=1800, step=1, key=f"sat_{i}")
            saturacoes.append(sat)

    metodo_ciclo = st.radio(
        "Selecione o método de cálculo do ciclo:",
        ["Webster", "Grau de Saturação Máximo"],
        horizontal=True,
        key="radio_metodo_ciclo"
    )

    xmax = []
    if metodo_ciclo == "Grau de Saturação Máximo":
        st.info("Defina o grau de saturação máximo de cada fase (xm):")
        for i in range(num_fases):
            xm_i = st.number_input(
                f"Grau de Saturação Máximo - Fase {i+1}",
                min_value=0.70, max_value=0.99, value=0.90,
                step=0.01, key=f"xmax_{i}"
            )
            xmax.append(xm_i)

    if st.button("Calcular Ciclo", key="btn_ciclo"):
        try:
            yi = [v / s for v, s in zip(fluxos, saturacoes)]
            soma_yi = sum(yi)

            if metodo_ciclo == "Webster":
                if soma_yi >= 1:
                    raise ValueError("Σyi deve ser menor que 1 para Webster.")
                tc = ((1.5 * tp) + 5) / (1 - soma_yi)
                tc = int(round(tc))
                metodo_label = "Webster"
            else:
                p = [yi[i] / xmax[i] for i in range(num_fases)]
                soma_p = sum(p)

                if soma_p >= 1:
                    raise ValueError("Somatório p ≥ 1 — impossível calcular o ciclo.")

                tc = tp / (1 - soma_p)
                tc = int(round(tc))
                metodo_label = "Grau de Saturação Máximo"

            st.success(f"**Ciclo calculado ({metodo_label}): {tc} s**")

            st.session_state["tc"] = tc
            st.session_state["fluxos"] = fluxos
            st.session_state["saturacoes"] = saturacoes

        except Exception as e:
            st.error(str(e))

    st.divider()
    st.header("Tempo Verde Efetivo")

    tc_default = int(st.session_state.get("tc", 60))
    tc_input = st.number_input("Tempo de Ciclo (tc) [s]", value=tc_default, min_value=1, step=1)
    tp_input = st.number_input("Tempo Perdido (Tp) [s]", value=int(tp), min_value=0, step=1)

    if st.button("Calcular Tempos Verdes", key="btn_verde"):
        fluxos_salvos = st.session_state.get("fluxos", [])
        saturacoes_salvas = st.session_state.get("saturacoes", [])

        if not fluxos_salvos or not saturacoes_salvas:
            st.error("⚠️ Você precisa calcular o Método de Webster primeiro para definir os fluxos.")
        else:
            try:
                tempos, yi, soma_yi = tempo_verde(tc_input, tp_input, fluxos_salvos, saturacoes_salvas)
                df_verde = pd.DataFrame({
                    "Fase": [f"Fase {i+1}" for i in range(len(tempos))],
                    "Tempo Verde Efetivo (s)": tempos
                })

                st.subheader("🟩 Tempos Verdes Efetivos (Cálculo Original)")
                st.dataframe(df_verde, use_container_width=True)

                verde_minimo = 12
                if any(t < verde_minimo for t in tempos):
                    st.warning(f"⚠️ Foi detectado tempo verde inferior a {verde_minimo}s. Aplicando reprogramação proporcional...")

                    idx_min = int(min(range(len(tempos)), key=lambda k: tempos[k]))
                    t_min = tempos[idx_min]

                    fator = verde_minimo / max(t_min, 1)
                    novos_tempos = [int(round(t * fator)) for t in tempos]
                    tc_recalc = sum(novos_tempos) + tp_input

                    st.info(f"🔁 Reprogramação proporcional aplicada → Fator: {fator:.2f} | Novo ciclo: {tc_recalc}s")

                    df_verde_recalc = pd.DataFrame({
                        "Fase": [f"Fase {i+1}" for i in range(len(novos_tempos))],
                        "Verde Original (s)": tempos,
                        "Verde Reprogramado (s)": novos_tempos
                    })

                    st.subheader("🟦 Comparativo: Verde Original × Verde Reprogramado (Proporcional)")
                    st.dataframe(df_verde_recalc, use_container_width=True)

                    st.session_state["df_verde"] = df_verde_recalc
                    st.session_state["tc"] = tc_recalc

                else:
                    st.success(f"✅ Todos os tempos verdes ≥ {verde_minimo}s.")
                    st.session_state["df_verde"] = df_verde
                    st.session_state["tc"] = tc_input

            except Exception as e:
                st.error(str(e))

    st.divider()
    st.header("Exportar Resultados")

    df_export_parts = []

    if "df_fases" in st.session_state:
        df_fases_export = st.session_state["df_fases"].copy()
        df_fases_export.insert(0, "Tipo", "Entreverdes por Fase")
        df_export_parts.append(df_fases_export)

    if "df_verde" in st.session_state:
        df_verde_export = st.session_state["df_verde"].copy()
        df_verde_export.insert(0, "Tipo", "Tempos Verdes Efetivos")
        df_export_parts.append(df_verde_export)

    resumo = pd.DataFrame({
        "Tipo": ["Resumo"],
        "Tp_Total (s)": [round(st.session_state.get("tp_total", 0), 1)],
        "Ciclo Ótimo Webster (s)": [round(st.session_state.get("tc", 0), 1)],
        "Data Exportação": [datetime.now().strftime("%d/%m/%Y %H:%M")],
    })
    df_export_parts.append(resumo)

    if df_export_parts:
        df_export = pd.concat(df_export_parts, ignore_index=True)
        csv = df_export.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Baixar Resultados em CSV",
            data=csv,
            file_name=f"calculadora_semaforo_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )
    else:
        st.info("⚠️ Nenhum dado disponível para exportação. Calcule primeiro os entreverdes ou tempos verdes.")


# ============================================================
# NAVEGAÇÃO
# ============================================================

st.sidebar.title("🚦 Ferramentas")
ferramenta = st.sidebar.radio(
    "Escolha a ferramenta:",
    ["Avaliação de Semáforo para Pedestres", "Calculadora Semafórica veicular"],
)
st.sidebar.divider()

if ferramenta == "Avaliação de Semáforo para Pedestres":
    pagina_pedestres()
else:
    pagina_semaforo()

st.sidebar.divider()
st.sidebar.markdown(
    """
    Aplicativo para análise de engenharia de tráfego.

    <div style='text-align: center; color: #90caf9; font-size: 0.85rem; margin-top: 1em;'>
        <strong>Guilherme Andrade Teixeira</strong><br>
    </div>
    """,
    unsafe_allow_html=True,
)





