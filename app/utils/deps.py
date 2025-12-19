from flask import current_app

def get_session():
    SessionLocal = current_app.extensions["SessionLocal"]
    return SessionLocal()
