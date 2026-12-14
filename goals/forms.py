from django import forms

from courses.models import Course
from goals.models import GoalLink, LearningGoal
from labs.models import Lab
from skills.models import Skill


class GoalForm(forms.ModelForm):
    class Meta:
        model = LearningGoal
        fields = ["title", "description", "target_date"]
        widgets = {
            "target_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class TargetForm(forms.Form):
    KIND_CHOICES = [("course", "Course"), ("lab", "Lab"), ("skill", "Skill")]
    kind = forms.ChoiceField(choices=KIND_CHOICES)
    course = forms.ModelChoiceField(queryset=Course.objects.all(), required=False)
    lab = forms.ModelChoiceField(queryset=Lab.objects.select_related("course"), required=False)
    skill = forms.ModelChoiceField(queryset=Skill.objects.all(), required=False)
    skill_level = forms.ChoiceField(choices=[("", "—")] + list(GoalLink.Level.choices), required=False)
    weight = forms.IntegerField(min_value=1, max_value=10, initial=1)

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        chosen = {"course": cleaned.get("course"), "lab": cleaned.get("lab"), "skill": cleaned.get("skill")}
        target = chosen.get(kind)
        if target is None:
            raise forms.ValidationError("Choose a target of the selected type.")
        if kind == "skill" and not cleaned.get("skill_level"):
            raise forms.ValidationError("A skill target needs a level.")
        if kind != "skill":
            cleaned["skill_level"] = ""
        cleaned["target"] = target
        return cleaned
