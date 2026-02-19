from sqlalchemy import create_engine, Column, Integer, String, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
import pymysql
from dotenv import load_dotenv
from urllib.parse import unquote

load_dotenv()

# MySQL for User Authentication
MYSQL_URL = os.getenv("MYSQL_URL")

def create_db_if_not_exists():
    try:
        # Parse connection details
        # Format: mysql+pymysql://user:pass@host:port/dbname
        base_url = MYSQL_URL.split("://")[1]
        auth_host, db_name = base_url.split("/")
        auth, host_port = auth_host.split("@")
        host, port = host_port.split(":")
        user, password = auth.split(":")
        password = unquote(password)
        
        print(f"Connecting to MySQL at {host}:{port} to check database '{db_name}'...")
        connection = pymysql.connect(
            host=host,
            user=user,
            password=password,
            port=int(port)
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name}")
                print(f"Database '{db_name}' confirmed/created.")
        finally:
            connection.close()
    except Exception as e:
        print(f"CRITICAL DB ERROR during creation check: {e}")
        # We don't raise here to allow sqlalchemy to try its own connection (maybe db exists)

engine = create_engine(MYSQL_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True)
    email = Column(String(100), unique=True, index=True)
    hashed_password = Column(String(255))

def init_db():
    create_db_if_not_exists()
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
