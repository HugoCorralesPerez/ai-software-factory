"""Requirements of the reference application, as its analyst would have written them."""

from ai_factory.domain.requirements import ProductDraft, QualityDraft, RequirementsSpec

SPECIFICATION = """\
Build an application to manage a small library.

* Register books and their authors.
* See how much was spent on books each month.
"""

PRODUCT = ProductDraft.model_validate(
    {
        "product_name": "Library Desk",
        "summary": "Keeps track of the books of a small library.",
        "problem": "The librarian loses track of what was bought and when.",
        "target_users": ["Librarian"],
        "functional": [
            {
                "title": "Register books and authors",
                "description": "The librarian registers books and the authors who wrote them.",
                "priority": "must",
                "acceptance_criteria": [
                    {
                        "given": "Given an author called Ursula",
                        "when": "the librarian registers a book of 12.50",
                        "then": "the book appears in the list.",
                    },
                    {
                        "given": "a book without a title",
                        "when": "the librarian saves it",
                        "then": "the form explains what is missing",
                    },
                ],
            },
            {
                "title": "Monthly spending",
                "description": "The librarian sees how much was spent on books in a month.",
                "priority": "must",
                "acceptance_criteria": [
                    {
                        "given": "two books of 10 and 20 bought in March",
                        "when": "the librarian looks at March",
                        "then": "the total spent is 30",
                    }
                ],
            },
        ],
    }
)

QUALITY = QualityDraft.model_validate(
    {
        "non_functional": [
            {"category": "usability", "description": "Works on a phone and on a desktop."},
            {"category": "reliability", "description": "Data survives a restart."},
        ],
        "ambiguities": [
            {
                "question": "Which currency is used?",
                "assumption": "All amounts are in euros.",
                "impact": "low",
            }
        ],
        "edge_cases": [
            {"situation": "a month without purchases", "expected_behavior": "the total is zero"},
            {"situation": "a repeated book", "expected_behavior": "it is rejected"},
        ],
        "out_of_scope": ["User accounts"],
    }
)

REQUIREMENTS = RequirementsSpec.from_drafts(PRODUCT, QUALITY)
