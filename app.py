"""
Cruscotto Cantiere — Project Control MVP
Avvio: streamlit run app.py
"""
import streamlit as st
import pandas as pd
import sqlite3
import os
from datetime import date, timedelta
import plotly.graph_objects as go

# ------------------------------------------------------------------
# CONFIGURAZIONE PAGINA
# ------------------------------------------------------------------
st.set_page_config(page_title="Cruscotto Cantiere", page_icon="🏗️", layout="wide")

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cruscotto.db")


# ------------------------------------------------------------------
# DATABASE (SQLite — nessuna installazione extra richiesta)
# ------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS progetti (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            bac REAL NOT NULL,
            data_creazione TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS avanzamenti (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            progetto_id INTEGER NOT NULL,
            settimana INTEGER NOT NULL,
            data TEXT NOT NULL,
            pct_pianificato REAL NOT NULL,
            pct_reale REAL NOT NULL,
            costo_consuntivo REAL NOT NULL,
            FOREIGN KEY (progetto_id) REFERENCES progetti(id) ON DELETE CASCADE
        )
    """)
    conn.commit()
    conn.close()


def get_progetti():
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM progetti ORDER BY data_creazione DESC", conn)
    conn.close()
    return df


def crea_progetto(nome, bac):
    conn = get_conn()
    conn.execute(
        "INSERT INTO progetti (nome, bac, data_creazione) VALUES (?, ?, ?)",
        (nome, bac, date.today().isoformat()),
    )
    conn.commit()
    conn.close()


def get_avanzamenti(progetto_id):
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM avanzamenti WHERE progetto_id = ? ORDER BY settimana",
        conn, params=(progetto_id,),
    )
    conn.close()
    return df


def salva_avanzamenti(progetto_id, df):
    """Sovrascrive tutte le righe di avanzamento del progetto con quelle correnti."""
    conn = get_conn()
    conn.execute("DELETE FROM avanzamenti WHERE progetto_id = ?", (progetto_id,))
    for _, row in df.iterrows():
        conn.execute(
            """INSERT INTO avanzamenti
               (progetto_id, settimana, data, pct_pianificato, pct_reale, costo_consuntivo)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                progetto_id,
                int(row["Settimana"]),
                str(row["Data"]),
                float(row["% Pianificato"]) / 100,
                float(row["% Reale"]) / 100,
                float(row["Costo Consuntivo (€)"]),
            ),
        )
    conn.commit()
    conn.close()


def elimina_progetto(progetto_id):
    conn = get_conn()
    conn.execute("DELETE FROM progetti WHERE id = ?", (progetto_id,))
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# LOGICA EVM (Earned Value Management)
# ------------------------------------------------------------------
def calcola_evm(df, bac):
    df = df.copy()
    df["PV"] = bac * df["pct_pianificato"]
    df["EV"] = bac * df["pct_reale"]
    df["AC"] = df["costo_consuntivo"]
    df["SV"] = df["EV"] - df["PV"]
    df["CV"] = df["EV"] - df["AC"]
    df["SPI"] = (df["EV"] / df["PV"]).replace([float("inf")], 0).fillna(0)
    df["CPI"] = (df["EV"] / df["AC"]).replace([float("inf")], 0).fillna(0)
    return df


def indicatori_correnti(df_evm, bac):
    ultima = df_evm.iloc[-1]
    spi, cpi = ultima["SPI"], ultima["CPI"]
    eac = bac / cpi if cpi > 0 else bac
    vac = bac - eac
    etc = eac - ultima["AC"]
    return {
        "settimana": int(ultima["settimana"]),
        "PV": ultima["PV"], "EV": ultima["EV"], "AC": ultima["AC"],
        "SV": ultima["SV"], "CV": ultima["CV"],
        "SPI": spi, "CPI": cpi, "EAC": eac, "VAC": vac, "ETC": etc,
    }


def stato_rag(spi, cpi):
    if spi >= 1 and cpi >= 1:
        return "IN LINEA", "🟢"
    elif spi >= 0.9 and cpi >= 0.9:
        return "ATTENZIONE", "🟡"
    else:
        return "CRITICITÀ", "🔴"


def genera_riepilogo(ind):
    spi, cpi = ind["SPI"], ind["CPI"]
    if spi >= 1:
        frase_tempi = f"in linea o in anticipo sui tempi (SPI {spi:.2f})"
    elif spi >= 0.9:
        frase_tempi = f"leggermente in ritardo sui tempi (SPI {spi:.2f})"
    else:
        frase_tempi = f"in ritardo significativo sui tempi (SPI {spi:.2f})"

    if cpi >= 1:
        frase_costi = f"in linea o sotto budget (CPI {cpi:.2f})"
    elif cpi >= 0.9:
        frase_costi = f"con un leggero sforamento di budget (CPI {cpi:.2f})"
    else:
        frase_costi = f"con uno sforamento di budget significativo (CPI {cpi:.2f})"

    return (
        f"Alla settimana {ind['settimana']}, il progetto risulta {frase_tempi} "
        f"e {frase_costi}. Il costo finale stimato (EAC) è di €{ind['EAC']:,.0f}, "
        f"con uno scostamento rispetto al budget (VAC) di €{ind['VAC']:,.0f} "
        f"e un costo residuo stimato (ETC) di €{ind['ETC']:,.0f}."
    ).replace(",", ".")


# ------------------------------------------------------------------
# DATI DI ESEMPIO (usati solo per popolare un nuovo progetto vuoto)
# ------------------------------------------------------------------
def tabella_vuota(n_settimane=8):
    start = date.today()
    return pd.DataFrame({
        "Settimana": list(range(1, n_settimane + 1)),
        "Data": [start + timedelta(weeks=i) for i in range(n_settimane)],
        "% Pianificato": [0.0] * n_settimane,
        "% Reale": [0.0] * n_settimane,
        "Costo Consuntivo (€)": [0.0] * n_settimane,
    })


# ------------------------------------------------------------------
# APP
# ------------------------------------------------------------------
init_db()

st.title("🏗️ Cruscotto Cantiere")
st.caption("Project Control automatico: da avanzamento settimanale a report esecutivo (EVM + S-Curve)")

# --- Sidebar: gestione progetti ---
st.sidebar.header("Progetti")
progetti_df = get_progetti()

with st.sidebar.expander("➕ Crea nuovo progetto"):
    nuovo_nome = st.text_input("Nome progetto", key="nuovo_nome")
    nuovo_bac = st.number_input("Budget a Completamento — BAC (€)", min_value=0.0, step=1000.0, key="nuovo_bac")
    if st.button("Crea progetto"):
        if nuovo_nome.strip() == "":
            st.sidebar.error("Inserisci un nome per il progetto.")
        elif nuovo_nome in progetti_df["nome"].values:
            st.sidebar.error("Esiste già un progetto con questo nome.")
        else:
            crea_progetto(nuovo_nome.strip(), nuovo_bac)
            st.rerun()

if progetti_df.empty:
    st.info("Nessun progetto ancora creato. Usa il pannello a sinistra ('➕ Crea nuovo progetto') per iniziare.")
    st.stop()

nomi_progetti = progetti_df["nome"].tolist()
progetto_sel_nome = st.sidebar.selectbox("Seleziona progetto", nomi_progetti)
progetto_sel = progetti_df[progetti_df["nome"] == progetto_sel_nome].iloc[0]
progetto_id = int(progetto_sel["id"])
bac = float(progetto_sel["bac"])

with st.sidebar.expander("⚠️ Elimina progetto corrente"):
    st.write(f"Stai per eliminare **{progetto_sel_nome}** e tutti i suoi dati.")
    if st.button("Conferma eliminazione", type="primary"):
        elimina_progetto(progetto_id)
        st.rerun()

st.sidebar.metric("Budget a Completamento (BAC)", f"€{bac:,.0f}".replace(",", "."))

# --- Input settimanale ---
st.subheader(f"📋 Input Settimanale — {progetto_sel_nome}")
st.caption("Modifica la tabella (doppio clic sulla cella), aggiungi righe con il '+' in basso, poi premi 'Salva e calcola'.")

avanzamenti_esistenti = get_avanzamenti(progetto_id)
if avanzamenti_esistenti.empty:
    tabella_input = tabella_vuota()
else:
    tabella_input = pd.DataFrame({
        "Settimana": avanzamenti_esistenti["settimana"],
        "Data": pd.to_datetime(avanzamenti_esistenti["data"]).dt.date,
        "% Pianificato": avanzamenti_esistenti["pct_pianificato"] * 100,
        "% Reale": avanzamenti_esistenti["pct_reale"] * 100,
        "Costo Consuntivo (€)": avanzamenti_esistenti["costo_consuntivo"],
    })

tabella_modificata = st.data_editor(
    tabella_input,
    num_rows="dynamic",
    use_container_width=True,
    column_config={
        "Settimana": st.column_config.NumberColumn(format="%d"),
        "Data": st.column_config.DateColumn(format="DD/MM/YYYY"),
        "% Pianificato": st.column_config.NumberColumn(help="% avanzamento pianificato cumulato", format="%.1f%%"),
        "% Reale": st.column_config.NumberColumn(help="% avanzamento reale cumulato", format="%.1f%%"),
        "Costo Consuntivo (€)": st.column_config.NumberColumn(help="Costo consuntivo cumulato (AC)", format="€%.0f"),
    },
    key="editor",
)

col_a, col_b = st.columns([1, 5])
with col_a:
    salva = st.button("💾 Salva e calcola", type="primary")

if salva:
    dati_validi = tabella_modificata.dropna(subset=["Settimana", "Data"])
    dati_validi = dati_validi[dati_validi["% Pianificato"] + dati_validi["% Reale"] + dati_validi["Costo Consuntivo (€)"] > 0]
    if dati_validi.empty:
        st.warning("Inserisci almeno una settimana con dati diversi da zero prima di salvare.")
    else:
        salva_avanzamenti(progetto_id, dati_validi)
        st.success("Dati salvati.")
        st.rerun()

# --- Dashboard ---
avanzamenti = get_avanzamenti(progetto_id)
if avanzamenti.empty:
    st.info("Inserisci e salva i dati settimanali per generare la dashboard.")
    st.stop()

df_evm = calcola_evm(avanzamenti, bac)
ind = indicatori_correnti(df_evm, bac)
stato, emoji = stato_rag(ind["SPI"], ind["CPI"])

st.divider()
st.subheader("📊 Dashboard")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("SPI attuale", f"{ind['SPI']:.2f}")
c2.metric("CPI attuale", f"{ind['CPI']:.2f}")
c3.metric("EAC (stima finale)", f"€{ind['EAC']:,.0f}".replace(",", "."))
c4.metric("VAC (scostamento)", f"€{ind['VAC']:,.0f}".replace(",", "."), delta=None)
c5.metric("Stato generale", f"{emoji} {stato}")

st.markdown("#### 📝 Riepilogo Esecutivo")
st.info(genera_riepilogo(ind))

st.markdown("#### 📈 S-Curve — Andamento Cumulato")
fig = go.Figure()
fig.add_trace(go.Scatter(x=df_evm["settimana"], y=df_evm["PV"], mode="lines+markers", name="PV (Pianificato)", line=dict(color="#1F4E78", width=3)))
fig.add_trace(go.Scatter(x=df_evm["settimana"], y=df_evm["EV"], mode="lines+markers", name="EV (Valore Reale)", line=dict(color="#70AD47", width=3)))
fig.add_trace(go.Scatter(x=df_evm["settimana"], y=df_evm["AC"], mode="lines+markers", name="AC (Costo Reale)", line=dict(color="#C00000", width=3)))
fig.update_layout(
    xaxis_title="Settimana", yaxis_title="Valore cumulato (€)",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    height=450, margin=dict(l=10, r=10, t=30, b=10),
)
st.plotly_chart(fig, use_container_width=True)

with st.expander("🔍 Dettaglio calcoli EVM per settimana"):
    tabella_evm = df_evm[["settimana", "PV", "EV", "AC", "SV", "CV", "SPI", "CPI"]].copy()
    tabella_evm.columns = ["Settimana", "PV (€)", "EV (€)", "AC (€)", "SV (€)", "CV (€)", "SPI", "CPI"]
    st.dataframe(tabella_evm.style.format({
        "PV (€)": "€{:,.0f}", "EV (€)": "€{:,.0f}", "AC (€)": "€{:,.0f}",
        "SV (€)": "€{:,.0f}", "CV (€)": "€{:,.0f}", "SPI": "{:.2f}", "CPI": "{:.2f}",
    }), use_container_width=True)
