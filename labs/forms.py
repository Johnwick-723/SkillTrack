from django import forms

from .validation import MAX_NAME_LENGTH, NOTES_MAX, validate_upload


class LabSubmissionForm(forms.Form):
    file = forms.FileField(label="Your file", help_text="Any file type. Maximum size applies.")
    implementation_notes = forms.CharField(
        label="How you implemented it",
        widget=forms.Textarea(attrs={"rows": 5, "maxlength": NOTES_MAX}),
        max_length=NOTES_MAX,
        help_text="Briefly explain what you built and the key decisions you made.",
    )

    def __init__(self, *args, checklist=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.checklist = list(checklist)
        for index, item in enumerate(self.checklist):
            self.fields[f"tick_{index}"] = forms.BooleanField(required=False, label=item)

    def clean_file(self):
        upload = self.cleaned_data["file"]
        validate_upload(upload)
        if len(upload.name or "") > 500:
            raise forms.ValidationError("That filename is too long.")
        return upload

    def clean(self):
        cleaned = super().clean()
        for index, _ in enumerate(self.checklist):
            if not cleaned.get(f"tick_{index}"):
                self.add_error(None, "Tick every checklist item to confirm your work.")
                break
        return cleaned

    def checklist_ticks(self):
        return {str(i): self.cleaned_data.get(f"tick_{i}", False) for i in range(len(self.checklist))}
