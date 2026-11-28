"""Registry of all standard LIVR 2.0 rules."""

from __future__ import annotations

from livr_to_pydantic.rules.common import COMMON_RULES
from livr_to_pydantic.rules.meta import META_RULES
from livr_to_pydantic.rules.modifiers import MODIFIER_RULES
from livr_to_pydantic.rules.numeric import NUMERIC_RULES
from livr_to_pydantic.rules.special import SPECIAL_RULES
from livr_to_pydantic.rules.string import STRING_RULES
from livr_to_pydantic.spec import RuleHandler

DEFAULT_RULES: dict[str, RuleHandler] = {
    **COMMON_RULES,
    **STRING_RULES,
    **NUMERIC_RULES,
    **SPECIAL_RULES,
    **META_RULES,
    **MODIFIER_RULES,
}
