# <img src="app/static/logo.svg" width="30" alt=""> Uptick

Uptick compares your CV with recent job ads for one job, in one country and at one level. It shows what employers ask for, what your CV already shows, and what to learn next.

It runs on your own computer, and you choose the AI model.

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/home.jpg">
    <img src="docs/images/flight.webp" width="860" alt="The home page shows a glowing brain with seven circles around it. A click on the circle Match score flies into its page, 63%.">
  </picture>
</p>

## What you get

- **Match score:** how many of the required skills your CV shows, as an average of all ads
- **Skills:** what employers ask for, and the ads behind every skill
- **Learn first:** the three skills that raise your score most
- **Roadmap:** a study plan for the skills that you choose
- **Export:** a report as a one-page PDF or for Notion

| Match score | Skills |
| --- | --- |
| ![A match score of 63% and the match by ad](docs/images/match.jpg) | ![The skill Selenium with the ads that ask for it](docs/images/skills.jpg) |
| **Job ads** | **Roadmap** |
| ![The list of job ads with one open ad](docs/images/ads.jpg) | ![A roadmap with topics for three skills](docs/images/roadmap.jpg) |

## Start

You need Python 3.12.

Windows:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m app
```

macOS or Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app
```

The app opens in your browser. Click on **Try the demo** to look around without any keys.

## Use it with your CV

1. Copy `.env.example`, name the copy `.env`, and add a key for JSearch or TheirStack. The links are in the file.
2. Open **AI model** in the app and choose Gemini, OpenRouter, OpenAI, Claude or a local model.
3. Open **New report** and add your CV (PDF or Word, in English).

Your reports stay on your computer. The text of your CV goes to the AI service that you choose, without your name, email, phone number and links. Some free plans use such texts to improve their products.

## How it works

```mermaid
flowchart LR
    A["CV, job,<br/>country, level"] --> B["<b>Search</b><br/>an AI agent"]
    B --> C["<b>Read</b><br/>an LLM"]
    C --> D["<b>Check</b><br/>Python"]
    D --> E["<b>Score</b><br/>Python"]
    E --> F["<b>Roadmap</b><br/>an LLM"]
```

- **Python calculates every number.** The AI only reads texts and makes suggestions.
- **Every requirement needs an exact sentence from the ad.** Without it, the requirement is dropped.
- **The agent has six tools and fixed limits.** It makes at most 8 searches for one report.
- **Every step is saved.** A report can stop and continue later without paying twice.

## Built with

Python, FastAPI, SQLite, Pydantic, and plain HTML, CSS and JavaScript.

```
app/       web pages and the small server behind them
core/      all rules, the agent and the exports
clients/   job ad services and AI services
db/        SQLite tables and queries
prompts/   one text file for each AI step
demo/      data for the demo
tests/     automated tests, run them with: python -m pytest
```
