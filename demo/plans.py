"""Prepared roadmap topics for the demo. The real app gets them from the AI."""

# Skill: (topics, skip for now, skills that are needed first)
_PLANS = {
    "SQL": (
        ["Joins between two and more tables", "Counting and grouping rows with GROUP BY",
         "Filtering groups with HAVING", "Subqueries", "Finding duplicate and missing rows",
         "Creating and removing test data safely"],
        ["Stored procedures", "Making queries faster", "Database administration"],
        [],
    ),
    "Selenium": (
        ["How WebDriver controls a browser", "Finding elements with id, CSS and XPath",
         "Clicking, typing and reading text", "Waiting for slow pages",
         "Checks with a test framework", "Page Object Model", "Running tests in several browsers"],
        ["Selenium Grid", "Your own framework from zero", "Comparing screenshots"],
        ["Java"],
    ),
    "Java": (
        ["Variables, conditions and loops", "Methods and classes", "Lists and maps",
         "Exceptions", "Packages and Maven", "Simple tests with JUnit"],
        ["Spring", "Threads", "Desktop apps"],
        [],
    ),
    "API testing": (
        ["HTTP methods and status codes", "Reading API documentation",
         "Headers and JSON bodies", "Good and bad input", "Login with tokens",
         "Comparing a response with the database"],
        ["GraphQL", "Contract testing", "SOAP services"],
        [],
    ),
    "Postman": (
        ["Requests with headers and a body", "Collections", "Environments and variables",
         "Automatic checks of a response", "Running a collection with a data file",
         "Sharing collections with the team"],
        ["Mock servers", "Monitors", "Newman in a pipeline"],
        ["API testing"],
    ),
    "Git": (
        ["Clone, commit and push", "Branches", "Pull requests and reviews",
         "Solving simple conflicts", "Undoing a change", "Files that Git must ignore"],
        ["Rebase", "Submodules", "Hooks"],
        [],
    ),
    "Performance testing": (
        ["Load, stress and spike tests", "Response time and throughput",
         "A first test plan in JMeter", "Virtual users", "Reading the results",
         "Writing a short result report"],
        ["Tuning servers", "Tests from several machines", "Your own plugins"],
        ["API testing"],
    ),
    "Mobile testing": (
        ["Differences between Android and iOS", "Emulators and real devices",
         "Installing and updating a test version", "Calls, weak network and empty battery",
         "Screen sizes and rotation", "Reading device logs"],
        ["Appium", "Device farms", "Security tests"],
        [],
    ),
    "Python": (
        ["Variables, conditions and loops", "Functions and modules", "Lists and dictionaries",
         "Reading and writing files", "Errors and exceptions", "Tests with pytest"],
        ["Web frameworks", "Data science packages", "Async code"],
        [],
    ),
    "Playwright": (
        ["Browser, context and page", "Finding elements by role and text",
         "Automatic waiting", "Checks of text and state", "Saving a login",
         "Traces and screenshots of failed tests"],
        ["Component tests", "Testing APIs", "Running tests on many machines"],
        ["Java"],
    ),
    "Cypress": (
        ["How Cypress runs in the browser", "Finding elements", "Commands and automatic waiting",
         "Checks with should", "Prepared answers with intercept", "Running tests in the terminal"],
        ["Component tests", "Your own plugins", "Cypress Cloud"],
        ["JavaScript"],
    ),
    "JavaScript": (
        ["Variables, conditions and loops", "Functions", "Arrays and objects",
         "Selecting elements of a page", "Promises and async/await", "npm and packages"],
        ["React and other frameworks", "TypeScript", "Server code with Node.js"],
        [],
    ),
    "CI/CD": (
        ["What happens in a pipeline", "Build, test and deploy steps",
         "A first workflow in GitHub Actions", "Starting tests automatically",
         "Reading the log of a failed run", "Secrets and variables"],
        ["Kubernetes", "Your own runners", "Release strategies"],
        ["Git"],
    ),
    "Docker": (
        ["Images and containers", "Starting a ready image", "Ports and volumes",
         "A simple Dockerfile", "A test environment with Docker Compose"],
        ["Kubernetes", "Docker Swarm", "Making images smaller"],
        [],
    ),
    "Linux": (
        ["Files and folders in the terminal", "Permissions", "Reading and searching logs",
         "Processes", "Connecting with SSH", "Short shell scripts"],
        ["Server administration", "Network configuration", "Building the kernel"],
        [],
    ),
    "Test strategy": (
        ["Risks of a product", "Test levels and test types", "What to automate and what not",
         "Start and end criteria", "Planning people and time", "Reporting quality to managers"],
        ["Certification exams", "Process audits", "Buying tools"],
        [],
    ),
    "Mentoring": (
        ["Listening and asking good questions", "Setting small goals together",
         "Useful feedback after a review", "Pair testing", "A plan for the first weeks"],
        ["Hiring", "Formal coaching methods"],
        [],
    ),
    "German": (
        ["Greetings and small talk", "Daily work and the calendar", "Short emails",
         "Words for software and bugs", "Simple questions in a meeting", "Present and past tense"],
        ["Literature", "Dialects", "Business contracts"],
        [],
    ),
    "TestRail": (
        ["Test cases and sections", "Test runs and plans", "Saving results",
         "Links to bugs in Jira", "Simple reports"],
        ["Automation through the API", "Your own report templates"],
        [],
    ),
    "HTML": (
        ["Structure of a page", "Common elements and attributes", "Forms and input fields",
         "Developer tools of the browser", "CSS selectors for testers"],
        ["Page design", "Animations", "Search engine rules"],
        [],
    ),
    "Appium": (
        ["How Appium controls a phone", "Starting an emulator", "Finding elements in an app",
         "Taps, swipes and typing", "Waiting for elements", "Tests for Android and iOS"],
        ["Device farms", "Image recognition", "Games"],
        ["Java", "Mobile testing"],
    ),
}  # fmt: skip

ROADMAP = {
    skill: {"topics": topics, "skip_for_now": skip, "depends_on": first}
    for skill, (topics, skip, first) in _PLANS.items()
}
