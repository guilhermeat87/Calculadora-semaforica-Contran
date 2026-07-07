# -*- coding: utf-8 -*-
"""
Created on Sun Oct 26 14:13:24 2025

@author: gteix
"""

import streamlit as st
import pandas as pd
import math
from datetime import datetime

# FUNÇÕES DE CÁLCULO

def calcular_entreverdes(d2, v, aad, tr, i, c, travessia=False):
    g = 9.8
    ty = tr + (v / 3.6) / (2 * (aad + i * g))
    trc = (d2 + c) / (v / 3.6)

    # Regras mínimas de segurança
    if v <= 40 and ty < 3:
        ty = 3
    elif v in (50, 60) and ty < 4:
        ty = 4
    elif v == 70 and ty < 5:
        ty = 5
    # Limite máximo 5s
    if ty > 5:
        trc += (ty - 5)
        ty = 5
    # Acréscimo travessia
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


# INTERFACE STREAMLIT

st.set_page_config(page_title="Calculadora Semafórica", page_icon="🚦", layout="centered")

st.markdown("""
<style>
    .main {
        background-color: #f8fafc;
        padding: 2rem;
        border-radius: 10px;}
    h1 {
        text-align: center;
        color: #1565c0;
        font-size: 2.2rem !important;
        margin-bottom: 0.3em;}
    h2, h3 {
        color: #0d47a1;
        margin-top: 1.2em;}
    .stButton>button {
        background-color: #1565c0;
        color: white;
        border: none;
        border-radius: 8px;
        font-weight: 500;
        padding: 0.6em 1.2em;
        box-shadow: 0 2px 5px rgba(21,101,192,0.3);}
    .stButton>button:hover {
        background-color: #0d47a1;}
    th {
        background-color: #e3f2fd !important;
        color: #0d47a1 !important;
        text-align: center !important;}
    td {
        text-align: center !important;}
</style>
""", unsafe_allow_html=True)

st.title("🚦 Calculadora Semafórica")
st.markdown("Ferramenta baseada no **Manual Brasileiro de Sinalização de Trânsito (Volume V) de 2022**")
st.markdown(
    """ 
    Você pode baixar o documento completo clicando no link abaixo:  
    [Baixar Manual em PDF](https://www.gov.br/transportes/pt-br/assuntos/transito/arquivos-senatran/docs/copy_of___05___MBST_Vol._V___Sinalizacao_Semaforica.pdf)
    """,
    unsafe_allow_html=True)

# -------------------------------------------------------------
st.divider()
st.header("Tempo de Entreverdes por Fase")

num_fases = st.number_input("Número de Fases", min_value=2, max_value=6, value=3, step=1)
fases = []
tp_total = 0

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

# -------------------------------------------------------------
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

# Seletor com os dois métodos de ciclo
metodo_ciclo = st.radio(
    "Selecione o método de cálculo do ciclo:",
    ["Webster", "Grau de Saturação Máximo"],
    horizontal=True,
    key="radio_metodo_ciclo"
)

# Campos de grau de saturação (xmax) só aparecem se for escolhido GS Máximo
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

        # -----------------------------
        #  MÉTODO 1 – WEBSTER
        # -----------------------------
        if metodo_ciclo == "Webster":
            if soma_yi >= 1:
                raise ValueError("Σyi deve ser menor que 1 para Webster.")
            tc = ((1.5 * tp) + 5) / (1 - soma_yi)
            tc = int(round(tc))
            metodo_label = "Webster"

        # -----------------------------
        #  MÉTODO 2 – GRAU DE SATURAÇÃO MÁXIMO (MBST)
        # -----------------------------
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

# -------------------------------------------------------------
st.divider()
st.header("Tempo Verde Efetivo")

tc_default = int(st.session_state.get("tc", 60))
tc_input = st.number_input("Tempo de Ciclo (tc) [s]", value=tc_default, min_value=1, step=1)
tp_input = st.number_input("Tempo Perdido (Tp) [s]", value=int(tp), min_value=0, step=1)

if st.button("Calcular Tempos Verdes", key="btn_verde"):
    fluxos = st.session_state.get("fluxos", [])
    saturacoes = st.session_state.get("saturacoes", [])

    if not fluxos or not saturacoes:
        st.error("⚠️ Você precisa calcular o Método de Webster primeiro para definir os fluxos.")
    else:
        try:
            # --- Cálculo normal do tempo verde efetivo ---
            tempos, yi, soma_yi = tempo_verde(tc_input, tp_input, fluxos, saturacoes)
            df_verde = pd.DataFrame({
                "Fase": [f"Fase {i+1}" for i in range(len(tempos))],
                "Tempo Verde Efetivo (s)": tempos
            })

            st.subheader("🟩 Tempos Verdes Efetivos (Cálculo Original)")
            st.dataframe(df_verde, use_container_width=True)

            # --- Verifica se há verdes abaixo de 15s ---
            verde_minimo = 12
            if any(t < verde_minimo for t in tempos):
                st.warning(f"⚠️ Foi detectado tempo verde inferior a {verde_minimo}s. Aplicando reprogramação proporcional...")

                # Índice e valor da fase crítica (menor tempo)
                idx_min = int(min(range(len(tempos)), key=lambda k: tempos[k]))
                t_min = tempos[idx_min]

                # Calcula o fator de aumento proporcional
                fator = verde_minimo / max(t_min, 1)  # evita divisão por zero

                # Aplica o aumento proporcional em todas as fases
                novos_tempos = [int(round(t * fator)) for t in tempos]

                # Novo ciclo proporcional = soma dos verdes + tempo perdido
                tc_recalc = sum(novos_tempos) + tp_input

                # Exibe resultados
                st.info(f"🔁 Reprogramação proporcional aplicada → Fator: {fator:.2f} | Novo ciclo: {tc_recalc}s")

                # Cria tabela comparativa
                df_verde_recalc = pd.DataFrame({
                    "Fase": [f"Fase {i+1}" for i in range(len(novos_tempos))],
                    "Verde Original (s)": tempos,
                    "Verde Reprogramado (s)": novos_tempos
                })

                st.subheader("🟦 Comparativo: Verde Original × Verde Reprogramado (Proporcional)")
                st.dataframe(df_verde_recalc, use_container_width=True)

                # Salva resultados
                st.session_state["df_verde"] = df_verde_recalc
                st.session_state["tc"] = tc_recalc

            else:
                st.success(f"✅ Todos os tempos verdes ≥ {verde_minimo}s.")
                st.session_state["df_verde"] = df_verde
                st.session_state["tc"] = tc_input

        except Exception as e:
            st.error(str(e))

# -------------------------------------------------------------
st.divider()
st.header("Exportar Resultados")

df_export_parts = []

if "df_fases" in st.session_state:
    df_fases = st.session_state["df_fases"].copy()
    df_fases.insert(0, "Tipo", "Entreverdes por Fase")
    df_export_parts.append(df_fases)

if "df_verde" in st.session_state:
    df_verde = st.session_state["df_verde"].copy()
    df_verde.insert(0, "Tipo", "Tempos Verdes Efetivos")
    df_export_parts.append(df_verde)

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

st.markdown(
    """
    <hr style="border: 1px solid #1e2d4a; margin-top: 2em;">
    <div style='text-align: center; color: #90caf9; font-size: 0.9rem; margin-top: 1em;'>
        <strong>Guilherme Andrade Teixeira</strong> <br>
        © 2025
    </div>
    """,
    unsafe_allow_html=True,
)










































