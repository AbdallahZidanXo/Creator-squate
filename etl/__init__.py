from . import bronze, silver, gold

def run_pipeline(db, user_id):
    """Bronze already loaded -> Silver (clean) -> Gold (model)."""
    silver.run(db, user_id)
    gold.run(db, user_id)
    db.commit()
