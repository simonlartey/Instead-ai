# Reads what a sentence asks for. Built from the main folder:
#   docker build -f infra/needs/Dockerfile -t instead-needs .
#
# The first steps are the same as in the web image, so both share them.
FROM python:3.11-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /srv/instead

COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

# See requirements-needs.txt.
ENV ORT_DISABLE_TELEMETRY=1

COPY requirements-needs.txt .
RUN pip install --no-cache-dir --disable-pip-version-check --no-deps -r requirements-needs.txt

# all-MiniLM-L6-v2 with small numbers, 23 MB, Apache License 2.0:
# https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2
# One fixed revision. The build stops if a file is not the same.
ARG MODEL=https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41
ADD --chmod=644 --checksum=sha256:b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21 \
    ${MODEL}/onnx/model_quint8_avx2.onnx /srv/model/model.onnx
ADD --chmod=644 --checksum=sha256:be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037 \
    ${MODEL}/tokenizer.json /srv/model/tokenizer.json

COPY . .
RUN chmod -R a+rX . /srv/model

RUN useradd --system --uid 10001 --no-create-home instead
USER 10001

CMD ["python", "-m", "app.needs.worker"]
