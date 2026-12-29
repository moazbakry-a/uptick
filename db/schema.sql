-- A role is one profession. "QA Engineer" and "Software Tester" are names of the same role,
-- so they share the same saved ads.
CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    meaning TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_names (
    name_key TEXT PRIMARY KEY,
    role_id INTEGER NOT NULL REFERENCES roles (id)
);

-- One row for each ad of each source. Copies of the same job are separate rows here.
-- core/dedupe.py joins them when a report is made, so no information is lost.
CREATE TABLE IF NOT EXISTS ads (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    country TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    text TEXT NOT NULL,
    city TEXT NOT NULL,
    posted_on TEXT,
    closed_on TEXT,
    link TEXT NOT NULL,
    publisher TEXT NOT NULL,
    UNIQUE (source, source_id, country)
);

-- Every search with its price. report_id is empty for searches outside a report.
CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY,
    role_id INTEGER NOT NULL REFERENCES roles (id),
    report_id INTEGER REFERENCES reports (id),
    source TEXT NOT NULL,
    country TEXT NOT NULL,
    level TEXT NOT NULL,
    query TEXT NOT NULL,
    cost INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS search_ads (
    search_id INTEGER NOT NULL REFERENCES searches (id),
    ad_id INTEGER NOT NULL REFERENCES ads (id),
    PRIMARY KEY (search_id, ad_id)
);

-- What the AI read in an ad. A new prompt version or another model reads the ad again.
CREATE TABLE IF NOT EXISTS ad_readings (
    ad_id INTEGER NOT NULL REFERENCES ads (id),
    role_id INTEGER NOT NULL REFERENCES roles (id),
    prompt_version INTEGER NOT NULL,
    model TEXT NOT NULL,
    facts TEXT NOT NULL,
    PRIMARY KEY (ad_id, role_id, prompt_version, model)
);

-- "ms excel" -> "Excel"
CREATE TABLE IF NOT EXISTS skill_names (
    name_key TEXT PRIMARY KEY,
    skill TEXT NOT NULL
);

-- status: running, paused (a daily limit was reached) or done
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    role_id INTEGER NOT NULL REFERENCES roles (id),
    status TEXT NOT NULL,
    request TEXT NOT NULL,
    data TEXT,
    roadmap TEXT,
    created_at TEXT NOT NULL
);

-- The steps of the agent. No result: the work of this step is not finished yet.
CREATE TABLE IF NOT EXISTS decisions (
    report_id INTEGER NOT NULL REFERENCES reports (id),
    number INTEGER NOT NULL,
    tool TEXT NOT NULL,
    arguments TEXT NOT NULL,
    reason TEXT NOT NULL,
    result TEXT,
    PRIMARY KEY (report_id, number)
);

-- Answers of the other AI steps. The same question is never asked twice.
CREATE TABLE IF NOT EXISTS ai_answers (
    question_key TEXT PRIMARY KEY,
    step TEXT NOT NULL,
    answer TEXT NOT NULL,
    created_at TEXT NOT NULL
);
