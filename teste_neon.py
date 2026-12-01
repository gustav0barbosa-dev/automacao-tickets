import os
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL não configurada.")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 15}
)

try:
    with engine.connect() as conn:
        resultado = conn.execute(
            text("SELECT current_database(), current_user, version()")
        ).fetchone()

        print("Conexão realizada com sucesso!")
        print("Banco:", resultado[0])
        print("Usuário:", resultado[1])
        print("PostgreSQL:", resultado[2])

except Exception as erro:
    print("Falha na conexão:", erro)

finally:
    engine.dispose()