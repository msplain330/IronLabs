# Run Training Hub locally without Docker (SQLite database, built frontend).
# First time: python -m venv .venv; .venv\Scripts\pip install -r backend\requirements.txt
#             cd frontend; npm ci; npm run build; cd ..; Copy-Item -Recurse frontend\dist backend\static
# Listens on all interfaces so an iPhone on the same Wi-Fi can open http://<this-PC-IP>:8000
Set-Location "$PSScriptRoot\backend"
& "$PSScriptRoot\.venv\Scripts\alembic.exe" upgrade head
& "$PSScriptRoot\.venv\Scripts\uvicorn.exe" app.main:app --host 0.0.0.0 --port 8000
