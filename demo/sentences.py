"""Sentences for the invented job ads of the demo.

Format: "[Good] knowledge of SQL | SQL"
  - the words in [ ] say how good the person must be
  - after the | comes the name that the AI would write down
"""

# Sentences that make a skill required, and sentences that make it a plus.
REQUIRED = {
    "Test cases": [
        "Write and run test cases for new features | Test cases",
        "Write clear test cases from the requirements | Test cases",
        "Prepare test cases, test data and test reports | Test cases",
        "Experience in writing test cases | Writing test cases",
        "You can turn a user story into test cases | Test cases",
    ],
    "Manual testing": [
        "[Good] understanding of manual testing | Manual testing",
        "[Hands-on] experience in manual testing | Manual testing",
        "Do manual testing before every release | Manual testing",
        "Manual testing of websites and mobile apps | Manual testing",
        "Experience in manual software testing | Manual software testing",
    ],
    "Bug tracking": [
        "Experience with bug tracking tools | Bug tracking",
        "Take care of bug tracking for your team | Bug tracking",
        "Use our bug tracking system every day | Bug tracking",
        "Good order in bug tracking is important to you | Bug tracking",
        "Do the bug tracking together with the developers | Bug tracking",
        "Track defects until they are fixed | Defect tracking",
        "Write bug reports that every developer understands | Bug reports",
    ],
    "SQL": [
        "[Good] knowledge of SQL | SQL",
        "[Good] SQL skills, because you will write your own queries | SQL",
        "[Strong] SQL skills to check data in the database | SQL",
        "[Working knowledge] of SQL and relational databases | SQL",
        "You can write SQL queries to check test data | SQL",
    ],
    "Jira": [
        "Experience with Jira | Jira",
        "Report your results in Jira | Jira",
        "You have worked with Jira or a similar tool | Jira",
        "Daily work with JIRA | JIRA",
    ],
    "API testing": [
        "[Good] knowledge of API testing | API testing",
        "Experience with REST API testing | REST API testing",
        "You understand how API testing works | API testing",
        "API testing of our web services | API testing",
    ],
    "Agile": [
        "[Good] understanding of Agile | Agile",
        "[Good] knowledge of Agile methods | Agile",
        "Work in an Agile team with short sprints | Agile",
        "[Solid] knowledge of Agile and Scrum | Agile",
    ],
    "Regression testing": [
        "Run regression testing before each release | Regression testing",
        "Plan and run regression testing | Regression testing",
        "Experience in functional and regression testing | Regression testing",
        "Help with regression tests every two weeks | Regression tests",
    ],
    "Selenium": [
        "Experience with Selenium | Selenium",
        "[Good] knowledge of Selenium WebDriver | Selenium WebDriver",
        "You have written automated tests with Selenium | Selenium",
        "Automate simple test cases with Selenium | Selenium",
    ],
    "Postman": [
        "Experience with Postman | Postman",
        "Check our services with Postman | Postman",
        "[Good] knowledge of Postman | Postman",
    ],
    "Mobile testing": [
        "Mobile testing on Android and iOS | Mobile testing",
        "Experience in mobile testing | Mobile testing",
    ],
    "Git": ["You have worked with Git | Git", "Knowledge of Git | Git"],
    "Java": [
        "[Good] knowledge of Java | Java",
        "You can read and write Java code | Java",
        "Programming skills in Java | Java",
    ],
    "Python": ["Programming skills in Python | Python", "[Good] knowledge of Python | Python"],
    "Performance testing": [
        "First experience in performance testing | Performance testing",
        "Performance testing with JMeter | Performance testing",
    ],
    "Playwright": ["Experience with Playwright | Playwright"],
    "Cypress": ["Experience with Cypress | Cypress"],
    "CI/CD": ["You understand how CI/CD works | CI/CD", "Experience with CI/CD pipelines | CI/CD"],
    "Linux": ["You can work with the Linux command line | Linux"],
    "TestRail": ["Keep our test cases in TestRail up to date | TestRail"],
    "Excel": ["[Good] skills in MS Excel | MS Excel", "Create simple reports in Excel | Excel"],
    "HTML": ["You understand HTML | HTML"],
    "Appium": ["Experience with Appium | Appium"],
    "Docker": ["Knowledge of Docker | Docker"],
    "Test strategy": [
        "Create the test strategy for new products | Test strategy",
        "Experience with test strategy and test planning | Test strategy",
    ],
    "Mentoring": ["Support and mentor new team members | Mentoring"],
    "English": [
        "[Good] English, spoken and written | English",
        "[Very good] command of English | English",
        "English at [B2] level or higher | English",
        "[Fluent] English | English",
    ],
    "German": ["German at [B1] level or higher | German"],
    "Computer science degree": [
        "Bachelor's degree in Computer Science or a similar field"
        " | Bachelor's degree in Computer Science",
        "BSc in Computer Science or Engineering | BSc in Computer Science",
        "University degree in Computer Science | Bachelor's degree in Computer Science",
    ],
    "ISTQB": ["ISTQB Foundation Level certificate | ISTQB Foundation Level"],
    "Communication": [
        "[Good] communication skills | Communication",
        "You explain problems clearly and politely | Communication",
    ],
    "Attention to detail": ["Attention to detail | Attention to detail"],
    "Teamwork": ["You like to work in a team | Teamwork", "You are a team player | Teamwork"],
    "Problem solving": ["[Strong] problem solving skills | Problem solving"],
    "Work permit": ["You already have a work permit | Work permit"],
}

PLUS = {
    "SQL": ["[Basic] SQL is a plus | SQL", "SQL is nice to have | SQL"],
    "Jira": ["Experience with Jira is a plus | Jira"],
    "API testing": ["API testing is a plus | API testing"],
    "Agile": ["Experience in an Agile team is a plus | Agile"],
    "Selenium": [
        "Selenium is a plus | Selenium",
        "First steps with Selenium are a plus | Selenium",
    ],
    "Postman": ["Postman is nice to have | Postman"],
    "Mobile testing": ["Mobile testing is a plus | Mobile testing"],
    "Git": ["Knowledge of Git is a plus | Git"],
    "Java": ["Java is nice to have | Java"],
    "Python": ["Python is a plus | Python"],
    "Performance testing": ["Performance testing is a plus | Performance testing"],
    "Playwright": ["Playwright is nice to have | Playwright"],
    "Cypress": ["Cypress is a plus | Cypress"],
    "CI/CD": ["Knowledge of CI/CD is a plus | CI/CD"],
    "ISTQB": [
        "ISTQB certificate is a plus | ISTQB certificate",
        "ISTQB Foundation Level is nice to have | ISTQB Foundation Level",
    ],
    "German": ["German is a plus | German"],
}

TYPES = {
    "English": "spoken_language",
    "German": "spoken_language",
    "Computer science degree": "education",
    "ISTQB": "certificate",
    "Work permit": "licence",
    "Communication": "soft_skill",
    "Attention to detail": "soft_skill",
    "Teamwork": "soft_skill",
    "Problem solving": "soft_skill",
}

# Ads in other languages: skill names in English, sentences in the language of the ad.
ARABIC = {
    "Test cases": "كتابة حالات الاختبار وتنفيذها | Test cases",
    "Manual testing": "اختبار يدوي للمواقع والتطبيقات | Manual testing",
    "Bug tracking": "تسجيل الأخطاء ومتابعتها حتى يتم حلها | Bug tracking",
    "SQL": "معرفة جيدة بلغة SQL | SQL",
    "Jira": "خبرة في استخدام Jira | Jira",
    "English": "مستوى جيد في اللغة الإنجليزية | English",
    "Computer science degree": "بكالوريوس حاسبات ومعلومات | Bachelor's degree in Computer Science",
    "Teamwork": "القدرة على العمل ضمن فريق | Teamwork",
}
GERMAN = {
    "Test cases": "Du schreibst Testfälle und führst sie aus | Test cases",
    "Manual testing": "Erfahrung im manuellen Testen | Manual testing",
    "SQL": "Gute Kenntnisse in SQL | SQL",
    "Jira": "Du arbeitest gern mit Jira | Jira",
    "API testing": "Erste Erfahrung im Testen von APIs | API testing",
    "Selenium": "Kenntnisse in Selenium | Selenium",
    "Git": "Du kennst Git | Git",
    "German": "Sehr gute Deutschkenntnisse | German",
    "English": "Gute Englischkenntnisse | English",
    "Teamwork": "Du bist ein Teamplayer | Teamwork",
}

# Sentence -> lowest number of years. None means that the level is only a word.
YEARS = {
    "entry": {
        "0-2 years of experience in software testing": 0,
        "1-3 years of experience in software testing": 1,
        "1+ years of experience as a tester": 1,
        "At least 1 year of experience in testing": 1,
        "2 years of experience in a similar job": 2,
        "No experience needed, we will train you": 0,
        "Up to 2 years of experience": 0,
    },
    "mid": {
        "3-5 years of experience in software testing": 3,
        "3+ years of experience as a tester": 3,
        "At least 4 years of experience in testing": 4,
    },
    "senior": {
        "6+ years of experience in software testing": 6,
        "At least 7 years of experience in testing": 7,
        "5-8 years of experience in software testing": 5,
    },
    "expert": {"10+ years of experience in software testing": 10},
}

TITLES = {
    "entry": [
        "QA Engineer", "Software Tester", "Junior QA Engineer", "Software Testing Engineer",
        "QA Tester", "Junior Software Tester", "Test Engineer", "Quality Assurance Engineer",
        "Associate QA Engineer", "Software QA Engineer", "Manual QA Tester", "QA Trainee",
        "Entry Level Test Engineer", "Junior Test Engineer",
    ],
    "mid": [
        "QA Engineer", "Mid-level QA Engineer", "Software Tester", "QA Automation Engineer",
        "Test Engineer", "Software QA Engineer",
    ],
    "senior": ["Senior QA Engineer", "Senior Software Tester", "Sr. Test Engineer"],
    "expert": ["QA Lead", "Lead Test Engineer", "Head of QA"],
}  # fmt: skip

PRODUCTS = [
    "web shop", "payment app", "booking website", "learning platform", "delivery app",
    "hotel system", "banking app", "health app", "travel portal", "warehouse system",
    "ticket shop", "chat app", "insurance portal", "school platform", "fitness app",
]  # fmt: skip

BENEFITS = [
    "Health insurance for you and your family",
    "Two days a week from home",
    "A friendly team and a modern office",
    "Paid courses and time to learn",
    "Free coffee and a good location",
    "Flexible working hours",
    "A bonus at the end of the year",
]

ABOUT = [
    "{company} builds a {product} that thousands of people use every day.",
    "We are {company}, a young company with a big plan.",
    "{company} has 60 people and one goal: no bugs in our {product}.",
    "At {company} we care about quality.",
    "{company} is growing fast, and we need your help.",
]
MATCH = [
    "You will test our {product} before every release.",
    "Your job is to test our {product} and to find bugs early.",
    "You test new features of our {product} together with the developers.",
    "We need a person who tests our {product} on the web and on phones.",
]

_COMPANY_NAMES = {
    "EG": """
        Nile Cart, Lotus Wallet, Papyrus Apps, Karnak Cloud, Blue Felucca, Delta Code House
        Sakkara Systems, Horus Health Apps, Oasis Delivery, Zamalek Pixel, Red Sea Bookings
        Koshary Express, Amun Data, Pyramid Learning Lab, Cleo Fashion Online, Ibis Mobile
        Giza Game Works, Luxor Travel Portal, Scarab Safe, Golden Palm Software, Harbor Byte
        Sandstone Digital, Desert Rose Media, Maadi Soft Garden, Jasmine Care, Sunboat Apps
        Qahwa Club, Mango Tree Code, Coral Reef Software, Crescent Cover, Nefer Beauty App
        Obelisk Bits, Reed Boat Software, Silver Ibis Pay, Wadi Works, Citadel Stack
        Fustat Finance Apps, Garden City Code, Sun City Apps, Rosetta Words, Sinai Maps
        Tut Tickets, Cotton Road Systems, Dahab Dive App, Fayoum Farm Software, Mosaic Class
    """,
    "JO": """
        Petra Pixel, Wadi Rum Rides, Amman Hill Software, Dead Sea Spa App, Jerash Code
        Olive Branch Systems, Aqaba Harbor Apps, Black Iris Labs, Seven Hills Pay
    """,
    "US": """
        Maple Hill Software, Lakeside Ledger, Prairie Pay, Bluebird Bookings, Cactus Cloud
        Harvest Health App, Pinecone Learning, Red Barn Retail, Sunny Coast Travel
    """,
    "GB": """
        Foxglove Software, Thistle Tickets, Harbour Lane Apps, Oakbridge Digital, Teacup Travel
        Lantern Learning, Red Kite Retail, Meadow Money
    """,
    "CA": """
        Beaver Creek Software, Northern Pine Pay, Snowdrop Health, Lakeshore Classroom
        Maple Leaf Lane Apps, Moose River Retail, Aurora Tickets
    """,
    "DE": """
        Blaubeer Software, Nordlicht Apps, Kiefer Digital, Alpenblick Reisen, Laterne Lernen
        Fuchsbau Systeme, Rheinufer Pay, Apfelbaum Apps
    """,
}
COMPANIES = {
    country: [name.strip() for name in names.strip().replace("\n", ",").split(",")]
    for country, names in _COMPANY_NAMES.items()
}

CITIES = {
    "EG": ["Cairo", "Giza", "Alexandria", "New Cairo", "Mansoura"],
    "JO": ["Amman", "Irbid"],
    "US": ["Austin", "Denver", "Chicago"],
    "GB": ["Leeds", "Bristol", "London"],
    "CA": ["Toronto", "Calgary"],
    "DE": ["Berlin", "Leipzig", "Hamburg"],
}

# Other professions with a similar job title: title, what the person really does, requirement.
OTHER_JOBS = [
    ("QA Engineer", "Check the quality of ceramic tiles on the production line",
     "Experience in a ceramics factory"),
    ("Quality Engineer", "Test LED lamps before they leave the factory",
     "Knowledge of electrical safety rules"),
    ("QA/QC Engineer", "Inspect concrete and steel on building sites",
     "Degree in civil engineering"),
    ("Quality Assurance Engineer", "Check medical devices and prepare the papers for the audit",
     "Knowledge of ISO 13485"),
    ("Test Engineer", "Test lifts in new buildings and write safety reports",
     "Degree in mechanical engineering"),
    ("Quality Assurance Specialist", "Check frozen food and the temperature of the trucks",
     "Knowledge of HACCP"),
    ("QA Specialist", "Listen to calls and rate the service of our call center",
     "Experience in a call center"),
    ("Test Engineer", "Test brakes and engines of our delivery vans",
     "Experience in a car workshop"),
    ("Quality Assurance Engineer", "Take samples of paint and check the colors",
     "Degree in chemistry"),
]  # fmt: skip
