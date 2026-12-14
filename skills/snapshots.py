"""Write historical skill snapshots from the approved engine. Never overwrites an existing snapshot."""
from decimal import Decimal, ROUND_HALF_UP

from .engine import compute
from .models import Skill, SkillSnapshot


def _dec(value, places):
    return Decimal(float(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def record_snapshots(user, snapshot_date):
    """Create one snapshot per skill for `snapshot_date` if none exists yet. Returns the count created."""
    created = 0
    for skill in Skill.objects.all():
        if SkillSnapshot.objects.filter(user=user, skill=skill, snapshot_date=snapshot_date).exists():
            continue
        result = compute(user, skill)
        SkillSnapshot.objects.create(
            user=user,
            skill=skill,
            snapshot_date=snapshot_date,
            theory_points=_dec(result.theory_points, 2),
            practical_points=_dec(result.practical_points, 2),
            theory_ratio=_dec(result.theory_ratio, 4),
            level=result.level,
        )
        created += 1
    return created
