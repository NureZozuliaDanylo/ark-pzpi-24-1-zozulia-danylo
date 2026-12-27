FROM python:3.12-alpine3.22
# pg_dump and pg_restore must have the same major version as the database server.
RUN apk add --no-cache postgresql16-client
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app
COPY scripts ./scripts
# The server works without root rights; it writes only to the directory of backups and certificates.
RUN adduser -D -H bedwise && mkdir data && chown bedwise data
USER bedwise
EXPOSE 8000
# The schema is brought up to date before the server starts. A hosting service may choose the port
# (PORT); the server works behind its proxy, which terminates HTTPS and passes the client address.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
