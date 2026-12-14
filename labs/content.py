"""Starter lab structure: titles, short descriptions and checklist items. Replace with your own labs.

Checklist items are what the learner must confirm. They are not lesson content.
"""

LABS = {
    "core-python": [
        ("Build a command-line expense parser", "Parse and validate lines of expense data from a file.",
         ["Reads the input file", "Validates each line and reports errors", "Includes at least one test"]),
        ("Write a small data-processing module", "Structure reusable functions and a package.",
         ["Uses functions with clear inputs and outputs", "Organised as a module or package", "Runs without errors"]),
    ],
    "computer-networks": [
        ("Inspect traffic with a packet tool", "Capture and explain a short HTTP exchange.",
         ["Captured at least one request and response", "Identified the TCP handshake", "Explained the status code"]),
        ("Subnet a small network", "Plan addresses for three subnets.",
         ["Calculated the masks and ranges", "Documented the address plan", "Checked for overlaps"]),
    ],
    "aws": [
        ("Host a static site on object storage", "Publish files and make them reachable.",
         ["Created a bucket with correct access settings", "Uploaded the site files", "Verified the public URL"]),
        ("Set up least-privilege access", "Create a role that only does what it needs.",
         ["Wrote a policy limited to required actions", "Attached the role to a trusted entity", "Tested that other actions are denied"]),
    ],
    "cloud-computing": [
        ("Deploy a containerised app", "Package an app and run it on a managed platform.",
         ["Built a container image", "Deployed it to a platform", "Documented how to roll back"]),
        ("Design for availability", "Describe a deployment that survives one zone failing.",
         ["Spread instances across zones", "Added health checks", "Explained the failure scenario"]),
    ],
    "django": [
        ("Build a models-and-views feature", "Add a model, a form and a view with tests.",
         ["Added a model with a migration", "Built a form with validation", "Wrote view tests"]),
        ("Protect a view with permissions", "Restrict an endpoint to the right users.",
         ["Enforced authentication", "Checked ownership on every object", "Tested a denied request"]),
    ],
}
