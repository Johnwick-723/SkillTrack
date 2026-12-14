import logging

from django.conf import settings

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Profile
from accounts.permissions import role_required
from courses.models import Course

from .forms import LabSubmissionForm
from .models import Lab, LabSubmission
from .services import submit_lab
from .storage import StorageError, open_for_read
from .validation import UploadError

logger = logging.getLogger(__name__)


@role_required(Profile.Role.SQUADDIE)
def lab_index(request):
    courses = []
    for course in Course.objects.prefetch_related("labs"):
        rows = []
        for lab in course.labs.all():
            subs = LabSubmission.objects.filter(user=request.user, lab=lab)
            rows.append({"lab": lab, "count": subs.count(), "latest": subs.order_by("-created_at").first()})
        if rows:
            courses.append({"course": course, "rows": rows})
    total_submitted = LabSubmission.objects.filter(user=request.user).count()
    labs_done = (
        LabSubmission.objects.filter(user=request.user).values("lab_id").distinct().count()
    )
    return render(
        request,
        "labs/index.html",
        {"courses": courses, "total_submitted": total_submitted, "labs_done": labs_done},
    )


@role_required(Profile.Role.SQUADDIE)
def lab_detail(request, pk, form=None):
    lab = get_object_or_404(Lab.objects.select_related("course"), pk=pk)
    history = list(
        LabSubmission.objects.filter(user=request.user, lab=lab).order_by("-created_at", "-id")
    )
    if form is None:
        form = LabSubmissionForm(checklist=lab.checklist)
    return render(
        request,
        "labs/detail.html",
        {
            "lab": lab,
            "history": history,
            "form": form,
            "checklist": list(lab.checklist or []),
            "max_mb": settings.LAB_UPLOAD_MAX_BYTES // (1024 * 1024),
        },
    )


@role_required(Profile.Role.SQUADDIE)
@require_POST
def lab_submit(request, pk):
    lab = get_object_or_404(Lab.objects.select_related("course"), pk=pk)
    form = LabSubmissionForm(request.POST, request.FILES, checklist=lab.checklist)
    if not form.is_valid():
        response = lab_detail(request, pk, form=form)
        response.status_code = 400
        return response
    try:
        submit_lab(
            user=request.user,
            lab=lab,
            upload=form.cleaned_data["file"],
            checklist_ticks=form.checklist_ticks(),
            implementation_notes=form.cleaned_data["implementation_notes"],
        )
    except UploadError as exc:
        form.add_error(None, str(exc))
        response = lab_detail(request, pk, form=form)
        response.status_code = 400
        return response
    messages.success(request, "Submission saved. Earlier versions are kept in your history.")
    return redirect("lab_detail", pk=lab.pk)


@role_required(Profile.Role.SQUADDIE)
def lab_download(request, pk):
    # Owner-only. Any other user, including faculty, receives 404 and learns nothing about the record.
    submission = get_object_or_404(LabSubmission.objects.select_related("lab"), pk=pk, user=request.user)
    try:
        handle = open_for_read(submission.file_storage_key)
    except (FileNotFoundError, StorageError):
        logger.error("Missing stored file for lab submission %s", submission.pk)
        raise Http404("The file is no longer available.")
    response = FileResponse(
        handle,
        as_attachment=True,
        filename=submission.original_filename,
        content_type="application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
