"""Specification of the main demonstration.

It is only text: the demonstration goes through the same form, agents, tools and gates as any other
project.
"""

from ai_factory.domain.technologies import STACK

DEMO_NAME = "Personal finance manager"
DEMO_TECHNOLOGIES = list(STACK)
DEMO_SPECIFICATION = """\
Build a personal finance management web application.

The application must allow users to:

* Create income and expense transactions.
* Categorize transactions.
* View monthly financial summaries.
* Filter transactions by date and category.
* Set monthly budgets.
* Visualize spending using charts.
* View their current balance.
* Edit and delete transactions.

Use React, TypeScript, FastAPI and SQLite.

Include validation, error handling, responsive design and automated tests.
"""
