"""Daily job for GitHub Actions."""
import app_db
import agents

book = agents.sheet()
if book is None:
    raise SystemExit("Add GOOGLE_CREDENTIALS and SHEET_ID secrets.")
app_db.create()
agents.pull(book)
_, text, _, sent = agents.run_team()
agents.push(book)
if not sent:
    raise SystemExit("Email not sent: add EMAIL_ADDRESS and EMAIL_APP_PASSWORD.")
print("Log written and email sent.")
