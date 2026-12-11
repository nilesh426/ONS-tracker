import os
import smtplib
from email.message import EmailMessage
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from mysql.connector import IntegrityError
from datetime import date, datetime
from database import get_db_connection
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY",
    "local-development-key-change-before-deployment"
)


def get_reset_serializer():
    return URLSafeTimedSerializer(app.secret_key)


def send_reset_email(recipient, reset_url):
    mail_server = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    mail_port = int(os.environ.get("MAIL_PORT", "587"))
    mail_username = os.environ.get("MAIL_USERNAME")
    mail_password = os.environ.get("MAIL_PASSWORD")
    sender = os.environ.get("MAIL_DEFAULT_SENDER") or mail_username

    if not all([mail_username, mail_password, sender]):
        raise RuntimeError("Email settings are not configured.")

    message = EmailMessage()
    message["Subject"] = "Reset your Om Namah Shivay Jap Tracker password"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
    "We received a request to reset your Jap Tracker password.\n\n"
    "Open this link to choose a new password (valid for 15 minutes):\n\n"
    f"{reset_url}\n\n"
    "If you did not request this, you can ignore this email."
)

    with smtplib.SMTP(mail_server, mail_port, timeout=20) as server:
        server.starttls()
        server.login(mail_username, mail_password)
        server.send_message(message)

# Home page
@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email or not password:
            flash("Please fill all fields.")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("Password must contain at least 6 characters.")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            query = """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
            """

            cursor.execute(query, (name, email, hashed_password))
            connection.commit()

            flash("Registration successful! Please login.")
            return redirect(url_for("login"))

        except IntegrityError:
            flash("Email already registered. Please login.")

        finally:
            cursor.close()
            connection.close()

    return render_template("register.html")


# Login
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )
            user = cursor.fetchone()

        finally:
            cursor.close()
            connection.close()

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            return redirect(url_for("dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


# Forgot Password - request a secure reset link
@app.route("/forgot_password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()

        if not email:
            flash("Please enter your registered email address.")
            return redirect(url_for("forgot_password"))

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                "SELECT email FROM users WHERE email = %s",
                (email,)
            )
            user = cursor.fetchone()
        finally:
            cursor.close()
            connection.close()

        # Use the same response whether the email exists or not.
        if user:
            token = get_reset_serializer().dumps(email, salt="password-reset")
            reset_url = url_for("reset_password", token=token, _external=True)

            try:
                send_reset_email(email, reset_url)
            except Exception:
                app.logger.exception("Could not send password reset email.")
                flash("We could not send the reset email right now. Please try again later.")
                return redirect(url_for("forgot_password"))

        flash("If that email is registered, a password reset link has been sent. Please check your inbox.")
        return redirect(url_for("login"))

    return render_template("forgot_password.html")


# Reset Password - link expires after 15 minutes
@app.route("/reset_password/<token>", methods=["GET", "POST"])
def reset_password(token):

    try:
        email = get_reset_serializer().loads(
            token,
            salt="password-reset",
            max_age=900
        )
    except SignatureExpired:
        flash("This password reset link has expired. Please request a new one.")
        return redirect(url_for("forgot_password"))
    except BadSignature:
        flash("This password reset link is invalid. Please request a new one.")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(password) < 6:
            flash("Password must contain at least 6 characters.")
            return render_template("reset_password.html", token=token)

        if password != confirm_password:
            flash("Passwords do not match.")
            return render_template("reset_password.html", token=token)

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                "UPDATE users SET password = %s WHERE email = %s",
                (hashed_password, email)
            )
            connection.commit()

            if cursor.rowcount == 0:
                flash("Unable to reset password. Please request a new link.")
                return redirect(url_for("forgot_password"))
        finally:
            cursor.close()
            connection.close()

        flash("Your password has been reset successfully. Please login.")
        return redirect(url_for("login"))

    return render_template("reset_password.html", token=token)


# Dashboard
@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    today = date.today()
    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Today's Jap count
        cursor.execute("""
            SELECT COALESCE(SUM(jap_count), 0)
            FROM jap_records
            WHERE user_id = %s AND jap_date = %s
        """, (user_id, today))

        today_count = cursor.fetchone()[0]

        # Total lifetime Jap count
        cursor.execute("""
            SELECT COALESCE(SUM(jap_count), 0)
            FROM jap_records
            WHERE user_id = %s
        """, (user_id,))

        total_count = cursor.fetchone()[0]

    finally:
        cursor.close()
        connection.close()

    return render_template(
        "dashboard.html",
        name=session["user_name"],
        today_count=today_count,
        total_count=total_count,
        today=today
    )




# Edit Today's Jap Count
@app.route("/edit_today_jap", methods=["POST"])
def edit_today_jap():

    if "user_id" not in session:
        return redirect(url_for("login"))

    try:
        jap_count = int(request.form["jap_count"])

        if jap_count <= 0:
            flash("Please enter a count greater than zero.")
            return redirect(url_for("dashboard"))

    except (ValueError, TypeError, KeyError):
        flash("Please enter a valid Jap count.")
        return redirect(url_for("dashboard"))

    today = date.today()

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE jap_records
            SET jap_count = %s
            WHERE user_id = %s AND jap_date = %s
        """, (jap_count, session["user_id"], today))

        if cursor.rowcount > 0:
            connection.commit()
            flash("Today's Jap count updated successfully!")
        else:
            flash("No Jap record found for today. Please save a count first.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("dashboard"))


# Edit a Jap History Record
@app.route("/edit_jap", methods=["POST"])
def edit_jap():

    if "user_id" not in session:
        return redirect(url_for("login"))

    try:
        jap_count = int(request.form["jap_count"])
        selected_date = datetime.strptime(
            request.form["selected_date"], "%Y-%m-%d"
        ).date()

        if jap_count <= 0:
            flash("Please enter a count greater than zero.")
            return redirect(url_for("history", date=selected_date))

    except (ValueError, TypeError, KeyError):
        flash("Please enter valid record details.")
        return redirect(url_for("history"))

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE jap_records
            SET jap_count = %s
            WHERE user_id = %s AND jap_date = %s
        """, (jap_count, session["user_id"], selected_date))

        if cursor.rowcount > 0:
            connection.commit()
            flash("Jap record updated successfully!")
        else:
            flash("No record found for the selected date.")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("history", date=selected_date))



# Save or update daily Jap count
@app.route("/save_jap", methods=["POST"])
def save_jap():

    if "user_id" not in session:
        return redirect(url_for("login"))

    try:
        jap_count = int(request.form["jap_count"])

        if jap_count <= 0:
            flash("Please enter a count greater than zero.")
            return redirect(url_for("dashboard"))

    except (ValueError, TypeError):
        flash("Please enter a valid Jap count.")
        return redirect(url_for("dashboard"))

    today = date.today()
    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO jap_records (user_id, jap_date, jap_count)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE jap_count = jap_count +%s
        """, (user_id, today, jap_count, jap_count))

        connection.commit()
        flash("Today's Jap count saved successfully!")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("dashboard"))


# Date-wise Jap history
@app.route("/history", methods=["GET"])
def history():

    if "user_id" not in session:
        return redirect(url_for("login"))

    selected_date = request.args.get("date", date.today().isoformat())

    try:
        selected_date = datetime.strptime(
            selected_date, "%Y-%m-%d"
        ).date()

    except ValueError:
        flash("Invalid date selected.")
        return redirect(url_for("history"))

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT jap_count
            FROM jap_records
            WHERE user_id = %s AND jap_date = %s
        """, (session["user_id"], selected_date))

        result = cursor.fetchone()

    finally:
        cursor.close()
        connection.close()

    jap_count = result[0] if result else 0

    return render_template(
        "history.html",
        selected_date=selected_date,
        jap_count=jap_count,
        record_found=result is not None
    )


# Logout
@app.route("/logout")
def logout():

    session.clear()
    flash("You have been logged out.")

    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
