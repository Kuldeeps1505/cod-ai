from dotenv import load_dotenv

from src.database import migrate

if __name__ == "__main__":
    load_dotenv()
    versions = migrate()
    print("Applied migrations: " + ", ".join(versions) if versions else "Database is current.")
