"""Starter MCQ bank: 4 questions per course per difficulty.

These are placeholder assessment questions so the flow can be exercised end to end. Replace or
extend them with your own questions. Edit this file and re-run `load_course_content`, or use the
admin. The loader is idempotent. It never deletes questions, so questions that have already been
answered stay intact.

Each entry: (course_slug, difficulty, question_text, correct_choice_text, [other choices...])
"""

COURSES = [
    ("Cloud Computing", "cloud-computing"),
    ("Computer Networks", "computer-networks"),
    ("AWS", "aws"),
    ("Core Python", "core-python"),
    ("Django", "django"),
]

QUESTIONS = [
    # ---- Core Python ----
    ("core-python", "easy", "Which keyword defines a function in Python?", "def", ["func", "function", "define"]),
    ("core-python", "easy", "Which built-in returns the number of items in a list?", "len()", ["size()", "count()", "length()"]),
    ("core-python", "easy", "Which collection type is immutable?", "tuple", ["list", "dict", "set"]),
    ("core-python", "easy", "Which symbol starts a comment in Python?", "#", ["//", "--", "/*"]),
    ("core-python", "medium", "What type does [x * x for x in range(3)] produce?", "list", ["tuple", "generator", "set"]),
    ("core-python", "medium", "Which statement guarantees a file is closed after use?", "A with block", ["A finally block only", "Calling file.end()", "Using del on the file"]),
    ("core-python", "medium", "What does dict.get(key, default) return when the key is missing?", "The default value", ["None always", "Raises KeyError", "Inserts the key"]),
    ("core-python", "medium", "What is the result of \"a\" * 3?", "aaa", ["3a", "a3", "An error"]),
    ("core-python", "hard", "Which keyword makes a function produce values lazily?", "yield", ["return", "async", "lambda"]),
    ("core-python", "hard", "Which magic method does repr() call?", "__repr__", ["__str__", "__init__", "__len__"]),
    ("core-python", "hard", "What does the GIL primarily restrict in CPython?", "Parallel execution of Python bytecode by threads", ["Memory allocation", "File input and output", "Recursion depth"]),
    ("core-python", "hard", "What does functools.lru_cache provide?", "Memoisation of function results", ["Thread locking", "Automatic type checking", "Async execution"]),

    # ---- Computer Networks ----
    ("computer-networks", "easy", "Which OSI layer is responsible for routing between networks?", "Network", ["Transport", "Data Link", "Session"]),
    ("computer-networks", "easy", "What is the default port for HTTP?", "80", ["443", "21", "25"]),
    ("computer-networks", "easy", "Which transport protocol is connectionless?", "UDP", ["TCP", "TLS", "SSH"]),
    ("computer-networks", "easy", "What does DNS translate?", "Domain names to IP addresses", ["IP addresses to MAC addresses", "MAC addresses to IP addresses", "URLs to port numbers"]),
    ("computer-networks", "medium", "What does the TCP three-way handshake establish?", "A connection between two hosts", ["Encryption keys only", "A new IP address", "A routing table"]),
    ("computer-networks", "medium", "What does a /24 subnet mask correspond to?", "255.255.255.0", ["255.255.0.0", "255.0.0.0", "255.255.255.128"]),
    ("computer-networks", "medium", "Which tool checks reachability using ICMP echo requests?", "ping", ["netstat", "nslookup", "arp -a"]),
    ("computer-networks", "medium", "Which HTTP status code means Not Found?", "404", ["500", "301", "403"]),
    ("computer-networks", "hard", "Which IPv4 header field stops packets looping indefinitely?", "TTL", ["Checksum", "Flags", "Options"]),
    ("computer-networks", "hard", "What does the TCP sliding window control?", "How much unacknowledged data can be in flight", ["IP fragmentation", "DNS caching", "Routing metrics"]),
    ("computer-networks", "hard", "Which mechanism lets many private hosts share one public IP address?", "NAT", ["DHCP", "ARP", "VLAN tagging"]),
    ("computer-networks", "hard", "What proves a TLS server's identity to a client?", "An X.509 certificate signed by a trusted authority", ["A symmetric session key alone", "A MAC address filter", "The DNS TTL value"]),

    # ---- AWS ----
    ("aws", "easy", "Which service stores objects?", "S3", ["EBS", "RDS", "Route 53"]),
    ("aws", "easy", "Which service provides virtual servers?", "EC2", ["Lambda", "S3", "RDS"]),
    ("aws", "easy", "Which service runs code without managing servers?", "Lambda", ["EC2", "EBS", "Lightsail"]),
    ("aws", "easy", "Which service provides DNS?", "Route 53", ["CloudFront", "VPC", "IAM"]),
    ("aws", "medium", "What is the purpose of an IAM role?", "Grant temporary permissions to trusted entities", ["Store user passwords", "Host a website", "Encrypt disks"]),
    ("aws", "medium", "Which service is a managed relational database?", "RDS", ["DynamoDB", "Redshift", "ElastiCache"]),
    ("aws", "medium", "Which component lets private subnets reach the internet outbound only?", "NAT gateway", ["Internet gateway", "VPC peering", "Transit gateway"]),
    ("aws", "medium", "What does CloudFront do?", "Delivers content from edge locations as a CDN", ["Stores relational data", "Manages DNS zones", "Runs virtual servers"]),
    ("aws", "hard", "Which feature defines allowed actions as JSON documents?", "IAM policy", ["Security group", "Network ACL", "Parameter Store"]),
    ("aws", "hard", "Which service records API calls for auditing?", "CloudTrail", ["CloudWatch Logs", "AWS Config", "X-Ray"]),
    ("aws", "hard", "What does an Auto Scaling group adjust?", "The number of instances", ["The instance size", "The VPC CIDR range", "The IAM permissions"]),
    ("aws", "hard", "Which S3 storage class suits infrequently accessed data that needs quick retrieval?", "S3 Standard-Infrequent Access", ["S3 Standard", "EBS gp3", "EFS"]),

    # ---- Cloud Computing ----
    ("cloud-computing", "easy", "What does IaaS provide?", "Virtualised infrastructure such as servers and storage", ["A finished application only", "A desktop operating system only", "A mobile app store"]),
    ("cloud-computing", "easy", "Which model delivers software over the internet on a subscription basis?", "SaaS", ["IaaS", "PaaS", "FaaS only"]),
    ("cloud-computing", "easy", "What does elasticity mean in cloud computing?", "Resources scale up and down with demand", ["Data is encrypted automatically", "Hardware is fixed for life", "Only one region is used"]),
    ("cloud-computing", "easy", "Which deployment model is run by a single organisation for itself?", "Private cloud", ["Public cloud", "Community cloud only", "Multi-tenant cloud only"]),
    ("cloud-computing", "medium", "What is the main benefit of pay-as-you-go pricing?", "Costs follow actual usage", ["Prices are fixed for years", "Hardware is owned outright", "Support is always free"]),
    ("cloud-computing", "medium", "What does a cloud region consist of?", "Multiple isolated availability zones", ["A single data centre only", "A global CDN only", "One virtual machine"]),
    ("cloud-computing", "medium", "What is horizontal scaling?", "Adding more instances", ["Making one instance larger", "Moving data to a new region", "Compressing files"]),
    ("cloud-computing", "medium", "Why use multiple availability zones?", "To tolerate the failure of one data centre", ["To reduce latency to zero", "To avoid encryption", "To lower licence fees"]),
    ("cloud-computing", "hard", "What does the shared responsibility model describe?", "Which security tasks belong to the provider and which to the customer", ["Who pays for support", "How code is licensed", "Which team writes documentation"]),
    ("cloud-computing", "hard", "What is the main purpose of infrastructure as code?", "Provision and version infrastructure through repeatable definitions", ["Replace all developers", "Remove the need for backups", "Eliminate networking"]),
    ("cloud-computing", "hard", "Which practice limits blast radius in a cloud architecture?", "Isolating workloads in separate accounts or networks", ["Sharing one admin password", "Disabling logging", "Using a single subnet for everything"]),
    ("cloud-computing", "hard", "What does high availability aim to achieve?", "Minimal downtime through redundancy", ["The lowest possible cost", "Maximum storage per server", "Fewer users"]),

    # ---- Django ----
    ("django", "easy", "Which command creates a new Django project?", "django-admin startproject", ["django-admin new", "python create project", "manage.py init"]),
    ("django", "easy", "Which command starts the development server?", "runserver", ["serve", "start", "launch"]),
    ("django", "easy", "Where are models conventionally defined?", "models.py", ["views.py", "urls.py", "settings.py"]),
    ("django", "easy", "Which file maps URLs to views?", "urls.py", ["views.py", "models.py", "admin.py"]),
    ("django", "medium", "What does makemigrations do?", "Creates migration files from model changes", ["Applies migrations to the database", "Deletes unused tables", "Runs the test suite"]),
    ("django", "medium", "What does a ModelForm provide?", "A form generated from a model's fields", ["A database connection", "A URL pattern", "A template tag"]),
    ("django", "medium", "What does select_related optimise?", "Fetching related objects through joins", ["Many-to-many writes", "Template rendering", "Password hashing"]),
    ("django", "medium", "What is the purpose of {% csrf_token %} in a form?", "Protects the POST request against cross-site request forgery", ["Encrypts form data", "Validates email addresses", "Caches the page"]),
    ("django", "hard", "Which decorator restricts a view to authenticated users?", "login_required", ["permission_required only", "csrf_exempt", "cache_page"]),
    ("django", "hard", "What does transaction.atomic guarantee?", "All database changes in the block succeed or none do", ["Changes are cached until the next request", "Queries run in parallel", "Passwords are hashed"]),
    ("django", "hard", "What does select_for_update do inside a transaction?", "Locks the selected rows until the transaction ends", ["Creates a new row", "Disables validation", "Clears the session"]),
    ("django", "hard", "Which setting points Django at a custom user model?", "AUTH_USER_MODEL", ["USER_MODEL", "AUTH_CLASS", "DEFAULT_USER"]),
]
