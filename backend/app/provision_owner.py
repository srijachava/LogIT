"""Configure the owner workspace from a trusted server terminal."""
import argparse
from getpass import getpass

from .db import database, initialize, pool
from .detection import default_rules
from .security import password_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--existing-organization", type=int)
    args = parser.parse_args()
    initialize()
    try:
        with database() as conn:
            conn.execute("LOCK TABLE portal_settings IN EXCLUSIVE MODE")
            if conn.execute("SELECT 1 FROM portal_settings").fetchone():
                raise SystemExit("The owner workspace is already configured.")
            if args.existing_organization:
                org = args.existing_organization
                admins = conn.execute("SELECT email FROM users WHERE organization_id=%s AND role='admin' AND approved",(org,)).fetchall()
                if len(admins) != 1 or admins[0]["email"] == "demo@incidentiq.test":
                    raise SystemExit("Select an existing workspace with one personal administrator.")
            else:
                name = input("Your full name: ").strip()
                organization = input("Organization: ").strip()
                email = input("Administrator email: ").strip().lower()
                password = getpass("Administrator password: ")
                if not (2 <= len(name) <= 80 and 2 <= len(organization) <= 100 and
                        3 <= len(email) <= 254 and email.count("@") == 1 and
                        "." in email.split("@")[1] and not any(c.isspace() for c in email) and
                        8 <= len(password) <= 128 and password == getpass("Confirm password: ")):
                    raise SystemExit("Invalid details or passwords do not match.")
                org = conn.execute("INSERT INTO organizations(name) VALUES (%s) RETURNING id",(organization,)).fetchone()["id"]
                conn.execute("INSERT INTO users(organization_id,name,email,password_hash,role) VALUES (%s,%s,%s,%s,'admin')",(org,name,email,password_hash(password)))
                default_rules(conn,org)
            conn.execute("INSERT INTO portal_settings(organization_id) VALUES (%s)",(org,))
        print("Owner workspace configured. Public registrations require administrator approval.")
    finally:
        pool.close()


if __name__ == "__main__":
    main()
