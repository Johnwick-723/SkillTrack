# Navigation is role-specific. Faculty see monitoring and the read-only catalogue only.
# Entries are (url_name, label, icon).
SQUADDIE_NAV = [
    ("dashboard", "Dashboard", "dashboard"),
    ("courses", "Courses", "book"),
    ("roadmap", "Roadmap", "route"),
    ("labs", "Practical Labs", "flask"),
    ("goals", "Learning Goals", "target"),
    ("planner", "Planner", "calendar"),
    ("progress", "Progress", "chart"),
    ("skills", "Skills", "star"),
]

FACULTY_NAV = [
    ("monitor", "Monitoring", "users"),
    ("courses", "Courses", "book"),
]

# Labels shown in the top bar for each section.
SECTION_TITLES = {
    "dashboard": "Dashboard",
    "monitor": "Monitoring",
    "courses": "Courses",
    "course_detail": "Courses",
    "take_assessment": "Assessment",
    "assessment_result": "Assessment result",
    "course_history": "Attempt history",
    "roadmap": "Roadmap",
    "course_roadmap": "Roadmap",
    "labs": "Practical Labs",
    "goals": "Learning Goals",
    "planner": "Planner",
    "progress": "Progress",
    "skills": "Skills",
    "profile": "Profile",
}


def navigation(request):
    from accounts.theme import resolve_theme

    theme = resolve_theme(request)
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"nav_items": [], "is_faculty": False, "section_title": "", "theme": theme, "unread_count": 0}
    from monitoring.services import unread_count
    profile = getattr(user, "profile", None)
    is_faculty = profile is not None and profile.is_faculty
    url_name = getattr(getattr(request, "resolver_match", None), "url_name", "") or ""
    return {
        "nav_items": FACULTY_NAV if is_faculty else SQUADDIE_NAV,
        "is_faculty": is_faculty,
        "section_title": SECTION_TITLES.get(url_name, ""),
        "theme": theme,
        "unread_count": unread_count(user),
    }
