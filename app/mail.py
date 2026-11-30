import os

from flask import current_app


def send_mail(to, subject, body):
    """no real email yet. gmail smtp needs an app password and thats a whole
    day of pain, so for now every email just turns into a txt file in
    logs/mail and gets printed in the terminal so u can copy the link.
    when we do real email, only this function has to change"""
    folder = current_app.config["MAIL_DIR"]
    os.makedirs(folder, exist_ok=True)

    # numbered so the newest one is always at the bottom.
    # not putting the email in the file name bc ppl can type weird stuff
    # like ../ in there and write files wherever they want
    number = len(os.listdir(folder)) + 1
    path = os.path.join(folder, f"{number:03d}.txt")

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"To: {to}\nSubject: {subject}\n\n{body}\n")

    print(f"\n[fake email to {to}] {subject}\n{body}\n")
