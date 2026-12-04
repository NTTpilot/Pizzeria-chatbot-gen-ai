class OrderError(Exception):
    """Raised whenever the customer asks for something the rules forbid.

    `code` is machine-readable (the LLM layer switches on it to phrase a refusal),
    `message` is a human sentence, `details` carries useful context (e.g. valid sizes).
    """

    # Initializes a new OrderError instance.
    def __init__(self, code: str, message: str, **details):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = details
