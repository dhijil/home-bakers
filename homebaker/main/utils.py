from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
import logging

logger = logging.getLogger(__name__)

def send_otp_email(email, otp, purpose="registration"):
    """
    Send OTP via Django's email backend (configured for SendGrid in settings)
    purpose: "registration" or "login"
    """
    subject = f"Your {purpose.capitalize()} OTP - Home Baker"
    message_text = f"Your OTP for {purpose} is {otp}. This OTP is valid for 5 minutes."
    html_content = f"""
    <html>
        <body>
            <h2>Your OTP Code</h2>
            <p>Your OTP for {purpose} is <strong style="font-size: 24px; color: #4F46E5;">{otp}</strong></p>
            <p>This OTP is valid for 5 minutes.</p>
            <p>If you didn't request this, please ignore this email.</p>
        </body>
    </html>
    """
    
    try:
        print(f"DEBUG: Attempting to send email to {email} via configured backend...")
        
        # Use Django's send_mail - it will use sendgrid_backend if configured
        send_mail(
            subject=subject,
            message=message_text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            html_message=html_content,
            fail_silently=False,
        )
        
        print(f"DEBUG: Email sent successfully to {email}")
        logger.info(f"OTP email sent to {email}")
        return True
    except Exception as e:
        print(f"DEBUG: ERROR sending OTP email: {e}")
        logger.error(f"Error sending OTP email: {e}")
        
        # Log to file for debugging
        with open('email_debug.log', 'a') as f:
            f.write(f"\n[{timezone.now()}] Email ERROR: {str(e)}\n")
            
        return False
