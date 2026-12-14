from django.dispatch import Signal

# Sent after a passed assessment is committed. Phase 4 roadmap suggestions subscribe to it.
# Sent with the Assessment instance as `assessment`.
assessment_passed = Signal()
