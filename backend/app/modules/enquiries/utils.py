from datetime import datetime
import secrets


def generate_enquiry_number() -> str:
    current_date = datetime.now()

    year_month = current_date.strftime("%Y%m")

    random_code = secrets.token_hex(3).upper()

    return f"ENQ-{year_month}-{random_code}"