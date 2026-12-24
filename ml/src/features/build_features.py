"""Text feature construction for the industry classifier.

The model's only input feature is a single text string. This function is the single source of
truth for how (name, description) combine into that string. Training and serving both
call it to prevent train/serve skew.
"""


def build_text_feature(name: str, description: str) -> str:
    name = (name or "").strip()
    description = (description or "").strip()
    if not name:
        return description
    if not description:
        return name
    return f"{name}. {description}"
