import os
from flask import Flask, render_template, request, session, redirect
from Db import db
from EloEngine import get_global_rating, record_vote, difference_in_rating
from kieys import SECRET_KEY

app = Flask(__name__, template_folder=".")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["DATABASE"] = os.path.join(app.root_path, "Db", "makanmana.sqlite")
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
        last_winner=session.get("last_winner"),
        gain=session.get("gain"),
        last_loser=session.get("last_loser"),
        loss=session.get("loss"),
        winner_before=session.get("winner_before"),
        winner_after=session.get("winner_after"),
        loser_before=session.get("loser_before"),
        loser_after=session.get("loser_after"),
    )


# Records the vote, then picks a new pair
@app.route("/vote", methods=["POST"])
def vote():
    a, b = session["pair"]

    if "restaurant_a" in request.form:
        winner, loser = a, b
    else:
        winner, loser = b, a

    winner_before = get_global_rating(winner)
    loser_before = get_global_rating(loser)
    record_vote("Ali", winner, loser)
    winner_after = get_global_rating(winner)
    loser_after = get_global_rating(loser)

    session["last_winner"] = winner
    session["gain"] = difference_in_rating(winner_after, winner_before)
    session["last_loser"] = loser
    session["loss"] = difference_in_rating(loser_after, loser_before)
    session["winner_before"] = winner_before
    session["winner_after"] = winner_after
    session["loser_before"] = loser_before
    session["loser_after"] = loser_after
    
    new_pair()
    return redirect("/")


if __name__ == "__main__":
    app.run(debug=True)
