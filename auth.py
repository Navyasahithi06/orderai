
import streamlit as st
import sqlite3
import hashlib
import secrets
import re
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "auth.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_connection():
    return sqlite3.connect(DB_PATH)


def init_auth_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        310000
    ).hex()

    return password_hash, salt


def register_user(full_name, email, username, password):
    full_name = full_name.strip()
    email = email.strip().lower()
    username = username.strip()

    if not all([full_name, email, username, password]):
        return False, "Please fill in all fields."

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return False, "Enter a valid email address."

    if len(username) < 3:
        return False, "Username must contain at least 3 characters."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    if not re.search(r"[A-Z]", password) or not re.search(r"[a-z]", password) or not re.search(r"\d", password):
        return False, "Password must include uppercase, lowercase and a number."

    password_hash, salt = hash_password(password)

    try:
        with get_connection() as conn:
            conn.execute("""
                INSERT INTO users
                (full_name, email, username, password_hash, salt)
                VALUES (?, ?, ?, ?, ?)
            """, (full_name, email, username, password_hash, salt))

        return True, "Account created successfully. Please log in."

    except sqlite3.IntegrityError:
        return False, "Email or username already exists. Please use another."


def login_user(username, password):
    username = username.strip()

    with get_connection() as conn:
        user = conn.execute("""
            SELECT id, full_name, email, username, password_hash, salt
            FROM users
            WHERE username = ? OR email = ?
        """, (username, username)).fetchone()

    if not user:
        return False

    entered_hash, _ = hash_password(password, user[5])

    if secrets.compare_digest(entered_hash, user[4]):
        st.session_state.auth_user = {
            "id": user[0],
            "full_name": user[1],
            "email": user[2],
            "username": user[3]
        }
        st.session_state.authenticated = True
        return True

    return False


def logout():
    st.session_state.authenticated = False
    st.session_state.auth_user = None
    st.rerun()


def render_auth():
    init_auth_db()

    if st.session_state.get("authenticated", False):
        return True

    st.markdown("""
    <style>
    .stApp {
        background: linear-gradient(135deg, #f8fafc, #eaf4f4);
    }
    .auth-title {
        text-align: center;
        color: #0b1f44;
        font-size: 34px;
        font-weight: 800;
        margin-bottom: 4px;
    }
    .auth-subtitle {
        text-align: center;
        color: #64748b;
        margin-bottom: 25px;
    }
    </style>
    """, unsafe_allow_html=True)

    left, center, right = st.columns([1, 1.4, 1])

    with center:
        st.markdown("<div class='auth-title'>📦 OrderGenius AI</div>", unsafe_allow_html=True)
        st.markdown(
            "<div class='auth-subtitle'>Intelligent B2B Order Intake Assistant</div>",
            unsafe_allow_html=True
        )

        mode = st.radio(
            "Choose account action",
            ["Login", "Create Account"],
            horizontal=True,
            label_visibility="collapsed"
        )

        if mode == "Login":
            st.subheader("Welcome back")
            st.caption("Sign in to manage your business orders.")

            with st.form("login_form"):
                username = st.text_input("Email or Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button(
                    "Login",
                    type="primary",
                    use_container_width=True
                )

            if submitted:
                if not username.strip() or not password:
                    st.error("Please enter your username/email and password.")
                elif login_user(username, password):
                    st.success("Login successful!")
                    st.rerun()
                else:
                    st.error("Invalid username/email or password.")

        else:
            st.subheader("Create your account")
            st.caption("Register to start managing your orders.")

            with st.form("signup_form"):
                full_name = st.text_input("Full Name")
                email = st.text_input("Email Address")
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                confirm_password = st.text_input(
                    "Confirm Password",
                    type="password"
                )

                submitted = st.form_submit_button(
                    "Create Account",
                    type="primary",
                    use_container_width=True
                )

            if submitted:
                if password != confirm_password:
                    st.error("Passwords do not match.")
                else:
                    success, message = register_user(
                        full_name, email, username, password
                    )

                    if success:
                        st.success(message)
                        st.info("Select Login above to sign in.")
                    else:
                        st.error(message)

    return False
