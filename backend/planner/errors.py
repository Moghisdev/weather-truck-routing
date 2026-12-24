class PlannerError(Exception):
    """An expected failure whose message is safe to show to the driver."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status
