"""Load the sample data into PostgreSQL:   python load_sample_data.py
It runs database/06_sample_data.sql, which does nothing if the database already has data."""
from agrilink.config import load_config
from agrilink.db import DATABASE_DIR, run_migrations, run_script

if __name__ == "__main__":
    dsn = load_config()
    run_migrations(dsn)                                        # make sure tables, procedures... exist
    run_script(DATABASE_DIR / "06_sample_data.sql", dsn)
    print("Done. (If the database already had data, nothing was added.)")
