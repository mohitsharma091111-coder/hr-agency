# HR Agency Portal

Streamlit app for a small HR agency: dashboard, employees (8 sample records),
attendance, leave approval, recruitment pipeline and payroll summary.

## Run on your computer
1. `pip install -r requirements.txt`
2. Create `.streamlit/secrets.toml` containing: `APP_PASSWORD = "your-password"`
3. `streamlit run app.py`

## Deploy
1. Upload these files to a GitHub repository.
2. At https://share.streamlit.io create an app from the repository, main file `app.py`.
3. In Advanced settings > Secrets add `APP_PASSWORD = "your-password"`, then Deploy.

## Important
Data is stored in a local SQLite file (`hr.db`). Streamlit Community Cloud does
not keep local files permanently, so data can reset after a restart or redeploy.
Use it as a demo there. Connect a hosted database before storing real records.

## Agent team
`agents.py` holds 8 rule-based agents. `.github/workflows/daily.yml` runs them daily,
logs to Google Sheets and emails a summary. Required secrets: GOOGLE_CREDENTIALS,
SHEET_ID, EMAIL_ADDRESS, EMAIL_APP_PASSWORD (REPORT_TO is optional).
