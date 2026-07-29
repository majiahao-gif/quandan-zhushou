class RegexPatterns:
    @staticmethod
    def get_phone_regex():
        """
        手机号正则
        """
        return "^1([38][0-9]|4[579]|5[0-3,5-9]|6[6]|7[0135678]|9[89])\\d{8}$"

    @staticmethod
    def get_email_regex():
        """
        邮箱正则
        """
        return "^[a-zA-Z0-9_-]+@[a-zA-Z0-9_-]+(\\.[a-zA-Z0-9_-]+)+$"

    @staticmethod 
    def get_password_regex():
        """
        密码正则
        """
        return "^\\w{4,32}$"
        
    @staticmethod 
    def get_verify_code_regex():
        """
        验证码正则
        """
        return "^[a-zA-Z\\d]{6}$"
