from django.shortcuts import render

from accounts.models import Profile
from accounts.permissions import role_required

from .engine import compute
from .models import Skill


@role_required(Profile.Role.SQUADDIE)
def skill_index(request):
    rows = []
    for skill in Skill.objects.all():
        result = compute(request.user, skill)
        rows.append({"skill": skill, "result": result})
    return render(request, "skills/index.html", {"rows": rows})
