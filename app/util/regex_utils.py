import re
from app.util.regex_patterns import RegexPatterns


class RegexUtils:
    """正则校验工具类。"""

    @staticmethod
    def is_phone_invalid(phone: str) -> bool:
        """是否是无效手机号格式。"""
        return RegexUtils.mismatch(phone, RegexPatterns.get_phone_regex())

    @staticmethod
    def is_email_invalid(email: str) -> bool:
        """是否是无效邮箱格式。"""
        return RegexUtils.mismatch(email, RegexPatterns.get_email_regex())

    @staticmethod
    def is_code_invalid(code: str) -> bool:
        """是否是无效验证码格式。"""
        return RegexUtils.mismatch(code, RegexPatterns.get_verify_code_regex())

    @staticmethod
    def mismatch(value: str, regex: str) -> bool:
        """校验是否不符合正则格式。"""
        if value is None:
            return True
        if str(value).strip() == "":
            return True
        return re.match(regex, str(value)) is None
