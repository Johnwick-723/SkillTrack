from datetime import datetime, time
from zoneinfo import ZoneInfo

from django import forms

from courses.models import Course

from .models import PlannerBlock


class BlockForm(forms.Form):
    title = forms.CharField(max_length=120)
    course = forms.ModelChoiceField(queryset=Course.objects.all(), required=False, empty_label="No course")
    day = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    start = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}))
    end = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean(self):
        cleaned = super().clean()
        day, start, end = cleaned.get("day"), cleaned.get("start"), cleaned.get("end")
        if not all([day, start, end]):
            return cleaned
        zone = ZoneInfo(self.user.profile.timezone)
        cleaned["start_at"] = datetime.combine(day, start, tzinfo=zone)
        cleaned["end_at"] = datetime.combine(day, end, tzinfo=zone)
        if cleaned["end_at"] <= cleaned["start_at"]:
            raise forms.ValidationError("The block must end after it starts.")
        return cleaned


def block_initial(block, user):
    zone = ZoneInfo(user.profile.timezone)
    local_start = block.start_at.astimezone(zone)
    local_end = block.end_at.astimezone(zone)
    return {
        "title": block.title,
        "course": block.course_id,
        "day": local_start.date(),
        "start": local_start.time().replace(second=0, microsecond=0),
        "end": local_end.time().replace(second=0, microsecond=0),
    }
