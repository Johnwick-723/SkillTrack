"""Roadmap structure for the five courses. Titles only: no lesson or note content in V1.

Each course has five modules. Each module has its subtopics. Edit this file and re-run
`load_roadmaps` to add or rename topics. The loader only adds missing topics.
"""

ROADMAPS = {
    "core-python": [
        ("Foundations", ["Syntax and variables", "Data types", "Operators and expressions"]),
        ("Control flow", ["Conditionals", "Loops", "Comprehensions"]),
        ("Functions", ["Defining functions", "Arguments and return values", "Scope and lambdas"]),
        ("Data structures", ["Lists and tuples", "Dictionaries and sets", "Strings"]),
        ("Object-oriented Python", ["Classes and objects", "Inheritance", "Special methods"]),
    ],
    "computer-networks": [
        ("Network fundamentals", ["OSI and TCP/IP models", "Addressing", "Ethernet and switching"]),
        ("IP networking", ["IPv4 and subnetting", "Routing", "ICMP and diagnostics"]),
        ("Transport layer", ["TCP connections", "UDP", "Flow and congestion control"]),
        ("Application protocols", ["DNS", "HTTP and HTTPS", "Email protocols"]),
        ("Security and performance", ["TLS", "Firewalls and NAT", "Latency and bandwidth"]),
    ],
    "aws": [
        ("Core compute", ["EC2", "Lambda", "Containers on AWS"]),
        ("Storage and databases", ["S3", "EBS and EFS", "RDS and DynamoDB"]),
        ("Networking", ["VPC", "Route 53", "Load balancing"]),
        ("Security and identity", ["IAM", "KMS and encryption", "CloudTrail and monitoring"]),
        ("Architecture and operations", ["Auto Scaling", "Cost management", "Well-architected principles"]),
    ],
    "cloud-computing": [
        ("Cloud fundamentals", ["Service models", "Deployment models", "Elasticity and scaling"]),
        ("Infrastructure", ["Virtualisation", "Regions and availability zones", "Storage concepts"]),
        ("Platforms and delivery", ["Containers", "Serverless", "CI/CD pipelines"]),
        ("Security and governance", ["Shared responsibility", "Identity and access", "Compliance basics"]),
        ("Operations", ["Monitoring", "Cost optimisation", "Disaster recovery"]),
    ],
    "django": [
        ("Project basics", ["Projects and apps", "Settings", "URL routing"]),
        ("Models and data", ["Models and migrations", "QuerySets", "Relationships"]),
        ("Views and templates", ["Function and class-based views", "Templates", "Forms"]),
        ("Authentication and security", ["Authentication", "Permissions", "CSRF and security settings"]),
        ("Deployment", ["Testing", "Production configuration", "Static files"]),
    ],
}
