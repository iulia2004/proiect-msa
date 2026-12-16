import re

from django.core.exceptions import ValidationError

SPECIAL_CHARACTERS = "!@#$%^&*()-_=+[]{};:'\",.<>/?\\|`~"


class PasswordComplexityValidator:
    """At least one uppercase letter, one lowercase letter, one digit and one special character."""

    RULES = [
        (r"[A-Z]", "password_no_upper", "at least one uppercase letter (A-Z)"),
        (r"[a-z]", "password_no_lower", "at least one lowercase letter (a-z)"),
        (r"[0-9]", "password_no_digit", "at least one number (0-9)"),
        (f"[{re.escape(SPECIAL_CHARACTERS)}]", "password_no_special",
         f"at least one special character ({' '.join(SPECIAL_CHARACTERS)})"),
    ]

    def validate(self, password, user=None):
        errors = [
            ValidationError(f"Your password must contain {text}.", code=code)
            for pattern, code, text in self.RULES
            if not re.search(pattern, password)
        ]
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return "Your password must contain " + ", ".join(text for _, _, text in self.RULES) + "."
