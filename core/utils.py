import random
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings
from .models import EmailToken


def generate_and_send_otp(user, purpose):
    # Delete old tokens
    EmailToken.objects.filter(user=user, purpose=purpose).delete()

    # Generate code
    code = str(random.randint(100000, 999999))
    EmailToken.objects.create(user=user, code=code, purpose=purpose)

    # Format purpose (e.g., 'login' -> 'LOGIN')
    purpose_display = purpose.upper()

    # Email details
    subject = f"PROJECT DV - {purpose_display} Verification Code"
    from_email = settings.DEFAULT_FROM_EMAIL
    to_email = [user.email]

    # Plain text fallback (for old phones)
    text_content = f"PROJECT DV\n\nYour 6-digit {purpose_display} code is: {code}\n\nThis code expires in 30 minutes."

    # HTML content
    html_content = render_to_string('core/email_otp.html', {
        'code': code,
        'purpose_display': purpose_display,
    })

    # Send email
    msg = EmailMultiAlternatives(subject, text_content, from_email, to_email)
    msg.attach_alternative(html_content, "text/html")
    msg.send()