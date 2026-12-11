"""One-time additive schema setup. Run explicitly from backend, never at startup."""

if __name__ == "__main__":
    from database import engine
    from models import StudentAgentProfile
    StudentAgentProfile.__table__.create(bind=engine, checkfirst=True)
    print("Agent preference table is ready. Existing data was not modified.")
