FROM node:24.24.0-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS portal

WORKDIR /srv/instead/portal

COPY portal/package.json portal/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund

COPY portal .
RUN npm run build

FROM python:3.11-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /srv/instead

COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

COPY . .
# Files keep the permissions they have on the computer that builds the
# image, and some may be readable only by their owner there.
RUN chmod -R a+rX .
COPY --from=portal /srv/instead/app/static/portal app/static/portal

RUN useradd --system --uid 10001 --no-create-home instead
USER 10001

EXPOSE 8000

# One process, because rate limits are counted in memory. See Procfile.
CMD ["gunicorn", "run:app", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "--timeout", "60", "--worker-tmp-dir", "/tmp"]
