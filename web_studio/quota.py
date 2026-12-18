"""Fail-closed classification boundary. No transport, credentials, or auto-reset."""
REASONS = ('quota', 'rate_limit', 'billing')


class QuotaStop(Exception):
    def __init__(self, reason):
        if reason not in REASONS:
            raise ValueError('Invalid quota guard reason')
        self.reason = reason
        super().__init__(reason)


def check_spend_signal(status, code):
    """Interpret only normalized status and code, never inspect or save provider prose."""
    if status == 402 or code in ('billing_hard_limit_reached', 'billing_not_active', 'payment_required'):
        raise QuotaStop('billing')
    if code in ('insufficient_quota', 'quota_exceeded', 'usage_limit_reached'):
        raise QuotaStop('quota')
    if status == 429 or code == 'rate_limit_exceeded':
        raise QuotaStop('rate_limit')
