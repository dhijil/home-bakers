from django.contrib import admin
from django.utils.html import format_html
from .models import (
    UserProfile, BakerProfile, Cake, CakeSize, Order, OrderItem,
    Expense, Review, Wallet, Notification, AuditLog, OTP
)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'phone_number', 'role', 'is_phone_verified', 'is_suspended', 'failed_login_attempts', 'created_at']
    list_filter = ['role', 'is_phone_verified', 'is_suspended', 'created_at']
    search_fields = ['user__username', 'user__email', 'phone_number']
    readonly_fields = ['created_at', 'updated_at']
    actions = ['suspend_accounts', 'unsuspend_accounts', 'unlock_accounts']
    
    def suspend_accounts(self, request, queryset):
        queryset.update(is_suspended=True)
        self.message_user(request, f"{queryset.count()} accounts suspended.")
    suspend_accounts.short_description = "Suspend selected accounts"
    
    def unsuspend_accounts(self, request, queryset):
        queryset.update(is_suspended=False)
        self.message_user(request, f"{queryset.count()} accounts unsuspended.")
    unsuspend_accounts.short_description = "Unsuspend selected accounts"
    
    def unlock_accounts(self, request, queryset):
        for profile in queryset:
            profile.unlock_account()
        self.message_user(request, f"{queryset.count()} accounts unlocked.")
    unlock_accounts.short_description = "Unlock selected accounts"


@admin.register(BakerProfile)
class BakerProfileAdmin(admin.ModelAdmin):
    list_display = ['shop_name', 'user_profile', 'status', 'city', 'total_revenue', 'average_rating', 'created_at']
    list_filter = ['status', 'city', 'created_at']
    search_fields = ['shop_name', 'user_profile__user__username', 'address']
    readonly_fields = ['total_revenue', 'total_profit', 'average_rating', 'total_reviews', 'created_at', 'updated_at']
    actions = ['approve_bakers', 'reject_bakers', 'suspend_bakers']
    
    def approve_bakers(self, request, queryset):
        queryset.update(status='approved')
        self.message_user(request, f"{queryset.count()} bakers approved.")
    approve_bakers.short_description = "Approve selected bakers"
    
    def reject_bakers(self, request, queryset):
        queryset.update(status='rejected')
        self.message_user(request, f"{queryset.count()} bakers rejected.")
    reject_bakers.short_description = "Reject selected bakers"
    
    def suspend_bakers(self, request, queryset):
        queryset.update(status='suspended')
        self.message_user(request, f"{queryset.count()} bakers suspended.")
    suspend_bakers.short_description = "Suspend selected bakers"


@admin.register(CakeSize)
class CakeSizeAdmin(admin.ModelAdmin):
    list_display = ['size', 'multiplier']
    list_editable = ['multiplier']


@admin.register(Cake)
class CakeAdmin(admin.ModelAdmin):
    list_display = ['name', 'flavor', 'occasion', 'price', 'stock_quantity', 'is_available', 'average_rating', 'order_count', 'created_at']
    list_filter = ['flavor', 'occasion', 'is_available', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['views_count', 'order_count', 'average_rating', 'total_reviews', 'created_at', 'updated_at']
    list_editable = ['is_available', 'stock_quantity']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['order_id', 'customer', 'get_items_count', 'total_amount', 'status', 'payment_status', 'delivery_date', 'created_at']
    list_filter = ['status', 'payment_status', 'delivery_date', 'created_at']
    search_fields = ['order_id', 'customer__username', 'customer__email']
    readonly_fields = ['order_id', 'created_at', 'updated_at', 'status_updated_at']
    date_hierarchy = 'created_at'
    
    def get_items_count(self, obj):
        return obj.items.count()
    get_items_count.short_description = 'Items'


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'cake', 'size', 'quantity', 'unit_price', 'subtotal']
    list_filter = ['order__status', 'cake']
    search_fields = ['order__order_id', 'cake__name']


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ['baker', 'category', 'description', 'amount', 'expense_date', 'created_at']
    list_filter = ['category', 'expense_date', 'created_at']
    search_fields = ['description', 'baker__username']
    date_hierarchy = 'expense_date'


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['customer', 'cake', 'rating', 'is_approved', 'helpful_count', 'created_at']
    list_filter = ['rating', 'is_approved', 'created_at']
    search_fields = ['customer__username', 'cake__name', 'comment']
    readonly_fields = ['created_at', 'updated_at']
    list_editable = ['is_approved']


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ['user', 'transaction_type', 'amount', 'source', 'balance_after', 'created_at']
    list_filter = ['transaction_type', 'source', 'created_at']
    search_fields = ['user__username', 'description']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['user', 'notification_type', 'title', 'is_read', 'created_at']
    list_filter = ['notification_type', 'is_read', 'created_at']
    search_fields = ['user__username', 'title', 'message']
    readonly_fields = ['created_at']
    list_editable = ['is_read']


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'action', 'model_name', 'object_id', 'ip_address', 'created_at']
    list_filter = ['action', 'model_name', 'created_at']
    search_fields = ['user__username', 'description', 'object_id']
    readonly_fields = ['user', 'action', 'model_name', 'object_id', 'description', 'ip_address', 'user_agent', 'created_at']
    date_hierarchy = 'created_at'





@admin.register(OTP)
class OTPAdmin(admin.ModelAdmin):
    list_display = ['phone_number', 'otp_code', 'is_verified', 'is_expired', 'created_at', 'expires_at']
    list_filter = ['is_verified', 'created_at']
    search_fields = ['phone_number']
    readonly_fields = ['created_at']
    
    def is_expired(self, obj):
        return obj.is_expired()
    is_expired.boolean = True
    is_expired.short_description = 'Expired'
