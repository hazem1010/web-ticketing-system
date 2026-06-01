import streamlit as st
import sqlite3
import hashlib
import pandas as pd
from datetime import datetime

# --- DATABASE SETUP & UTILITIES ---
def get_db_connection():
    return sqlite3.connect('tickets.db', check_same_thread=False)

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT NOT NULL,
            description TEXT,
            category TEXT,
            priority TEXT,
            status TEXT,
            created_at TEXT,
            assigned_to INTEGER,
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(assigned_to) REFERENCES users(id)
        )
    ''')
    c.execute("SELECT * FROM users WHERE username = 'admin'")
    if not c.fetchone():
        admin_pass = hashlib.sha256('admin123'.encode()).hexdigest()
        c.execute("INSERT INTO users (username, password, role) VALUES ('admin', ?, 'admin')", (admin_pass,))
    c.execute("SELECT * FROM users WHERE username = 'user1'")
    if not c.fetchone():
        user_pass = hashlib.sha256('user123'.encode()).hexdigest()
        c.execute("INSERT INTO users (username, password, role) VALUES ('user1', ?, 'user')", (user_pass,))
    conn.commit()
    conn.close()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def check_login(username, password):
    conn = get_db_connection()
    c = conn.cursor()
    hashed = hash_password(password)
    c.execute("SELECT id, username, role FROM users WHERE username = ? AND password = ?", (username, hashed))
    user = c.fetchone()
    conn.close()
    return user

def create_user(username, password, role):
    conn = get_db_connection()
    c = conn.cursor()
    hashed = hash_password(password)
    try:
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (username, hashed, role))
        conn.commit()
        success = True
    except sqlite3.IntegrityError:
        success = False
    conn.close()
    return success

def get_all_users():
    conn = get_db_connection()
    df = pd.read_sql_query("SELECT id, username, role FROM users", conn)
    conn.close()
    return df

def analyze_and_route(title, description):
    combined_text = (title + " " + description).lower()
    priority = "Low"
    critical_keywords = ["down", "broken", "critical", "crash", "error 500", "urgent", "security", "breach"]
    medium_keywords = ["slow", "bug", "not working", "fail", "glitch"]
    if any(k in combined_text for k in critical_keywords):
        priority = "High"
    elif any(k in combined_text for k in medium_keywords):
        priority = "Medium"
    category = "Other"
    if any(k in combined_text for k in ["password", "login", "account", "user", "access"]):
        category = "Account"
    elif any(k in combined_text for k in ["wifi", "network", "internet", "server", "dns", "router"]):
        category = "Network"
    elif any(k in combined_text for k in ["software", "app", "crash", "bug", "code"]):
        category = "Software"
    elif any(k in combined_text for k in ["hardware", "printer", "laptop", "mouse", "keyboard", "monitor"]):
        category = "Hardware"
    return priority, category

def trigger_webhook_notification(ticket_id, action, details):
    payload = {
        "ticket_id": ticket_id,
        "action": action,
        "details": details,
        "timestamp": str(datetime.now())
    }
    return payload

st.set_page_config(page_title="Support Ticketing System", layout="wide")
init_db()

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = None
    st.session_state.role = None
    st.session_state.user_id = None

st.title("\u20ab TicketFlow Support Center")

if not st.session_state.logged_in:
    st.sidebar.subheader("Account Login")
    login_username = st.sidebar.text_input("Username")
    login_password = st.sidebar.text_input("Password", type="password")
    if st.sidebar.button("Log In"):
        user = check_login(login_username, login_password)
        if user:
            st.session_state.logged_in = True
            st.session_state.user_id = user[0]
            st.session_state.username = user[1]
            st.session_state.role = user[2]
            st.rerun()
        else:
            st.sidebar.error("Invalid credentials.")
    st.info("Please log in using the sidebar panel.")
else:
    st.sidebar.write(f"Logged in as: **{st.session_state.username}**")
    if st.sidebar.button("Log Out"):
        st.session_state.logged_in = False
        st.session_state.username = None
        st.session_state.role = None
        st.session_state.user_id = None
        st.rerun()

    if st.session_state.role == 'admin':
        menu = ["Analytics & Reports", "Manage All Tickets", "User Management"]
        choice = st.sidebar.selectbox("Navigate Menu", menu)

        if choice == "Analytics & Reports":
            st.header("System Overview & Ticket Analytics")
            conn = get_db_connection()
            df_tickets = pd.read_sql_query("""
                SELECT t.id, t.title, t.category, t.priority, t.status, t.created_at,
                       u.username as submitted_by, a.username as assigned_to
                FROM tickets t
                LEFT JOIN users u ON t.user_id = u.id
                LEFT JOIN users a ON t.assigned_to = a.id
            """, conn)
            conn.close()
            if df_tickets.empty:
                st.info("No tickets registered yet.")
            else:
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Total Received", len(df_tickets))
                col2.metric("Open Tickets", len(df_tickets[df_tickets['status'] == 'Open']))
                col3.metric("In Progress", len(df_tickets[df_tickets['status'] == 'In Progress']))
                col4.metric("Resolved", len(df_tickets[df_tickets['status'] == 'Resolved']))
                st.markdown("### Performance Indicators")
                chart_col1, chart_col2 = st.columns(2)
                with chart_col1:
                    st.write("**Tickets by Status**")
                    st.bar_chart(df_tickets['status'].value_counts())
                with chart_col2:
                    st.write("**Tickets by Priority Level**")
                    st.bar_chart(df_tickets['priority'].value_counts())
                st.write("**Recent Activities**")
                st.dataframe(df_tickets.tail(10), use_container_width=True)

        elif choice == "Manage All Tickets":
            st.header("Admin Escalation & Routing Console")
            conn = get_db_connection()
            df_tickets = pd.read_sql_query("""
                SELECT t.id, t.title, t.description, t.category, t.priority, t.status, t.created_at,
                       u.username as submitted_by, t.assigned_to
                FROM tickets t
                LEFT JOIN users u ON t.user_id = u.id
            """, conn)
            users_df = get_all_users()
            conn.close()
            if df_tickets.empty:
                st.info("No tickets found.")
            else:
                st.dataframe(df_tickets, use_container_width=True)
                st.subheader("Edit Ticket")
                ticket_ids = df_tickets['id'].tolist()
                selected_id = st.selectbox("Select Ticket ID", ticket_ids)
                selected_ticket = df_tickets[df_tickets['id'] == selected_id].iloc[0]
                col1, col2 = st.columns(2)
                with col1:
                    status_options = ["Open", "In Progress", "Resolved"]
                    current_status = selected_ticket['status'] if selected_ticket['status'] in status_options else "Open"
                    new_status = st.selectbox("Status", status_options, index=status_options.index(current_status))
                    cat_options = ["Account", "Network", "Software", "Hardware", "Other"]
                    current_cat = selected_ticket['category'] if selected_ticket['category'] in cat_options else "Other"
                    new_category = st.selectbox("Category", cat_options, index=cat_options.index(current_cat))
                with col2:
                    pri_options = ["Low", "Medium", "High"]
                    current_pri = selected_ticket['priority'] if selected_ticket['priority'] in pri_options else "Low"
                    new_priority = st.selectbox("Priority", pri_options, index=pri_options.index(current_pri))
                    user_list = users_df['username'].tolist()
                    current_assigned_idx = 0
                    if selected_ticket['assigned_to'] and not pd.isna(selected_ticket['assigned_to']):
                        assigned_user_row = users_df[users_df['id'] == int(selected_ticket['assigned_to'])]
                        if not assigned_user_row.empty:
                            current_assigned_idx = user_list.index(assigned_user_row.iloc[0]['username'])
                    assigned_username = st.selectbox("Assignee", user_list, index=current_assigned_idx)
                    assigned_user_id = int(users_df[users_df['username'] == assigned_username].iloc[0]['id'])
                if st.button("Update Ticket"):
                    conn = get_db_connection()
                    c = conn.cursor()
                    c.execute("UPDATE tickets SET status=?, category=?, priority=?, assigned_to=? WHERE id=?",
                              (new_status, new_category, new_priority, assigned_user_id, selected_id))
                    conn.commit()
                    conn.close()
                    webhook_log = trigger_webhook_notification(selected_id, "UPDATE", f"Assigned to {assigned_username}.")
                    st.success(f"Ticket #{selected_id} updated!")
                    st.json({"Webhook Simulation": webhook_log})
                    st.rerun()

        elif choice == "User Management":
            st.header("Account Administration")
            with st.form("create_user_form"):
                new_username = st.text_input("Username")
                new_password = st.text_input("Password", type="password")
                new_role = st.selectbox("Role", ["user", "admin"])
                if st.form_submit_button("Register"):
                    if new_username and new_password:
                        if create_user(new_username, new_password, new_role):
                            st.success(f"User '{new_username}' registered.")
                        else:
                            st.error("Username already taken.")
                    else:
                        st.error("All fields required.")

    elif st.session_state.role == 'user':
        menu = ["File Support Ticket", "My Ticket Statuses"]
        choice = st.sidebar.selectbox("Menu", menu)

        if choice == "File Support Ticket":
            st.header("File a Support Request")
            with st.form("ticket_submission"):
                title = st.text_input("Subject / Title")
                description = st.text_area("Problem Description")
                if st.form_submit_button("Submit Ticket"):
                    if title and description:
                        auto_priority, auto_category = analyze_and_route(title, description)
                        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        conn = get_db_connection()
                        c = conn.cursor()
                        c.execute("INSERT INTO tickets (user_id, title, description, category, priority, status, created_at) VALUES (?, ?, ?, ?, ?, 'Open', ?)",
                                  (st.session_state.user_id, title, description, auto_category, auto_priority, created_at))
                        new_id = c.lastrowid
                        conn.commit()
                        conn.close()
                        st.success(f"Ticket #{new_id} submitted!")
                        webhook_log = trigger_webhook_notification(new_id, "CREATED", f"Issue: {title}.")
                        st.json({"Webhook Simulation": webhook_log})
                    else:
                        st.error("Title and description required.")

        elif choice == "My Ticket Statuses":
            st.header("My Tickets")
            conn = get_db_connection()
            df_user_tickets = pd.read_sql_query("""
                SELECT t.id, t.title, t.description, t.category, t.priority, t.status, t.created_at,
                       a.username as assigned_to
                FROM tickets t
                LEFT JOIN users a ON t.assigned_to = a.id
                WHERE t.user_id = ?
            """, conn, params=(st.session_state.user_id,))
            conn.close()
            if df_user_tickets.empty:
                st.info("No tickets submitted yet.")
            else:
                st.dataframe(df_user_tickets, use_container_width=True)
