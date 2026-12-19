from pathlib import Path

from sqlalchemy import select

from app.config import UPLOAD_DIR
from app.db.database import SessionLocal, init_db
from app.db.models import Claim

TAG = "[E2E-TEST]"


def remove_file(path):
    """Delete a file only if it is inside the uploads folder."""
    if not path:
        return 0
    p = Path(path)
    try:
        p.resolve().relative_to(UPLOAD_DIR.resolve())
    except ValueError:
        return 0
    if p.exists():
        p.unlink()
        return 1
    return 0


def main():
    init_db()
    files = 0
    with SessionLocal() as db:
        claims = db.execute(select(Claim).where(Claim.incident_description.startswith(TAG))).scalars().all()
        for c in claims:
            for d in c.documents:
                files += remove_file(d.file_path)
            for i in c.images:
                files += remove_file(i.image_path)
                files += remove_file(i.annotated_image_path)
                if i.annotated_image_path:
                    files += remove_file(str(i.annotated_image_path).replace("_annotated.jpg", "_result.json"))
            db.delete(c)
        db.commit()
        print(f"Removed {len(claims)} test claim(s) and {files} uploaded file(s).")


if __name__ == "__main__":
    main()