# -*- coding: utf-8 -*-
"""
Created on Sun Oct 26 14:13:24 2025

@author: gteix
"""
Calculadora Semafórica Veicular
Base: Manual Brasileiro de Sinalização de Trânsito (Volume V, 2022)

Etapas:
  1. Entreverdes por fase (amarelo + vermelho geral)
  2. Tempo de ciclo (Webster ou grau de saturação máximo)
  3. Tempos verdes e, se necessário, recálculo da programação (itens 5.14.1 a 5.14.3)
  4. Medidas de desempenho: paradas, fila máxima e atraso (itens 5.18.1 a 5.18.3)
"""

import math
from datetime import datetime

import pandas as pd
import streamlit as st

# ============================================================
# CONFIGURAÇÃO GERAL DA PÁGINA
# ============================================================

st.set_page_config(page_title="Calculadora Semafórica Veicular", page_icon="🚦", layout="wide")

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

LINK_MANUAL = (
    "https://www.gov.br/transportes/pt-br/assuntos/transito/arquivos-senatran/docs/"
    "copy_of___05___MBST_Vol._V___Sinalizacao_Semaforica.pdf"
)

G = 9.8  # aceleração da gravidade (m/s²)


# ============================================================
# FUNÇÕES DE CÁLCULO
# ============================================================

def arred_manual(x: float) -> int:
    """Arredondamento do manual: fração >= 0,5 sobe.
    (O round() do Python arredonda metade para o par: round(62.5) = 62.
    O round(x, 6) interno elimina resíduos de ponto flutuante, como 62.49999999999.)"""
    return int(math.floor(round(x, 6) + 0.5))


def calcular_entreverdes(d2, v, aad, tr, i, c, travessia=False):
    """Entreverdes = amarelo (Eq. 6.4) + vermelho geral (Eq. 6.5).
    O total é arredondado para cima (item de arredondamento do manual);
    o amarelo adotado é o inteiro superior e o vermelho geral é o restante."""
    denominador = 2 * (aad + i * G)
    if denominador <= 0:
        raise ValueError("Taxa de frenagem e inclinação resultam em desaceleração nula ou negativa.")

    ty = tr + (v / 3.6) / denominador
    trc = (d2 + c) / (v / 3.6)

    if v <= 40 and ty < 3:
        ty = 3
    elif v in (50, 60) and ty < 4:
        ty = 4
    elif v == 70 and ty < 5:
        ty = 5
    if ty > 5:
        trc += ty - 5
        ty = 5
    if travessia:
        trc += 1

    total = math.ceil(round(ty + trc, 6))
    amarelo = min(math.ceil(round(ty, 6)), total)
    return {
        "amarelo_calc": round(ty, 2),
        "vermelho_calc": round(trc, 2),
        "amarelo": amarelo,
        "vermelho": total - amarelo,
        "total": total,
    }


def calcular_ciclo(tp, yi, metodo, xm=None):
    """Retorna (tc_calculado, tc_adotado).
    Webster: Eq. 6.11 | Grau de saturação máximo: Eqs. 6.8 e 6.9."""
    if metodo == "Webster":
        soma_yi = sum(yi)
        if soma_yi >= 1:
            raise ValueError("Σy deve ser menor que 1 para o método de Webster.")
        tc_calc = (1.5 * tp + 5) / (1 - soma_yi)
    else:
        soma_p = sum(y / x for y, x in zip(yi, xm))
        if soma_p >= 1:
            raise ValueError("Σp ≥ 1: impossível calcular o ciclo. Reduza os graus de saturação ou os fluxos.")
        tc_calc = tp / (1 - soma_p)

    tc = arred_manual(tc_calc)
    if tc < 1:
        raise ValueError("Ciclo calculado inválido. Verifique o tempo perdido total (Tp).")
    return tc_calc, tc


def verdes_do_ciclo(tc, tp, yi, metodo, xm=None):
    """Tempos de verde efetivo conforme o método usado no ciclo.
    Grau de saturação máximo: Eq. 6.12 (t = p × tc) | Webster: Eq. 6.13."""
    if metodo == "Grau de Saturação Máximo":
        if len(xm) != len(yi):
            raise ValueError("Número de fases mudou: recalcule o ciclo.")
        return [arred_manual((y / x) * tc) for y, x in zip(yi, xm)]

    soma_yi = sum(yi)
    if soma_yi == 0:
        raise ValueError("Σy não pode ser zero.")
    if tc <= tp:
        raise ValueError("O tempo de ciclo deve ser maior que o tempo perdido total.")
    return [arred_manual((tc - tp) * y / soma_yi) for y in yi]


def recalcular_programacao(yi, tp, seg, violados, metodo, xm=None, aj=None):
    """Recálculo da programação (itens 5.14.1 a 5.14.3).

    seg[i]: verde de segurança (real) do estágio i.
    aj[i] = t_ent,i - t_pin,i - t_pfn,i  (verde real = verde efetivo - aj[i], Eq. 6.14).
    metodo = 1 -> Eq. 6.16 (mesmo grau de saturação nos estágios críticos)
    metodo = 2 -> Eq. 6.17 (grau de saturação adotado nos demais estágios)

    O manual trata um estágio deficiente por vez; aqui o caso de vários estágios
    é generalizado (Método 2 repete o cálculo se outro estágio cair abaixo do mínimo).
    """
    n = len(yi)
    soma_yi = sum(yi)
    aj = aj or [0] * n
    fixados = set(violados)

    if metodo == 1:
        if any(yi[j] <= 0 for j in fixados):
            raise ValueError("O Método 1 exige taxa de ocupação > 0 nos estágios com verde insuficiente.")
        tc_calc = max((soma_yi / yi[j]) * (seg[j] + aj[j]) + tp for j in fixados)   # Eq. 6.16
        tc = arred_manual(tc_calc)
        efet = [arred_manual((tc - tp) * y / soma_yi) for y in yi]                   # Eq. 6.13
        real = [max(e - a, s) for e, a, s in zip(efet, aj, seg)]
    else:
        while True:
            livres = [i for i in range(n) if i not in fixados]
            soma_p = sum(yi[i] / xm[i] for i in livres)
            if soma_p >= 1:
                raise ValueError("Σp ≥ 1 nos estágios livres: reduza o grau de saturação adotado.")
            tc_calc = (sum(seg[j] + aj[j] for j in fixados) + tp) / (1 - soma_p)    # Eq. 6.17
            novos = [i for i in livres if (yi[i] / xm[i]) * tc_calc - aj[i] < seg[i]]
            if not novos:
                break
            fixados.update(novos)   # outro estágio ficou abaixo do mínimo: fixa e repete
        tc = arred_manual(tc_calc)
        real = [
            seg[i] if i in fixados else max(arred_manual(yi[i] / xm[i] * tc) - aj[i], seg[i])
            for i in range(n)
        ]

    # item [j] do manual: após os arredondamentos, ciclo = Σ verdes (efetivos) + Tp
    tc_final = sum(r + a for r, a in zip(real, aj)) + tp
    x = [y * tc_final / (r + a) if (r + a) > 0 else float("inf") for y, r, a in zip(yi, real, aj)]
    return {
        "tc_calc": tc_calc, "tc": tc, "verdes": real,
        "fixados": sorted(fixados), "tc_final": tc_final, "x": x,
    }


def medidas_desempenho(F, FS, tc, verde_efetivo):
    """Medidas de desempenho do grupo crítico de um estágio (itens 5.18.1 a 5.18.3).

    F e FS em veíc/h (ou ucp/h); tc e verde efetivo em segundos.
    Valores não calculáveis retornam None (tudo se F >= FS; só o atraso se x >= 1).
    """
    vermelho_efetivo = tc - verde_efetivo
    p = verde_efetivo / tc                                   # fração de verde
    x = F / (FS * p) if p > 0 else float("inf")              # grau de saturação
    res = {"p": p, "x": x, "np_ciclo": None, "np_hora": None, "fmax": None, "td": None, "atraso": None}

    if F <= 0:
        res.update(np_ciclo=0.0, np_hora=0.0, fmax=0, td=0.0, atraso=0.0)
        return res
    if F >= FS:
        return res

    q = F / 3600                                             # veíc/s
    np_ciclo = (F * FS / (FS - F)) * vermelho_efetivo / 3600  # Eq. 6.18
    fmax = F * vermelho_efetivo / 3600                        # Eq. 6.19
    td = F / (FS - F) * vermelho_efetivo                      # Eq. 6.20
    res.update(
        np_ciclo=np_ciclo, np_hora=np_ciclo * 3600 / tc,
        fmax=math.ceil(round(fmax, 6)), td=td,
    )

    if x < 1:  # Eq. 6.22 só vale para situações não congestionadas
        au = tc * (1 - p) ** 2 / (2 * (1 - p * x))           # Eq. 6.21 (atraso uniforme)
        res["atraso"] = (
            au + x ** 2 / (2 * q * (1 - x))
            - 0.65 * (tc / q ** 2) ** (1 / 3) * x ** (2 + 5 * p)
        )
    return res


def tabela_desempenho(fluxos, saturacoes, tc, efetivos):
    """Tabela por fase e totais do cruzamento para uma programação (ciclo + verdes efetivos)."""
    linhas = []
    paradas, atraso_tot = [], []
    saturadas = []

    for i, (f, fs, e) in enumerate(zip(fluxos, saturacoes, efetivos)):
        m = medidas_desempenho(f, fs, tc, e)
        if f >= fs:
            situacao = "F ≥ FS: demanda acima da capacidade"
            saturadas.append(i)
        elif m["x"] >= 1:
            situacao = "x ≥ 1: fila residual cresce a cada ciclo (paradas e fila subestimadas; atraso não calculado)"
            saturadas.append(i)
        else:
            situacao = "OK"

        paradas.append(m["np_hora"])
        atraso_tot.append(None if m["atraso"] is None else f * m["atraso"])

        linhas.append({
            "Fase": f"Fase {i+1}",
            "F (veíc/h)": f,
            "FS (veíc/h)": fs,
            "Verde efetivo (s)": e,
            "p": round(m["p"], 2),
            "x": round(m["x"], 2) if math.isfinite(m["x"]) else None,
            "Paradas (veíc/ciclo)": None if m["np_ciclo"] is None else round(m["np_ciclo"], 2),
            "Paradas (veíc/h)": None if m["np_hora"] is None else round(m["np_hora"]),
            "Fila máxima (veíc)": m["fmax"],
            "Tempo de dissipação (s)": None if m["td"] is None else round(m["td"], 1),
            "Atraso médio (s/veíc)": None if m["atraso"] is None else round(m["atraso"], 2),
            "Situação": situacao,
        })

    fluxo_total = sum(fluxos)
    tot = {"ciclo": tc, "fluxo_total": fluxo_total, "saturadas": saturadas,
           "paradas_hora": None, "pct_paradas": None,
           "atraso_total_s": None, "atraso_total_h": None, "atraso_medio": None}
    if all(v is not None for v in paradas):
        tot["paradas_hora"] = sum(paradas)
        tot["pct_paradas"] = 100 * sum(paradas) / fluxo_total if fluxo_total > 0 else 0.0
    if all(v is not None for v in atraso_tot):
        tot["atraso_total_s"] = sum(atraso_tot)                      # veíc·s/h
        tot["atraso_total_h"] = sum(atraso_tot) / 3600               # veíc·h/h
        tot["atraso_medio"] = sum(atraso_tot) / fluxo_total if fluxo_total > 0 else 0.0
    return pd.DataFrame(linhas), tot


def entreverdes_da_fase(i):
    """Lê os parâmetros da fase i no session_state e calcula o entreverdes."""
    ss = st.session_state
    return calcular_entreverdes(
        ss[f"d2_{i}"], ss[f"v_{i}"], ss[f"aad_{i}"], ss[f"tr_{i}"],
        ss[f"i_{i}"] / 100,   # o campo está em %
        ss[f"c_{i}"], ss[f"ped_{i}"],
    )


# ============================================================
# PÁGINA
# ============================================================

def main() -> None:
    st.title("🚦 Calculadora Semafórica Veicular")
    st.markdown("Ferramenta baseada no **Manual Brasileiro de Sinalização de Trânsito (Volume V) de 2022**")
    st.markdown(
        f"""
        Você pode baixar o documento completo clicando no link abaixo:
        [Baixar Manual em PDF]({LINK_MANUAL})
        """
    )

    # --------------------------------------------------------
    # 1. ENTREVERDES
    # --------------------------------------------------------
    st.divider()
    st.header("Tempo de Entreverdes por Fase")

    num_fases = int(st.number_input("Número de Fases (estágios)", min_value=2, max_value=6, value=3, step=1))

    for i in range(num_fases):
        with st.expander(f"⚙️ Parâmetros da Fase {i+1}", expanded=(i == 0)):
            st.number_input(f"Extensão da trajetória (m) - Fase {i+1}", value=24, min_value=1, step=1, key=f"d2_{i}")
            st.number_input(f"Velocidade (km/h) - Fase {i+1}", value=40, min_value=1, step=1, key=f"v_{i}")
            st.number_input(f"Máx. Taxa de Frenagem (m/s²) - Fase {i+1}", value=3, min_value=1, step=1, key=f"aad_{i}")
            st.number_input(f"Tempo de Reação (s) - Fase {i+1}", value=1, min_value=1, step=1, key=f"tr_{i}")
            st.number_input(
                f"Inclinação (%) - Fase {i+1}", value=0, min_value=-30, max_value=30, step=1, key=f"i_{i}"
            )
            st.number_input(f"Comprimento do Veículo (m) - Fase {i+1}", value=12, min_value=1, step=1, key=f"c_{i}")
            st.checkbox("Travessia de Pedestres no estágio subsequente?", key=f"ped_{i}")

            if st.button(f"Calcular Fase {i+1}", key=f"calc_{i}"):
                try:
                    res = entreverdes_da_fase(i)
                    st.success(
                        f"Fase {i+1}: Amarelo = {res['amarelo']}s (calculado {res['amarelo_calc']}s) | "
                        f"Vermelho geral = {res['vermelho']}s (calculado {res['vermelho_calc']}s) | "
                        f"Entreverdes = {res['total']}s"
                    )
                except ValueError as erro:
                    st.error(str(erro))

    if st.button("Calcular Todas as Fases", key="btn_fases"):
        try:
            linhas = []
            for i in range(num_fases):
                res = entreverdes_da_fase(i)
                linhas.append({
                    "Fase": f"Fase {i+1}",
                    "Amarelo calculado (s)": res["amarelo_calc"],
                    "Vermelho geral calculado (s)": res["vermelho_calc"],
                    "Tempo de Amarelo (s)": res["amarelo"],
                    "Tempo de Vermelho (s)": res["vermelho"],
                    "Entreverdes Total (s)": res["total"],
                })
            df_fases = pd.DataFrame(linhas)
            tp_total = int(df_fases["Entreverdes Total (s)"].sum())

            st.session_state["df_fases"] = df_fases
            st.session_state["entreverdes"] = df_fases["Entreverdes Total (s)"].astype(int).tolist()
            st.session_state["tp_total"] = tp_total

            st.dataframe(df_fases, use_container_width=True, hide_index=True)
            st.info(f"**Tempo Perdido Total (Tp) = soma dos entreverdes: {tp_total} s**")
        except ValueError as erro:
            st.error(str(erro))

    # --------------------------------------------------------
    # 2. CICLO
    # --------------------------------------------------------
    st.divider()
    st.header("Cálculo do Ciclo Semafórico")

    tp = st.number_input(
        "Tempo Perdido Total (Tp) [s]", value=int(st.session_state.get("tp_total", 9)), min_value=0, step=1,
        help="Eq. 6.1: Tp = t_ep + Σ(t_pin + t_pfn). Sem levantamento de campo, usa-se a soma dos entreverdes.",
    )

    st.caption("Informe, para cada fase, o fluxo e o fluxo de saturação do **grupo de movimentos crítico** do estágio.")

    fluxos, saturacoes = [], []
    colunas = st.columns(2)
    for i in range(num_fases):
        with colunas[0]:
            fluxos.append(st.number_input(
                f"Fluxo de Veículos - Fase {i+1} (ucp/h)", min_value=0, value=100, step=1, key=f"fluxo_{i}"))
        with colunas[1]:
            saturacoes.append(st.number_input(
                f"Fluxo de Saturação - Fase {i+1} (ucp/h)", min_value=1, value=1800, step=1, key=f"sat_{i}"))

    metodo_ciclo = st.radio(
        "Selecione o método de cálculo do ciclo:",
        ["Webster", "Grau de Saturação Máximo"],
        horizontal=True,
        key="radio_metodo_ciclo",
    )

    xmax = []
    if metodo_ciclo == "Grau de Saturação Máximo":
        st.info("Defina o grau de saturação máximo de cada fase (xm):")
        for i in range(num_fases):
            xmax.append(st.number_input(
                f"Grau de Saturação Máximo - Fase {i+1}",
                min_value=0.70, max_value=0.99, value=0.90, step=0.01, key=f"xmax_{i}"))

    tc_max = st.number_input(
        "Tempo de ciclo máximo [s] (0 = não verificar)", min_value=0, value=0, step=1, key="tc_max",
        help="Valor máximo admitido para o plano. Se o ciclo calculado ou recalculado ultrapassar, é exibido um aviso.",
    )

    if st.button("Calcular Ciclo", key="btn_ciclo"):
        try:
            yi = [f / s for f, s in zip(fluxos, saturacoes)]
            tc_calc, tc = calcular_ciclo(tp, yi, metodo_ciclo, xmax)

            st.success(f"**Ciclo calculado ({metodo_ciclo}): {tc_calc:.1f} s → adotado: {tc} s**")
            st.caption("y = F/FS por fase: " + " | ".join(f"Fase {i+1}: {y:.3f}" for i, y in enumerate(yi)))
            if tc_max > 0 and tc > tc_max:
                st.warning(f"⚠️ O ciclo adotado ({tc} s) ultrapassa o ciclo máximo ({tc_max} s).")

            st.session_state["tc"] = tc
            st.session_state["fluxos"] = list(fluxos)
            st.session_state["saturacoes"] = list(saturacoes)
            st.session_state["metodo_ciclo"] = metodo_ciclo
            st.session_state["xmax"] = list(xmax)
            for chave in ("verdes_orig", "recalculo", "df_verde", "tc_final", "programacao_final"):
                st.session_state.pop(chave, None)
        except ValueError as erro:
            st.error(str(erro))

    # --------------------------------------------------------
    # 3. VERDES E RECÁLCULO
    # --------------------------------------------------------
    st.divider()
    st.header("Tempo Verde Efetivo")

    tc_input = st.number_input(
        "Tempo de Ciclo (tc) [s]", value=int(st.session_state.get("tc", 60)), min_value=1, step=1)
    tp_input = st.number_input("Tempo Perdido (Tp) [s]", value=int(tp), min_value=0, step=1)

    st.markdown("**Verde de segurança por fase** (item 5.14)")
    for i, coluna in enumerate(st.columns(num_fases)):
        coluna.number_input(f"Fase {i+1} [s]", min_value=1, value=12, step=1, key=f"seg_{i}")

    aj = [0] * num_fases
    usar_campo = st.checkbox(
        "Informar tempos perdidos medidos em campo (t_pin e t_pfn)", key="usar_tempos_campo",
        help="Sem essa opção, assume-se t_pin + t_pfn = entreverdes de cada estágio (verde real = verde efetivo).",
    )
    if usar_campo:
        st.caption(
            "Verde real = verde efetivo − entreverdes + t_pin + t_pfn (Eq. 6.14). "
            "Por padrão t_pin = 0 e t_pfn = entreverdes, o que equivale a não ter ajuste."
        )
        entreverdes_salvos = st.session_state.get("entreverdes", [])
        soma_perdidos = 0
        for i in range(num_fases):
            padrao_ent = int(entreverdes_salvos[i]) if i < len(entreverdes_salvos) else 5
            c1, c2, c3 = st.columns(3)
            tent = c1.number_input(f"Entreverdes - Fase {i+1} [s]", min_value=0, value=padrao_ent, step=1, key=f"tent_{i}")
            tpin = c2.number_input(f"t_pin - Fase {i+1} [s]", min_value=0, value=0, step=1, key=f"tpin_{i}")
            tpfn = c3.number_input(f"t_pfn - Fase {i+1} [s]", min_value=0, value=padrao_ent, step=1, key=f"tpfn_{i}")
            aj[i] = tent - tpin - tpfn
            soma_perdidos += tpin + tpfn
        st.caption(f"Tp pela Eq. 6.1 (com t_ep = 0): {soma_perdidos} s. Ajuste o campo Tp acima, se necessário.")

    if st.button("Calcular Tempos Verdes", key="btn_verde"):
        fluxos_salvos = st.session_state.get("fluxos", [])
        saturacoes_salvas = st.session_state.get("saturacoes", [])

        if not fluxos_salvos or not saturacoes_salvas:
            st.error("⚠️ Você precisa calcular o ciclo primeiro para definir os fluxos.")
        elif len(fluxos_salvos) != num_fases:
            st.error("⚠️ O número de fases mudou desde o cálculo do ciclo. Calcule o ciclo novamente.")
        else:
            try:
                yi = [f / s for f, s in zip(fluxos_salvos, saturacoes_salvas)]
                metodo_salvo = st.session_state.get("metodo_ciclo", "Webster")
                xm_salvo = st.session_state.get("xmax", [])
                tempos = verdes_do_ciclo(tc_input, tp_input, yi, metodo_salvo, xm_salvo)
                seg = [st.session_state[f"seg_{i}"] for i in range(num_fases)]

                for chave in ("verdes_orig", "recalculo", "df_verde", "tc_final", "programacao_final"):
                    st.session_state.pop(chave, None)
                st.session_state["verdes_orig"] = {
                    "tempos": tempos, "yi": yi, "tc": tc_input, "tp": tp_input, "seg": seg, "aj": list(aj),
                }

                real = [t - a for t, a in zip(tempos, aj)]
                if all(r >= s for r, s in zip(real, seg)):
                    st.session_state["df_verde"] = pd.DataFrame({
                        "Fase": [f"Fase {i+1}" for i in range(num_fases)],
                        "Verde Efetivo (s)": tempos,
                        "Verde Real (s)": real,
                        "Verde de Segurança (s)": seg,
                    })
                    st.session_state["tc_final"] = sum(tempos) + tp_input
                    st.session_state["programacao_final"] = {
                        "tc": sum(tempos) + tp_input,
                        "efetivos": list(tempos),
                        "origem": "Cálculo original",
                    }
            except ValueError as erro:
                st.error(str(erro))

    ctx = st.session_state.get("verdes_orig")
    if ctx:
        tempos, seg, aj_ctx = ctx["tempos"], ctx["seg"], ctx["aj"]
        n = len(tempos)
        real_orig = [t - a for t, a in zip(tempos, aj_ctx)]
        violados = [i for i in range(n) if real_orig[i] < seg[i]]

        st.subheader("🟩 Tempos verdes (cálculo original)")
        st.dataframe(pd.DataFrame({
            "Fase": [f"Fase {i+1}" for i in range(n)],
            "Verde Efetivo (s)": tempos,
            "Verde Real (s)": real_orig,
            "Verde de Segurança (s)": seg,
            "Situação": ["Abaixo do verde de segurança" if i in violados else "OK" for i in range(n)],
        }), use_container_width=True, hide_index=True)

        if not violados:
            soma = sum(tempos) + ctx["tp"]
            st.success("✅ Todos os tempos verdes reais atendem ao verde de segurança.")
            if soma != ctx["tc"]:
                st.warning(
                    f"Após os arredondamentos, Σ verdes efetivos + Tp = {soma} s, diferente do ciclo de "
                    f"{ctx['tc']} s. O ciclo efetivo da programação é {soma} s."
                )
            if tc_max > 0 and soma > tc_max:
                st.warning(f"⚠️ O ciclo ({soma} s) ultrapassa o ciclo máximo ({tc_max} s).")
        else:
            nomes = ", ".join(f"Fase {i+1}" for i in violados)
            st.warning(
                f"⚠️ Verde real inferior ao verde de segurança em: {nomes}. "
                "É necessário recalcular a programação (item 5.14.1): o verde desse estágio é imposto "
                "igual ao verde de segurança e o ciclo é recalculado."
            )

            metodo_rec = st.radio(
                "Método de recálculo:",
                ["Método 2 — grau de saturação adotado", "Método 1 — mesmo grau de saturação"],
                key="radio_metodo_rec",
                help="Método 1: todos os grupos críticos com o mesmo grau de saturação (ciclo costuma subir muito). "
                     "Método 2: mantém o grau de saturação desejado nos demais estágios.",
            )
            usa_m2 = metodo_rec.startswith("Método 2")

            xm_rec = []
            if usa_m2:
                st.caption("Grau de saturação desejado nos estágios que não foram fixados no verde de segurança.")
                xm_salvo = st.session_state.get("xmax", [])
                for i in range(n):
                    padrao = float(xm_salvo[i]) if i < len(xm_salvo) else 0.90
                    xm_rec.append(st.number_input(
                        f"Grau de saturação - Fase {i+1}", min_value=0.50, max_value=0.99,
                        value=padrao, step=0.01, key=f"xmrec_{i}", disabled=(i in violados),
                    ))

            if st.button("Aplicar recálculo", key="btn_recalculo"):
                try:
                    res = recalcular_programacao(
                        ctx["yi"], ctx["tp"], seg, violados, 2 if usa_m2 else 1, xm_rec, aj_ctx)
                    res["original"] = real_orig
                    res["metodo"] = 2 if usa_m2 else 1
                    st.session_state["recalculo"] = res
                    st.session_state["df_verde"] = pd.DataFrame({
                        "Fase": [f"Fase {i+1}" for i in range(n)],
                        "Verde Original (s)": real_orig,
                        "Verde Recalculado (s)": res["verdes"],
                        "Grau de Saturação (x)": [round(v, 2) for v in res["x"]],
                    })
                    st.session_state["tc_final"] = res["tc_final"]
                    st.session_state["programacao_final"] = {
                        "tc": res["tc_final"],
                        "efetivos": [r + a for r, a in zip(res["verdes"], aj_ctx)],
                        "origem": f"Recálculo (Método {res['metodo']})",
                        "original": {"tc": sum(tempos) + ctx["tp"], "efetivos": list(tempos)},
                    }
                except ValueError as erro:
                    st.error(str(erro))

            res = st.session_state.get("recalculo")
            if res:
                st.subheader(f"🟦 Programação recalculada (Método {res['metodo']})")
                st.info(
                    f"Ciclo calculado: {res['tc_calc']:.1f} s → adotado: {res['tc']} s | "
                    f"Ciclo final (Σ verdes + Tp): {res['tc_final']} s"
                )
                if res["tc_final"] != res["tc"]:
                    st.caption("Após os arredondamentos dos verdes, vale o ciclo final (Σ verdes + Tp).")
                if tc_max > 0 and res["tc_final"] > tc_max:
                    st.warning(
                        f"⚠️ O ciclo recalculado ({res['tc_final']} s) ultrapassa o ciclo máximo ({tc_max} s). "
                        "Considere outro método ou outro grau de saturação."
                    )

                st.dataframe(pd.DataFrame({
                    "Fase": [f"Fase {i+1}" for i in range(n)],
                    "Verde Original (s)": res["original"],
                    "Verde Recalculado (s)": res["verdes"],
                    "Grau de Saturação (x)": [round(v, 2) for v in res["x"]],
                    "Situação": ["Imposto = verde de segurança" if i in res["fixados"] else "Recalculado"
                                 for i in range(n)],
                }), use_container_width=True, hide_index=True)

    # --------------------------------------------------------
    # 4. MEDIDAS DE DESEMPENHO (item 5.18)
    # --------------------------------------------------------
    st.divider()
    st.header("Medidas de Desempenho")

    df_desempenho = None
    prog = st.session_state.get("programacao_final")
    fluxos_des = st.session_state.get("fluxos", [])
    saturacoes_des = st.session_state.get("saturacoes", [])

    if not prog:
        st.info("Calcule os tempos verdes (e o recálculo, se necessário) para avaliar paradas, fila e atraso.")
    elif len(fluxos_des) != len(prog["efetivos"]):
        st.warning("O número de fases mudou desde o cálculo. Recalcule o ciclo e os tempos verdes.")
    else:
        st.caption(
            f"Programação avaliada: {prog['origem']} | ciclo de {prog['tc']} s. "
            "As equações valem para o grupo crítico de cada estágio, com fluxos de chegada e saída constantes "
            "(itens 5.18.1 a 5.18.3). O atraso (Eq. 6.22) só vale para situações não congestionadas e chegadas "
            "aleatórias, sem interferência de semáforos a montante."
        )

        df_desempenho, tot = tabela_desempenho(fluxos_des, saturacoes_des, prog["tc"], prog["efetivos"])
        st.dataframe(df_desempenho, use_container_width=True, hide_index=True)

        for i in tot["saturadas"]:
            st.warning(
                f"⚠️ Fase {i+1}: grau de saturação ≥ 1 (ou fluxo ≥ fluxo de saturação). "
                "O tempo de dissipação supera o verde e a fila residual cresce a cada ciclo; "
                "as equações do manual não consideram essa fila, então paradas e fila ficam subestimadas "
                "e o atraso pela Eq. 6.22 não se aplica."
            )

        def fmt(valor, formato):
            return "—" if valor is None else format(valor, formato)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Veículos parados (veíc/h)", fmt(tot["paradas_hora"], ".0f"))
        m2.metric("% do fluxo total", fmt(tot["pct_paradas"], ".0f"))
        m3.metric("Atraso total (veíc·h/h)", fmt(tot["atraso_total_h"], ".2f"))
        m4.metric("Atraso médio ponderado (s/veíc)", fmt(tot["atraso_medio"], ".1f"))

        original = prog.get("original")
        if original:
            _, tot_orig = tabela_desempenho(fluxos_des, saturacoes_des, original["tc"], original["efetivos"])
            st.subheader("Impacto do recálculo")
            st.caption(
                "O ciclo original não pode ser implantado (verde abaixo do verde de segurança); "
                "a comparação serve só para medir o custo do recálculo."
            )

            def linha_comparacao(rotulo, t):
                return {
                    "Programação": rotulo,
                    "Ciclo (s)": t["ciclo"],
                    "Parados (veíc/h)": None if t["paradas_hora"] is None else round(t["paradas_hora"]),
                    "% do fluxo": None if t["pct_paradas"] is None else round(t["pct_paradas"]),
                    "Atraso total (veíc·h/h)": None if t["atraso_total_h"] is None else round(t["atraso_total_h"], 2),
                    "Atraso médio (s/veíc)": None if t["atraso_medio"] is None else round(t["atraso_medio"], 1),
                }

            st.dataframe(pd.DataFrame([
                linha_comparacao("Original (inviável)", tot_orig),
                linha_comparacao(prog["origem"], tot),
            ]), use_container_width=True, hide_index=True)

    # --------------------------------------------------------
    # 5. EXPORTAÇÃO
    # --------------------------------------------------------
    st.divider()
    st.header("Exportar Resultados")

    partes = []
    if "df_fases" in st.session_state:
        df_f = st.session_state["df_fases"].copy()
        df_f.insert(0, "Tipo", "Entreverdes por Fase")
        partes.append(df_f)
    if "df_verde" in st.session_state:
        df_v = st.session_state["df_verde"].copy()
        df_v.insert(0, "Tipo", "Tempos Verdes")
        partes.append(df_v)
    if df_desempenho is not None:
        df_d = df_desempenho.copy()
        df_d.insert(0, "Tipo", "Medidas de Desempenho")
        partes.append(df_d)

    if partes:
        partes.append(pd.DataFrame({
            "Tipo": ["Resumo"],
            "Tp_Total (s)": [st.session_state.get("tp_total", 0)],
            "Ciclo (s)": [st.session_state.get("tc_final", st.session_state.get("tc", 0))],
            "Data Exportação": [datetime.now().strftime("%d/%m/%Y %H:%M")],
        }))
        csv = pd.concat(partes, ignore_index=True).to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="Baixar Resultados em CSV",
            data=csv,
            file_name=f"calculadora_semaforo_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )
    else:
        st.info("⚠️ Nenhum dado disponível para exportação. Calcule primeiro os entreverdes ou os tempos verdes.")

    # --------------------------------------------------------
    # BARRA LATERAL
    # --------------------------------------------------------
    st.sidebar.title("🚦 Calculadora Semafórica")
    st.sidebar.markdown(
        """
        Aplicativo para análise de engenharia de tráfego.

        <div style='text-align: center; color: #90caf9; font-size: 0.85rem; margin-top: 1em;'>
            <strong>Guilherme Andrade Teixeira</strong><br>
        </div>
        """,
        unsafe_allow_html=True,
    )


main()



