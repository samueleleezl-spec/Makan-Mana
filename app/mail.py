import os
import smtplib
from datetime import datetime
from email.message import EmailMessage

from flask import current_app


def send_mail(to, subject, body):
    """sends a real email thru gmail if MAIL_USERNAME and MAIL_PASSWORD are in
    instance/config.py. if theyre not there (tests, or teammates who dont
    have the password) it does the old fake email instead"""
    user = current_app.config.get("MAIL_USERNAME")
    password = current_app.config.get("MAIL_PASSWORD")

    if user and password:
        msg = EmailMessage()
        msg["From"] = user
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            # 465 = gmail's port where everything is encrypted from the start
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as smtp:
                smtp.login(user, password)
                smtp.send_message(msg)
            return
        except (smtplib.SMTPException, OSError) as e:
            # wrong password, no wifi etc. dont crash the whole sign up over
            # it, just save the fake email so the link isnt lost
            print(f"\n[real email failed: {e}] saving it as a fake one instead")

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
