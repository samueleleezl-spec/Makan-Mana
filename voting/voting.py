import os
from flask import Flask, render_template, request, session, redirect
import db
from EloEngine import get_global_rating, record_vote

app = Flask(__name__, template_folder=".")
app.config["SECRET_KEY"] = "jupiter2011"
app.config["DATABASE"] = os.path.join(app.root_path, "makanmana.sqlite")
db.init_app(app)    


# Pair Choosing
def new_pair():
    rows = db.get_db().execute(
        "SELECT name FROM restaurant ORDER BY RANDOM() LIMIT 2"
    ).fetchall()
    session["pair"] = [rows[0]["name"], rows[1]["name"]]

# Shows the saved pair and their ratings
@app.route("/")
def display():
    if "pair" not in session:
        new_pair()
    a, b = session["pair"]
    return render_template(
        "voting.html",
        a=a,
        b=b,
        rating_a=get_global_rating(a),
        rating_b=get_global_rating(b),
    )


# Records the vote, then picks a new pair
@app.route("/vote", methods=["POST"])
def vote():
    a, b = session["pair"]

    if "restaurant_a" in request.form:
        winner, loser = a, b
    else:
        winner, loser = b, a

    record_vote("Ali", winner, loser)
    new_pair()
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)
