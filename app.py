import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, date, time, timedelta
from urllib.parse import quote
import os

# =========================
# CONFIG ARQUIVOS / BRAND
# =========================
DB_PATH = "crm_bolsao.sqlite"
LOGO_PATH = "logo_bolsao.png"
FAVICON_PATH = "icon_bolsao_128.png"

STATUS_OPCOES = [
    "Novo Lead",
    "Em Atendimento",
    "Aguardando Documentos",
    "Simulação/Análise",
    "Crédito Aprovado",
    "Visita Agendada",
    "Proposta",
    "Fechado",
    "Perdido",
]

ORIGENS = ["Instagram", "WhatsApp", "Indicação", "Portal", "Placa", "Outro"]
INTERESSE = ["Apartamento", "Casa", "Terreno", "Comercial", "Outro"]

LINK_INSTAGRAM_DEPOIMENTO = "https://instagram.com/"  # troque pelo seu link real
ENDERECO_ESCRITORIO = "Rua Clube de Regatas Flamengo, 154 — DIC 1 (Próx. Mercado Paraná)"

TEXTO_MCMV_PADRAO = (
    "✅ Trabalhamos com *Minha Casa Minha Vida*.\n"
    "✅ Condições especiais para *renda informal* (mediante análise).\n"
    "✅ Possibilidade de usar *FGTS* e *subsídio* (conforme regras).\n"
)

TEMPLATES = {
    "Novo Lead (apresentação)": "novo_lead",
    "Pedido de Documentos": "docs",
    "Simulação/Análise": "simulacao",
    "Crédito Aprovado (parabéns)": "aprovado",
}

# =========================
# PAGE CONFIG + FAVICON
# =========================
if os.path.exists(FAVICON_PATH):
    st.set_page_config(page_title="CRM — Bolsão dos Imóveis", page_icon=FAVICON_PATH, layout="wide")
else:
    st.set_page_config(page_title="CRM — Bolsão dos Imóveis", page_icon="🏠", layout="wide")

# =========================
# CSS (PRETO/DOURADO/BRANCO)
# =========================
st.markdown("""
<style>
.block-container { padding-top: 1.1rem; padding-bottom: 2.0rem; }

.bol-header {
  display:flex; align-items:center; gap:16px;
  padding: 14px 16px;
  border-radius: 18px;
  background: linear-gradient(180deg, #0b0b0b 0%, #121212 100%);
  border: 1px solid rgba(212,175,55,0.45);
}
.bol-title { margin:0; font-size: 1.45rem; color:#fff; }
.bol-sub { margin:0; color: rgba(255,255,255,0.72); font-size: 0.95rem; }

.logo-wrap {
  width: 66px; height: 66px;
  border-radius: 999px;
  border: 2px solid rgba(212,175,55,0.7);
  box-shadow: 0 8px 25px rgba(0,0,0,0.25);
  overflow:hidden;
  flex: 0 0 auto;
}

.badge {
  display:inline-block;
  padding: 6px 10px;
  border-radius: 999px;
  border: 1px solid rgba(212,175,55,0.5);
  color: #D4AF37;
  background: rgba(212,175,55,0.08);
  font-size: 0.85rem;
}

section[data-testid="stSidebar"] {
  background: #0b0b0b;
  border-right: 1px solid rgba(212,175,55,0.25);
}
section[data-testid="stSidebar"] * { color: rgba(255,255,255,0.92); }

.stButton>button, .stDownloadButton>button { border-radius: 12px !important; }
</style>
""", unsafe_allow_html=True)

# =========================
# DB HELPERS
# =========================
def get_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def ensure_column(conn, table: str, col: str, col_type: str):
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    cols = [r[1] for r in cur.fetchall()]
    if col not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
        conn.commit()

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS contatos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        telefone TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL,
        origem TEXT,
        interesse TEXT,
        renda_aprox REAL,
        renda_informal TEXT,
        fgts TEXT,
        filhos_menores INTEGER,
        entrada_aprox REAL,
        regiao_pref TEXT,
        imovel_interesse TEXT,
        torre_unidade TEXT,
        proximo_retorno TEXT,
        observacoes TEXT,
        criado_em TEXT NOT NULL,
        atualizado_em TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        contato_id INTEGER NOT NULL,
        data_hora TEXT NOT NULL,
        tipo TEXT NOT NULL,
        mensagem TEXT NOT NULL,
        FOREIGN KEY (contato_id) REFERENCES contatos(id)
    )
    """)
    conn.commit()

    # ✅ MIGRAÇÃO: agenda real (datetime)
    ensure_column(conn, "contatos", "proximo_retorno_dt", "TEXT")

    conn.close()

def normalize_phone(phone: str) -> str:
    return "".join([c for c in (phone or "") if c.isdigit()])

def fetch_contatos() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM contatos ORDER BY atualizado_em DESC", conn)
    conn.close()
    return df

def fetch_logs(contato_id: int) -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM logs WHERE contato_id = ? ORDER BY data_hora DESC",
        conn,
        params=(contato_id,)
    )
    conn.close()
    return df

def insert_contato(data: dict):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO contatos (
            nome, telefone, status, origem, interesse, renda_aprox, renda_informal, fgts,
            filhos_menores, entrada_aprox, regiao_pref, imovel_interesse, torre_unidade,
            proximo_retorno, proximo_retorno_dt, observacoes, criado_em, atualizado_em
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data["nome"], data["telefone"], data["status"], data["origem"], data["interesse"],
        data["renda_aprox"], data["renda_informal"], data["fgts"], data["filhos_menores"],
        data["entrada_aprox"], data["regiao_pref"], data["imovel_interesse"], data["torre_unidade"],
        data["proximo_retorno"], data["proximo_retorno_dt"], data["observacoes"],
        data["criado_em"], data["atualizado_em"]
    ))
    conn.commit()
    conn.close()

def update_contato(contato_id: int, data: dict):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        UPDATE contatos SET
            nome = ?,
            telefone = ?,
            status = ?,
            origem = ?,
            interesse = ?,
            renda_aprox = ?,
            renda_informal = ?,
            fgts = ?,
            filhos_menores = ?,
            entrada_aprox = ?,
            regiao_pref = ?,
            imovel_interesse = ?,
            torre_unidade = ?,
            proximo_retorno = ?,
            proximo_retorno_dt = ?,
            observacoes = ?,
            atualizado_em = ?
        WHERE id = ?
    """, (
        data["nome"], data["telefone"], data["status"], data["origem"], data["interesse"],
        data["renda_aprox"], data["renda_informal"], data["fgts"], data["filhos_menores"],
        data["entrada_aprox"], data["regiao_pref"], data["imovel_interesse"], data["torre_unidade"],
        data["proximo_retorno"], data["proximo_retorno_dt"], data["observacoes"],
        data["atualizado_em"], contato_id
    ))
    conn.commit()
    conn.close()

def delete_contato(contato_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM logs WHERE contato_id = ?", (contato_id,))
    cur.execute("DELETE FROM contatos WHERE id = ?", (contato_id,))
    conn.commit()
    conn.close()

def add_log(contato_id: int, tipo: str, mensagem: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO logs (contato_id, data_hora, tipo, mensagem)
        VALUES (?, ?, ?, ?)
    """, (contato_id, now_str(), tipo, mensagem))
    conn.commit()
    conn.close()

# =========================
# DATETIME HELPERS (AGENDA)
# =========================
def dt_to_iso(d: date | None, t: time | None) -> str | None:
    if not d:
        return None
    t = t or time(9, 0)
    return datetime.combine(d, t).strftime("%Y-%m-%d %H:%M:%S")

def iso_to_dt(iso: str | None) -> datetime | None:
    if not iso or str(iso).strip() == "" or iso == "None":
        return None
    try:
        return datetime.strptime(str(iso), "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None

def human_dt(iso: str | None) -> str:
    dt = iso_to_dt(iso)
    if not dt:
        return ""
    return dt.strftime("%d/%m %H:%M")

def add_hours_to_now(hours: int) -> str:
    dt = datetime.now() + timedelta(hours=hours)
    return dt.strftime("%Y-%m-%d %H:%M:%S")

def tomorrow_9am_iso() -> str:
    d = date.today() + timedelta(days=1)
    return datetime.combine(d, time(9, 0)).strftime("%Y-%m-%d %H:%M:%S")

# =========================
# WhatsApp + Templates
# =========================
def build_whatsapp_link(phone_digits: str, message: str) -> str:
    p = phone_digits
    if p and not p.startswith("55") and len(p) in (10, 11):
        p = "55" + p
    return f"https://wa.me/{p}?text={quote(message)}"

def money_br(v):
    if v is None or v == 0:
        return ""
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")

def template_message(kind: str, c: dict) -> str:
    nome = c.get("nome") or "tudo bem?"
    imovel = (c.get("imovel_interesse") or "").strip()
    regiao = (c.get("regiao_pref") or "").strip()
    renda = c.get("renda_aprox")
    fgts = c.get("fgts") or "Não sei"
    filhos = c.get("filhos_menores") if c.get("filhos_menores") is not None else 0
    informal = c.get("renda_informal") or "Não sei"
    entrada = c.get("entrada_aprox")

    assinatura = (
        f"\n\n📍 Escritório: {ENDERECO_ESCRITORIO}\n"
        f"🎥 Depoimento: {LINK_INSTAGRAM_DEPOIMENTO}\n"
        f"— Bolsão dos Imóveis"
    )

    if kind == "novo_lead":
        return (
            f"Olá {nome}! Tudo bem? 😊\n\n"
            f"Vi seu interesse e vou te ajudar a encontrar a melhor opção.\n\n"
            f"{TEXTO_MCMV_PADRAO}\n"
            f"Me confirma rapidinho:\n"
            f"1) Renda (registrada ou informal)? ({informal})\n"
            f"2) FGTS? ({fgts})\n"
            f"3) Filhos menores? ({filhos})\n"
            f"4) Região que prefere? ({regiao if regiao else 'me diga'})\n"
            f"{'5) Imóvel de interesse: ' + imovel if imovel else '5) Você tem algum condomínio/torre em mente?'}\n"
            f"{assinatura}"
        )

    if kind == "docs":
        return (
            f"Olá {nome}! 😊\n\n"
            f"Para avançarmos na análise do *Minha Casa Minha Vida*, preciso destes itens (foto/arquivo):\n"
            f"✅ RG e CPF\n"
            f"✅ Comprovante de endereço\n"
            f"✅ Comprovante de renda (se informal, me diga como recebe)\n"
            f"✅ Estado civil (se casado(a), documentos do cônjuge)\n"
            f"✅ Extrato/Saldo do FGTS (se tiver)\n\n"
            f"Me enviando por aqui, eu já te retorno com as melhores condições. 🤝"
            f"{assinatura}"
        )

    if kind == "simulacao":
        return (
            f"{nome}, ótimo! Vamos fazer a simulação. ✅\n\n"
            f"Me confirma:\n"
            f"• Renda aproximada: {money_br(renda) if renda else 'me informe'}\n"
            f"• Entrada disponível: {money_br(entrada) if entrada else 'se tiver, me diga'}\n"
            f"• FGTS: {fgts}\n"
            f"• Filhos menores: {filhos}\n"
            f"• Região/condomínio: {regiao if regiao else 'me diga'}\n\n"
            f"Com isso eu te retorno com as opções mais vantajosas."
            f"{assinatura}"
        )

    if kind == "aprovado":
        return (
            f"Parabéns {nome}! 🎉✅\n\n"
            f"*Crédito aprovado* (ou pré-aprovado conforme análise)!\n\n"
            f"Próximos passos:\n"
            f"📌 Escolher a melhor unidade\n"
            f"📌 Agendar visita\n"
            f"📌 Separar documentação final\n\n"
            f"Qual melhor horário hoje/amanhã para a gente alinhar tudo?"
            f"{assinatura}"
        )

    return f"Olá {nome}! 😊{assinatura}"

# =========================
# INIT
# =========================
init_db()
df = fetch_contatos()

# =========================
# HEADER
# =========================
if os.path.exists(LOGO_PATH):
    header_left, header_right = st.columns([0.55, 4], vertical_alignment="center")
    with header_left:
        st.markdown("<div class='logo-wrap'>", unsafe_allow_html=True)
        st.image(LOGO_PATH, width=66)
        st.markdown("</div>", unsafe_allow_html=True)
    with header_right:
        st.markdown("""
        <div class="bol-header">
          <div>
            <h1 class="bol-title">CRM — Bolsão dos Imóveis</h1>
            <p class="bol-sub">Contatos • Funil • Mensagens prontas (MCMV) • Agenda + WhatsApp</p>
            <span class="badge">Preto • Dourado • Branco</span>
          </div>
        </div>
        """, unsafe_allow_html=True)
else:
    st.markdown("""
    <div class="bol-header">
      <div>
        <h1 class="bol-title">CRM — Bolsão dos Imóveis</h1>
        <p class="bol-sub">Coloque <b>logo_bolsao.png</b> na pasta do app para aparecer aqui.</p>
        <span class="badge">Preto • Dourado • Branco</span>
      </div>
    </div>
    """, unsafe_allow_html=True)

st.write("")

# =========================
# SIDEBAR + EXPORT/IMPORT
# =========================
with st.sidebar:
    st.markdown("## 🏠 Bolsão — Painel")
    st.caption("Agenda + WhatsApp para não perder lead.")

    total = len(df)
    novos = int((df["status"] == "Novo Lead").sum()) if total else 0
    docs_ct = int((df["status"] == "Aguardando Documentos").sum()) if total else 0
    aprov = int((df["status"] == "Crédito Aprovado").sum()) if total else 0
    fech = int((df["status"] == "Fechado").sum()) if total else 0

    st.metric("Total", total)
    st.metric("Novo Lead", novos)
    st.metric("Aguardando Docs", docs_ct)
    st.metric("Crédito Aprovado", aprov)
    st.metric("Fechados", fech)

    st.divider()

    if st.button("🔄 Recarregar"):
        st.rerun()

    st.divider()
    st.markdown("### 📤 Exportar / 📥 Importar")

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button("📤 Baixar CSV", data=csv_bytes, file_name="contatos_bolsao.csv", mime="text/csv")

    up = st.file_uploader("📥 Importar CSV (Nome, Telefone)", type=["csv"])
    if up is not None:
        try:
            df_imp = pd.read_csv(up)
            cols = {c.lower().strip(): c for c in df_imp.columns}
            nome_col = cols.get("nome")
            tel_col = cols.get("telefone")
            if not nome_col or not tel_col:
                st.error("CSV precisa ter colunas: Nome e Telefone.")
            else:
                imported, skipped = 0, 0
                for _, row in df_imp.iterrows():
                    nome = str(row.get(nome_col, "")).strip()
                    tel = normalize_phone(str(row.get(tel_col, "")).strip())
                    if not nome or not tel:
                        skipped += 1
                        continue
                    data = {
                        "nome": nome,
                        "telefone": tel,
                        "status": "Novo Lead",
                        "origem": "Outro",
                        "interesse": "Outro",
                        "renda_aprox": None,
                        "renda_informal": "Não sei",
                        "fgts": "Não sei",
                        "filhos_menores": 0,
                        "entrada_aprox": None,
                        "regiao_pref": "",
                        "imovel_interesse": "",
                        "torre_unidade": "",
                        "proximo_retorno": "",
                        "proximo_retorno_dt": None,
                        "observacoes": "Importado via CSV",
                        "criado_em": now_str(),
                        "atualizado_em": now_str(),
                    }
                    try:
                        insert_contato(data)
                        imported += 1
                    except sqlite3.IntegrityError:
                        skipped += 1
                st.success(f"Importação: {imported} adicionados, {skipped} ignorados.")
                st.rerun()
        except Exception as e:
            st.error(f"Erro: {e}")

# =========================
# ✅ AGENDA DE RETORNOS
# =========================
st.subheader("📅 Agenda de Retornos")

df_ag = df.copy()
df_ag["ret_dt"] = pd.to_datetime(df_ag["proximo_retorno_dt"], errors="coerce")

now = datetime.now()
today = now.date()
tomorrow = today + timedelta(days=1)
week_end = today + timedelta(days=7)

overdue = df_ag[df_ag["ret_dt"].notna() & (df_ag["ret_dt"] < now)].copy()
today_df = df_ag[df_ag["ret_dt"].notna() & (df_ag["ret_dt"].dt.date == today)].copy()
tomorrow_df = df_ag[df_ag["ret_dt"].notna() & (df_ag["ret_dt"].dt.date == tomorrow)].copy()
week_df = df_ag[df_ag["ret_dt"].notna() & (df_ag["ret_dt"].dt.date >= today) & (df_ag["ret_dt"].dt.date <= week_end)].copy()

for dfx in [overdue, today_df, tomorrow_df, week_df]:
    if len(dfx):
        dfx.sort_values("ret_dt", inplace=True)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Atrasados", len(overdue))
c2.metric("Hoje", len(today_df))
c3.metric("Amanhã", len(tomorrow_df))
c4.metric("Próx. 7 dias", len(week_df))

with st.expander("Ver lista da agenda"):
    t1, t2, t3, t4 = st.tabs(["Atrasados", "Hoje", "Amanhã", "Próx. 7 dias"])

    def show_agenda(dfx: pd.DataFrame):
        if len(dfx) == 0:
            st.info("Nada aqui.")
            return
        view = dfx[["id", "nome", "telefone", "status", "ret_dt", "imovel_interesse"]].copy()
        view["Retorno"] = view["ret_dt"].apply(lambda x: x.strftime("%d/%m %H:%M"))
        view.drop(columns=["ret_dt"], inplace=True)
        st.dataframe(view, use_container_width=True, hide_index=True)

    with t1: show_agenda(overdue)
    with t2: show_agenda(today_df)
    with t3: show_agenda(tomorrow_df)
    with t4: show_agenda(week_df)

st.divider()

# =========================
# MAIN: CADASTRO + GESTÃO
# =========================
left, right = st.columns([1.15, 1.85], gap="large")

with left:
    st.subheader("➕ Novo Lead (Padrão Bolsão)")
    with st.form("form_add", clear_on_submit=True):
        nome = st.text_input("Nome *")
        tel = st.text_input("Telefone * (pode colar com traço/espaço)")

        a1, a2 = st.columns(2)
        status = a1.selectbox("Status", STATUS_OPCOES, index=0)
        origem = a2.selectbox("Origem", ORIGENS, index=1)

        a3, a4 = st.columns(2)
        interesse = a3.selectbox("Interesse", INTERESSE, index=0)
        renda_informal = a4.selectbox("Renda informal?", ["Não sei", "Sim", "Não"], index=0)

        renda_aprox = st.number_input("Renda aproximada (R$)", min_value=0.0, value=0.0, step=100.0)
        fgts = st.selectbox("Possui FGTS?", ["Não sei", "Sim", "Não"], index=0)
        filhos_menores = st.number_input("Filhos menores (qtd)", min_value=0, value=0, step=1)
        entrada_aprox = st.number_input("Entrada aproximada (R$) — se houver", min_value=0.0, value=0.0, step=100.0)

        regiao_pref = st.text_input("Região preferida")
        imovel_interesse = st.text_input("Imóvel/Condomínio de interesse")
        torre_unidade = st.text_input("Torre/Bloco e Unidade")

        st.markdown("**📅 Agenda (próximo retorno)**")
        r1, r2 = st.columns(2)
        retorno_data = r1.date_input("Data do retorno", value=None)
        retorno_hora = r2.time_input("Hora", value=time(9, 0))

        observacoes = st.text_area("Observações")

        salvar = st.form_submit_button("Salvar Lead")

    if salvar:
        nome = (nome or "").strip()
        tel_n = normalize_phone(tel)
        if not nome:
            st.error("Informe o nome.")
        elif not tel_n:
            st.error("Informe um telefone válido.")
        else:
            retorno_iso = dt_to_iso(retorno_data, retorno_hora) if retorno_data else None
            retorno_label = human_dt(retorno_iso) if retorno_iso else ""

            data = {
                "nome": nome,
                "telefone": tel_n,
                "status": status,
                "origem": origem,
                "interesse": interesse,
                "renda_aprox": float(renda_aprox) if renda_aprox and renda_aprox > 0 else None,
                "renda_informal": renda_informal,
                "fgts": fgts,
                "filhos_menores": int(filhos_menores),
                "entrada_aprox": float(entrada_aprox) if entrada_aprox and entrada_aprox > 0 else None,
                "regiao_pref": (regiao_pref or "").strip(),
                "imovel_interesse": (imovel_interesse or "").strip(),
                "torre_unidade": (torre_unidade or "").strip(),
                "proximo_retorno": retorno_label,
                "proximo_retorno_dt": retorno_iso,
                "observacoes": (observacoes or "").strip(),
                "criado_em": now_str(),
                "atualizado_em": now_str(),
            }
            try:
                insert_contato(data)
                st.success("Lead salvo! ✅")
                st.rerun()
            except sqlite3.IntegrityError:
                st.warning("Já existe um contato com esse telefone. Selecione na lista para editar.")

with right:
    st.subheader("🔎 Buscar / Editar / Mensagens")

    f1, f2, f3, f4 = st.columns([1.4, 1, 1, 1])
    busca = f1.text_input("Busca (nome/telefone/imóvel)", placeholder="Ex: 119..., Tulipas")
    f_status = f2.multiselect("Status", STATUS_OPCOES, default=[])
    f_origem = f3.multiselect("Origem", ORIGENS, default=[])
    f_interesse = f4.multiselect("Interesse", INTERESSE, default=[])

    order = st.selectbox("Ordenar por", ["Mais recente", "Nome (A-Z)", "Status"], index=0)

    df = fetch_contatos()
    df_view = df.copy()

    if busca:
        b = busca.strip().lower()
        df_view = df_view[
            df_view["nome"].str.lower().str.contains(b, na=False) |
            df_view["telefone"].astype(str).str.contains(b, na=False) |
            df_view["imovel_interesse"].astype(str).str.lower().str.contains(b, na=False) |
            df_view["torre_unidade"].astype(str).str.lower().str.contains(b, na=False) |
            df_view["regiao_pref"].astype(str).str.lower().str.contains(b, na=False)
        ]
    if f_status:
        df_view = df_view[df_view["status"].isin(f_status)]
    if f_origem:
        df_view = df_view[df_view["origem"].isin(f_origem)]
    if f_interesse:
        df_view = df_view[df_view["interesse"].isin(f_interesse)]

    if order == "Nome (A-Z)":
        df_view = df_view.sort_values("nome", ascending=True)
    elif order == "Status":
        df_view = df_view.sort_values("status", ascending=True)
    else:
        df_view = df_view.sort_values("atualizado_em", ascending=False)

    st.caption(f"Mostrando {len(df_view)} de {len(df)} contatos")

    if len(df_view) == 0:
        st.info("Nenhum contato encontrado.")
    else:
        # ✅ Tabela e atalho WhatsApp na lista
        df_show = df_view[["id", "nome", "telefone", "status", "origem", "imovel_interesse", "proximo_retorno", "atualizado_em"]].copy()
        st.dataframe(df_show, use_container_width=True, hide_index=True)

        # ✅ Atalho WhatsApp (sem entrar no contato)
        st.markdown("### ⚡ Atalho WhatsApp (rápido)")
        quick_ids = df_show["id"].tolist()
        quick_sel = st.selectbox(
            "Escolher contato para WhatsApp rápido",
            options=quick_ids,
            format_func=lambda x: f"ID {x} — {df_show[df_show['id']==x]['nome'].values[0]}",
            key="quick_whats"
        )
        quick_contato = df[df["id"] == quick_sel].iloc[0].to_dict()
        quick_template = st.selectbox("Template rápido", list(TEMPLATES.keys()), index=0, key="quick_tpl")
        q_kind = TEMPLATES[quick_template]
        q_msg = template_message(q_kind, quick_contato)
        q_phone = normalize_phone(str(quick_contato["telefone"]))
        if q_phone:
            q_link = build_whatsapp_link(q_phone, q_msg)
            st.link_button("📲 Abrir WhatsApp (atalho)", q_link)
        else:
            st.warning("Telefone inválido nesse contato.")

        st.divider()

        # ✅ Gestão completa do contato
        ids = df_show["id"].tolist()
        sel_id = st.selectbox(
            "Selecionar contato (gestão completa)",
            options=ids,
            format_func=lambda x: f"ID {x} — {df_show[df_show['id']==x]['nome'].values[0]}",
            key="full_manage"
        )
        contato = df[df["id"] == sel_id].iloc[0].to_dict()

        st.divider()
        tab1, tab2, tab3 = st.tabs(["✏️ Editar + Agenda", "📲 WhatsApp (Completo)", "🧾 Histórico"])

        with tab1:
            current_dt = iso_to_dt(contato.get("proximo_retorno_dt"))
            default_date = current_dt.date() if current_dt else None
            default_time = current_dt.time().replace(second=0) if current_dt else time(9, 0)

            with st.form("form_edit"):
                enome = st.text_input("Nome", value=contato["nome"])
                etel = st.text_input("Telefone", value=str(contato["telefone"]))

                c1, c2, c3 = st.columns(3)
                estatus = c1.selectbox("Status", STATUS_OPCOES, index=STATUS_OPCOES.index(contato["status"]) if contato["status"] in STATUS_OPCOES else 0)
                eorigem = c2.selectbox("Origem", ORIGENS, index=ORIGENS.index(contato["origem"]) if contato["origem"] in ORIGENS else 0)
                einteresse = c3.selectbox("Interesse", INTERESSE, index=INTERESSE.index(contato["interesse"]) if contato["interesse"] in INTERESSE else 0)

                st.markdown("**📅 Agenda (próximo retorno)**")
                rr1, rr2 = st.columns(2)
                eret_date = rr1.date_input("Data do retorno", value=default_date)
                eret_time = rr2.time_input("Hora", value=default_time)

                eobs = st.text_area("Observações", value=str(contato.get("observacoes") or ""))

                b1, b2, b3, b4 = st.columns(4)
                marcar_amanha = b1.form_submit_button("⏩ Amanhã 09:00")
                marcar_2h = b2.form_submit_button("⏩ +2h")
                limpar_retorno = b3.form_submit_button("🧹 Limpar")
                salvar_edit = b4.form_submit_button("💾 Salvar")

            if marcar_amanha:
                retorno_iso = tomorrow_9am_iso()
                retorno_label = human_dt(retorno_iso)
                up = contato.copy()
                up["telefone"] = normalize_phone(str(contato["telefone"]))
                up["proximo_retorno_dt"] = retorno_iso
                up["proximo_retorno"] = retorno_label
                up["atualizado_em"] = now_str()
                update_contato(sel_id, up)
                add_log(sel_id, "Agenda", f"Retorno marcado para {retorno_label}.")
                st.success("Retorno marcado para amanhã 09:00 ✅")
                st.rerun()

            if marcar_2h:
                retorno_iso = add_hours_to_now(2)
                retorno_label = human_dt(retorno_iso)
                up = contato.copy()
                up["telefone"] = normalize_phone(str(contato["telefone"]))
                up["proximo_retorno_dt"] = retorno_iso
                up["proximo_retorno"] = retorno_label
                up["atualizado_em"] = now_str()
                update_contato(sel_id, up)
                add_log(sel_id, "Agenda", f"Retorno automático (+2h) marcado para {retorno_label}.")
                st.success("Retorno marcado para daqui 2h ✅")
                st.rerun()

            if limpar_retorno:
                up = contato.copy()
                up["telefone"] = normalize_phone(str(contato["telefone"]))
                up["proximo_retorno_dt"] = None
                up["proximo_retorno"] = ""
                up["atualizado_em"] = now_str()
                update_contato(sel_id, up)
                add_log(sel_id, "Agenda", "Retorno removido.")
                st.success("Retorno removido ✅")
                st.rerun()

            if salvar_edit:
                enome = (enome or "").strip()
                etel_n = normalize_phone(etel)
                if not enome:
                    st.error("Nome não pode ficar vazio.")
                elif not etel_n:
                    st.error("Telefone inválido.")
                else:
                    retorno_iso = dt_to_iso(eret_date, eret_time) if eret_date else None
                    retorno_label = human_dt(retorno_iso) if retorno_iso else ""

                    data_up = contato.copy()
                    data_up["nome"] = enome
                    data_up["telefone"] = etel_n
                    data_up["status"] = estatus
                    data_up["origem"] = eorigem
                    data_up["interesse"] = einteresse
                    data_up["proximo_retorno_dt"] = retorno_iso
                    data_up["proximo_retorno"] = retorno_label
                    data_up["observacoes"] = (eobs or "").strip()
                    data_up["atualizado_em"] = now_str()
                    try:
                        update_contato(sel_id, data_up)
                        add_log(sel_id, "Atualização", "Contato/agenda atualizados.")
                        st.success("Salvo! ✅")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("Esse telefone já existe em outro contato.")

        with tab2:
            st.caption("Envio com 1 clique + grava no histórico e já marca retorno/status.")

            tsel = st.selectbox("Template", list(TEMPLATES.keys()), index=0, key="tpl_full")
            kind = TEMPLATES[tsel]
            msg = template_message(kind, contato)
            msg_edit = st.text_area("Mensagem (edite se quiser)", value=msg, height=240)

            phone_digits = normalize_phone(str(contato["telefone"]))
            if not phone_digits:
                st.warning("Telefone inválido. Corrija no cadastro.")
            else:
                wa_link = build_whatsapp_link(phone_digits, msg_edit)

                cwa1, cwa2, cwa3, cwa4 = st.columns(4)

                # 1) Botão normal
                cwa1.link_button("📲 Abrir WhatsApp", wa_link)

                # 2) WhatsApp + retorno +2h
                if cwa2.button("📲 + retorno em 2h"):
                    retorno_iso = add_hours_to_now(2)
                    retorno_label = human_dt(retorno_iso)

                    up = contato.copy()
                    up["telefone"] = normalize_phone(str(contato["telefone"]))
                    up["proximo_retorno_dt"] = retorno_iso
                    up["proximo_retorno"] = retorno_label
                    up["atualizado_em"] = now_str()
                    update_contato(sel_id, up)

                    add_log(sel_id, "Mensagem", msg_edit)
                    add_log(sel_id, "Agenda", f"Retorno automático (+2h) marcado para {retorno_label}.")
                    st.success(f"✅ Retorno marcado para {retorno_label}. Agora clique em 'Abrir WhatsApp'.")
                    st.link_button("➡️ Abrir WhatsApp agora", wa_link)

                # 3) WhatsApp + retorno amanhã 09:00
                if cwa3.button("📲 + amanhã 09:00"):
                    retorno_iso = tomorrow_9am_iso()
                    retorno_label = human_dt(retorno_iso)

                    up = contato.copy()
                    up["telefone"] = normalize_phone(str(contato["telefone"]))
                    up["proximo_retorno_dt"] = retorno_iso
                    up["proximo_retorno"] = retorno_label
                    up["atualizado_em"] = now_str()
                    update_contato(sel_id, up)

                    add_log(sel_id, "Mensagem", msg_edit)
                    add_log(sel_id, "Agenda", f"Retorno marcado para {retorno_label}.")
                    st.success(f"✅ Retorno marcado para {retorno_label}. Agora clique em 'Abrir WhatsApp'.")
                    st.link_button("➡️ Abrir WhatsApp agora", wa_link)

                # 4) WhatsApp + status Em Atendimento
                if cwa4.button("📲 + Em Atendimento"):
                    up = contato.copy()
                    up["telefone"] = normalize_phone(str(contato["telefone"]))
                    up["status"] = "Em Atendimento"
                    up["atualizado_em"] = now_str()
                    update_contato(sel_id, up)

                    add_log(sel_id, "Mensagem", msg_edit)
                    add_log(sel_id, "Atualização", "Status -> Em Atendimento (WhatsApp).")
                    st.success("✅ Status atualizado. Agora clique em 'Abrir WhatsApp'.")
                    st.link_button("➡️ Abrir WhatsApp agora", wa_link)

        with tab3:
            logs = fetch_logs(sel_id)
            if len(logs) == 0:
                st.info("Sem histórico ainda.")
            else:
                st.dataframe(logs[["data_hora", "tipo", "mensagem"]], use_container_width=True, hide_index=True)

st.caption("✅ Completo: Agenda + WhatsApp + atalhos + logs automáticos (Bolsão).")