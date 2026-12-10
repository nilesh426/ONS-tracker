import os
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
