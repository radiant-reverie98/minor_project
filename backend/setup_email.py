"""Explicit additive schema setup; no existing rows are changed."""
if __name__ == "__main__":
    from database import engine
    from models import EmailOutbox
    EmailOutbox.__table__.create(bind=engine, checkfirst=True)
    print("Email outbox table ready. Existing appointments and slots were not modified.")
