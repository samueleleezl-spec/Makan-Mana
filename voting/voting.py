import os
from flask import Flask, render_template, request, session, redirect
import db

app = Flask(__name__, template_folder=".")
app.config["SECRET_KEY"] = "dev"
app.config["DATABASE"] = os.path.join(app.root_path, "makanmana.sqlite")
db.init_app(app)


# Pair Choosing
def new_pair():
    rows = db.get_db().execute(
        "SELECT name FROM restaurant ORDER BY RANDOM() LIMIT 2"
    ).fetchall()
    session["pair"] = [rows[0]["name"], rows[1]["name"]]

# Saves the pair between refreshes
@app.route("/")
def display():
    if "pair" not in session:
        new_pair()
    a, b = session["pair"]
    return render_template("voting.html", a=a, b=b)

# Choice
@app.route("/vote", methods=["POST"])
def vote():
    if "restaurant_a" in request.form:
        choice = request.form["restaurant_a"]
    else:
        choice = request.form["restaurant_b"]
    print(f"Vote for {choice} received!")

    new_pair()
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)
