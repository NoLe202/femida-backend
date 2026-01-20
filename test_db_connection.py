"""Test script to debug PostgreSQL connection."""
import os
from pathlib import Path

# Load .env from api/ directory
api_dir = Path(__file__).parent / "api"
env_path = api_dir / ".env"
if env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=env_path, override=True)
    print(f"✓ Loaded .env from: {env_path}")
else:
    print(f"✗ .env file not found at: {env_path}")

# Check DB_DSN
db_dsn = os.getenv("DB_DSN")
print(f"\nDB_DSN from environment: {db_dsn}")

if not db_dsn:
    print("✗ DB_DSN is not set!")
    exit(1)

# Test connection
try:
    import psycopg2
    print(f"\nAttempting to connect with DSN: {db_dsn}")
    conn = psycopg2.connect(db_dsn, connect_timeout=5)
    print("✓ Connection successful!")
    
    # Test query
    with conn.cursor() as cur:
        cur.execute("SELECT version();")
        version = cur.fetchone()[0]
        print(f"✓ PostgreSQL version: {version.split(',')[0]}")
        
        # Check if database exists
        cur.execute("SELECT current_database();")
        db_name = cur.fetchone()[0]
        print(f"✓ Connected to database: {db_name}")
        
        # Check if required tables exist
        cur.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name IN ('chat_session', 'chat_message', 'chat_summary');
        """)
        tables = [row[0] for row in cur.fetchall()]
        print(f"✓ Found tables: {tables if tables else 'None'}")
        required_tables = ['chat_session', 'chat_message', 'chat_summary']
        missing = set(required_tables) - set(tables)
        if missing:
            print(f"⚠ Missing required tables: {missing}")
    
    conn.close()
    print("\n✓ All checks passed!")
    
except psycopg2.OperationalError as e:
    print(f"\n✗ Connection failed!")
    print(f"Error: {e}")
    print("\nTroubleshooting:")
    print("1. Is PostgreSQL running?")
    print("2. Is the port correct?")
    print("3. Is the database 'femida' created?")
    print("4. Are the username and password correct?")
    exit(1)
except Exception as e:
    print(f"\n✗ Unexpected error: {e}")
    exit(1)
