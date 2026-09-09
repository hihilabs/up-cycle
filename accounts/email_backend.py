"""Same as Django's SMTP backend, but skips TLS certificate verification.
Only used for EMAIL_HOST=localhost: the connection never leaves the loopback
interface, and this box's Postfix presents Plesk's generic self-signed
placeholder cert rather than one issued for this domain, so there's nothing
real to verify against."""
import ssl

from django.core.mail.backends.smtp import EmailBackend as SMTPEmailBackend


class LocalEmailBackend(SMTPEmailBackend):
    @property
    def ssl_context(self):
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context
