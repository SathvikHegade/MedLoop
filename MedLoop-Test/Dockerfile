FROM node:24-bookworm-slim AS ui
WORKDIR /build
COPY package*.json ./
RUN npm ci --logs-max=0
COPY index.html tsconfig.json ./
COPY web web
ARG UI_BUILD=build:training
RUN npm run $UI_BUILD
FROM python:3.12-slim-trixie
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr-eng tesseract-ocr && rm -rf /var/lib/apt/lists/* && useradd -m medloop
COPY requirements.lock .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.lock && pip check
COPY app.py service.py flows.py db.py schema.sql seed.py diagnostics.py serve.py cloud_entry.py ./
COPY fulfilment.py private_docs.py manage.py bootstrap.py channels.py settings.py accounts.py account_delivery.py access_admin.py ./
COPY parcels.py delivery_*.py inventory.py governance.py notices.py providers.py provider_http.py mail_transport.py ops_agent.py ./
RUN mkdir /private-mail && chown medloop:medloop /private-mail && chmod 700 /private-mail
COPY migrations migrations
COPY --from=ui /build/dist dist
USER medloop
CMD ["python","serve.py","--container"]
