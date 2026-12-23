"""Write an Alembic migration from the difference between the models and an up-to-date database.

Usage: uv run python ../scripts/new-migration.py "describe the change"
"""

import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

from ai_factory.persistence.database import MIGRATIONS, Database


def main() -> None:
    message = sys.argv[1]
    number = len(list((MIGRATIONS / "versions").glob("*.py"))) + 1
    with tempfile.TemporaryDirectory() as directory:
        database = Database(f"sqlite:///{Path(directory) / 'schema.db'}")
        if number > 1:
            database.migrate()
        config = Config()
        config.set_main_option("script_location", str(MIGRATIONS))
        config.set_main_option("file_template", "%%(rev)s_%%(slug)s")
        with database.engine.connect() as connection:
            config.attributes["connection"] = connection
            command.revision(config, message, autogenerate=True, rev_id=f"{number:04d}")
        database.close()


if __name__ == "__main__":
    main()
