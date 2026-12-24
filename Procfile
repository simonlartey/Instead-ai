release: FLASK_ENV=production flask --app run.py db upgrade
web: FLASK_ENV=production gunicorn run:app --workers 1 --threads 8 --timeout 60
