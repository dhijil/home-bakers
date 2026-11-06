"""
Authentication Views with Enhanced Security
Includes: Login with account lock, Email OTP verification, Role-based access
"""

import logging
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import JsonResponse
from django.contrib.auth.models import User
from django.conf import settings
from datetime import timedelta
import random

from .models import UserProfile, AuditLog, BakerProfile, Order
from django.db.models import Sum
from decimal import Decimal
from .forms import PasswordLoginForm, RegistrationForm, BakerRegistrationForm, UserProfileForm, BakerProfileForm
from .utils import send_otp_email
from django.utils import timezone


logger = logging.getLogger(__name__)


def get_client_ip(request):
    """Get client IP address"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def log_audit(user, action, model_name, object_id, description, request=None):
    """Log admin/user actions"""
    AuditLog.objects.create(
        user=user,
        action=action,
        model_name=model_name,
        object_id=str(object_id),
        description=description,
        ip_address=get_client_ip(request) if request else None,
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:200] if request else ''
    )


def login_view(request):
    """Enhanced login view with account lock"""
    if request.user.is_authenticated:
        return redirect('home')
    
    if request.method == 'POST':
        form = PasswordLoginForm(request.POST)
        if form.is_valid():
            phone_number = form.cleaned_data['phone_number']
            password = form.cleaned_data['password']
            
            # Try to get user by phone number (which is the username)
            user = authenticate(request, username=phone_number, password=password)
            
            if user is not None:
                # Check account lock/suspension via profile
                try:
                    profile = user.profile
                    if profile.is_account_locked():
                        messages.error(request, 'Account is locked. Please try again later.')
                        log_audit(user, 'login', 'User', user.id, 'Failed login - Account locked', request)
                        return render(request, 'login.html', {'form': form})
                    
                    if profile.is_suspended:
                        messages.error(request, 'Your account has been suspended. Contact admin.')
                        return render(request, 'login.html', {'form': form})
                    
                    profile.reset_failed_attempts()
                except UserProfile.DoesNotExist:
                    pass
                
                login(request, user)
                messages.success(request, f'Welcome back, {user.first_name or user.username}!')
                log_audit(user, 'login', 'User', user.id, 'Successful login', request)
                
                # Redirect based on role
                next_url = request.GET.get('next', None)
                if next_url:
                    return redirect(next_url)
                
                try:
                    if user.profile.role == 'baker':
                        return redirect('baker_dashboard')
                    elif user.is_staff:
                        return redirect('admin_dashboard')
                except UserProfile.DoesNotExist:
                    pass
                
                return redirect('home')
            else:
                # Handle failed login
                try:
                    user_obj = User.objects.get(username=phone_number)
                    try:
                        profile = user_obj.profile
                        profile.increment_failed_attempts()
                        remaining = 5 - profile.failed_login_attempts
                        if remaining > 0:
                            messages.error(request, f'Invalid credentials. {remaining} attempts remaining.')
                        else:
                            messages.error(request, 'Account locked after 5 failed attempts.')
                    except UserProfile.DoesNotExist:
                            messages.error(request, 'Invalid phone number or password.')
                    log_audit(user_obj, 'login', 'User', user_obj.id, 'Failed login - Invalid credentials', request)
                except User.DoesNotExist:
                    messages.error(request, 'Invalid phone number or password.')
    else:
        form = PasswordLoginForm()
    
    return render(request, 'login.html', {'form': form})


def logout_view(request):
    """Logout view"""
    if request.user.is_authenticated:
        log_audit(request.user, 'logout', 'User', request.user.id, 'User logged out', request)
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('home')


def register(request):
    """
    Registration view with email OTP verification.
    - Creates user with is_active=False
    - Sends OTP to user's email
    - Stores email in session for OTP verification page
    - Redirects to verify_otp
    """
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        role = request.POST.get('role', 'customer')
        print(f"DEBUG: Role selected: {role}")
        print(f"DEBUG: POST data: {request.POST}")

        if role == 'baker':
            form = BakerRegistrationForm(request.POST, request.FILES)
            print("DEBUG: Using BakerRegistrationForm")
        else:
            form = RegistrationForm(request.POST)
            print("DEBUG: Using RegistrationForm")

        if form.is_valid():
            print("DEBUG: Form is valid")
            # Create user with phone number as username
            phone_number = form.cleaned_data['phone_number']
            email = form.cleaned_data['email']
            user = User.objects.create_user(
                username=phone_number,
                email=email, 
                password=form.cleaned_data['password1'],
                first_name=form.cleaned_data.get('full_name', ''),
                is_active=False, # Wait for OTP
            )

            # Generate OTP
            otp = str(random.randint(100000, 999999))
            
            # Create user profile
            profile = UserProfile.objects.create(
                user=user,
                phone_number=phone_number,
                role=form.cleaned_data['role'],
                is_phone_verified=False,
                email_otp=otp,
                otp_expiry=timezone.now() + timedelta(minutes=5)
            )

            # Store phone in session for verification
            request.session['verify_phone'] = phone_number
            request.session['verify_type'] = 'registration'

            # Send OTP
            sent = send_otp_email(email, otp, purpose="registration")
            if not sent:
                messages.warning(request, "Registration successful, but we couldn't send the verification email. Please check the server logs or try resending.")
            else:
                messages.success(request, "OTP has been sent to your email. Please verify to complete registration.")

            # Create baker profile if baker
            if role == 'baker':
                try:
                    BakerProfile.objects.create(
                        user_profile=profile,
                        shop_name=form.cleaned_data['shop_name'],
                        address=form.cleaned_data['address'],
                        city=form.cleaned_data['city'],
                        pincode=form.cleaned_data['pincode'],
                        license_number=form.cleaned_data.get('license_number', ''),
                        fssai_certificate=form.cleaned_data.get('fssai_certificate'),
                        status='pending',
                    )
                    # print("DEBUG: BakerProfile created")
                except Exception as e:
                    # print(f"DEBUG: Error creating BakerProfile: {e}")
                    pass

            # Redirect to OTP verification
            return redirect('verify_otp')
        else:
            print(f"DEBUG: Form errors: {form.errors}")
            messages.error(request, "Please correct the errors below.")
    else:
        # Use BakerRegistrationForm for GET so all fields (including baker ones) are rendered
        # Hidden by JS initially for non-bakers
        form = BakerRegistrationForm()

    return render(request, 'register.html', {'form': form})


@login_required
def profile(request):
    """
    Profile view for viewing and editing user details.
    Handles both Customer and Baker profiles.
    """
    user = request.user
    
    # Get user profile safely
    try:
        user_profile = user.profile
    except UserProfile.DoesNotExist:
        # Create profile if it doesn't exist (should exist on registration but just in case)
        user_profile = UserProfile.objects.create(user=user, phone_number=user.username)

    # Check if user is a baker
    is_baker = user_profile.role == 'baker'
    baker_profile = None
    if is_baker:
        try:
            baker_profile = user_profile.baker_profile
        except BakerProfile.DoesNotExist:
            pass

    # Calculate Total Revenue (Lifetime)
    calculated_total_revenue = Decimal('0.00')
    if is_baker:
        calculated_total_revenue = Order.objects.filter(
            items__cake__baker=user,
            payment_status='paid'
        ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')

    if request.method == 'POST':
        # Default forms
        user_form = UserProfileForm(request.POST, request.FILES, instance=user)
        baker_form = None

        if is_baker and baker_profile:
            baker_form = BakerProfileForm(request.POST, request.FILES, instance=baker_profile)
        
        # Validation
        valid = user_form.is_valid()
        if baker_form:
            valid = valid and baker_form.is_valid()
        
        print(f"DEBUG: request.FILES: {request.FILES.keys()}")
        print(f"DEBUG: user_form valid: {user_form.is_valid()}")
        if not user_form.is_valid():
             print(f"DEBUG: user_form errors: {user_form.errors}")
        
        if valid:
            user_form.save()
            
            # Explicitly handle profile picture upload to ensure it's saved
            if 'profile_picture' in request.FILES:
                profile = user.profile
                profile.profile_picture = request.FILES['profile_picture']
                profile.save()
                
            if baker_form:
                baker_form.save()
            
            messages.success(request, 'Profile updated successfully!')
            return redirect('profile')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        # Initial forms
        user_form = UserProfileForm(instance=user)
        baker_form = None
        if is_baker and baker_profile:
            baker_form = BakerProfileForm(instance=baker_profile)
    
    context = {
        'user_form': user_form,
        'baker_form': baker_form,
        'is_baker': is_baker,
        'baker_form': baker_form,
        'is_baker': is_baker,
        'baker_profile': baker_profile, # For read-only fields display
        'total_revenue': calculated_total_revenue,
    }
    return render(request, 'profile.html', context)


@login_required
def remove_profile_picture(request):
    """Remove user's profile picture"""
    try:
        user_profile = request.user.profile
        if user_profile.profile_picture:
            user_profile.profile_picture.delete(save=False)
            user_profile.profile_picture = None
            user_profile.save()
            messages.success(request, "Profile picture removed.")
    except UserProfile.DoesNotExist:
        pass
    
    return redirect('profile')

def verify_otp(request):
    """Verify registration or login OTP"""
    phone = request.session.get('verify_phone')
    verify_type = request.session.get('verify_type', 'registration')
    
    if not phone:
        messages.error(request, "Session expired. Please try again.")
        return redirect('login')
        
    if request.method == 'POST':
        otp_received = request.POST.get('otp')
        try:
            user = User.objects.get(username=phone)
            profile = user.profile
            
            if profile.email_otp == otp_received and timezone.now() < profile.otp_expiry:
                # Success
                profile.email_otp = None
                profile.otp_expiry = None
                profile.is_phone_verified = True # Mark as verified
                profile.save()
                
                if verify_type == 'registration':
                    user.is_active = True
                    user.save()
                    log_audit(user, 'verify', 'User', user.id, 'User email/phone verified via OTP', request)
                
                login(request, user)
                messages.success(request, f"Welcome, {user.first_name or user.username}!")
                
                # Cleanup session
                if 'verify_phone' in request.session: del request.session['verify_phone']
                if 'verify_type' in request.session: del request.session['verify_type']
                
                if user.is_staff:
                    return redirect('admin_dashboard')
                if user.profile.role == 'baker':
                    return redirect('baker_dashboard')
                return redirect('home')
            else:
                messages.error(request, "Invalid or expired OTP.")
        except User.DoesNotExist:
            messages.error(request, "User not found.")
            return redirect('register')
            
    return render(request, 'verify_otp.html', {'phone': phone, 'type': verify_type})

def resend_otp(request):
    """Resend OTP to user's email"""
    phone = request.session.get('verify_phone')
    if not phone:
        return JsonResponse({'status': 'error', 'message': 'Session expired'}, status=400)
        
    try:
        user = User.objects.get(username=phone)
        profile = user.profile
        otp = str(random.randint(100000, 999999))
        profile.email_otp = otp
        profile.otp_expiry = timezone.now() + timedelta(minutes=5)
        profile.save()
        
        send_otp_email(user.email, otp, purpose=request.session.get('verify_type', 'registration'))
        return JsonResponse({'status': 'success', 'message': 'New OTP sent to your email.'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

def send_login_otp(request):
    """AJAX view to send OTP for login"""
    if request.method == 'POST':
        phone = request.POST.get('phone_number')
        try:
            user = User.objects.get(username=phone)
            # Check if user is active
            if not user.is_active:
                return JsonResponse({'status': 'error', 'message': 'Account is not verified. Please register or verify your email.'})
                
            profile = user.profile
            otp = str(random.randint(100000, 999999))
            profile.email_otp = otp
            profile.otp_expiry = timezone.now() + timedelta(minutes=5)
            profile.save()
            
            # Store in session for verification
            request.session['verify_phone'] = phone
            request.session['verify_type'] = 'login'
            
            sent = send_otp_email(user.email, otp, purpose="login")
            if sent:
                return JsonResponse({'status': 'success', 'message': f'OTP sent to {user.email[:3]}...{user.email[-4:]}'})
            else:
                return JsonResponse({'status': 'error', 'message': 'Failed to send OTP email. Please try again later.'})
        except User.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Phone number not found.'})
    return JsonResponse({'status': 'error', 'message': 'Invalid request.'})






