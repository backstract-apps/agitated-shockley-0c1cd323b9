

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

engine = create_engine(
     "sqlite+libsql:///embedded.db",
     connect_args={
         "sync_url": "libsql://coll-e076d2e1421d44f687705ff38444ae01-mayson.aws-ap-south-1.turso.io",
         "auth_token": "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJpYXQiOjE3NzgxNDYzNzAsInAiOnsicm9hIjp7Im5zIjpbIjAxOWUwMWM4LTU5MDEtNzljYS05ZWY1LTJkNzM1NWM4NWIwOSJdfSwicnciOnsibnMiOlsiMDE5ZTAxYzgtNTkwMS03OWNhLTllZjUtMmQ3MzU1Yzg1YjA5Il19fSwicmlkIjoiNjAyYzQ5ZjUtMWVlYy00MjE0LWFiYTItY2U5OGQ1Y2E2ZDMyIn0.CUlL3lNTJHlDYB7Bhe6STi9ilzCNuSa9-WydY6gsQgx_GI8726Uqb9o4BA6m60rKHQqZLxNrUbQFZpChVVsQAA",
     },
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
Base = declarative_base()

