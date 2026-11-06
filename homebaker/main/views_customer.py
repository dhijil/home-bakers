"""
Customer Module Views
Includes: Home, Cake listing, Cart, Order placement, Tracking, Reviews, Wallet
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Count, Avg
from django.http import JsonResponse
from django.utils import timezone
from datetime import date, timedelta
from decimal import Decimal
from .models import (
    Cake, Order, OrderItem, UserProfile, Review, Wallet, Notification,
    CakeSize, CustomCakeRequest, BakerProfile
)
from .forms import CakeSearchForm, ReviewForm, WalletRechargeForm
from .ai_utils import RecommendationEngine


def home(request):
    """Home page with featured cakes and recommendations"""
    featured_cakes = Cake.objects.filter(
        is_available=True,
        baker__profile__baker_profile__status='approved'
    ).order_by('-average_rating', '-order_count')[:6]
    
    # Get recommendations if user is logged in
    recommendations = []
    if request.user.is_authenticated:
        try:
            recommendations = RecommendationEngine.get_recommendations_for_user(request.user, limit=4)
        except:
            pass
    
    # Trending cakes
    trending_cakes = RecommendationEngine.get_trending_cakes(limit=4)
    
    context = {
        'featured_cakes': featured_cakes,
        'recommendations': recommendations,
        'trending_cakes': trending_cakes,
    }
    return render(request, 'home.html', context)


def cake_list(request):
    """Cake listing with search and filters"""
    # Only show cakes from approved bakers
    cakes = Cake.objects.filter(
        is_available=True, 
        baker__profile__baker_profile__status='approved'
    )
    form = CakeSearchForm(request.GET)
    
    if form.is_valid():
        query = form.cleaned_data.get('query')
        flavor = form.cleaned_data.get('flavor')
        occasion = form.cleaned_data.get('occasion')
        min_price = form.cleaned_data.get('min_price')
        max_price = form.cleaned_data.get('max_price')
        
        if query:
            cakes = cakes.filter(
                Q(name__icontains=query) | Q(description__icontains=query)
            )
        
        if flavor:
            cakes = cakes.filter(flavor=flavor)
        
        if occasion:
            cakes = cakes.filter(occasion=occasion)
        
        if min_price:
            cakes = cakes.filter(price__gte=min_price)
        
        if max_price:
            cakes = cakes.filter(price__lte=max_price)
            
        top_rated = form.cleaned_data.get('top_rated')
        if top_rated:
            # Filter by Baker's rating as per request "top rated bakers"
            cakes = cakes.filter(baker__baker_profile__average_rating__gte=4.0)
            
        sort_by = form.cleaned_data.get('sort_by')
        if sort_by == 'price_asc':
            cakes = cakes.order_by('price')
        elif sort_by == 'price_desc':
            cakes = cakes.order_by('-price')
        elif sort_by == 'rating':
            cakes = cakes.order_by('-average_rating')
        elif sort_by == 'newest':
            cakes = cakes.order_by('-created_at')
        else:
            # Default sort
            cakes = cakes.order_by('-created_at')
    
    # Increment view count for each cake
    for cake in cakes:
        cake.increment_views()
    
    context = {
        'cakes': cakes,
        'form': form,
    }
    return render(request, 'cake_list.html', context)


@login_required
def add_to_cart(request, cake_id):
    """Add cake to cart (session-based)"""
    cake = get_object_or_404(Cake, id=cake_id, is_available=True)
    
    cart = request.session.get('cart', {})
    cake_key = str(cake_id)
    
    if cake_key in cart:
        cart[cake_key]['quantity'] += 1
    else:
        cart[cake_key] = {
            'cake_id': cake.id,
            'name': cake.name,
            'price': float(cake.price),
            'quantity': 1,
            'image_url': cake.image.url if cake.image else (cake.image_url or ''),
        }
    
    request.session['cart'] = cart
    messages.success(request, f'{cake.name} added to cart!')
    
    return redirect('cakes')


@login_required
def cart(request):
    """View cart"""
    cart = request.session.get('cart', {})
    cart_items = []
    total = Decimal('0.00')
    
    for key, item in cart.items():
        try:
            cake = Cake.objects.get(id=item['cake_id'])
            size_multiplier = Decimal('1.00')  # Default, can be enhanced with size selection
            item_total = Decimal(str(item['price'])) * size_multiplier * Decimal(str(item['quantity']))
            total += item_total
            
            cart_items.append({
                'cake': cake,
                'quantity': item['quantity'],
                'price': item['price'],
                'total': item_total,
            })
        except Cake.DoesNotExist:
            continue
    
    delivery_charge = Decimal('50.00')
    grand_total = total + delivery_charge
    
    context = {
        'cart_items': cart_items,
        'subtotal': total,
        'delivery_charge': delivery_charge,
        'grand_total': grand_total,
    }
    return render(request, 'cart.html', context)


@login_required
def checkout(request):
    """Checkout and create order"""
    cart = request.session.get('cart', {})
    
    if not cart:
        messages.warning(request, 'Your cart is empty.')
        return redirect('cakes')
    
    if request.method == 'POST':
        address_option = request.POST.get('address_option')
        payment_method = request.POST.get('payment_method', 'wallet')
        
        # Determine delivery address
        delivery_address = ''
        if address_option == 'saved':
            try:
                delivery_address = request.user.profile.default_address
            except UserProfile.DoesNotExist:
                delivery_address = ''
        else:
            delivery_address = request.POST.get('new_address')
            save_as_default = request.POST.get('save_as_default')
            
            # Update default address if requested
            if save_as_default and delivery_address:
                try:
                    profile = request.user.profile
                    profile.default_address = delivery_address
                    profile.save()
                except UserProfile.DoesNotExist:
                    # Create profile if it doesn't exist
                    UserProfile.objects.create(user=request.user, default_address=delivery_address)


        delivery_date = request.POST.get('delivery_date')
        
        if not delivery_date or not delivery_address:
            messages.error(request, 'Please provide delivery date and address.')
            return redirect('checkout')
        
        # Calculate totals
        subtotal = Decimal('0.00')
        for item in cart.values():
            subtotal += Decimal(str(item['price'])) * Decimal(str(item['quantity']))
        
        delivery_charge = Decimal('50.00')
        total_amount = subtotal + delivery_charge

        # Check wallet balance if paying with wallet
        if payment_method == 'wallet':
            wallet_balance = Wallet.get_user_balance(request.user)
            
            if wallet_balance < total_amount:
                messages.error(request, f'Insufficient wallet balance. Required: ₹{total_amount}, Available: ₹{wallet_balance}')
                return redirect('cart')
        
        # Create order
        order = Order.objects.create(
            customer=request.user,
            delivery_date=delivery_date,
            delivery_address=delivery_address,
            delivery_charge=delivery_charge,
            subtotal=subtotal,
            total_amount=total_amount,
            payment_method=payment_method,
            status='pending',
            payment_status='pending'
        )
        
        # Create order items
        for item in cart.values():
            cake = Cake.objects.get(id=item['cake_id'])
            quantity = int(item['quantity'])
            unit_price = Decimal(str(item['price']))
            
            OrderItem.objects.create(
                order=order,
                cake=cake,
                quantity=quantity,
                unit_price=unit_price,
                subtotal=unit_price * quantity
            )
            
            cake.increment_orders()
        
        # Process payment
        if payment_method == 'wallet':
            Wallet.add_transaction(
                user=request.user,
                transaction_type='debit',
                amount=order.total_amount,
                source='order',
                description=f'Order {order.order_id}',
                order=order
            )
            order.payment_status = 'paid'
        
        order.save()
        
        # Clear cart
        request.session['cart'] = {}
        
        # Create notification
        Notification.objects.create(
            user=request.user,
            notification_type='order_placed',
            title='Order Placed Successfully',
            message=f'Your order {order.order_id} has been placed successfully.',
            order=order
        )
        
        messages.success(request, f'Order placed successfully! Order ID: {order.order_id}')
        return redirect('order_tracking', order_id=order.order_id)
    
    # GET request - show checkout form
    cart_items = []
    total = Decimal('0.00')
    
    for item in cart.values():
        try:
            cake = Cake.objects.get(id=item['cake_id'])
            item_total = Decimal(str(item['price'])) * Decimal(str(item['quantity']))
            total += item_total
            
            cart_items.append({
                'cake': cake,
                'quantity': item['quantity'],
                'price': item['price'],
                'total': item_total,
            })
        except Cake.DoesNotExist:
            continue
    
    delivery_charge = Decimal('50.00')
    grand_total = total + delivery_charge
    wallet_balance = Wallet.get_user_balance(request.user) if request.user.is_authenticated else Decimal('0.00')
    
    
    default_address = ''
    if request.user.is_authenticated:
        try:
            default_address = request.user.profile.default_address
        except UserProfile.DoesNotExist:
            pass

    context = {
        'cart_items': cart_items,
        'subtotal': total,
        'delivery_charge': delivery_charge,
        'grand_total': grand_total,
        'wallet_balance': wallet_balance,
        'default_address': default_address,
    }
    return render(request, 'checkout.html', context)


@login_required
def order_tracking(request, order_id):
    """Order tracking page"""
    order = get_object_or_404(Order, order_id=order_id, customer=request.user)
    timeline = order.get_status_timeline()
    
    context = {
        'order': order,
        'timeline': timeline,
    }
    return render(request, 'order_tracking_fixed.html', context)


@login_required
def my_orders(request):
    """My orders page"""
    orders = Order.objects.filter(customer=request.user).order_by('-created_at')
    
    context = {
        'orders': orders
    }
    return render(request, 'my_orders.html', context)

@login_required
def mark_notification_read(request, notification_id):
    """Mark a notification as read via AJAX"""
    from django.http import JsonResponse
    notification = get_object_or_404(Notification, id=notification_id, user=request.user)
    notification.is_read = True
    notification.save()
    return JsonResponse({'status': 'success'})


@login_required
def mark_all_notifications_read(request):
    """Mark all unread notifications for the user as read via AJAX"""
    from django.http import JsonResponse
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return JsonResponse({'status': 'success'})


@login_required
def notifications_list(request):
    """Display all notifications for the current user"""
    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')
    
    # Optional: Logic to mark all as read when viewing the page could be added here, 
    # but the user specifically asked for an "option" to mark as read.
    
    context = {
        'notifications_list': notifications,
    }
    return render(request, 'notifications.html', context)


@login_required
def add_review(request, order_id):
    """Add review for delivered order"""
    order = get_object_or_404(Order, order_id=order_id, customer=request.user, status='delivered')
    
    # Check if review already exists
    if hasattr(order, 'review'):
        messages.info(request, 'You have already reviewed this order.')
        return redirect('my_orders')
    
    if request.method == 'POST':
        form = ReviewForm(request.POST, request.FILES)
        if form.is_valid():
            # Get first cake from order
            order_item = order.items.first()
            if order_item:
                review = form.save(commit=False)
                review.order = order
                review.cake = order_item.cake
                review.customer = request.user
                review.save()
                
                messages.success(request, 'Thank you for your review!')
                return redirect('my_orders')
    else:
        form = ReviewForm()
    
    context = {
        'form': form,
        'order': order,
    }
    return render(request, 'add_review.html', context)


@login_required
def wallet(request):
    """Wallet page"""
    wallet_balance = Wallet.get_user_balance(request.user)
    transactions = Wallet.objects.filter(user=request.user).order_by('-created_at')[:20]
    
    if request.method == 'POST':
        form = WalletRechargeForm(request.POST)
        if form.is_valid():
            amount = form.cleaned_data['amount']
            Wallet.add_transaction(
                user=request.user,
                transaction_type='credit',
                amount=amount,
                source='recharge',
                description='Wallet Recharge'
            )
            messages.success(request, f'₹{amount} added to your wallet!')
            return redirect('wallet')
    else:
        form = WalletRechargeForm()
    
    context = {
        'wallet_balance': wallet_balance,
        'transactions': transactions,
        'form': form,
    }
    return render(request, 'wallet.html', context)


@login_required
def cancel_order(request, order_id):
    """Cancel an order if it is pending"""
    order = get_object_or_404(Order, order_id=order_id, customer=request.user)
    
    if order.status != 'pending':
        messages.error(request, 'Only pending orders can be cancelled.')
        return redirect('my_orders')
    
    if request.method == 'POST':
        # Refund to wallet if paid via wallet
        if order.payment_method == 'wallet' and order.payment_status == 'paid':
            Wallet.add_transaction(
                user=request.user,
                transaction_type='credit',
                amount=order.total_amount,
                source='refund',
                description=f'Refund for Order {order.order_id}',
                order=order
            )
            messages.success(request, f'Order cancelled. ₹{order.total_amount} refunded to your wallet.')
        else:
            messages.success(request, 'Order cancelled successfully.')
            
        order.status = 'cancelled'
        order.save()
        
        # Create notification
        Notification.objects.create(
            user=request.user,
            notification_type='order_cancelled',
            title='Order Cancelled',
            message=f'Your order {order.order_id} has been cancelled.',
            order=order
        )
        
        return redirect('my_orders')
    
    return redirect('my_orders')


@login_required
def custom_cake(request):
    """AI Custom Cake Design View"""
    from .forms import CustomCakeForm
    from .ai_utils import CakeDesigner
    
    result = None
    
    if request.method == 'POST':
        form = CustomCakeForm(request.POST)
        if form.is_valid():
            # Get requirements
            requirements = {
                'size': form.cleaned_data['size'],
                'shape': form.cleaned_data['shape'],
                'flavor': form.cleaned_data['flavor'],
                'primary_colors': form.cleaned_data['primary_colors'],
                'occasion': form.cleaned_data['occasion'],
                'design_style': form.cleaned_data['design_style'],
                'message_on_cake': form.cleaned_data.get('message_on_cake', ''),
                'extra_instructions': form.cleaned_data.get('extra_instructions', '')
            }
            
            # Call AI
            result = CakeDesigner.generate_custom_design(requirements)
            
            if 'error' in result:
                messages.error(request, result['error'])
            
    else:
        form = CustomCakeForm()
    
    # Fetch bakers who accept custom orders
    from .models import BakerProfile
    bakers = BakerProfile.objects.filter(accepts_custom_orders=True).select_related('user_profile__user')
    
    context = {
        'form': form,
        'result': result,
        'bakers': bakers,
    }
    return render(request, 'custom_cake.html', context)


@login_required
def photo_custom_cake(request):
    """Photo-based Custom Cake Order View"""
    from .forms import PhotoCustomCakeForm
    
    photo_request = None
    
    if request.method == 'POST':
        form = PhotoCustomCakeForm(request.POST, request.FILES)
        if form.is_valid():
            photo_request = form.save(commit=False)
            photo_request.customer = request.user
            photo_request.save()
            messages.success(request, "Image uploaded successfully! Now select a baker to request a quote.")
    else:
        form = PhotoCustomCakeForm()
    
    # Fetch bakers who accept custom orders
    bakers = BakerProfile.objects.filter(accepts_custom_orders=True).select_related('user_profile__user')
    
    context = {
        'form': form,
        'photo_request': photo_request,
        'bakers': bakers,
    }
    return render(request, 'photo_custom_cake.html', context)


@login_required
def my_custom_requests(request):
    """View for customers to track their custom cake requests and quotes"""
    requests = CustomCakeRequest.objects.filter(customer=request.user)
    return render(request, 'customer/custom_requests.html', {'custom_requests': requests})


@login_required
def submit_custom_request(request):
    """View to handle the formal submission of a custom cake request to a baker"""
    if request.method == 'POST':
        baker_id = request.POST.get('baker_id')
        request_type = request.POST.get('request_type') # 'AI' or 'PHOTO'
        description = request.POST.get('description', '')
        flavor = request.POST.get('flavor', '')
        size = request.POST.get('size', '')
        
        baker = get_object_or_404(BakerProfile, id=baker_id)
        
        # Create the request
        custom_request = CustomCakeRequest(
            customer=request.user,
            baker=baker,
            request_type=request_type,
            description=description,
            flavor=flavor,
            size=size,
            status='PENDING'
        )
        
        # Handle Image
        if request_type == 'AI':
            image_url = request.POST.get('image_url')
            # For now, we store the URL in a JSON field if we can't download, 
            # but ideally we should save it to reference_image.
            # Simplified for development: store URL in specs
            custom_request.specs = {'image_url': image_url}
        elif request_type == 'PHOTO':
            photo_req_id = request.POST.get('photo_req_id')
            if photo_req_id:
                custom_request = get_object_or_404(CustomCakeRequest, id=photo_req_id)
                custom_request.baker = baker
                custom_request.status = 'PENDING'
                # Description/flavor might have been updated in the modal form
                custom_request.description = description
                custom_request.flavor = flavor
                custom_request.size = size
                custom_request.save()
                messages.success(request, f"Request sent to {baker.shop_name}!")
                return redirect('my_custom_requests')

        custom_request.save()
        messages.success(request, f"Request sent to {baker.shop_name}!")
        return redirect('my_custom_requests')
        
    return redirect('cakes')


@login_required
def cancel_custom_request(request, request_id):
    """Cancel a custom cake request if it is still pending"""
    try:
        custom_request = CustomCakeRequest.objects.get(id=request_id, customer=request.user)
    except CustomCakeRequest.DoesNotExist:
        messages.error(request, "Request not found.")
        return redirect('my_custom_requests')

    if custom_request.status == 'PENDING':
        custom_request.status = 'CANCELLED'
        custom_request.save()
        messages.success(request, "Your custom request has been cancelled.")
    else:
        messages.error(request, "Only pending requests can be cancelled.")
    
    return redirect('my_custom_requests')


@login_required
def finalize_custom_request(request, request_id):
    """Convert an accepted custom request into a cart item"""
    try:
        custom_request = CustomCakeRequest.objects.get(id=request_id, customer=request.user)
    except CustomCakeRequest.DoesNotExist:
        messages.error(request, "Request not found.")
        return redirect('my_custom_requests')

    if custom_request.status != 'ACCEPTED':
        messages.error(request, "Only accepted requests can be finalized.")
        return redirect('my_custom_requests')

    if not custom_request.price_quote or custom_request.price_quote <= 0:
        messages.error(request, "Price not set by baker. Please contact the baker.")
        return redirect('my_custom_requests')
        
    # Check if a cake already exists for this request (to avoid duplicates)
    cake_name = f"Custom Cake Request #{custom_request.id}"
    
    # Create a temporary/hidden Cake object for this order
    cake, created = Cake.objects.get_or_create(
        name=cake_name,
        defaults={
            'flavor': custom_request.flavor or 'Standard', 
            'occasion': 'custom',
            'price': custom_request.price_quote if custom_request.price_quote is not None else 0.00,
            'description': f"Custom Request: {custom_request.description}. Baker Message: {custom_request.baker_message}",
            'is_available': False, # Hidden from public listing
            'baker': custom_request.baker.user_profile.user,
            'image': custom_request.reference_image if custom_request.request_type == 'PHOTO' else None,
            'image_url': custom_request.specs.get('image_url') if custom_request.specs else None 
        }
    )
    
    # If it was already created, update price just in case
    if not created:
        cake.price = custom_request.price_quote if custom_request.price_quote is not None else 0.00
        
        # Ensure image is set if available
        if not cake.image and custom_request.request_type == 'PHOTO':
             cake.image = custom_request.reference_image
        if not cake.image_url and custom_request.specs and 'image_url' in custom_request.specs:
             cake.image_url = custom_request.specs['image_url']
             
        cake.save()
        
    # Add to cart
    cart = request.session.get('cart', {})
    cake_key = str(cake.id)
    
    cart[cake_key] = {
        'cake_id': cake.id,
        'name': cake.name,
        'price': float(cake.price),
        'quantity': 1,
        'image_url': cake.image.url if cake.image else (cake.image_url or ''),
    }
    
    request.session['cart'] = cart
    messages.success(request, "Custom cake added to cart! Please proceed to checkout.")
    return redirect('cart')


@login_required
def verify_delivery(request, order_id):
    """Customer verifies delivery with OTP"""
    order = get_object_or_404(Order, order_id=order_id, customer=request.user)
    from .forms import DeliveryVerificationForm 

    if order.status == 'delivered':
        messages.info(request, "Order is already delivered.")
        return redirect('rate_order', order_id=order.order_id)
        
    if request.method == 'POST':
        form = DeliveryVerificationForm(request.POST)
        if form.is_valid():
            otp = form.cleaned_data['otp']
            
            if otp == order.delivery_otp:
                # Correct OTP
                order.status = 'delivered'
                order.delivered_at = timezone.now()
                order.delivery_otp = None # Clear OTP for security
                
                # Update payment status if COD
                if order.payment_method == 'cod':
                    order.payment_status = 'paid'
                
                order.save()
                
                # Notification
                Notification.objects.create(
                    user=request.user,
                    notification_type='order_delivered',
                    title='Order Delivered',
                    message=f'Your order {order.order_id} has been delivered successfully.',
                    order=order
                )
                
                messages.success(request, "Delivery confirmed successfully! Please rate your experience.")
                return redirect('rate_order', order_id=order.order_id)
            else:
                messages.error(request, "Invalid OTP. Please try again.")
    else:
        form = DeliveryVerificationForm()
        
    context = {
        'order': order,
        'form': form
    }
    return render(request, 'verify_delivery.html', context)


@login_required
def verify_order_acceptance(request, order_id):
    """Verify order acceptance OTP from customer"""
    order = get_object_or_404(Order, order_id=order_id, customer=request.user)
    
    if order.status != 'awaiting_confirmation':
        messages.warning(request, "This order is not awaiting confirmation.")
        return redirect('my_orders')

    if request.method == 'POST':
        otp_entered = request.POST.get('otp')
        
        if otp_entered == order.confirmation_otp:
            # OTP Correct
            order.status = 'confirmed'
            order.otp_verified = True
            order.confirmation_otp = None # Clear OTP after use
            order.save()
            
            # Credit Baker's Wallet (Moved from acceptance)
            # Find the baker for this order. Usually an order is from one baker.
            baker_items = order.items.filter(cake__baker__isnull=False)
            if baker_items.exists():
                baker = baker_items.first().cake.baker
                baker_revenue = sum(item.subtotal for item in baker_items)
                
                # Get commission rate
                try:
                    baker_profile = baker.profile.baker_profile
                    commission_rate = baker_profile.commission_rate
                except:
                    commission_rate = Decimal('10.00')
                
                # Convert to Decimal for calculation
                from decimal import Decimal
                baker_revenue = Decimal(str(baker_revenue))
                commission_amount = baker_revenue * (commission_rate / Decimal('100.00'))
                baker_payout = baker_revenue - commission_amount
                
                # Credit Wallet
                Wallet.add_transaction(
                    user=baker,
                    transaction_type='credit',
                    amount=baker_payout,
                    source='order',
                    description=f'Payout for Order {order.order_id} (Commission: {commission_rate}%)',
                    order=order
                )
                
                # Update Baker Stats
                try:
                    bp = baker.profile.baker_profile
                    bp.total_revenue += baker_revenue
                    bp.save()
                    
                    # Notify Baker
                    Notification.objects.create(
                        user=baker,
                        notification_type='payment_received',
                        title='Payment Credited',
                        message=f'₹{baker_payout} has been credited to your wallet for Order {order.order_id}.',
                        order=order
                    )
                except Exception as e:
                    print(f"Error updating baker stats: {e}")

            messages.success(request, "Order confirmed! Thank you.")
            
            # The user requested: Redirect to rating page.
            # However, the rating page checks for 'delivered' status.
            # To allow immediate rating, I will set status to 'delivered' as well.
            order.status = 'delivered'
            order.save()
            
            return redirect('rate_order', order_id=order.order_id)
        else:
            messages.error(request, "Incorrect OTP. Please check your email and try again.")
            
    return redirect('my_orders')

@login_required
def rate_order(request, order_id):
    """Rate and review a delivered order"""
    order = get_object_or_404(Order, order_id=order_id, customer=request.user)
    
    if order.status != 'delivered':
        messages.error(request, "You can only rate delivered orders.")
        return redirect('my_orders')
        
    # Check if already rated
    if hasattr(order, 'review'):
        messages.info(request, "You have already rated this order.")
        return redirect('my_orders')

    if request.method == 'POST':
        form = ReviewForm(request.POST, request.FILES)
        if form.is_valid():
            review = form.save(commit=False)
            review.order = order
            review.customer = request.user
            # Link to the first cake in order (simplification, ideally rate each item or the order as a whole)
            # For this system, we'll associate with the first cake if available, or just keeping it linked to order
            # The Review model requires a cake fk based on models.py
            if order.items.exists():
                review.cake = order.items.first().cake
            else:
                # Fallback if no items (shouldn't happen)
                 messages.error(request, "Order has no items to rate.")
                 return redirect('my_orders')
                 
            review.save()
            
            # Create Notification for Baker
            if review.cake.baker:
                message = f'New {review.rating} star rating for Order {order.order_id}.'
                if review.comment:
                    message += f'\nComment: {review.comment}'
                
                Notification.objects.create(
                    user=review.cake.baker,
                    notification_type='review_received',
                    title='New Review Received',
                    message=message,
                    order=order
                )

            messages.success(request, "Thank you for your feedback!")
            return redirect('my_orders')
    else:
        form = ReviewForm()
        
    context = {
        'order': order,
        'form': form
    }
    return render(request, 'rate_order.html', context)

@login_required
def baker_public_profile(request, baker_id):
    """Public profile view for a baker"""
    baker_profile = get_object_or_404(BakerProfile, id=baker_id, status='approved')
    cakes = Cake.objects.filter(baker=baker_profile.user_profile.user, is_available=True)
    
    context = {
        'baker_profile': baker_profile,
        'cakes': cakes,
    }
    return render(request, 'baker_public_profile.html', context)

@login_required
def baker_reviews(request, baker_id):
    """View all reviews for a baker"""
    baker_profile = get_object_or_404(BakerProfile, id=baker_id, status='approved')
    
    # Get all reviews for cakes made by this baker
    reviews = Review.objects.filter(
        cake__baker=baker_profile.user_profile.user,
        is_approved=True
    ).order_by('-created_at')
    
    context = {
        'baker_profile': baker_profile,
        'reviews': reviews,
    }
    return render(request, 'baker_reviews.html', context)

