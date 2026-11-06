"""
Admin Module Views (Dark Theme Panel)
Includes: Admin Dashboard, System Analytics, User Management, Baker Approval
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db.models import Q, Count, Sum, Avg
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
from .models import (
    User, UserProfile, BakerProfile, Cake, Order, Expense, Review,
    Wallet, Notification, AuditLog
)
from .ai_utils import BusinessInsights
from .views_auth import log_audit


def is_admin(user):
    """Check if user is admin/staff"""
    return user.is_authenticated and user.is_staff


@login_required
@user_passes_test(is_admin)
def admin_dashboard(request):
    """Admin dashboard with system analytics"""
    # System KPIs
    total_users = User.objects.count()
    total_customers = UserProfile.objects.filter(role='customer').count()
    total_bakers = UserProfile.objects.filter(role='baker').count()
    total_orders = Order.objects.count()
    
    # Revenue overview
    total_revenue = Order.objects.filter(
        payment_status='paid'
    ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    
    monthly_revenue = Order.objects.filter(
        created_at__gte=timezone.now().replace(day=1),
        payment_status='paid'
    ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    
    # Platform commission
    total_commission = Decimal('0.00')
    for baker_profile in BakerProfile.objects.all():
        baker_revenue = Order.objects.filter(
            items__cake__baker=baker_profile.user_profile.user,
            payment_status='paid'
        ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        commission = baker_revenue * (baker_profile.commission_rate / 100)
        total_commission += commission
    
    # Pending baker approvals
    pending_bakers = BakerProfile.objects.filter(status='pending').count()
    
    # Recent activity
    recent_orders = Order.objects.order_by('-created_at')[:10]
    recent_audit_logs = AuditLog.objects.order_by('-created_at')[:10]
    
    # Chart data
    chart_data = get_admin_chart_data()
    # Convert to JSON for template
    import json
    from django.core.serializers.json import DjangoJSONEncoder
    chart_data_json = json.dumps(chart_data, cls=DjangoJSONEncoder)
    
    context = {
        'total_users': total_users,
        'total_customers': total_customers,
        'total_bakers': total_bakers,
        'total_orders': total_orders,
        'total_revenue': total_revenue,
        'monthly_revenue': monthly_revenue,
        'total_commission': total_commission,
        'pending_bakers': pending_bakers,
        'recent_orders': recent_orders,
        'recent_audit_logs': recent_audit_logs,
        'chart_data': chart_data_json,
    }
    return render(request, 'admin_dashboard.html', context)


def get_admin_chart_data():
    """Get data for admin charts"""
    # Revenue over last 6 months
    monthly_revenue = []
    for i in range(5, -1, -1):
        month_start = (timezone.now() - timedelta(days=30*i)).replace(day=1, hour=0, minute=0, second=0)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        revenue = Order.objects.filter(
            created_at__gte=month_start,
            created_at__lte=month_end,
            payment_status='paid'
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        
        monthly_revenue.append({
            'month': month_start.strftime('%b %Y'),
            'revenue': float(revenue)
        })
    
    # User growth
    user_growth = []
    for i in range(5, -1, -1):
        month_start = (timezone.now() - timedelta(days=30*i)).replace(day=1, hour=0, minute=0, second=0)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        users = User.objects.filter(
            date_joined__gte=month_start,
            date_joined__lte=month_end
        ).count()
        
        user_growth.append({
            'month': month_start.strftime('%b %Y'),
            'users': users
        })
    
    # Order status distribution
    status_distribution = []
    for status_code, status_name in Order.STATUS_CHOICES:
        count = Order.objects.filter(status=status_code).count()
        status_distribution.append({
            'status': status_name,
            'count': count
        })
    
    return {
        'monthly_revenue': monthly_revenue,
        'user_growth': user_growth,
        'status_distribution': status_distribution,
    }


@login_required
@user_passes_test(is_admin)
def admin_users(request):
    """Manage users"""
    users = User.objects.all().order_by('-date_joined')
    
    # Filter by role
    role_filter = request.GET.get('role', '')
    if role_filter:
        users = users.filter(profile__role=role_filter)
    
    # Search
    search_query = request.GET.get('search', '')
    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(first_name__icontains=search_query)
        )
    
    context = {
        'users': users,
        'role_filter': role_filter,
        'search_query': search_query,
    }
    return render(request, 'admin_users.html', context)


@login_required
@user_passes_test(is_admin)
def admin_bakers(request):
    """Manage bakers and approvals"""
    bakers = BakerProfile.objects.all().order_by('-created_at')
    
    # Filter by status
    status_filter = request.GET.get('status', '')
    if status_filter:
        bakers = bakers.filter(status=status_filter)
    
    context = {
        'bakers': bakers,
        'status_filter': status_filter,
    }
    return render(request, 'admin_bakers.html', context)


@login_required
@user_passes_test(is_admin)
def admin_approve_baker(request, baker_id):
    """Approve baker"""
    baker_profile = get_object_or_404(BakerProfile, id=baker_id)
    
    if request.method == 'POST':
        baker_profile.status = 'approved'
        baker_profile.save()
        
        # Create notification
        Notification.objects.create(
            user=baker_profile.user_profile.user,
            notification_type='baker_approved',
            title='Baker Account Approved',
            message='Your baker account has been approved. You can now start managing your cakes!'
        )
        
        log_audit(
            request.user, 'approve', 'BakerProfile', baker_id,
            f'Approved baker: {baker_profile.shop_name}', request
        )
        
        messages.success(request, f'Baker {baker_profile.shop_name} approved successfully!')
    
    return redirect('admin_bakers')


@login_required
@user_passes_test(is_admin)
def admin_reject_baker(request, baker_id):
    """Reject baker"""
    baker_profile = get_object_or_404(BakerProfile, id=baker_id)
    
    if request.method == 'POST':
        baker_profile.status = 'rejected'
        baker_profile.save()
        
        # Create notification
        Notification.objects.create(
            user=baker_profile.user_profile.user,
            notification_type='baker_rejected',
            title='Baker Account Rejected',
            message='Your baker account application has been rejected. Please contact support for more information.'
        )
        
        log_audit(
            request.user, 'reject', 'BakerProfile', baker_id,
            f'Rejected baker: {baker_profile.shop_name}', request
        )
        
        messages.success(request, f'Baker {baker_profile.shop_name} rejected.')
    
    return redirect('admin_bakers')


@login_required
@user_passes_test(is_admin)
def admin_suspend_user(request, user_id):
    """Suspend user account"""
    user = get_object_or_404(User, id=user_id)
    
    if request.method == 'POST':
        try:
            profile = user.profile
            profile.is_suspended = True
            profile.save()
            
            log_audit(
                request.user, 'suspend', 'User', user_id,
                f'Suspended user: {user.username}', request
            )
            
            messages.success(request, f'User {user.username} suspended.')
        except UserProfile.DoesNotExist:
            messages.error(request, 'User profile not found.')
    
    return redirect('admin_users')


@login_required
@user_passes_test(is_admin)
def admin_unsuspend_user(request, user_id):
    """Unsuspend user account"""
    user = get_object_or_404(User, id=user_id)
    
    if request.method == 'POST':
        try:
            profile = user.profile
            profile.is_suspended = False
            profile.save()
            
            log_audit(
                request.user, 'unsuspend', 'User', user_id,
                f'Unsuspended user: {user.username}', request
            )
            
            messages.success(request, f'User {user.username} unsuspended.')
        except UserProfile.DoesNotExist:
            messages.error(request, 'User profile not found.')
    
    return redirect('admin_users')


@login_required
@user_passes_test(is_admin)
def admin_audit_logs(request):
    """View audit logs"""
    logs = AuditLog.objects.all().order_by('-created_at')[:100]
    
    # Filter by action
    action_filter = request.GET.get('action', '')
    if action_filter:
        logs = logs.filter(action=action_filter)
    
    context = {
        'logs': logs,
        'action_filter': action_filter,
    }
    return render(request, 'admin_audit_logs.html', context)


@login_required
@user_passes_test(is_admin)
def admin_analytics(request):
    """Advanced analytics page"""
    # Revenue analytics
    revenue_data = BusinessInsights.get_revenue_analytics(days=30)
    
    # Growth prediction
    growth_data = BusinessInsights.get_growth_prediction(days=30)
    
    # Top selling cakes
    top_cakes = Cake.objects.annotate(
        order_count=Count('order_items')
    ).order_by('-order_count')[:10]
    
    # Top bakers
    top_bakers = BakerProfile.objects.order_by('-total_revenue')[:10]
    
    context = {
        'revenue_data': revenue_data,
        'growth_data': growth_data,
        'top_cakes': top_cakes,
        'top_bakers': top_bakers,
    }
    return render(request, 'admin_analytics.html', context)
