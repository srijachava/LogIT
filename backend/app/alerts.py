import os


def notify(conn, iid, kind):
    for channel,setting in (("email","SMTP_HOST"),("slack","SLACK_WEBHOOK_URL")):
        if os.getenv(setting):
            conn.execute("""INSERT INTO alerts(incident_id,kind,channel) VALUES (%s,%s,%s)
                ON CONFLICT DO NOTHING""",(iid,kind,channel))
