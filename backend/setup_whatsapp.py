"""Explicit additive schema setup. Never run automatically at startup."""
if __name__ == "__main__":
    from database import engine
    from models import WhatsAppWorkflow, WhatsAppContact, WhatsAppInbox, WhatsAppOutbox
    for model in (WhatsAppWorkflow, WhatsAppContact, WhatsAppInbox, WhatsAppOutbox):
        model.__table__.create(bind=engine, checkfirst=True)
    print("WhatsApp tables ready. Existing appointments and slots were not modified.")
