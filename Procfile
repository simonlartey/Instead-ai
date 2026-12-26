release: FLASK_ENV=production flask --app run.py db upgrade
web: FLASK_ENV=production gunicorn run:app --threads 8 --timeout 60
