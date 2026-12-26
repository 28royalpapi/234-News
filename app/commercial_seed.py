from __future__ import annotations

from sqlalchemy.orm import Session

from app.commercial_models import SponsorshipPackage
from app.models import Programme


PACKAGE_TYPES = (
    ("title_sponsorship", "Programme title sponsor",
     "Named, clearly labelled sponsorship of the programme. No editorial influence or guaranteed editorial coverage.",
     ["Sponsor acknowledgement at programme opening", "Sponsor acknowledgement at programme close", "Approved logo/brand slate where scheduled"]),
    ("segment_sponsorship", "Segment sponsor",
     "Clearly labelled sponsor acknowledgement for an agreed editorial segment. Editorial decisions remain independent.",
     ["Sponsor acknowledgement at the approved segment boundary", "Approved sponsor slate and lower-third treatment"]),
    ("commercial_break", "Commercial break placement",
     "A paid commercial placement in a defined programme break, subject to creative and rights approval.",
     ["Defined duration and insertion position", "Creative rights and brand-safety review", "Playback delivery record"]),
    ("sponsored_production", "Sponsored production",
     "A separately commissioned branded production, documentary or explainer, with sponsorship disclosure and editorial separation.",
     ["Agreed production scope and deliverables", "Prominent sponsorship disclosure", "Production acceptance and delivery proof"]),
)


def seed_commercial_packages(db: Session) -> None:
    """Create quote-only sponsorship inventory for each active programme."""
    programmes = db.query(Programme).filter(Programme.active.is_(True)).all()
    for programme in programmes:
        for package_type, label, description, deliverables in PACKAGE_TYPES:
            slug = f"{programme.slug}-{package_type}"
            exists = db.query(SponsorshipPackage.id).filter(SponsorshipPackage.slug == slug).first()
            if exists:
                continue
            db.add(SponsorshipPackage(
                slug=slug,
                programme_id=programme.id,
                package_type=package_type,
                name=f"{programme.name} — {label}",
                description=description,
                deliverables=deliverables,
                base_price=None,
                currency="NGN",
                quote_required=True,
                status="active",
                editorial_review_required=True,
            ))
    db.commit()
