"""数据库迁移 - 兼容 SQLite 与 PostgreSQL 双方言的增量列检测与补齐"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import async_session


async def get_table_columns(session: AsyncSession, table_name: str, dialect_name: str | None = None) -> set[str]:
    """根据数据库方言查询指定表已存在的列名集合。"""
    dialect = dialect_name
    if not dialect:
        bind = session.get_bind()
        dialect = bind.dialect.name if bind is not None else "sqlite"

    if dialect == "postgresql":
        result = await session.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = :table_name"
            ),
            {"table_name": table_name},
        )
        return {row[0] for row in result.fetchall()}

    # 默认 SQLite 方言
    result = await session.execute(text(f"PRAGMA table_info({table_name})"))
    return {row[1] for row in result.fetchall()}


def build_add_column_sql(table_name: str, column_name: str, dialect_name: str) -> str:
    """生成方言兼容的 ALTER TABLE ADD COLUMN 语句。"""
    if column_name == "is_admin":
        col_def = "BOOLEAN DEFAULT FALSE" if dialect_name == "postgresql" else "BOOLEAN DEFAULT 0"
    elif column_name == "is_active":
        col_def = "BOOLEAN DEFAULT TRUE" if dialect_name == "postgresql" else "BOOLEAN DEFAULT 1"
    elif column_name == "avatar_url":
        col_def = "VARCHAR(500)"
    else:
        raise ValueError(f"Unsupported migration column: {table_name}.{column_name}")
    return f"ALTER TABLE {table_name} ADD COLUMN {column_name} {col_def}"


async def run_migrations(session_factory=None):
    """为已有数据库添加新列（兼容 SQLite 与 PostgreSQL）。"""
    factory = session_factory or async_session
    async with factory() as session:
        bind = session.get_bind()
        dialect = bind.dialect.name if bind is not None else "sqlite"
        columns = await get_table_columns(session, "users", dialect_name=dialect)

        for col_name in ("is_admin", "is_active", "avatar_url"):
            if col_name not in columns:
                await session.execute(text(build_add_column_sql("users", col_name, dialect)))
                print(f"[OK] 已添加 users.{col_name} 列")

        admin_flag = "TRUE" if dialect == "postgresql" else "1"
        await session.execute(
            text(f"UPDATE users SET is_admin = {admin_flag} WHERE username = 'admin'")
        )

        # Round 6：确保已有数据库补齐 admin_audit_logs 审计表（双方言兼容）
        id_col = "SERIAL PRIMARY KEY" if dialect == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
        await session.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS admin_audit_logs (
                    id {id_col},
                    admin_id INTEGER NOT NULL,
                    admin_username VARCHAR(100) NOT NULL,
                    action VARCHAR(80) NOT NULL,
                    target_type VARCHAR(80) NOT NULL,
                    target_id VARCHAR(120) NOT NULL DEFAULT '',
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )

        await session.commit()
