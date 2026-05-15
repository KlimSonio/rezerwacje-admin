from datetime import datetime, date, timedelta
import pandas as pd
from sqlalchemy import create_engine, text
import streamlit as st
from streamlit_calendar import calendar

try:
    db_url = st.secrets["connections"]["supabase_db"]["url"]
    ADMIN_USERS = st.secrets["admin_passwords"]
except KeyError:
    st.error("Błąd konfiguracji w secrets.toml!")
    st.stop()

engine = create_engine(db_url)

def usun_rezerwacje(rezerwacja_id):
    query = "DELETE FROM rezerwacje WHERE id = :id"
    with engine.begin() as connection:
        connection.execute(text(query), {"id": rezerwacja_id})

def usun_blokady_z_calego_dnia(data_str):
    query = "DELETE FROM rezerwacje WHERE data = :data AND imie_nazwisko = '🔒 BLOKADA TERMINU'"
    with engine.begin() as connection:
        connection.execute(text(query), {"data": data_str})

def zapisz_rezerwacje(data_str, g_start, g_koniec, realizator, imie, email, uwagi):
    query = """
        INSERT INTO rezerwacje (data, godzina, godzina_konca, realizator, imie_nazwisko, email, uwagi)
        VALUES (:data, :godzina, :godzina_konca, :realizator, :imie, :email, :uwagi)
    """
    with engine.begin() as connection:
        connection.execute(text(query), {
            "data": data_str, "godzina": g_start, "godzina_konca": g_koniec,
            "realizator": realizator, "imie": imie, "email": email, "uwagi": uwagi
        })

def zablokuj_caly_dzien(data_str, powod):
    with engine.begin() as connection:
        query = """
            INSERT INTO rezerwacje (data, godzina, godzina_konca, realizator, imie_nazwisko, email, uwagi)
            VALUES (:data, '08:00', '23:59', 'Wszyscy', '🔒 BLOKADA TERMINU', 'admin@studio.pl', :uwagi)
        """
        connection.execute(text(query), {"data": data_str, "uwagi": powod})

# --- CONFIG STRONY ---
st.set_page_config(page_title="Panel Admina", page_icon="🛠️", layout="wide")

if "zalogowany" not in st.session_state:
    st.session_state.zalogowany = False
if "aktywny_admin" not in st.session_state:
    st.session_state.aktywny_admin = None

# --- LOGOWANIE ---
if not st.session_state.zalogowany:
    st.title("🔐 Panel Administratora - Logowanie")
    with st.form(key="login_form"):
        wpisane_haslo = st.text_input("Hasło:", type="password", autocomplete="current-password")
        if st.form_submit_button("Zaloguj się"):
            zaleziony_user = None
            for user, password in ADMIN_USERS.items():
                if wpisane_haslo == password:
                    zaleziony_user = user
                    break
            if zaleziony_user:
                st.session_state.zalogowany = True
                st.session_state.aktywny_admin = zaleziony_user
                st.rerun()
            else:
                st.error("❌ Niepoprawne hasło.")
else:
    # --- SIDEBAR ---
    with st.sidebar:
        st.markdown(f"👤 Zalogowany jako: **{st.session_state.aktywny_admin}**")
        st.header("➕ Szybkie akcje")
        side_tab1, side_tab2 = st.tabs(["🎙️ Ręczna rezerwacja", "🔒 Blokada dnia"])
        
        with side_tab1:
            with st.form(key="manual_booking_form", clear_on_submit=True):
                m_realizator = st.selectbox("Dla realizatora:", ["Maciek", "Tomek"])
                m_data = st.date_input("Data:", min_value=date.today(), value=date.today())
                
                # Dynamiczna siatka godzin w zależności od wybranego realizatora przy wpisie ręcznym
                m_godz_lista = []
                s_h = "08:00" if m_realizator == "Maciek" else "16:00"
                e_h = "15:30" if m_realizator == "Maciek" else "23:00"
                s_curr = datetime.strptime(s_h, "%H:%M")
                while s_curr <= datetime.strptime(e_h, "%H:%M"):
                    m_godz_lista.append(s_curr.strftime("%H:%M"))
                    s_curr += timedelta(minutes=30)
                
                m_start = st.selectbox("Godzina startu:", m_godz_lista)
                m_dlugosc = st.selectbox("Czas trwania:", ["1 godzina", "2 godziny", "3 godziny"])
                m_imie = st.text_input("Projekt / Imię:")
                m_uwagi = st.text_area("Uwagi:")
                
                if st.form_submit_button("Zapisz w grafiku"):
                    h_int = int(m_dlugosc.split()[0])
                    dt_s = datetime.strptime(m_start, "%H:%M")
                    dt_k_buf = dt_s + timedelta(hours=h_int, minutes=30)
                    g_koniec_str = dt_k_buf.strftime("%H:%M") if dt_k_buf <= datetime.strptime("23:30", "%H:%M") else "23:59"
                    
                    notka_admina = f"{m_uwagi}\n[Dodane przez: {st.session_state.aktywny_admin}]" if m_uwagi else f"[Dodane przez: {st.session_state.aktywny_admin}]"
                    zapisz_rezerwacje(m_data.strftime("%Y-%m-%d"), m_start, g_koniec_str, m_realizator, m_imie, "kontakt-manualny@studio.pl", notka_admina)
                    st.toast("Dodano rezerwację!")
                    st.rerun()
                        
        with side_tab2:
            with st.form(key="lock_day_form", clear_on_submit=True):
                lock_data = st.date_input("Dzień:", min_value=date.today(), value=date.today())
                lock_reason = st.text_input("Powód:", value="Urlop / Wolne")
                if st.form_submit_button("🔒 Zablokuj dzień", type="primary"):
                    notka_blokady = f"{lock_reason} [Zablokował: {st.session_state.aktywny_admin}]"
                    zablokuj_caly_dzien(lock_data.strftime("%Y-%m-%d"), notka_blokady)
                    st.toast("Zablokowano dzień!")
                    st.rerun()
        
        st.markdown("---")
        if st.button("🔒 Wyloguj", use_container_width=True):
            st.session_state.zalogowany = False
            st.session_state.aktywny_admin = None
            st.rerun()

    # --- GŁÓWNA SEKCJA ADMINA ---
    st.title("🛠️ Kalendarz Rezerwacji Studia")
    
    # Mała legenda kolorów na górze panelu
    st.markdown("**Legenda kolorów:** 🟦 Maciek (08:00-16:00) | 🟪 Tomek (16:00-24:00) | 🟥 Całkowita Blokada Studia")
    st.markdown("---")

    try:
        df_admin = pd.read_sql_query(text("SELECT id, data, godzina, godzina_konca, realizator, imie_nazwisko, email, uwagi FROM rezerwacje"), con=engine)
    except Exception:
        df_admin = pd.DataFrame()

    calendar_events = []
    if not df_admin.empty:
        for index, row in df_admin.iterrows():
            czysta_data_str = row['data'].strftime("%Y-%m-%d") if isinstance(row['data'], (date, datetime)) else str(row['data'])
            start_time = f"{czysta_data_str}T{row['godzina']}:00"
            end_time = f"{czysta_data_str}T{row['godzina_konca']}:00"
            
            is_lock = "BLOKADA" in str(row['imie_nazwisko'])
            
            # Przypisywanie kolorów w zależności od realizatora
            if is_lock:
                color = "#ea4335" # Czerwony dla blokad
            elif row['realizator'] == "Tomek":
                color = "#8e44ad" # Fioletowy dla Tomka
            else:
                color = "#2d7ff9" # Błękitny dla Maćka
            
            try:
                dt_k_czysty = datetime.strptime(row['godzina_konca'], "%H:%M") - timedelta(minutes=30)
                pokaz_koniec = dt_k_czysty.strftime("%H:%M")
            except:
                pokaz_koniec = row['godzina_konca']

            calendar_events.append({
                "id": str(row['id']),
                "title": f"[{row['realizator']}] {row['imie_nazwisko']} ({row['godzina']}-{pokaz_koniec})",
                "start": start_time,
                "end": end_time,
                "backgroundColor": color,
                "borderColor": color,
                "extendedProps": {
                    "realizator": row['realizator'],
                    "email": row['email'],
                    "uwagi": row['uwagi'] if row['uwagi'] else "Brak uwag",
                    "czysta_godzina": row['godzina'],
                    "pokaz_koniec": pokaz_koniec,
                    "godzina_konca_bufor": row['godzina_konca'],
                    "czysta_data": czysta_data_str,
                    "is_lock": is_lock
                }
            })

    calendar_options = {
        "editable": False,
        "selectable": True,
        "headerToolbar": {"left": "prev,next today", "center": "title", "right": "dayGridMonth,timeGridWeek,timeGridDay"},
        "initialView": "timeGridWeek",
        "locale": "pl",
        "slotMinTime": "08:00:00",
        "slotMaxTime": "24:00:00",    # Wydłużone do północy dla zmiany Tomka
        "firstDay": 1,
        "slotDuration": "00:30:00"
    }

    col_cal, col_details = st.columns([3, 1], gap="large")

    with col_cal:
        state = calendar(events=calendar_events, options=calendar_options, key="studio_calendar")

    with col_details:
        st.subheader("📋 Szczegóły wpisu")
        if state.get("eventClick"):
            clicked_event = state["eventClick"]["event"]
            props = clicked_event.get("extendedProps", {})
            event_id = clicked_event.get("id")
            wybrana_data_blokady = props.get('czysta_data')
            
            with st.container(border=True):
                if props.get('is_lock'):
                    st.markdown("### 🔒 Blokada Dnia")
                    st.markdown(f"📅 **Data:** {wybrana_data_blokady}")
                    st.markdown(f"💬 **Powód:** *{props.get('uwagi')}*")
                    st.markdown("---")
                    if st.button("💥 ODBLOKUJ DZIEŃ", type="primary", use_container_width=True):
                        usun_blokady_z_calego_dnia(wybrana_data_blokady)
                        st.toast("Dzień odblokowany!")
                        st.rerun()
                else:
                    st.markdown(f"### 🎙️ {props.get('realizator')} - {clicked_event.get('title').split('] ')[1].split(' (')[0]}")
                    st.markdown(f"👤 **Realizator:** `{props.get('realizator')}`")
                    st.markdown(f"📅 **Data:** {props.get('czysta_data')}")
                    st.markdown(f"⏰ **Czas sesji:** {props.get('czysta_godzina')} - {props.get('pokaz_koniec')}")
                    st.markdown(f"⏳ **Z buforem:** do {props.get('godzina_konca_bufor')}")
                    st.markdown(f"✉️ **Email:** {props.get('email')}")
                    st.markdown(f"💬 **Uwagi:** *{props.get('uwagi')}*")
                    st.markdown("---")
                    if st.button("❌ Anuluj rezerwację", type="primary", use_container_width=True):
                        usun_rezerwacje(event_id)
                        st.toast("Usunięto!")
                        st.rerun()
        else:
            st.info("Wybierz pozycję z kalendarza.")