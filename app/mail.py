import os
from datetime import datetime

from flask import current_app


def send_mail(to, subject, body):
    """no real email yet. gmail smtp needs an app password and thats a whole
    day of pain, so for now every email just turns into a txt file in
    logs/mail and gets printed in the terminal so u can copy the link.
    when we do real email, only this function has to change"""
    folder = current_app.config["MAIL_DIR"]
    os.makedirs(folder, exist_ok=True)

    # named by the exact time so the newest one is always at the bottom.
    # was numbering them by counting files before but if u deleted one in
    # the middle the next email overwrote the last one lol
    # not putting the email in the file name bc ppl can type weird stuff
    # like ../ in there and write files wherever they want
    name = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".txt"
    path = os.path.join(folder, name)

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"To: {to}\nSubject: {subject}\n\n{body}\n")

    print(f"\n[fake email to {to}] {subject}\n{body}\n")
