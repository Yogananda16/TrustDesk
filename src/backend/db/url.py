"""Turn a plain Postgres URL into one SQLAlchemy will open with the psycopg 3 driver."""


def to_sqlalchemy_url(url: str) -> str:
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url
